"""Salons de jeu (« rooms ») et arbitrage, par-dessus le réseau pair-à-pair de QChat.

Une *room* est un salon éphémère, invisible dans la liste des conversations : tout son trafic passe
par des paquets ``t:"game"`` et n'apparaît jamais dans l'historique du chat. Elle se lance depuis
n'importe quelle conversation (directe ou groupe).

Modèle d'arbitre, sans serveur : **le host (celui qui lance = premier dans la room) fait l'arbitre**.
Son poste tient la partie autoritaire, tire les dés de tout le monde, et transmet à chaque joueur,
par message invisible, **sa seule main** ; l'état public (tours, enchère, nombre de dés) est diffusé
à tous. Les joueurs n'envoient que leurs actions au host, qui valide et rediffuse.

Protocole (champ ``ev`` d'un paquet ``t:"game"``) :

- ``invite``  host → invités : proposition de partie (``room``, ``game``, ``host_name``).
- ``join``    invité → host : je rejoins.
- ``leave``   participant → host : je quitte le salon / la partie.
- ``roster``  host → tous : composition du salon (``players``, ``host``, ``started``).
- ``state``   host → chaque joueur : état public + **sa** main (``hand``) + dénouement éventuel.
- ``act``     joueur → host : une action (``bid`` / ``dudo`` / ``calza``).
- ``end``     host → tous : la partie/le salon se termine (``reason``).
"""

import json
import threading
import uuid

from . import perudo

MAX_PLAYERS = 8
_HEX = set("0123456789abcdef")


def _is_room_id(s):
    return isinstance(s, str) and 8 <= len(s) <= 64 and all(c in _HEX for c in s)


class Room:
    """Un salon, du point de vue d'un poste.

    ``role`` : ``host`` ou ``player``. ``members`` : vk → cid (cid ``None`` pour moi).
    ``order`` : ordre d'arrivée (le host d'abord), qui fixe l'ordre de table."""

    def __init__(self, rid, game, role, host_vk, host_cid):
        self.id = rid
        self.game = game                 # "perudo"
        self.role = role
        self.host_vk = host_vk
        self.host_cid = host_cid          # None si je suis le host
        self.phase = "lobby"              # lobby | playing | over
        self.members = {}                 # vk -> cid (None = moi)
        self.names = {}                   # vk -> nom
        self.order = []                   # vk, dans l'ordre d'arrivée
        self.engine = None                # PerudoGame (host seulement)

    def add(self, vk, cid, name):
        if vk not in self.members:
            self.order.append(vk)
        self.members[vk] = cid
        self.names[vk] = name

    def remove(self, vk):
        self.members.pop(vk, None)
        self.names.pop(vk, None)
        if vk in self.order:
            self.order.remove(vk)

    def roster(self):
        return {"host": self.host_vk, "started": self.phase != "lobby",
                "players": [{"vk": vk, "name": self.names.get(vk, "?")} for vk in self.order]}


class GameHub:
    """Gère toutes les rooms de ce poste et route les paquets ``t:"game"``."""

    def __init__(self, core):
        self.core = core
        self.rooms = {}                   # room id -> Room
        self._lock = threading.RLock()

    # ------------------------------------------------------------- utilitaires
    def _me(self):
        return self.core.identity.vk_hex

    def _my_name(self):
        return self.core.name or "Moi"

    def _flush(self, cids):
        cids = [c for c in cids if c is not None]
        if cids:
            self.core.request_flush(cids)

    def _emit(self, kind, room, **extra):
        # On fait transiter l'événement local par JSON pour que host et joueurs voient
        # exactement la même forme de données (tuples -> listes, etc.).
        data = json.loads(json.dumps({"kind": kind, "room": room, **extra}))
        self.core._emit("game_event", **data)

    def _conv_participants(self, conv):
        """Contacts (cid) à inviter depuis une conversation, hors moi-même."""
        kind, ident = conv.split(":", 1)
        if kind == "g":
            return list(self.core.store.group_member_ids(ident))
        return [int(ident)]

    # -------------------------------------------------------------- côté host
    def launch(self, conv, game="perudo"):
        """Lance une session depuis ``conv``. Je deviens host (premier dans la room)."""
        with self._lock:
            rid = uuid.uuid4().hex
            room = Room(rid, game, "host", self._me(), None)
            room.add(self._me(), None, self._my_name())
            self.rooms[rid] = room
            recipients = [c for c in self._conv_participants(conv) if self.core._keyed(c)]
            payload = {"t": "game", "room": rid, "ev": "invite", "game": game,
                       "host_name": self._my_name()}
            for cid in recipients:
                self.core.store.enqueue(cid, payload)
            self._flush(recipients)
            self._emit("lobby", rid, roster=room.roster(), role="host")
        return rid

    def start(self, rid, dice=5, mode="dice", lives=3):
        """Le host démarre la partie avec sa configuration (dés par joueur, mode, vies)."""
        with self._lock:
            room = self.rooms.get(rid)
            if not room or room.role != "host" or room.phase != "lobby" or len(room.order) < 2:
                return False
            dice = max(1, min(6, int(dice)))
            lives = max(1, min(9, int(lives)))
            mode = mode if mode in ("dice", "lives") else "dice"
            room.phase = "playing"
            room.engine = perudo.PerudoGame(room.order, names=dict(room.names),
                                            start_dice=dice, mode=mode, lives=lives)
            self._send_state(room)
            self._send_roster(room)
        return True

    def act(self, rid, action, qty=None, face=None):
        """Action d'un joueur. Côté host : appliquée directement. Côté joueur : envoyée au host."""
        with self._lock:
            room = self.rooms.get(rid)
            if not room:
                return False
            if room.role == "host":
                return self._apply(room, self._me(), action, qty, face)
            payload = {"t": "game", "room": rid, "ev": "act", "action": action}
            if qty is not None:
                payload["qty"] = int(qty)
            if face is not None:
                payload["face"] = int(face)
            self.core.store.enqueue(room.host_cid, payload)
            self._flush([room.host_cid])
        return True

    def _apply(self, room, actor_vk, action, qty, face):
        g = room.engine
        if g is None or room.phase != "playing":
            return False
        if g.phase == "reveal":
            return False
        last = None
        if action == "bid":
            if not g.do_bid(actor_vk, qty, face):
                return False
            last = g.last
        elif action == "dudo":
            last = g.do_dudo(actor_vk)
            if last is None:
                return False
        elif action == "calza":
            last = g.do_calza(actor_vk)
            if last is None:
                return False
        else:
            return False
        if g.phase == "over":
            room.phase = "over"
        self._send_state(room, last=last)
        return True

    def next_round(self, rid):
        """Le host passe à la manche suivante après un dénouement."""
        with self._lock:
            room = self.rooms.get(rid)
            if not room or room.role != "host" or not room.engine:
                return False
            if room.engine.next_round():
                self._send_state(room)
                return True
        return False

    def autoplay(self, rid):
        """Le host joue à la place du joueur actif (inactivité) : petite enchère légale, ou Dudo
        si la plus petite enchère dépasse le nombre de dés en jeu."""
        with self._lock:
            room = self.rooms.get(rid)
            if not room or room.role != "host" or not room.engine or room.phase != "playing":
                return False
            g = room.engine
            if g.phase != "bidding":
                return False
            pid = g.turn
            total = sum(g.dice.values())
            if g.bid is None:
                return self._apply(room, pid, "bid", 1, 2)
            q, f = perudo.min_raise(tuple(g.bid))
            if q <= total:
                return self._apply(room, pid, "bid", q, f)
            return self._apply(room, pid, "dudo")

    def _send_roster(self, room):
        payload = {"t": "game", "room": room.id, "ev": "roster", **room.roster()}
        targets = [cid for cid in room.members.values() if cid is not None]
        for cid in targets:
            self.core.store.enqueue(cid, payload)
        self._flush(targets)
        self._emit("lobby", room.id, roster=room.roster(), role="host")

    def _send_state(self, room, last=None):
        """Diffuse l'état public à chacun, avec sa seule main. ``last`` : dénouement à animer."""
        g = room.engine
        pub = g.public_state()
        flush = []
        for vk, cid in list(room.members.items()):
            hand = g.hand(vk)
            if cid is None:                       # moi (host)
                self._emit("state", room.id, state=pub, hand=hand, last=last, role=room.role)
            else:
                payload = {"t": "game", "room": room.id, "ev": "state", "state": pub, "hand": hand}
                if last is not None:
                    payload["last"] = last
                self.core.store.enqueue(cid, payload)
                flush.append(cid)
        self._flush(flush)

    # ------------------------------------------------------------------- chat
    def send_chat(self, rid, text):
        """Envoie un message dans le chat du salon (trash-talk). Il ne va jamais dans la conversation."""
        text = (text or "").strip()[:500]
        if not text:
            return
        with self._lock:
            room = self.rooms.get(rid)
            if not room:
                return
            if room.role == "host":
                self._broadcast_chat(room, self._me(), self._my_name(), text)
            else:
                self.core.store.enqueue(room.host_cid,
                                        {"t": "game", "room": rid, "ev": "chat", "text": text})
                self._flush([room.host_cid])

    def _broadcast_chat(self, room, vk, name, text):
        flush = []
        for mvk, cid in list(room.members.items()):
            if cid is None:
                self._emit("chat", room.id, vk=vk, who=name, text=text, mine=(vk == self._me()))
            else:
                self.core.store.enqueue(cid, {"t": "game", "room": room.id, "ev": "chat",
                                              "from": vk, "name": name, "text": text})
                flush.append(cid)
        self._flush(flush)

    # ------------------------------------------------------------ côté joueur
    def join(self, rid):
        """Je rejoins un salon sur invitation."""
        with self._lock:
            room = self.rooms.get(rid)
            if not room or room.role != "player" or room.phase != "lobby":
                return False
            payload = {"t": "game", "room": rid, "ev": "join"}
            self.core.store.enqueue(room.host_cid, payload)
            self._flush([room.host_cid])
            self._emit("lobby", rid, roster=room.roster(), role="player", joining=True)
        return True

    def leave(self, rid):
        """Je quitte un salon ou une partie (fermeture de la fenêtre)."""
        with self._lock:
            room = self.rooms.pop(rid, None)
            if not room:
                return
            if room.role == "host":
                payload = {"t": "game", "room": rid, "ev": "end", "reason": "host_left"}
                targets = [cid for cid in room.members.values() if cid is not None]
                for cid in targets:
                    self.core.store.enqueue(cid, payload)
                self._flush(targets)
            else:
                payload = {"t": "game", "room": rid, "ev": "leave"}
                self.core.store.enqueue(room.host_cid, payload)
                self._flush([room.host_cid])

    # --------------------------------------------------------- réception brute
    def handle(self, cid, obj):
        """Traite un paquet ``t:"game"`` reçu du contact ``cid`` (déjà authentifié)."""
        rid = obj.get("room")
        ev = obj.get("ev")
        if not _is_room_id(rid) or not isinstance(ev, str):
            return
        with self._lock:
            if ev == "invite":
                self._on_invite(cid, rid, obj)
            elif ev == "join":
                self._on_join(cid, rid)
            elif ev == "leave":
                self._on_leave(cid, rid)
            elif ev == "roster":
                self._on_roster(cid, rid, obj)
            elif ev == "state":
                self._on_state(cid, rid, obj)
            elif ev == "act":
                self._on_act(cid, rid, obj)
            elif ev == "chat":
                self._on_chat(cid, rid, obj)
            elif ev == "end":
                self._on_end(cid, rid, obj)

    def _on_invite(self, cid, rid, obj):
        if rid in self.rooms:
            return
        game = obj.get("game")
        if game != "perudo":
            return
        c = self.core.store.get_contact(cid)
        if not c:
            return
        room = Room(rid, game, "player", c.vk, cid)
        host_name = obj.get("host_name") if isinstance(obj.get("host_name"), str) else c.name
        room.add(c.vk, cid, host_name[:64])
        room.add(self._me(), None, self._my_name())
        self.rooms[rid] = room
        self._emit("invite", rid, game=game, host_name=host_name[:64], host_cid=cid)

    def _on_join(self, cid, rid):
        room = self.rooms.get(rid)
        if not room or room.role != "host" or room.phase != "lobby":
            return
        if len(room.order) >= MAX_PLAYERS:
            return
        c = self.core.store.get_contact(cid)
        if not c:
            return
        room.add(c.vk, cid, c.name)
        self._send_roster(room)

    def _on_leave(self, cid, rid):
        room = self.rooms.get(rid)
        if not room or room.role != "host":
            return
        c = self.core.store.get_contact(cid)
        if not c:
            return
        if room.phase == "lobby":
            room.remove(c.vk)
            self._send_roster(room)
        else:
            # En pleine partie : on retire ses dés et on continue (ou on clôt).
            if room.engine and c.vk in room.engine.dice:
                room.engine.dice[c.vk] = 0
                room.remove(c.vk)
                if len([v for v in room.engine.alive()]) <= 1:
                    room.phase = "over"
                self._send_state(room)

    def _on_roster(self, cid, rid, obj):
        room = self.rooms.get(rid)
        if not room or room.role != "player" or room.host_cid != cid:
            return
        players = obj.get("players")
        if not isinstance(players, list):
            return
        room.order = []
        room.members = {}
        room.names = {}
        for p in players[:MAX_PLAYERS]:
            if not isinstance(p, dict):
                continue
            vk, name = p.get("vk"), p.get("name")
            if not isinstance(vk, str):
                continue
            mycid = None if vk == self._me() else (cid if vk == room.host_vk else "?")
            room.add(vk, mycid, (name if isinstance(name, str) else "?")[:64])
        if obj.get("started"):
            room.phase = "playing"
        self._emit("lobby", rid, roster=room.roster(), role="player",
                   started=bool(obj.get("started")))

    def _on_state(self, cid, rid, obj):
        room = self.rooms.get(rid)
        if not room or room.role != "player" or room.host_cid != cid:
            return
        state = obj.get("state")
        hand = obj.get("hand")
        if not isinstance(state, dict) or not isinstance(hand, list):
            return
        room.phase = "over" if state.get("phase") == "over" else "playing"
        self._emit("state", rid, state=state, hand=hand, last=obj.get("last"), role="player")

    def _on_act(self, cid, rid, obj):
        room = self.rooms.get(rid)
        if not room or room.role != "host" or room.phase != "playing":
            return
        c = self.core.store.get_contact(cid)
        if not c or c.vk not in room.members:
            return
        action = obj.get("action")
        self._apply(room, c.vk, action, obj.get("qty"), obj.get("face"))

    def _on_chat(self, cid, rid, obj):
        room = self.rooms.get(rid)
        if not room:
            return
        text = obj.get("text")
        if not isinstance(text, str) or not text.strip():
            return
        text = text.strip()[:500]
        c = self.core.store.get_contact(cid)
        if not c:
            return
        if room.role == "host":
            if c.vk not in room.members:
                return
            self._broadcast_chat(room, c.vk, c.name, text)
        elif room.host_cid == cid:
            frm = obj.get("from") if isinstance(obj.get("from"), str) else c.vk
            name = obj.get("name") if isinstance(obj.get("name"), str) else c.name
            self._emit("chat", rid, vk=frm, who=name[:64], text=text, mine=(frm == self._me()))

    def _on_end(self, cid, rid, obj):
        room = self.rooms.get(rid)
        if not room or room.role != "player" or room.host_cid != cid:
            return
        self.rooms.pop(rid, None)
        self._emit("end", rid, reason=obj.get("reason") or "ended")

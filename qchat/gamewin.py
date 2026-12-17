"""Fenêtre de jeu du Perudo : lobby, plateau animé (Cairo) et écran de fin.

Une fenêtre par salon (``room``). Elle ne connaît rien des règles : elle affiche l'état public que
le host diffuse, la main privée reçue, et joue les petites animations (lancer de dés, pulsation du
joueur actif, révélation au Dudo, confettis de victoire). Les actions partent vers le ``GameHub``.
"""

import math
import random

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import perudo  # noqa: E402

WIDTH = 620
BOARD_H = 400
ROLL_T = 0.75          # durée du lancer de dés
REVEAL_HOLD = 4.0      # temps d'affichage d'un dénouement avant la manche suivante


def _rgb(hexstr):
    h = hexstr.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _initials(name):
    parts = [p for p in (name or "?").split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def _rounded(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


_PIPS = {
    1: [(.5, .5)],
    2: [(.28, .28), (.72, .72)],
    3: [(.28, .28), (.5, .5), (.72, .72)],
    4: [(.3, .3), (.7, .3), (.3, .7), (.7, .7)],
    5: [(.3, .3), (.7, .3), (.5, .5), (.3, .7), (.7, .7)],
    6: [(.3, .27), (.7, .27), (.3, .5), (.7, .5), (.3, .73), (.7, .73)],
}


def _draw_die(cr, x, y, s, face, pal, back=False, wild=False, dim=False):
    """Un dé de côté ``s`` en (x, y). ``back`` : face cachée. ``wild`` : un 1 (paco), mis en valeur."""
    _rounded(cr, x, y, s, s, s * 0.22)
    if back:
        r, g, b = _rgb(pal["accent"])
        cr.set_source_rgb(r, g, b)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.25)
        cr.set_line_width(max(1, s * 0.05))
        cr.stroke()
        cr.set_source_rgba(1, 1, 1, 0.9)
        cr.select_font_face("sans", 0, 1)
        cr.set_font_size(s * 0.5)
        ext = cr.text_extents("?")
        cr.move_to(x + s / 2 - ext.width / 2 - ext.x_bearing, y + s / 2 - ext.height / 2 - ext.y_bearing)
        cr.show_text("?")
        return
    # face blanche (ou ambre pour un 1 joker)
    if wild:
        cr.set_source_rgb(*_rgb("#ffd66b"))
    else:
        cr.set_source_rgb(0.98, 0.98, 0.99)
    cr.fill_preserve()
    cr.set_source_rgba(0, 0, 0, 0.12 if not dim else 0.06)
    cr.set_line_width(max(1, s * 0.04))
    cr.stroke()
    pip = _rgb(pal["accent"]) if wild else (0.12, 0.12, 0.14)
    a = 0.4 if dim else 1.0
    cr.set_source_rgba(pip[0], pip[1], pip[2], a)
    pr = s * 0.09
    for px, py in _PIPS.get(face, []):
        cr.arc(x + px * s, y + py * s, pr, 0, 2 * math.pi)
        cr.fill()


class GameWindow(Gtk.Window):
    def __init__(self, app, rid, mode="lobby", host_name="", game="perudo"):
        super().__init__(type=Gtk.WindowType.TOPLEVEL, title="Perudo")
        self.app = app
        self.core = app.core
        self.rid = rid
        self.role = "host" if mode == "lobby_host" else "player"
        self.me = self.core.identity.vk_hex
        self.state = None
        self.hand = []
        self.last = None
        self._roll_at = 0.0
        self._reveal_at = 0.0
        self._advanced_round = -1
        self._round = 0
        self._seats = {}            # vk -> rect (x, y, w, h) pour la pulsation
        self.rng = random.Random()
        self._confetti = []
        self._closed = False
        self._shown_board = False

        self.set_default_size(WIDTH, 540)
        self.set_resizable(False)
        try:
            self.set_transient_for(app.win)
        except Exception:
            pass
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.connect("destroy", self._on_destroy)
        self.connect("key-press-event", self._on_key)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                               transition_duration=150)
        self.add(self.stack)
        self._build_invite(host_name)
        self._build_lobby()
        self._build_board()
        self._build_over()

        if mode == "invite":
            self.stack.set_visible_child_name("invite")
        else:
            self.stack.set_visible_child_name("lobby")
        self.area.add_tick_callback(self._tick)
        self.show_all()
        self._refresh_lobby_controls()

    # ======================================================================
    # Pages
    # ======================================================================
    def _title(self, text, sub=None):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t = Gtk.Label(xalign=0.5)
        t.set_markup(f"<span size='xx-large' weight='bold'>🎲  {text}</span>")
        box.pack_start(t, False, False, 0)
        if sub:
            s = Gtk.Label(label=sub, xalign=0.5)
            s.get_style_context().add_class("dim-label")
            box.pack_start(s, False, False, 0)
        return box

    def _build_invite(self, host_name):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin=28)
        page.set_valign(Gtk.Align.CENTER)
        page.pack_start(self._title("Perudo", "Les dés menteurs"), False, False, 0)
        self.invite_label = Gtk.Label(xalign=0.5)
        self.invite_label.set_line_wrap(True)
        self.invite_label.set_markup(f"<b>{GLib.markup_escape_text(host_name)}</b> vous invite à jouer.")
        page.pack_start(self.invite_label, False, False, 0)
        btns = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        join = Gtk.Button(label="Rejoindre")
        join.get_style_context().add_class("suggested-action")
        join.connect("clicked", self._do_join)
        refuse = Gtk.Button(label="Refuser")
        refuse.connect("clicked", lambda *_: self.close())
        btns.pack_start(join, False, False, 0)
        btns.pack_start(refuse, False, False, 0)
        page.pack_start(btns, False, False, 0)
        self.stack.add_named(page, "invite")

    def _build_lobby(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin=24)
        page.pack_start(self._title("Salon Perudo", "Les joueurs rejoignent la partie…"), False, False, 0)
        frame = Gtk.Frame()
        frame.set_shadow_type(Gtk.ShadowType.IN)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_height(190)
        self.lobby_list = Gtk.ListBox()
        self.lobby_list.set_selection_mode(Gtk.SelectionMode.NONE)
        sc.add(self.lobby_list)
        frame.add(sc)
        page.pack_start(frame, True, True, 0)
        self.lobby_hint = Gtk.Label(xalign=0.5)
        self.lobby_hint.get_style_context().add_class("dim-label")
        page.pack_start(self.lobby_hint, False, False, 0)
        btns = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        self.start_btn = Gtk.Button(label="Démarrer la partie")
        self.start_btn.get_style_context().add_class("suggested-action")
        self.start_btn.connect("clicked", lambda *_: self.core.games.start(self.rid))
        quit_btn = Gtk.Button(label="Quitter")
        quit_btn.connect("clicked", lambda *_: self.close())
        btns.pack_start(self.start_btn, False, False, 0)
        btns.pack_start(quit_btn, False, False, 0)
        page.pack_start(btns, False, False, 0)
        self.stack.add_named(page, "lobby")

    def _build_board(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=10)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(WIDTH - 20, BOARD_H)
        self.area.connect("draw", self._draw_board)
        page.pack_start(self.area, True, True, 0)

        # Contrôles d'enchère
        ctrl = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        ctrl.pack_start(Gtk.Label(label="Je parie"), False, False, 0)
        self.qty = Gtk.SpinButton.new_with_range(1, 40, 1)
        ctrl.pack_start(self.qty, False, False, 0)
        ctrl.pack_start(Gtk.Label(label="×"), False, False, 0)
        self.face_btns = []
        fbox = Gtk.Box()
        fbox.get_style_context().add_class("linked")
        for f in range(1, 7):
            b = Gtk.ToggleButton()
            b.set_tooltip_text("Les 1 sont jokers" if f == 1 else f"Valeur {f}")
            da = Gtk.DrawingArea()
            da.set_size_request(30, 30)
            da.connect("draw", self._draw_face_btn, f)
            b.add(da)
            b.connect("toggled", self._on_face_toggle, f)
            self.face_btns.append(b)
            fbox.pack_start(b, False, False, 0)
        ctrl.pack_start(fbox, False, False, 0)
        self.bid_btn = Gtk.Button(label="Enchérir")
        self.bid_btn.get_style_context().add_class("suggested-action")
        self.bid_btn.connect("clicked", self._do_bid)
        ctrl.pack_start(self.bid_btn, False, False, 0)
        page.pack_start(ctrl, False, False, 0)

        actions = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        self.dudo_btn = Gtk.Button(label="🗣  Dudo (menteur !)")
        self.dudo_btn.get_style_context().add_class("destructive-action")
        self.dudo_btn.connect("clicked", lambda *_: self.core.games.act(self.rid, "dudo"))
        self.calza_btn = Gtk.Button(label="🎯  Calza (pile !)")
        self.calza_btn.connect("clicked", lambda *_: self.core.games.act(self.rid, "calza"))
        actions.pack_start(self.dudo_btn, False, False, 0)
        actions.pack_start(self.calza_btn, False, False, 0)
        page.pack_start(actions, False, False, 0)

        self.turn_label = Gtk.Label(xalign=0.5)
        page.pack_start(self.turn_label, False, False, 0)
        self._face = None
        self.stack.add_named(page, "board")

    def _build_over(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin=24)
        page.set_valign(Gtk.Align.CENTER)
        self.over_area = Gtk.DrawingArea()
        self.over_area.set_size_request(WIDTH - 40, 170)
        self.over_area.connect("draw", self._draw_confetti)
        page.pack_start(self.over_area, False, False, 0)
        self.over_label = Gtk.Label(xalign=0.5)
        page.pack_start(self.over_label, False, False, 0)
        close = Gtk.Button(label="Fermer")
        close.set_halign(Gtk.Align.CENTER)
        close.connect("clicked", lambda *_: self.close())
        page.pack_start(close, False, False, 0)
        self.stack.add_named(page, "over")

    # ======================================================================
    # Événements entrants (appelés sur le thread GUI)
    # ======================================================================
    def on_lobby(self, roster, role, **_):
        if role == "host":
            self.role = "host"
        self._render_roster(roster)
        if self.stack.get_visible_child_name() == "invite":
            self.stack.set_visible_child_name("lobby")
        self._refresh_lobby_controls()

    def on_state(self, state, hand, last=None, **_):
        prev_round = self._round
        self.state = state
        self.hand = list(hand or [])
        self.last = last
        self._round = state.get("round", 0)
        if self.stack.get_visible_child_name() not in ("board", "over"):
            self.stack.set_visible_child_name("board")
        now = GLib.get_monotonic_time() / 1e6
        if last and last.get("kind") in ("dudo", "calza"):
            self._reveal_at = now
            if last.get("reveal"):
                self._seed_confetti()
        elif self._round != prev_round:
            self._roll_at = now          # nouvelle manche : on relance les dés
            self._reveal_at = 0.0
        if state.get("phase") == "over":
            GLib.timeout_add(1200, self._to_over)
        else:
            self._maybe_autoadvance()
        self._sync_controls()
        self.area.queue_draw()
        if not self._shown_board:
            self._shown_board = True
            self.present()
        elif state.get("turn") == self.me and state.get("phase") == "bidding" and self._reveal_at == 0.0:
            self.set_urgency_hint(True)      # c'est mon tour : clignote dans la barre des tâches

    def on_end(self, reason="", **_):
        if self._closed:
            return
        if self.stack.get_visible_child_name() == "over":
            return
        self.turn_label.set_markup("<b>L'hôte a quitté : partie terminée.</b>")
        d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.INFO,
                              buttons=Gtk.ButtonsType.OK, text="Partie terminée",
                              secondary_text="L'hôte a quitté le salon.")
        d.run()
        d.destroy()
        self.close()

    # ======================================================================
    # Lobby
    # ======================================================================
    def _render_roster(self, roster):
        for ch in self.lobby_list.get_children():
            self.lobby_list.remove(ch)
        players = roster.get("players", [])
        host = roster.get("host")
        for i, p in enumerate(players):
            row = Gtk.Box(spacing=10, margin=8)
            av = Gtk.DrawingArea()
            av.set_size_request(34, 34)
            av.connect("draw", self._draw_seat_avatar, p.get("name", "?"))
            row.pack_start(av, False, False, 0)
            name = p.get("name", "?")
            tags = []
            if p.get("vk") == host:
                tags.append("hôte")
            if p.get("vk") == self.me:
                tags.append("vous")
            label = Gtk.Label(xalign=0)
            suffix = f"  <small>({', '.join(tags)})</small>" if tags else ""
            label.set_markup(f"<b>{GLib.markup_escape_text(name)}</b>{suffix}")
            row.pack_start(label, False, False, 0)
            self.lobby_list.add(row)
        self.lobby_list.show_all()
        n = len(players)
        self.lobby_hint.set_text(f"{n} joueur{'s' if n > 1 else ''} dans le salon"
                                 + ("" if n >= 2 else " — il en faut au moins 2."))

    def _refresh_lobby_controls(self):
        host = self.role == "host"
        self.start_btn.set_visible(host)
        n = len(self.state["players"]) if self.state else len(self.lobby_list.get_children())
        self.start_btn.set_sensitive(host and n >= 2)
        if not host:
            self.lobby_hint.set_text("En attente que l'hôte lance la partie…")

    # ======================================================================
    # Contrôles du plateau
    # ======================================================================
    def _draw_face_btn(self, area, cr, f):
        pal = self.app.theme.palette
        w = area.get_allocated_width()
        h = area.get_allocated_height()
        s = min(w, h) - 6
        _draw_die(cr, (w - s) / 2, (h - s) / 2, s, f, pal, wild=(f == 1))
        return False

    def _on_face_toggle(self, btn, face):
        if btn.get_active():
            self._face = face
            for b in self.face_btns:
                if b is not btn:
                    b.set_active(False)
        elif self._face == face:
            self._face = None

    def _set_face(self, face):
        self._face = face
        for i, b in enumerate(self.face_btns, 1):
            b.set_active(i == face)

    def _my_turn(self):
        return bool(self.state) and self.state.get("turn") == self.me \
            and self.state.get("phase") == "bidding" and self._reveal_at == 0.0

    def _total_dice(self):
        return sum(p["dice"] for p in self.state["players"]) if self.state else 0

    def _sync_controls(self):
        reveal = self._reveal_at > 0.0
        mine = self._my_turn()
        for w in (self.qty, self.bid_btn, self.dudo_btn, self.calza_btn, *self.face_btns):
            w.set_sensitive(mine and not reveal)
        self.qty.set_range(1, max(1, self._total_dice()))
        bid = self.state.get("bid") if self.state else None
        self.dudo_btn.set_sensitive(mine and not reveal and bid is not None)
        # Calza : à son tour, s'il y a une enchère et qu'on n'est pas le dernier enchérisseur.
        can_calza = mine and not reveal and bid is not None \
            and self.state.get("last_bidder") != self.me
        self.calza_btn.set_sensitive(can_calza)
        if mine and not reveal:
            q, f = perudo.min_raise(tuple(bid) if bid else None)
            self.qty.set_value(q)
            self._set_face(f)
        self._update_turn_label(reveal)

    def _update_turn_label(self, reveal):
        if not self.state:
            return
        if self.state.get("phase") == "over":
            self.turn_label.set_text("")
            return
        if reveal and self.last:
            self.turn_label.set_markup(self._reveal_text())
            return
        turn = self.state.get("turn")
        name = self._name(turn)
        if turn == self.me:
            self.turn_label.set_markup("<b>À vous de jouer !</b>")
        else:
            self.turn_label.set_markup(f"Au tour de <b>{GLib.markup_escape_text(name)}</b>…")

    def _reveal_text(self):
        last = self.last or {}
        bid = last.get("bid") or [0, 0]
        actual = last.get("actual", 0)
        loser = self._name(last.get("loser")) if last.get("loser") else None
        gained = self._name(last.get("gained")) if last.get("gained") else None
        face = bid[1]
        fname = "de 1 (paco)" if face == 1 else f"de {face}"
        head = f"Enchère : <b>{bid[0]} × dés {fname}</b>  —  en réalité <b>{actual}</b>"
        if last.get("kind") == "calza":
            if gained:
                return head + f".  🎯 <b>{GLib.markup_escape_text(gained)}</b> tombe pile et récupère un dé !"
            return head + f".  Raté : <b>{GLib.markup_escape_text(loser or '')}</b> perd un dé."
        verb = "avait raison" if (last.get("loser") == last.get("caller")) else "a menti"
        tail = f".  {GLib.markup_escape_text(loser or '')} perd un dé." if loser else "."
        elim = last.get("eliminated")
        if elim:
            tail += f"  💀 {GLib.markup_escape_text(self._name(elim))} est éliminé !"
        return head + tail

    def _do_join(self, *_):
        self.core.games.join(self.rid)
        self.stack.set_visible_child_name("lobby")
        self.lobby_hint.set_text("En attente que l'hôte lance la partie…")

    def _do_bid(self, *_):
        if not self._my_turn() or self._face is None:
            return
        qty = int(self.qty.get_value())
        bid = self.state.get("bid")
        if not perudo.is_legal_raise(tuple(bid) if bid else None, (qty, self._face)):
            self.turn_label.set_markup("<span foreground='#e8412d'>Enchère trop basse.</span>")
            return
        self.core.games.act(self.rid, "bid", qty=qty, face=self._face)

    # ======================================================================
    # Avance automatique des manches (host)
    # ======================================================================
    def _maybe_autoadvance(self):
        if self.role != "host" or not self.last or self._reveal_at == 0.0:
            return
        if self.state.get("phase") == "over" or self._round == self._advanced_round:
            return
        self._advanced_round = self._round
        GLib.timeout_add(int(REVEAL_HOLD * 1000), self._advance)

    def _advance(self):
        if not self._closed and self.role == "host":
            self.core.games.next_round(self.rid)
        return False

    def _to_over(self):
        if not self._closed:
            self._render_over()
            self.stack.set_visible_child_name("over")
        return False

    # ======================================================================
    # Dessin du plateau
    # ======================================================================
    def _name(self, vk):
        if not self.state:
            return "?"
        for p in self.state["players"]:
            if p["id"] == vk:
                return p["name"]
        return "?"

    def _draw_seat_avatar(self, area, cr, name):
        w = area.get_allocated_width()
        pal = self.app.theme.palette
        cr.set_source_rgb(*_rgb(pal["avatar_bg"]))
        cr.arc(w / 2, w / 2, w / 2, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgb(*_rgb(pal["avatar_fg"]))
        cr.select_font_face("sans", 0, 1)
        cr.set_font_size(w * 0.4)
        txt = _initials(name)
        ext = cr.text_extents(txt)
        cr.move_to(w / 2 - ext.width / 2 - ext.x_bearing, w / 2 - ext.height / 2 - ext.y_bearing)
        cr.show_text(txt)
        return False

    def _draw_board(self, area, cr):
        pal = self.app.theme.palette
        W = area.get_allocated_width()
        H = area.get_allocated_height()
        # fond feutrine
        base = _rgb(pal["chat_bg"])
        cr.set_source_rgb(*base)
        _rounded(cr, 0, 0, W, H, 18)
        cr.fill()
        if not self.state:
            return False
        now = GLib.get_monotonic_time() / 1e6
        rolling = 0 < (now - self._roll_at) < ROLL_T
        reveal = self._reveal_at > 0.0
        players = self.state["players"]
        opponents = [p for p in players if p["id"] != self.me]
        me = next((p for p in players if p["id"] == self.me), None)
        self._seats = {}

        # Adversaires en haut, répartis sur une ligne (deux rangées si > 4).
        rows = [opponents] if len(opponents) <= 4 else [opponents[:len(opponents) // 2 + len(opponents) % 2],
                                                        opponents[len(opponents) // 2 + len(opponents) % 2:]]
        sw = 150
        y = 16
        for row in rows:
            n = len(row)
            total = n * sw
            x0 = (W - total) / 2
            for i, p in enumerate(row):
                self._draw_opponent(cr, pal, x0 + i * sw, y, sw - 14, p, now, reveal)
            y += 112

        # Enchère au centre
        self._draw_bid(cr, pal, W, H)

        # Moi, en bas
        if me:
            self._draw_me(cr, pal, W, H, me, rolling, now)
        return False

    def _seat_ring(self, cr, pal, x, y, w, h, active, now):
        _rounded(cr, x, y, w, h, 14)
        cr.set_source_rgba(*_rgb(pal["bg"]), 0.85)
        cr.fill()
        if active:
            pulse = 0.5 + 0.5 * math.sin(now * 4)
            _rounded(cr, x - 2, y - 2, w + 4, h + 4, 16)
            r, g, b = _rgb(pal["accent"])
            cr.set_source_rgba(r, g, b, 0.4 + 0.5 * pulse)
            cr.set_line_width(3)
            cr.stroke()

    def _draw_opponent(self, cr, pal, x, y, w, p, now, reveal):
        h = 96
        active = self.state.get("turn") == p["id"] and self.state.get("phase") == "bidding" and not reveal
        self._seat_ring(cr, pal, x, y, w, h, active, now)
        self._seats[p["id"]] = (x, y, w, h)
        # avatar + nom
        cx = x + 26
        cy = y + 24
        cr.set_source_rgb(*_rgb(pal["avatar_bg"]))
        cr.arc(cx, cy, 16, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgb(*_rgb(pal["avatar_fg"]))
        cr.select_font_face("sans", 0, 1)
        cr.set_font_size(13)
        ini = _initials(p["name"])
        ext = cr.text_extents(ini)
        cr.move_to(cx - ext.width / 2 - ext.x_bearing, cy - ext.height / 2 - ext.y_bearing)
        cr.show_text(ini)
        cr.set_source_rgb(*_rgb(pal["fg"]))
        cr.set_font_size(13)
        nm = p["name"] if len(p["name"]) <= 12 else p["name"][:11] + "…"
        cr.move_to(x + 48, y + 28)
        if not p["alive"]:
            cr.set_source_rgba(*_rgb(pal["muted"]), 1)
        cr.show_text(nm + ("  (éliminé)" if not p["alive"] else ""))
        # dés
        reveal_hand = (self.last or {}).get("reveal", {}).get(p["id"]) if reveal else None
        s = 22
        dx = x + 14
        dy = y + 44
        face = (self.last or {}).get("bid", [0, 0])[1] if reveal else 0
        for k in range(p["dice"]):
            jitter = 0
            if self.state.get("turn") == p["id"] and not reveal:
                jitter = 0
            if reveal_hand is not None and k < len(reveal_hand):
                val = reveal_hand[k]
                hit = (val == face) or (val == 1 and face != 1)
                _draw_die(cr, dx, dy, s, val, pal, wild=(val == 1), dim=not hit)
            else:
                _draw_die(cr, dx, dy, s, 0, pal, back=True)
            dx += s + 5
            if dx > x + w - s:
                dx = x + 14
                dy += s + 5

    def _draw_bid(self, cr, pal, W, H):
        cy = H / 2 + 6
        bid = self.state.get("bid")
        cr.select_font_face("sans", 0, 1)
        if bid:
            qty, face = bid[0], bid[1]
            die_s = 44
            cr.set_source_rgb(*_rgb(pal["accent"]))
            cr.set_font_size(44)
            qt = str(qty)
            qe = cr.text_extents(qt)
            cr.set_font_size(30)
            xe = cr.text_extents("×")
            gap = 16
            total = qe.width + gap + xe.width + gap + die_s
            x = W / 2 - total / 2
            cr.set_font_size(44)
            cr.move_to(x, cy)
            cr.show_text(qt)
            x += qe.width + gap
            cr.set_font_size(30)
            cr.move_to(x, cy - 4)
            cr.show_text("×")
            x += xe.width + gap
            _draw_die(cr, x, cy - die_s * 0.82, die_s, face, pal, wild=(face == 1))
        else:
            txt = "À vous d'ouvrir l'enchère" if self.state.get("turn") == self.me else "Nouvelle manche…"
            cr.set_source_rgba(*_rgb(pal["muted"]), 1)
            cr.set_font_size(18)
            ext = cr.text_extents(txt)
            cr.move_to(W / 2 - ext.width / 2 - ext.x_bearing, cy)
            cr.show_text(txt)
        # manche
        cr.set_source_rgba(*_rgb(pal["muted"]), 1)
        cr.set_font_size(12)
        r = f"Manche {self.state.get('round', 0)}"
        ext = cr.text_extents(r)
        cr.move_to(W / 2 - ext.width / 2, cy - 44)
        cr.show_text(r)

    def _draw_me(self, cr, pal, W, H, me, rolling, now):
        w = min(360, W - 60)
        x = (W - w) / 2
        h = 86
        y = H - h - 10
        active = self.state.get("turn") == self.me and self.state.get("phase") == "bidding" \
            and self._reveal_at == 0.0
        self._seat_ring(cr, pal, x, y, w, h, active, now)
        self._seats[self.me] = (x, y, w, h)
        cr.set_source_rgb(*_rgb(pal["fg"]))
        cr.select_font_face("sans", 0, 1)
        cr.set_font_size(13)
        cr.move_to(x + 16, y + 22)
        cr.show_text("Vos dés" + ("" if me["alive"] else "  — éliminé"))
        # dés : animation de lancer
        s = 34
        n = max(len(self.hand), me["dice"])
        dx = x + 16
        dy = y + 34
        reveal = self._reveal_at > 0.0
        face = (self.last or {}).get("bid", [0, 0])[1] if reveal else 0
        for k in range(len(self.hand)):
            if rolling:
                val = self.rng.randint(1, 6)
                off = -abs(math.sin((now - self._roll_at) * 18 + k)) * 6
            else:
                val = self.hand[k]
                off = 0
            hit = reveal and ((val == face) or (val == 1 and face != 1))
            _draw_die(cr, dx, dy + off, s, val, pal, wild=(val == 1), dim=(reveal and not hit))
            dx += s + 8

    def _draw_confetti(self, area, cr):
        w = area.get_allocated_width()
        h = area.get_allocated_height()
        pal = self.app.theme.palette
        for c in self._confetti:
            cr.save()
            cr.translate(c["x"] * w, c["y"] * h)
            cr.rotate(c["rot"])
            cr.set_source_rgb(*c["col"])
            cr.rectangle(-4, -6, 8, 12)
            cr.fill()
            cr.restore()
        # étoile de vainqueur (dessinée, fiable sur tous les systèmes)
        cx, cy, R, r = w / 2, h / 2, 46, 20
        cr.move_to(cx, cy - R)
        for i in range(1, 10):
            ang = -math.pi / 2 + i * math.pi / 5
            rad = r if i % 2 else R
            cr.line_to(cx + rad * math.cos(ang), cy + rad * math.sin(ang))
        cr.close_path()
        cr.set_source_rgb(*_rgb("#ffd66b"))
        cr.fill_preserve()
        cr.set_source_rgb(*_rgb(pal["accent"]))
        cr.set_line_width(3)
        cr.stroke()
        return False

    def _seed_confetti(self):
        cols = ["#e8412d", "#ffd66b", "#2ec27e", "#4aa3ff", "#b76bff"]
        self._confetti = [{"x": self.rng.random(), "y": self.rng.random(),
                           "rot": self.rng.uniform(0, 6.28), "col": _rgb(self.rng.choice(cols)),
                           "vy": self.rng.uniform(0.002, 0.006)} for _ in range(60)]

    def _render_over(self):
        winner = (self.state or {}).get("winner")
        name = self._name(winner) if winner else "Personne"
        if winner == self.me:
            self.over_label.set_markup("<span size='xx-large' weight='bold'>🎉 Vous avez gagné !</span>")
        else:
            self.over_label.set_markup(
                f"<span size='x-large' weight='bold'>{GLib.markup_escape_text(name)} remporte la partie !</span>")
        self._seed_confetti()

    # ======================================================================
    # Animation
    # ======================================================================
    def _tick(self, _w, _clock):
        name = self.stack.get_visible_child_name()
        if name == "board":
            self.area.queue_draw()
        elif name == "over":
            for c in self._confetti:
                c["y"] = (c["y"] + c["vy"]) % 1.0
                c["rot"] += 0.05
            self.over_area.queue_draw()
        return True

    # ======================================================================
    def _on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _on_destroy(self, *_):
        self._closed = True
        try:
            self.core.games.leave(self.rid)
        except Exception:
            pass
        self.app.game_windows.pop(self.rid, None)

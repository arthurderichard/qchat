"""Moteur du Perudo (dés menteurs / Dudo) — règles pures, sans réseau ni interface.

Chaque joueur est désigné par sa clé publique (``vk``), stable d'un poste à l'autre. L'arbitre
(le poste *host*) détient l'instance autoritaire : il tire les dés de tout le monde et ne révèle à
chaque joueur que sa propre main (``hand``). L'état *public* (``public_state``) — tours, nombre de
dés, enchère en cours — est diffusé à tous ; les mains ne le sont qu'au moment d'un « Dudo » ou d'un
« Calza ».

Règles retenues (variante courante, sans *palifico* pour l'instant) :

- 5 dés par joueur au départ ; un joueur sans dé est éliminé ; le dernier en lice gagne.
- À chaque manche, chacun lance ses dés en secret, puis les joueurs enchérissent à tour de rôle.
- Une enchère = (quantité, valeur) : « au moins *quantité* dés montrant *valeur* » sur **tous** les
  dés en jeu. Les **1 (paco)** sont jokers : ils comptent pour n'importe quelle valeur (sauf quand
  on parie justement sur les 1).
- Enchère suivante valable si elle est strictement supérieure : quantité plus grande, ou même
  quantité avec valeur plus grande. Passages depuis/vers les 1 : voir ``min_raise``.
- Au lieu d'enchérir, un joueur peut dire **Dudo** (« menteur ») sur l'enchère précédente : on
  révèle tout. Si le compte réel atteint la quantité annoncée, celui qui a douté perd un dé ; sinon
  c'est l'enchérisseur qui perd un dé.
- **Calza** (« pile ») : le joueur affirme que l'enchère est exacte. Si c'est exactement le compte,
  il récupère un dé (plafonné au départ) ; sinon il en perd un.
"""

import random

START_DICE = 5
FACES = 6


def count_face(hands, face, aces_wild=True):
    """Nombre de dés montrant ``face`` sur toutes les mains ; les 1 comptent en plus (jokers),
    sauf si l'on compte justement les 1."""
    n = 0
    for hand in hands.values():
        for d in hand:
            if d == face or (aces_wild and face != 1 and d == 1):
                n += 1
    return n


def min_raise(bid, aces_wild=True):
    """Enchère minimale valable juste au-dessus de ``bid`` (quantité, valeur).

    ``bid`` à ``None`` : ouverture (``(1, 2)`` par convention). Sinon, plus petite enchère
    strictement supérieure, en tenant compte des 1."""
    if bid is None:
        return (1, 2)
    qty, face = bid
    if not aces_wild:
        if face < FACES:
            return (qty, face + 1)
        return (qty + 1, 1)
    if face == 1:
        # Depuis les 1, on repart sur une valeur ordinaire : 2×quantité + 1, valeur 2.
        return (2 * qty + 1, 2)
    if face < FACES:
        return (qty, face + 1)
    # On était à la valeur maximale : soit on monte en quantité, soit on bascule sur les 1.
    return (qty + 1, 2)


def is_legal_raise(bid, new, aces_wild=True):
    """L'enchère ``new`` = (quantité, valeur) est-elle strictement supérieure à ``bid`` ?"""
    q2, f2 = new
    if not (isinstance(q2, int) and isinstance(f2, int) and q2 >= 1 and 1 <= f2 <= FACES):
        return False
    if bid is None:
        return True
    q1, f1 = bid
    if not aces_wild:
        return q2 > q1 or (q2 == q1 and f2 > f1)
    a1, a2 = (f1 == 1), (f2 == 1)
    if a1 and a2:
        return q2 > q1
    if a1 and not a2:                 # des 1 vers une valeur ordinaire
        return q2 >= 2 * q1 + 1
    if not a1 and a2:                 # d'une valeur ordinaire vers les 1
        return q2 >= (q1 + 1) // 2
    return q2 > q1 or (q2 == q1 and f2 > f1)


class PerudoGame:
    """Partie autoritaire, détenue par le host. Les ``pid`` sont des clés publiques (vk)."""

    def __init__(self, players, names=None, start_dice=START_DICE, aces_wild=True, rng=None,
                 mode="dice", lives=3):
        self.order = list(players)                 # ordre de table, fixe
        self.names = dict(names or {})
        self.start_dice = start_dice
        self.max_dice = start_dice
        self.mode = mode if mode in ("dice", "lives") else "dice"   # « à mort » ou « vies »
        self.start_lives = max(1, int(lives))
        self.lives = {p: self.start_lives for p in self.order}
        self.aces_wild = aces_wild
        self.rng = rng or random.Random()
        self.dice = {p: start_dice for p in self.order}
        self.hands = {p: [] for p in self.order}
        self.turn = self.order[0]
        self.bid = None                            # (quantité, valeur) ou None
        self.last_bidder = None
        self.round = 0
        self.phase = "bidding"                     # bidding | reveal | over
        self.winner = None
        self.last = None                           # dernier dénouement, pour l'animation
        self.start_round(first=self.order[0])

    # ------------------------------------------------------------------ util
    def alive(self):
        return [p for p in self.order if self.dice[p] > 0]

    def _next_alive(self, pid):
        alive = self.alive()
        if pid not in alive:
            # On part de la position d'origine dans l'ordre de table.
            idx = self.order.index(pid)
            for k in range(1, len(self.order) + 1):
                cand = self.order[(idx + k) % len(self.order)]
                if cand in alive:
                    return cand
            return None
        i = alive.index(pid)
        return alive[(i + 1) % len(alive)]

    # --------------------------------------------------------------- manches
    def start_round(self, first=None):
        self.round += 1
        for p in self.alive():
            self.hands[p] = sorted(self.rng.randint(1, FACES) for _ in range(self.dice[p]))
        self.hands = {p: (self.hands[p] if self.dice[p] > 0 else []) for p in self.order}
        self.bid = None
        self.last_bidder = None
        self.phase = "bidding"
        starter = first if (first in self.alive()) else (self.alive()[0] if self.alive() else None)
        self.turn = starter

    def hand(self, pid):
        return list(self.hands.get(pid, []))

    # ---------------------------------------------------------------- actions
    def do_bid(self, pid, qty, face):
        """Enchère. Renvoie ``True`` si acceptée."""
        if self.phase != "bidding" or pid != self.turn:
            return False
        if not is_legal_raise(self.bid, (qty, face), self.aces_wild):
            return False
        self.bid = (int(qty), int(face))
        self.last_bidder = pid
        self.turn = self._next_alive(pid)
        self.last = {"kind": "bid", "who": pid, "bid": self.bid}
        return True

    def do_dudo(self, pid):
        """« Menteur » sur l'enchère en cours. Renvoie le dénouement (dict) ou ``None``."""
        if self.phase != "bidding" or pid != self.turn or self.bid is None or self.last_bidder is None:
            return None
        qty, face = self.bid
        actual = count_face(self.hands, face, self.aces_wild)
        bid_good = actual >= qty
        loser = pid if bid_good else self.last_bidder
        return self._resolve("dudo", pid, loser, actual, gain=False)

    def do_calza(self, pid):
        """« Pile » : l'enchère est-elle exactement juste ?"""
        if self.phase != "bidding" or self.bid is None or pid == self.last_bidder:
            return None
        if self.dice.get(pid, 0) <= 0:
            return None
        qty, face = self.bid
        actual = count_face(self.hands, face, self.aces_wild)
        exact = actual == qty
        if exact:
            return self._resolve("calza", pid, None, actual, gain=pid)
        return self._resolve("calza", pid, pid, actual, gain=False)

    def _resolve(self, kind, caller, loser, actual, gain):
        self.phase = "reveal"
        reveal = {p: list(self.hands[p]) for p in self.order if self.dice[p] > 0}
        gained = None
        if gain:
            if self.mode == "lives":
                if self.lives[gain] < self.start_lives:
                    self.lives[gain] += 1
                    gained = gain
            elif self.dice[gain] < self.max_dice:
                self.dice[gain] += 1
                gained = gain
        if loser is not None:
            if self.mode == "lives":
                self.lives[loser] = max(0, self.lives[loser] - 1)
                if self.lives[loser] == 0:
                    self.dice[loser] = 0           # plus de vie : éliminé
            else:
                self.dice[loser] = max(0, self.dice[loser] - 1)
        alive = self.alive()
        self.last = {
            "kind": kind, "caller": caller, "loser": loser, "gained": gained,
            "actual": actual, "bid": self.bid, "reveal": reveal,
            "eliminated": loser if (loser is not None and self.dice[loser] == 0) else None,
        }
        if len(alive) <= 1:
            self.phase = "over"
            self.winner = alive[0] if alive else None
            self.last["winner"] = self.winner
        return self.last

    def next_round(self):
        """Passe à la manche suivante après un dénouement. Le prochain à parler :
        le perdant s'il est encore en lice, sinon le gagnant d'un Calza, sinon le joueur suivant."""
        if self.phase != "reveal":
            return False
        last = self.last or {}
        loser = last.get("loser")
        gained = last.get("gained")
        if loser is not None and self.dice.get(loser, 0) > 0:
            first = loser
        elif gained is not None:
            first = gained
        else:
            first = self._next_alive(loser if loser is not None else self.turn)
        self.start_round(first=first)
        return True

    # ----------------------------------------------------------------- vues
    def public_state(self):
        """État diffusable à tous (sans les mains)."""
        return {
            "round": self.round,
            "phase": self.phase,
            "turn": self.turn,
            "bid": list(self.bid) if self.bid else None,
            "last_bidder": self.last_bidder,
            "winner": self.winner,
            "mode": self.mode,
            "max_lives": self.start_lives,
            "players": [
                {"id": p, "name": self.names.get(p, "?"), "dice": self.dice[p],
                 "lives": self.lives[p], "alive": self.dice[p] > 0}
                for p in self.order
            ],
        }

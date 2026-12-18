"""Fenêtre de jeu du Perudo : lobby, plateau animé (Cairo), chat de salon et écran de fin.

Une fenêtre par salon (``room``). Elle n'applique aucune règle : elle montre l'état public que le host
diffuse et la main privée reçue, joue les animations (lancer de dés, bannière de résultat, pulsation
du joueur actif, pendule, confettis) et les effets sonores. Les actions et le chat partent vers le
``GameHub``.

Nouveautés de présentation : informations affichées **en grand** au centre, **bannière de dénouement**
très visible, possibilité de **cacher son jeu** (anti-regard par-dessus l'épaule), **pendule**
d'inactivité qui fait jouer le host à la place d'un joueur absent, et **chat** à droite pour se
chambrer.
"""

import math
import random

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

from . import gamesfx, perudo  # noqa: E402

GAME_W = 660
CHAT_W = 260
BOARD_H = 440
ROLL_T = 0.8           # durée du lancer de dés
REVEAL_HOLD = 4.5      # temps d'affichage d'un dénouement avant la manche suivante
TURN_SECONDS = 60      # pendule : au bout de ce temps, le host joue à la place du joueur inactif
PEEK_T = 2.5           # durée d'un coup d'œil quand le jeu est caché

# Habillage « arcade néon » : le jeu a sa propre ambiance, indépendante du thème clair/sombre de QChat.
ARCADE = {
    "bg": "#0f0c18", "bg2": "#0a0812", "grid": "#2a2340",
    "card": "#161324", "card_edge": "#2a2340",
    "cyan": "#22e3ff", "magenta": "#ff3df0", "yellow": "#ffe14d", "green": "#39ff88",
    "accent": "#22e3ff", "fg": "#eaf6ff", "muted": "#8f86b5",
    "die": "#1a1730", "pip": "#eaf6ff", "danger": "#ff5a6e",
    "avatar_bg": "#2a2340", "avatar_fg": "#eaf6ff",
}

ARCADE_CSS = b"""
.game-arcade, .game-arcade .view, .game-arcade stack, .game-arcade box { background-color: #0f0c18; }
.game-arcade label { color: #eaf6ff; }
.game-arcade .dim-label { color: #8f86b5; }
.game-arcade entry { background-color: #161324; color: #eaf6ff; border: 1px solid #2a2340;
    border-radius: 8px; }
.game-arcade entry:focus { border-color: #22e3ff; }
.game-arcade button, .game-arcade spinbutton { background-image: none; background-color: #161324;
    color: #eaf6ff; border: 1px solid #2a2340; border-radius: 8px; text-shadow: none; }
.game-arcade spinbutton entry { border: none; }
.game-arcade button:hover { background-color: #221b38; border-color: #22e3ff; }
.game-arcade button:active, .game-arcade togglebutton:checked { background-color: #22e3ff; color: #0f0c18; }
.game-arcade button.suggested-action { background-color: #22e3ff; color: #06202a; border-color: #22e3ff; }
.game-arcade button.destructive-action { background-color: #ff3df0; color: #2a0526; border-color: #ff3df0; }
.game-arcade button.bid-action { background-color: #39ff88; color: #05230f; border-color: #39ff88;
    font-weight: bold; }
.game-arcade button.bid-action:hover { background-color: #63ffa3; border-color: #63ffa3; }
.game-arcade button:disabled, .game-arcade button.suggested-action:disabled,
.game-arcade button.destructive-action:disabled, .game-arcade button.bid-action:disabled {
    background-color: #1b1830; color: #6a638a; border-color: #241f3a; }
.game-arcade frame, .game-arcade list, .game-arcade row, .game-arcade scrolledwindow {
    background-color: #120f1e; border-color: #2a2340; }
.game-arcade radiobutton { color: #eaf6ff; }
.game-arcade .game-chat { background-color: #120f1e; border-left: 1px solid #2a2340; }
"""

_css_installed = []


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


def _ease_out_back(t):
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def _text(cr, txt, size, x, y, rgb, bold=True, center=True, alpha=1.0):
    cr.select_font_face("sans", 0, 1 if bold else 0)
    cr.set_font_size(size)
    ext = cr.text_extents(txt)
    tx = x - ext.width / 2 - ext.x_bearing if center else x
    cr.set_source_rgba(rgb[0], rgb[1], rgb[2], alpha)
    cr.move_to(tx, y)
    cr.show_text(txt)
    return ext


_PIPS = {
    1: [(.5, .5)],
    2: [(.28, .28), (.72, .72)],
    3: [(.28, .28), (.5, .5), (.72, .72)],
    4: [(.3, .3), (.7, .3), (.3, .7), (.7, .7)],
    5: [(.3, .3), (.7, .3), (.5, .5), (.3, .7), (.7, .7)],
    6: [(.3, .27), (.7, .27), (.3, .5), (.7, .5), (.3, .73), (.7, .73)],
}


def _draw_die(cr, x, y, s, face, pal=ARCADE, back=False, wild=False, dim=False):
    """Dé « néon » : corps sombre, liseré cyan, points clairs ; un 1 (joker) est jaune."""
    _rounded(cr, x, y, s, s, s * 0.22)
    if back:
        cr.set_source_rgb(*_rgb(pal["die"]))
        cr.fill_preserve()
        cr.set_source_rgba(*_rgb(pal["cyan"]), 0.8)
        cr.set_line_width(max(1.5, s * 0.06))
        cr.stroke()
        _text(cr, "?", s * 0.5, x + s / 2, y + s * 0.68, _rgb(pal["cyan"]), alpha=0.9)
        return
    a = 0.3 if dim else 1.0
    if wild:
        cr.set_source_rgba(*_rgb(pal["yellow"]), a)
        cr.fill_preserve()
        cr.set_source_rgba(*_rgb(pal["yellow"]), a)
        cr.set_line_width(max(1.5, s * 0.06))
        cr.stroke()
        pip = (_rgb("#15121f"), a)
    else:
        cr.set_source_rgba(*_rgb(pal["die"]), a)
        cr.fill_preserve()
        cr.set_source_rgba(*_rgb(pal["cyan"]), a)
        cr.set_line_width(max(1.5, s * 0.06))
        cr.stroke()
        pip = (_rgb(pal["pip"]), a)
    cr.set_source_rgba(pip[0][0], pip[0][1], pip[0][2], pip[1])
    for px, py in _PIPS.get(face, []):
        cr.arc(x + px * s, y + py * s, s * 0.09, 0, 2 * math.pi)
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
        self.rng = random.Random()
        self._confetti = []
        self._avatars = {}          # (vk, taille) -> pixbuf ou None
        self._closed = False
        self._shown_board = False
        self._hidden = False
        self._peek_until = 0.0
        self._my_rect = None
        self._eye_rect = None        # zone cliquable de l'œil « cacher / montrer » sur le chevalet
        self._ctrl_taps = []         # boss key : 2 appuis rapides sur Ctrl réduisent le jeu et QChat
        self._turn_vk = None
        self._turn_started = 0.0
        self._autoplayed = None
        self._tick_sec = -1

        self.set_default_size(GAME_W + CHAT_W, BOARD_H + 150)
        self.set_resizable(True)
        try:
            self.set_transient_for(app.win)
        except Exception:
            pass
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.connect("destroy", self._on_destroy)
        self.connect("key-press-event", self._on_key)
        self.connect("key-release-event", self._boss_key_release)
        self._install_arcade_css()
        self.get_style_context().add_class("game-arcade")

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                               transition_duration=150)
        self.add(self.stack)
        self._build_invite(host_name)
        self._build_lobby()
        self._build_board()
        self._build_over()

        self.stack.set_visible_child_name("invite" if mode == "invite" else "lobby")
        self.area.add_tick_callback(self._tick)
        self.show_all()
        self._refresh_lobby_controls()

    def _install_arcade_css(self):
        if _css_installed:
            return
        provider = Gtk.CssProvider()
        provider.load_from_data(ARCADE_CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        _css_installed.append(provider)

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

        # Réglages de l'hôte (dés par joueur, système de vie)
        self.config_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=6)
        r1 = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        r1.pack_start(Gtk.Label(label="Dés par joueur :"), False, False, 0)
        self.dice_spin = Gtk.SpinButton.new_with_range(2, 6, 1)
        self.dice_spin.set_value(5)
        r1.pack_start(self.dice_spin, False, False, 0)
        self.config_box.pack_start(r1, False, False, 0)
        r2 = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        self.mode_dice = Gtk.RadioButton.new_with_label_from_widget(None, "À mort (perdre un dé)")
        self.mode_lives = Gtk.RadioButton.new_with_label_from_widget(self.mode_dice,
                                                                     "Vies (perdre une vie)")
        self.mode_lives.connect("toggled", lambda b: self.lives_spin.set_sensitive(b.get_active()))
        r2.pack_start(self.mode_dice, False, False, 0)
        r2.pack_start(self.mode_lives, False, False, 0)
        self.config_box.pack_start(r2, False, False, 0)
        r3 = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        r3.pack_start(Gtk.Label(label="Nombre de vies :"), False, False, 0)
        self.lives_spin = Gtk.SpinButton.new_with_range(1, 9, 1)
        self.lives_spin.set_value(3)
        self.lives_spin.set_sensitive(False)
        r3.pack_start(self.lives_spin, False, False, 0)
        self.config_box.pack_start(r3, False, False, 0)
        page.pack_start(self.config_box, False, False, 0)

        btns = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        self.start_btn = Gtk.Button(label="Démarrer la partie")
        self.start_btn.get_style_context().add_class("suggested-action")
        self.start_btn.connect("clicked", self._do_start)
        quit_btn = Gtk.Button(label="Quitter")
        quit_btn.connect("clicked", lambda *_: self.close())
        btns.pack_start(self.start_btn, False, False, 0)
        btns.pack_start(quit_btn, False, False, 0)
        page.pack_start(btns, False, False, 0)
        self.stack.add_named(page, "lobby")

    def _build_board(self):
        page = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=10)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(GAME_W - 20, BOARD_H)
        self.area.connect("draw", self._draw_board)
        ev = Gtk.EventBox()
        ev.add(self.area)
        ev.connect("button-press-event", self._on_board_click)
        left.pack_start(ev, True, True, 0)

        ctrl = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        self.ctrl_row = ctrl
        hdr = Gtk.Label()
        hdr.set_markup("<b>Votre pari :</b>")
        ctrl.pack_start(hdr, False, False, 0)
        self.qty = Gtk.SpinButton.new_with_range(1, 40, 1)
        self.qty.set_tooltip_text("Combien de dés de cette valeur, selon vous, sur toute la table")
        ctrl.pack_start(self.qty, False, False, 0)
        ctrl.pack_start(Gtk.Label(label="dés de"), False, False, 0)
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
        self.bid_btn.get_style_context().add_class("bid-action")
        self.bid_btn.connect("clicked", self._do_bid)
        self.qty.connect("value-changed", lambda *_: self._update_bid_preview())
        ctrl.pack_start(self.bid_btn, False, False, 0)
        left.pack_start(ctrl, False, False, 0)

        # Rappel en toutes lettres de ce que l'on s'apprête à annoncer (clarté de la sélection).
        self.bid_preview = Gtk.Label(xalign=0.5)
        self.bid_preview.set_line_wrap(True)
        self.bid_preview.set_margin_top(2)
        left.pack_start(self.bid_preview, False, False, 0)

        actions = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        self.actions_row = actions
        self.dudo_btn = Gtk.Button(label="🗣  Dudo (menteur !)")
        self.dudo_btn.get_style_context().add_class("destructive-action")
        self.dudo_btn.connect("clicked", lambda *_: self._send("dudo"))
        self.calza_btn = Gtk.Button(label="🎯  Calza (pile !)")
        self.calza_btn.connect("clicked", lambda *_: self._send("calza"))
        actions.pack_start(self.dudo_btn, False, False, 0)
        actions.pack_start(self.calza_btn, False, False, 0)
        left.pack_start(actions, False, False, 0)

        # Rappel discret quand ce n'est pas à nous : les commandes d'enchère sont masquées.
        self.wait_hint = Gtk.Label()
        self.wait_hint.set_markup("<span foreground='#8f86b5'>En attente de votre tour…</span>")
        left.pack_start(self.wait_hint, False, False, 0)

        # Les commandes n'apparaissent que lorsque c'est notre tour (gérées par _sync_controls).
        for _w in (self.ctrl_row, self.bid_preview, self.actions_row, self.wait_hint):
            _w.set_no_show_all(True)

        self._face = None
        page.pack_start(left, True, True, 0)

        # Panneau de chat à droite
        page.pack_start(self._build_chat(), False, False, 0)
        self.stack.add_named(page, "board")

    def _build_chat(self):
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=8)
        col.set_size_request(CHAT_W, -1)
        col.get_style_context().add_class("game-chat")
        head = Gtk.Label(xalign=0)
        head.set_markup("<b>💬  Tchat</b>")
        col.pack_start(head, False, False, 0)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.chat_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        sc.add(self.chat_box)
        self._chat_scroll = sc
        col.pack_start(sc, True, True, 0)
        row = Gtk.Box(spacing=6)
        self.chat_entry = Gtk.Entry(placeholder_text="Chambrer…")
        self.chat_entry.set_max_length(500)
        self.chat_entry.connect("activate", self._send_chat)
        send = Gtk.Button(label="➤")
        send.connect("clicked", self._send_chat)
        row.pack_start(self.chat_entry, True, True, 0)
        row.pack_start(send, False, False, 0)
        col.pack_start(row, False, False, 0)
        return col

    def _build_over(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin=24)
        page.set_valign(Gtk.Align.CENTER)
        self.over_area = Gtk.DrawingArea()
        self.over_area.set_size_request(GAME_W - 40, 200)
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
    # Événements entrants (thread GUI)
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
        prev_turn = self._turn_vk
        self.state = state
        self.hand = list(hand or [])
        self.last = last
        self._round = state.get("round", 0)
        if self.stack.get_visible_child_name() not in ("board", "over"):
            self.stack.set_visible_child_name("board")
        now = GLib.get_monotonic_time() / 1e6

        if last and last.get("kind") in ("dudo", "calza"):
            self._reveal_at = now
            self._turn_vk = None
            gamesfx.play("dudo")
            self._after_reveal_sounds(last)
        elif self._round != prev_round:
            self._roll_at = now
            self._reveal_at = 0.0
            gamesfx.play("roll")

        # Pendule : nouveau tour → on repart à zéro.
        if state.get("phase") == "bidding" and self._reveal_at == 0.0:
            turn = state.get("turn")
            if turn != self._turn_vk or turn != prev_turn:
                self._turn_vk = turn
                self._turn_started = now
                self._autoplayed = None
                self._tick_sec = -1
                if turn == self.me:
                    gamesfx.play("turn")

        if state.get("phase") == "over":
            GLib.timeout_add(1300, self._to_over)
        else:
            self._maybe_autoadvance()
        self._sync_controls()
        self.area.queue_draw()
        if not self._shown_board:
            self._shown_board = True
            self.present()
        elif state.get("turn") == self.me and state.get("phase") == "bidding" and self._reveal_at == 0.0:
            self.set_urgency_hint(True)

    def _after_reveal_sounds(self, last):
        def seq():
            if last.get("eliminated") == self.me:
                gamesfx.play("elim")
            elif last.get("loser") == self.me:
                gamesfx.play("lose")
            return False
        GLib.timeout_add(450, seq)

    def on_chat(self, who, text, mine=False, **_):
        row = Gtk.Label(xalign=0)
        row.set_line_wrap(True)
        row.set_max_width_chars(28)
        safe = GLib.markup_escape_text(text)
        who = GLib.markup_escape_text(who)
        col = ARCADE["yellow"] if mine else ARCADE["cyan"]
        row.set_markup(f"<span foreground='{col}' weight='bold'>{who}</span>  "
                       f"<span foreground='{ARCADE['fg']}'>{safe}</span>")
        row.set_margin_start(2)
        self.chat_box.pack_start(row, False, False, 0)
        row.show()
        GLib.idle_add(self._chat_to_bottom)

    def _chat_to_bottom(self):
        adj = self._chat_scroll.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())
        return False

    def on_end(self, reason="", **_):
        if self._closed or self.stack.get_visible_child_name() == "over":
            return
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
        for p in players:
            row = Gtk.Box(spacing=10, margin=8)
            av = Gtk.DrawingArea()
            av.set_size_request(34, 34)
            av.connect("draw", self._draw_seat_avatar, (p.get("vk"), p.get("name", "?")))
            row.pack_start(av, False, False, 0)
            tags = []
            if p.get("vk") == host:
                tags.append("hôte")
            if p.get("vk") == self.me:
                tags.append("vous")
            label = Gtk.Label(xalign=0)
            suffix = f"  <small>({', '.join(tags)})</small>" if tags else ""
            label.set_markup(f"<b>{GLib.markup_escape_text(p.get('name', '?'))}</b>{suffix}")
            row.pack_start(label, False, False, 0)
            self.lobby_list.add(row)
        self.lobby_list.show_all()
        n = len(players)
        self.lobby_hint.set_text(f"{n} joueur{'s' if n > 1 else ''} dans le salon"
                                 + ("" if n >= 2 else " — il en faut au moins 2."))

    def _refresh_lobby_controls(self):
        host = self.role == "host"
        self.start_btn.set_visible(host)
        self.config_box.set_visible(host)
        n = len(self.state["players"]) if self.state else len(self.lobby_list.get_children())
        self.start_btn.set_sensitive(host and n >= 2)
        if not host:
            self.lobby_hint.set_text("En attente que l'hôte lance la partie…")

    def _do_start(self, *_):
        self.core.games.start(self.rid, dice=int(self.dice_spin.get_value()),
                              mode="lives" if self.mode_lives.get_active() else "dice",
                              lives=int(self.lives_spin.get_value()))

    # ======================================================================
    # Contrôles du plateau
    # ======================================================================
    def _on_face_toggle(self, btn, face):
        if btn.get_active():
            self._face = face
            for b in self.face_btns:
                if b is not btn:
                    b.set_active(False)
        elif self._face == face:
            self._face = None
        self._redraw_faces()
        self._update_bid_preview()

    def _set_face(self, face):
        self._face = face
        for i, b in enumerate(self.face_btns, 1):
            b.set_active(i == face)
        self._redraw_faces()

    def _redraw_faces(self):
        for b in self.face_btns:
            child = b.get_child()
            if child is not None:
                child.queue_draw()

    def _on_board_click(self, _w, event):
        # Icône œil sur le chevalet : bascule « cacher / montrer » mon jeu.
        r = self._eye_rect
        if r and r[0] <= event.x <= r[0] + r[2] and r[1] <= event.y <= r[1] + r[3]:
            self._hidden = not self._hidden
            self._peek_until = 0.0
            self.area.queue_draw()
            return False
        # Jeu caché : un clic sur mes dés en donne un coup d'œil bref.
        if self._hidden and self._my_rect:
            x, y, w, h = self._my_rect
            if x <= event.x <= x + w and y <= event.y <= y + h:
                self._peek_until = GLib.get_monotonic_time() / 1e6 + PEEK_T
                self.area.queue_draw()
        return False

    def _show_mine(self):
        return (not self._hidden) or (GLib.get_monotonic_time() / 1e6 < self._peek_until) \
            or self._reveal_at > 0.0

    def _my_turn(self):
        return bool(self.state) and self.state.get("turn") == self.me \
            and self.state.get("phase") == "bidding" and self._reveal_at == 0.0

    def _total_dice(self):
        return sum(p["dice"] for p in self.state["players"]) if self.state else 0

    def _send(self, action):
        if self._reveal_at == 0.0:
            self.core.games.act(self.rid, action)

    def _sync_controls(self):
        reveal = self._reveal_at > 0.0
        mine = self._my_turn()
        # Rien à choisir tant qu'on n'a pas la main : on masque toutes les commandes.
        show = mine and not reveal
        self.ctrl_row.set_visible(show)
        self.bid_preview.set_visible(show)
        self.actions_row.set_visible(show)
        self.wait_hint.set_visible(not show and not reveal)
        for w in (self.qty, *self.face_btns):
            w.set_sensitive(mine and not reveal)
        self.qty.set_range(1, max(1, self._total_dice()))
        bid = self.state.get("bid") if self.state else None
        self.dudo_btn.set_sensitive(mine and not reveal and bid is not None)
        can_calza = mine and not reveal and bid is not None and self.state.get("last_bidder") != self.me
        self.calza_btn.set_sensitive(can_calza)
        if mine and not reveal:
            q, f = perudo.min_raise(tuple(bid) if bid else None)
            self.qty.set_value(q)
            self._set_face(f)
        self._update_bid_preview()

    def _update_bid_preview(self):
        """Annonce en toutes lettres l'enchère composée et n'active « Enchérir » que si elle est
        strictement supérieure à l'enchère en cours."""
        if not hasattr(self, "bid_preview"):
            return
        if not self._my_turn():
            self.bid_preview.set_text("")
            self.bid_btn.set_sensitive(False)
            return
        if self._face is None:
            self.bid_preview.set_markup(
                "<span foreground='#8f86b5'>Choisissez une valeur de dé ci-dessus</span>")
            self.bid_btn.set_sensitive(False)
            return
        qty, face = int(self.qty.get_value()), self._face
        bid = self.state.get("bid") if self.state else None
        legal = perudo.is_legal_raise(tuple(bid) if bid else None, (qty, face))
        joker = " <span foreground='#ffe14d'>(joker)</span>" if face == 1 else ""
        phrase = (f"au moins <b>{qty}</b> dé{'s' if qty > 1 else ''} "
                  f"de valeur <b>{face}</b>{joker} sur la table")
        if legal:
            self.bid_preview.set_markup(
                f"<span foreground='#39ff88'>✓ Vous annoncez : {phrase}</span>")
        else:
            mq, mf = perudo.min_raise(tuple(bid) if bid else None)
            self.bid_preview.set_markup(
                f"<span foreground='#ff5a6e'>Enchère trop faible — montez à {mq} × {mf} au minimum</span>")
        self.bid_btn.set_sensitive(legal)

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
            return
        gamesfx.play("bid")
        self.core.games.act(self.rid, "bid", qty=qty, face=self._face)

    def _send_chat(self, *_):
        text = self.chat_entry.get_text().strip()
        if text:
            self.core.games.send_chat(self.rid, text)
            self.chat_entry.set_text("")

    # ======================================================================
    # Avance automatique / pendule (host)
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
            if (self.state or {}).get("winner") == self.me:
                gamesfx.play("win")
        return False

    # ======================================================================
    # Dessin du plateau
    # ======================================================================
    def _name(self, vk):
        for p in (self.state or {}).get("players", []):
            if p["id"] == vk:
                return p["name"]
        return "?"

    def _avatar_path(self, vk):
        if vk == self.me:
            return self.core.avatar_path("me")
        c = self.core.store.contact_by_vk(vk)
        return self.core.avatar_path(c.conv) if c else None

    def _avatar_pixbuf(self, vk, size):
        key = (vk, size)
        if key not in self._avatars:
            pb = None
            path = self._avatar_path(vk)
            if path:
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size, size, False)
                except Exception:
                    pb = None
            self._avatars[key] = pb
        return self._avatars[key]

    def _draw_avatar(self, cr, cx, cy, r, vk, name, pal):
        pb = self._avatar_pixbuf(vk, int(r * 2))
        if pb:
            cr.save()
            cr.arc(cx, cy, r, 0, 2 * math.pi)
            cr.clip()
            Gdk.cairo_set_source_pixbuf(cr, pb, cx - r, cy - r)
            cr.paint()
            cr.restore()
            cr.set_source_rgba(0, 0, 0, 0.12)
            cr.set_line_width(1)
            cr.arc(cx, cy, r, 0, 2 * math.pi)
            cr.stroke()
        else:
            cr.set_source_rgb(*_rgb(pal["avatar_bg"]))
            cr.arc(cx, cy, r, 0, 2 * math.pi)
            cr.fill()
            _text(cr, _initials(name), r * 0.85, cx, cy + r * 0.3, _rgb(pal["avatar_fg"]))

    def _draw_seat_avatar(self, area, cr, info):
        vk, name = info
        w = area.get_allocated_width()
        self._draw_avatar(cr, w / 2, w / 2, w / 2, vk, name, ARCADE)
        return False

    def _draw_face_btn(self, area, cr, f):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        s = min(w, h) - 8
        x, y = (w - s) / 2, (h - s) / 2
        selected = (self._face == f)
        if selected:
            _rounded(cr, x - 4, y - 4, s + 8, s + 8, (s + 8) * 0.26)
            cr.set_source_rgba(*_rgb(ARCADE["yellow"]), 0.22)
            cr.fill()
        # Dé choisi en pleine lumière ; les autres s'estompent dès qu'une valeur est sélectionnée.
        _draw_die(cr, x, y, s, f, ARCADE, wild=(f == 1),
                  dim=(not selected and self._face is not None))
        if selected:
            _rounded(cr, x - 3, y - 3, s + 6, s + 6, (s + 6) * 0.26)
            cr.set_source_rgba(*_rgb(ARCADE["yellow"]), 0.95)
            cr.set_line_width(2.5)
            cr.stroke()
        return False

    def _draw_board(self, area, cr):
        pal = ARCADE
        W, H = area.get_allocated_width(), area.get_allocated_height()
        _rounded(cr, 0, 0, W, H, 18)
        cr.set_source_rgb(*_rgb(pal["bg"]))
        cr.fill()
        # grille néon en fuite (sol d'arcade)
        cr.save()
        _rounded(cr, 0, 0, W, H, 18)
        cr.clip()
        cr.set_source_rgba(*_rgb(pal["grid"]), 0.8)
        cr.set_line_width(1.2)
        vp = (W / 2, H * 0.62)
        for fx in (-0.6, -0.25, 0.0, 0.25, 0.6, 1.0, 1.4):
            cr.move_to(vp[0], vp[1])
            cr.line_to(fx * W, H + 10)
            cr.stroke()
        for gy in (0.72, 0.82, 0.93):
            cr.move_to(0, H * gy)
            cr.line_to(W, H * gy)
            cr.stroke()
        cr.restore()
        if not self.state:
            return False
        now = GLib.get_monotonic_time() / 1e6
        rolling = 0 < (now - self._roll_at) < ROLL_T
        reveal = self._reveal_at > 0.0
        players = self.state["players"]
        opponents = [p for p in players if p["id"] != self.me]
        me = next((p for p in players if p["id"] == self.me), None)

        # Adversaires en haut
        rows = ([opponents] if len(opponents) <= 4 else
                [opponents[:(len(opponents) + 1) // 2], opponents[(len(opponents) + 1) // 2:]])
        sw = 158
        y = 14
        for row in rows:
            x0 = (W - len(row) * sw) / 2
            for i, p in enumerate(row):
                self._draw_opponent(cr, pal, x0 + i * sw, y, sw - 14, p, now, reveal)
            y += 118

        # Zone centrale : info EN GRAND
        self._draw_center(cr, pal, W, H, reveal, now)

        # Moi, en bas
        if me:
            self._draw_me(cr, pal, W, H, me, rolling, now, reveal)

        # Bannière de dénouement par-dessus tout
        if reveal:
            self._draw_banner(cr, pal, W, H, now)
        return False

    def _seat_ring(self, cr, pal, x, y, w, h, active, now, clock=None):
        _rounded(cr, x, y, w, h, 12)
        cr.set_source_rgb(*_rgb(pal["card"]))
        cr.fill_preserve()
        if active:
            pulse = 0.5 + 0.5 * math.sin(now * 4)
            cr.set_source_rgba(*_rgb(pal["cyan"]), 0.5 + 0.5 * pulse)
            cr.set_line_width(2.5)
        else:
            cr.set_source_rgb(*_rgb(pal["card_edge"]))
            cr.set_line_width(1.2)
        cr.stroke()
        if active and clock is not None:
            self._draw_clock(cr, pal, x + w - 17, y + 17, clock)

    def _draw_clock(self, cr, pal, cx, cy, left):
        urgent = left <= 10
        col = pal["danger"] if urgent else pal["cyan"]
        frac = max(0.0, min(1.0, left / TURN_SECONDS))
        cr.set_source_rgb(*_rgb(pal["bg"]))
        cr.arc(cx, cy, 13, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgba(*_rgb(col), 0.25)
        cr.set_line_width(3)
        cr.arc(cx, cy, 13, 0, 2 * math.pi)
        cr.stroke()
        cr.set_source_rgb(*_rgb(col))
        cr.arc(cx, cy, 13, -math.pi / 2, -math.pi / 2 + 2 * math.pi * frac)
        cr.stroke()
        _text(cr, str(int(math.ceil(left))), 12, cx, cy + 4, _rgb(col))

    def _turn_left(self, now):
        if self._turn_vk is None or self.state is None or self.state.get("phase") != "bidding":
            return None
        return max(0.0, TURN_SECONDS - (now - self._turn_started))

    def _draw_lifebar(self, cr, x, y, w, lives, maxl, pal):
        seg = (w - (maxl - 1) * 3) / max(1, maxl)
        for i in range(maxl):
            _rounded(cr, x + i * (seg + 3), y, seg, 7, 3)
            cr.set_source_rgb(*_rgb(pal["green"] if i < lives else pal["grid"]))
            cr.fill()

    def _draw_opponent(self, cr, pal, x, y, w, p, now, reveal):
        h = 104
        active = self.state.get("turn") == p["id"] and self.state.get("phase") == "bidding" and not reveal
        left = self._turn_left(now) if active else None
        self._seat_ring(cr, pal, x, y, w, h, active, now, clock=left)
        self._draw_avatar(cr, x + 26, y + 26, 16, p["id"], p["name"], pal)
        nm = p["name"] if len(p["name"]) <= 12 else p["name"][:11] + "…"
        color = pal["muted"] if not p["alive"] else pal["fg"]
        _text(cr, nm + ("  — K.O." if not p["alive"] else ""), 14, x + 48, y + 24,
              _rgb(color), bold=True, center=False)
        lives_mode = self.state.get("mode") == "lives"
        if lives_mode and p["alive"]:
            self._draw_lifebar(cr, x + 48, y + 34, w - 62, p.get("lives", 0),
                               self.state.get("max_lives", 3), pal)
        # nombre de dés, toujours visible, avec un compteur (à gauche de la pendule)
        _text(cr, f"×{p['dice']}", 13, x + w - 54, y + 24, _rgb(pal["cyan"]), center=False)
        reveal_hand = (self.last or {}).get("reveal", {}).get(p["id"]) if reveal else None
        face = (self.last or {}).get("bid", [0, 0])[1] if reveal else 0
        s, dx, dy = 20, x + 14, y + 50
        for k in range(p["dice"]):
            if reveal_hand is not None and k < len(reveal_hand):
                val = reveal_hand[k]
                hit = (val == face) or (val == 1 and face != 1)
                _draw_die(cr, dx, dy, s, val, pal, wild=(val == 1), dim=not hit)
            else:
                _draw_die(cr, dx, dy, s, 0, pal, back=True)
            dx += s + 5
            if dx > x + w - s:
                dx, dy = x + 14, dy + s + 5

    def _draw_center(self, cr, pal, W, H, reveal, now):
        cy = H / 2 - 2
        _text(cr, f"MANCHE {self.state.get('round', 0)}", 12, W / 2, cy - 86, _rgb(pal["muted"]))
        if not reveal:
            turn = self.state.get("turn")
            if self.state.get("phase") == "over":
                pass
            elif turn == self.me:
                _text(cr, "À VOUS DE JOUER !", 28, W / 2, cy - 54, _rgb(pal["yellow"]))
            else:
                _text(cr, f"au tour de {self._name(turn)}", 20, W / 2, cy - 56, _rgb(pal["cyan"]))
        bid = self.state.get("bid")
        if bid:
            qty, face = bid[0], bid[1]
            die_s = 56
            cr.set_font_size(60)
            qe = cr.text_extents(str(qty))
            cr.set_font_size(36)
            xe = cr.text_extents("×")
            gap = 18
            inner = qe.width + gap + xe.width + gap + die_s
            cw = inner + 56
            cx0 = W / 2 - cw / 2
            _rounded(cr, cx0, cy - 42, cw, 84, 16)
            cr.set_source_rgb(*_rgb(pal["card"]))
            cr.fill_preserve()
            cr.set_source_rgba(*_rgb(pal["yellow"]), 0.9)
            cr.set_line_width(2)
            cr.stroke()
            x = W / 2 - inner / 2
            _text(cr, str(qty), 60, x + qe.width / 2, cy + 22, _rgb(pal["fg"]))
            _text(cr, "×", 36, x + qe.width + gap + xe.width / 2, cy + 14, _rgb(pal["yellow"]))
            _draw_die(cr, x + qe.width + gap + xe.width + gap, cy - die_s / 2, die_s, face, pal,
                      wild=(face == 1))
        elif not reveal:
            msg = "à vous d'ouvrir l'enchère" if self.state.get("turn") == self.me else "nouvelle manche…"
            _text(cr, msg, 20, W / 2, cy + 10, _rgb(pal["muted"]))

    def _draw_eye(self, cr, cx, cy, rx, pal, off):
        """Icône œil (jeu visible) ou œil barré (jeu caché)."""
        ry = rx * 0.60
        k = ry * 1.34                # bombé des paupières (amande pointue)
        col = pal["yellow"] if off else pal["cyan"]
        cr.save()
        cr.set_line_width(2.0)
        cr.set_source_rgb(*_rgb(col))
        # amande : deux paupières symétriques qui se rejoignent en pointe
        cr.move_to(cx - rx, cy)
        cr.curve_to(cx - rx * 0.5, cy - k, cx + rx * 0.5, cy - k, cx + rx, cy)
        cr.curve_to(cx + rx * 0.5, cy + k, cx - rx * 0.5, cy + k, cx - rx, cy)
        cr.close_path()
        cr.stroke()
        if off:                      # pupille discrète + barre diagonale « caché »
            cr.arc(cx, cy, ry * 0.42, 0, 2 * math.pi)
            cr.fill()
            cr.set_line_width(2.6)
            cr.set_source_rgb(*_rgb(pal["danger"]))
            cr.move_to(cx - rx - 2, cy + ry + 3)
            cr.line_to(cx + rx + 2, cy - ry - 3)
            cr.stroke()
        else:                        # pupille pleine
            cr.arc(cx, cy, ry * 0.60, 0, 2 * math.pi)
            cr.fill()
        cr.restore()

    def _draw_chevalet_eye(self, cr, pal, x, y, w):
        """Bascule « cacher / montrer » directement sur le chevalet, et mémorise sa zone cliquable."""
        cx, cy = x + w - 30, y + 24
        label = "montrer" if self._hidden else "cacher"
        _text(cr, label, 12, x + w - 108, y + 28, _rgb(pal["muted"]), bold=False, center=False)
        self._draw_eye(cr, cx, cy, 13, pal, off=self._hidden)
        self._eye_rect = (x + w - 112, y + 8, 100, 34)

    def _draw_me(self, cr, pal, W, H, me, rolling, now, reveal):
        w = min(410, W - 60)
        x, h = (W - w) / 2, 98
        y = H - h - 10
        active = self.state.get("turn") == self.me and self.state.get("phase") == "bidding" and not reveal
        left = self._turn_left(now) if active else None
        self._seat_ring(cr, pal, x, y, w, h, active, now, clock=left)
        self._my_rect = (x, y, w, h)
        self._draw_avatar(cr, x + 28, y + 32, 17, self.me, self.core.name or "Vous", pal)
        _text(cr, "VOS DÉS" + ("" if me["alive"] else "  — K.O."), 13, x + 54, y + 22,
              _rgb(pal["fg"]), center=False)
        _text(cr, f"×{me['dice']}", 13, x + 118, y + 22, _rgb(pal["cyan"]), center=False)
        if self.state.get("mode") == "lives" and me["alive"]:
            self._draw_lifebar(cr, x + 180, y + 15, 110, me.get("lives", 0),
                               self.state.get("max_lives", 3), pal)
        self._draw_chevalet_eye(cr, pal, x, y, w)
        show = self._show_mine()
        s, dx, dy = 34, x + 54, y + 40
        face = (self.last or {}).get("bid", [0, 0])[1] if reveal else 0
        for k in range(len(self.hand)):
            if not show:
                _draw_die(cr, dx, dy, s, 0, pal, back=True)
            elif rolling:
                val = self.rng.randint(1, 6)
                off = -abs(math.sin((now - self._roll_at) * 18 + k)) * 6
                _draw_die(cr, dx, dy + off, s, val, pal, wild=(val == 1))
            else:
                val = self.hand[k]
                hit = reveal and ((val == face) or (val == 1 and face != 1))
                _draw_die(cr, dx, dy, s, val, pal, wild=(val == 1), dim=(reveal and not hit))
            dx += s + 8
        if self._hidden and not show:
            _text(cr, "cliquez pour regarder", 12, x + w - 140, y + h - 12, _rgb(pal["muted"]),
                  bold=False, center=False)

    def _draw_banner(self, cr, pal, W, H, now):
        t = _ease_out_back(min(1.0, (now - self._reveal_at) / 0.45))
        last = self.last or {}
        if last.get("kind") == "calza":
            title = "PILE !" if last.get("gained") else "RATÉ !"
            tint = pal["green"] if last.get("gained") else pal["magenta"]
        elif last.get("loser") == last.get("caller"):
            title, tint = "C'ÉTAIT VRAI !", pal["cyan"]
        else:
            title, tint = "MENTEUR !", pal["magenta"]
        cx, cyc = W / 2, H / 2 - 4
        bw, bh, sl = min(W - 36, 560), 64, 26
        xl, xr, top, bot = cx - bw / 2, cx + bw / 2, cyc - bh / 2, cyc + bh / 2
        cr.save()
        cr.translate(cx, cyc)
        cr.scale(max(0.02, t), max(0.02, t))
        cr.translate(-cx, -cyc)
        cr.set_source_rgb(*_rgb(pal["cyan"]))
        cr.move_to(xl + sl, top - 7)
        cr.line_to(xr, top - 7)
        cr.line_to(xr - sl, top)
        cr.line_to(xl, top)
        cr.close_path()
        cr.fill()
        cr.move_to(xl, bot)
        cr.line_to(xr - sl, bot)
        cr.line_to(xr, bot + 7)
        cr.line_to(xl + sl, bot + 7)
        cr.close_path()
        cr.fill()
        cr.move_to(xl + sl, top)
        cr.line_to(xr, top)
        cr.line_to(xr - sl, bot)
        cr.line_to(xl, bot)
        cr.close_path()
        cr.set_source_rgb(*_rgb(tint))
        cr.fill()
        _text(cr, title, 44, cx, cyc + 15, (1, 1, 1))
        cr.restore()
        if t > 0.55:
            bid = last.get("bid") or [0, 0]
            fname = "de 1 (paco)" if bid[1] == 1 else f"de {bid[1]}"
            _text(cr, f"{bid[0]} × dés {fname} — il y en avait {last.get('actual', 0)}", 15,
                  cx, bot + 36, _rgb(pal["fg"]))
            if last.get("eliminated"):
                sub, col = f"{self._name(last['eliminated'])} est éliminé !", pal["danger"]
            elif last.get("gained"):
                sub, col = f"{self._name(last['gained'])} récupère une vie !", pal["green"]
            elif last.get("loser"):
                unit = "une vie" if self.state.get("mode") == "lives" else "un dé"
                sub, col = f"{self._name(last['loser'])} perd {unit}", pal["muted"]
            else:
                sub, col = "", pal["muted"]
            if sub:
                _text(cr, sub, 17, cx, bot + 62, _rgb(col))

    def _draw_confetti(self, area, cr):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        pal = ARCADE
        for c in self._confetti:
            cr.save()
            cr.translate(c["x"] * w, c["y"] * h)
            cr.rotate(c["rot"])
            cr.set_source_rgb(*c["col"])
            cr.rectangle(-4, -6, 8, 12)
            cr.fill()
            cr.restore()
        # coupe de vainqueur (dessinée, style néon)
        cx, cy = w / 2, h / 2 - 6
        cr.set_source_rgb(*_rgb(pal["yellow"]))
        cr.move_to(cx - 30, cy - 26)
        cr.line_to(cx + 30, cy - 26)
        cr.curve_to(cx + 30, cy + 10, cx + 14, cy + 20, cx, cy + 20)
        cr.curve_to(cx - 14, cy + 20, cx - 30, cy + 10, cx - 30, cy - 26)
        cr.close_path()
        cr.fill()
        cr.set_line_width(4)
        cr.set_source_rgb(*_rgb(pal["yellow"]))
        cr.arc(cx - 34, cy - 18, 11, math.pi * 0.5, math.pi * 1.5)
        cr.stroke()
        cr.arc(cx + 34, cy - 18, 11, -math.pi * 0.5, math.pi * 0.5)
        cr.stroke()
        cr.set_source_rgb(*_rgb(pal["yellow"]))
        cr.rectangle(cx - 5, cy + 20, 10, 14)
        cr.fill()
        _rounded(cr, cx - 22, cy + 34, 44, 9, 3)
        cr.fill()
        cr.set_source_rgb(*_rgb(pal["cyan"]))
        cr.set_line_width(2)
        cr.move_to(cx - 30, cy - 26)
        cr.line_to(cx + 30, cy - 26)
        cr.stroke()
        return False

    def _seed_confetti(self):
        cols = ["#22e3ff", "#ff3df0", "#ffe14d", "#39ff88", "#b76bff"]
        self._confetti = [{"x": self.rng.random(), "y": self.rng.random(),
                           "rot": self.rng.uniform(0, 6.28), "col": _rgb(self.rng.choice(cols)),
                           "vy": self.rng.uniform(0.002, 0.006)} for _ in range(70)]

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
    # Animation + pendule
    # ======================================================================
    def _tick(self, _w, _clock):
        name = self.stack.get_visible_child_name()
        if name == "board":
            now = GLib.get_monotonic_time() / 1e6
            left = self._turn_left(now)
            if left is not None and self._reveal_at == 0.0:
                sec = int(math.ceil(left))
                if 0 < sec <= 10 and sec != self._tick_sec and self.state.get("turn") == self.me:
                    self._tick_sec = sec
                    gamesfx.play("tick")
                if self.role == "host" and left <= 0 and self._autoplayed != self._turn_vk:
                    self._autoplayed = self._turn_vk
                    self.core.games.autoplay(self.rid)
            self.area.queue_draw()
        elif name == "over":
            for c in self._confetti:
                c["y"] = (c["y"] + c["vy"]) % 1.0
                c["rot"] += 0.05
            self.over_area.queue_draw()
        return True

    def _on_key(self, _w, event):
        if event.keyval not in (Gdk.KEY_Control_L, Gdk.KEY_Control_R):
            self._ctrl_taps = []     # toute autre touche remet à zéro le compteur du boss key
        if event.keyval == Gdk.KEY_Escape and not self.chat_entry.has_focus():
            self.close()
            return True
        return False

    def _boss_key_release(self, _w, event):
        """Boss key : 2 appuis rapides sur Ctrl, fenêtre de jeu au premier plan, réduisent le jeu
        et la fenêtre principale de QChat."""
        if event.keyval not in (Gdk.KEY_Control_L, Gdk.KEY_Control_R):
            return False
        now = GLib.get_monotonic_time() / 1e6
        self._ctrl_taps = [t for t in self._ctrl_taps if now - t <= 0.5][-1:] + [now]
        if len(self._ctrl_taps) >= 2 and self.is_active():
            self._ctrl_taps = []
            self.iconify()
            try:
                self.app.win.iconify()
            except Exception:
                pass
        return False

    def _on_destroy(self, *_):
        self._closed = True
        try:
            self.core.games.leave(self.rid)
        except Exception:
            pass
        self.app.game_windows.pop(self.rid, None)

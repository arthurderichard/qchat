"""Emojis personnalisés au fil du texte, à la taille des lettres (animés s'il s'agit de GIF).

Le texte porte un caractère de remplacement (U+FFFC) à la place de chaque emoji. Un attribut Pango
« shape » lui réserve un carré de la hauteur de la ligne ; l'image est ensuite peinte à cet endroit,
par-dessus le texte. Ça marche pour une étiquette GTK (bulle de message) comme pour une mise en page
dessinée à la main (fenêtre wizz).
"""

import warnings

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

from .viewer import load_animation, load_pixbuf  # noqa: E402

MARK = "￼"
SCALE = 1.25        # l'emoji dépasse un peu la taille des lettres, comme un emoji ordinaire


class InlineEmojis:
    """Images des emojis d'un texte, dans l'ordre de leurs caractères U+FFFC."""

    def __init__(self, paths):
        self.items = []         # [image fixe, itérateur d'animation ou None, image courante]
        for path in paths:
            still = it = None
            try:
                anim = load_animation(path) if path else None
                if anim is not None:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", DeprecationWarning)
                        it = anim.get_iter(None)
                        still = it.get_pixbuf()
                elif path:
                    still = load_pixbuf(path, 128, 128)
            except (GLib.Error, OSError):
                still = it = None
            self.items.append([still, it, still])

    @property
    def animated(self):
        return any(it is not None for _s, it, _f in self.items)

    def next_delay(self):
        delays = [it.get_delay_time() for _s, it, _f in self.items if it is not None]
        delays = [d for d in delays if d > 0]
        return max(20, min(delays)) if delays else 100

    def advance(self):
        """Passe à l'image suivante des GIF dont c'est l'heure ; True si l'une a changé."""
        changed = False
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            for item in self.items:
                if item[1] is not None and item[1].advance(None):
                    item[2] = item[1].get_pixbuf()
                    changed = True
        return changed

    # -- mise en page --------------------------------------------------------------
    @staticmethod
    def marks(text):
        """Positions (en octets UTF-8, comme Pango) des caractères U+FFFC de ``text``."""
        out, pos = [], 0
        for ch in text:
            if ch == MARK:
                out.append(pos)
            pos += len(ch.encode())
        return out

    def attributes(self, text, size_px, metrics, attrs=None):
        """Réserve un carré de ``size_px`` pour chaque emoji, centré sur la hauteur de la ligne."""
        attrs = attrs or Pango.AttrList()
        size = int(size_px * Pango.SCALE)
        center = (metrics.get_descent() - metrics.get_ascent()) // 2      # milieu de la ligne
        rect = Pango.Rectangle()
        rect.x, rect.y, rect.width, rect.height = 0, center - size // 2, size, size
        for start in self.marks(text):
            attr = Pango.attr_shape_new(rect, rect)
            attr.start_index, attr.end_index = start, start + len(MARK.encode())
            attrs.insert(attr)
        return attrs

    def draw(self, cr, layout, text, x0, y0, alpha=1.0):
        """Peint les emojis aux carrés réservés de ``layout`` (dessinée en ``x0``, ``y0``)."""
        for (start, item) in zip(self.marks(text), self.items):
            frame = item[2]
            if frame is None:
                continue
            pos = layout.index_to_pos(start)
            w, h = pos.width / Pango.SCALE, pos.height / Pango.SCALE
            if w <= 0 or h <= 0:
                continue
            side = min(w, h)
            cr.save()
            cr.translate(x0 + pos.x / Pango.SCALE + (w - side) / 2, y0 + pos.y / Pango.SCALE + (h - side) / 2)
            fw, fh = frame.get_width(), frame.get_height()
            k = side / max(fw, fh)
            cr.translate((side - fw * k) / 2, (side - fh * k) / 2)
            cr.scale(k, k)
            Gdk.cairo_set_source_pixbuf(cr, frame, 0, 0)
            cr.paint_with_alpha(alpha)
            cr.restore()


def font_pixels(desc):
    """Taille en pixels d'une police Pango (points convertis selon la résolution de l'écran)."""
    size = desc.get_size() / Pango.SCALE
    if desc.get_size_is_absolute():
        return size
    screen = Gdk.Screen.get_default()
    dpi = screen.get_resolution() if screen else -1
    return size * (dpi if dpi > 0 else 96) / 72


def attach_to_label(label, paths):
    """Emojis personnalisés au fil d'une étiquette dont le texte contient des U+FFFC : taille des
    lettres (suivie si le style change, ex. emojis seuls affichés en grand), animés tant que
    l'étiquette est visible."""
    emojis = InlineEmojis(paths)
    state = {"timer": None}

    def apply(*_a):
        desc = label.get_style_context().get_font(Gtk.StateFlags.NORMAL)
        metrics = label.get_pango_context().get_metrics(desc, None)
        # étiquette réservée à ce texte : ses seuls attributs propres sont nos carrés (la mise en
        # forme vient du balisage, que GTK garde à part)
        label.set_attributes(emojis.attributes(label.get_text(), font_pixels(desc) * SCALE, metrics))

    def draw(_w, cr):
        layout = label.get_layout()
        x, y = label.get_layout_offsets()
        alloc = label.get_allocation()
        if label.get_has_window():
            alloc.x = alloc.y = 0
        emojis.draw(cr, layout, layout.get_text(), x - alloc.x, y - alloc.y)
        return False

    def tick():
        if label.get_parent() is None and not label.get_realized():
            state["timer"] = None
            return False
        if label.get_mapped() and emojis.advance():
            label.queue_draw()
        state["timer"] = GLib.timeout_add(emojis.next_delay(), tick)
        return False

    def start(*_a):
        if emojis.animated and state["timer"] is None:
            state["timer"] = GLib.timeout_add(emojis.next_delay(), tick)

    def stop(*_a):
        if state["timer"] is not None:
            GLib.source_remove(state["timer"])
            state["timer"] = None

    label.connect("style-updated", apply)
    label.connect_after("draw", draw)
    label.connect("map", start)
    label.connect("unmap", stop)
    label.connect("destroy", stop)
    apply()
    label.inline_emojis = emojis
    return emojis


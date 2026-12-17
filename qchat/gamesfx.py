"""Effets sonores du jeu, synthétisés (aucune dépendance, aucun fichier à fournir).

Chaque son est un petit WAV fabriqué une fois dans le cache, puis joué via ``pw-play`` / ``paplay`` /
``aplay`` — exactement comme le son du wizz. Rien à installer.
"""

import logging
import math
import os
import random
import shutil
import struct
import subprocess
import wave

log = logging.getLogger("qchat")

RATE = 22050
_CACHE = []        # résolu à la première lecture


def _dir():
    if not _CACHE:
        from gi.repository import GLib
        _CACHE.append(os.path.join(GLib.get_user_cache_dir(), "qchat", "sfx"))
    return _CACHE[0]


def _env(i, n, attack=0.01, release=0.2):
    t = i / RATE
    dur = n / RATE
    a = min(1.0, t / attack) if attack else 1.0
    r = min(1.0, (dur - t) / release) if release else 1.0
    return max(0.0, a * r)


def _tone(frames, freq, dur, vol=0.5, attack=0.01, release=0.15, kind="sine"):
    n = int(RATE * dur)
    for i in range(n):
        t = i / RATE
        if kind == "sine":
            s = math.sin(2 * math.pi * freq * t)
        elif kind == "square":
            s = 1.0 if math.sin(2 * math.pi * freq * t) > 0 else -1.0
        else:  # saw
            s = 2 * ((t * freq) % 1.0) - 1
        frames += struct.pack("<h", int(max(-1, min(1, vol * _env(i, n, attack, release) * s)) * 30000))


def _silence(frames, dur):
    frames += bytes(2 * int(RATE * dur))


def _noise(frames, dur, vol=0.5, release=0.3):
    n = int(RATE * dur)
    rng = random.Random(1)
    for i in range(n):
        s = rng.uniform(-1, 1)
        frames += struct.pack("<h", int(max(-1, min(1, vol * _env(i, n, 0.002, release) * s)) * 30000))


def _build(name):
    frames = bytearray()
    if name == "roll":                 # dés qui s'entrechoquent
        rng = random.Random(7)
        for _ in range(5):
            _noise(frames, 0.05, vol=0.5, release=0.04)
            _silence(frames, rng.uniform(0.02, 0.06))
    elif name == "turn":               # c'est à vous : petit « ding » montant
        _tone(frames, 660, 0.09, vol=0.4, release=0.06)
        _tone(frames, 990, 0.16, vol=0.4, release=0.12)
    elif name == "bid":                # clic discret
        _tone(frames, 420, 0.05, vol=0.3, release=0.04, kind="square")
    elif name == "dudo":               # suspense : grave qui monte
        n = int(RATE * 0.5)
        for i in range(n):
            t = i / RATE
            freq = 180 + 500 * (t / 0.5)
            s = math.sin(2 * math.pi * freq * t)
            frames += struct.pack("<h", int(0.5 * _env(i, n, 0.01, 0.2) * s * 30000))
    elif name == "win":                # fanfare ascendante
        for f in (523, 659, 784, 1047):
            _tone(frames, f, 0.13, vol=0.45, release=0.08)
    elif name == "lose":               # descente, un dé perdu
        for f in (440, 349, 262):
            _tone(frames, f, 0.14, vol=0.4, release=0.1, kind="saw")
    elif name == "elim":               # élimination : plus lourd
        _tone(frames, 196, 0.3, vol=0.5, release=0.25, kind="square")
        _tone(frames, 147, 0.4, vol=0.5, release=0.3, kind="square")
    elif name == "tick":               # tic de pendule (urgence)
        _tone(frames, 1200, 0.03, vol=0.35, release=0.02, kind="square")
    else:
        return None
    return bytes(frames)


def path(name):
    d = _dir()
    p = os.path.join(d, f"{name}.wav")
    if os.path.isfile(p):
        return p
    data = _build(name)
    if data is None:
        return None
    os.makedirs(d, exist_ok=True)
    tmp = p + ".tmp"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data)
    os.replace(tmp, p)
    return p


_PLAYER = []


def _player():
    if not _PLAYER:
        for exe in ("pw-play", "paplay", "aplay"):
            found = shutil.which(exe)
            if found:
                _PLAYER.append((exe, found))
                break
        else:
            _PLAYER.append((None, None))
    return _PLAYER[0]


def play(name):
    """Joue l'effet ``name`` sans bloquer. Silencieux si aucun lecteur audio n'est disponible."""
    try:
        p = path(name)
    except OSError as e:
        log.debug("Son de jeu « %s » indisponible : %s", name, e)
        return
    if not p:
        return
    exe, full = _player()
    if not full:
        return
    args = [full, "-q", p] if exe == "aplay" else [full, p]
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass

"""Read-only battle cues. All poses are optional, with native art as fallback."""
from functools import lru_cache
import json
from pathlib import Path
from weakref import WeakKeyDictionary

import pygame

_DIR = Path(__file__).resolve().parents[2] / "assets/enemies/motion"
_history = WeakKeyDictionary()


@lru_cache(maxsize=1)
def _frames():
    try:
        data = json.loads((_DIR / "frames.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=2)
def _sheet(file):
    return pygame.image.load(str(_DIR / file)).convert_alpha()


@lru_cache(maxsize=80)
def frame(key, mirror=False, diameter=0):
    """Crop at source resolution and keep the supplied pivot over the node."""
    try:
        file, x, y, w, h, px, py, scale = _frames()[key]
        raw = _sheet(file).subsurface((x, y, w, h))
        if diameter:
            scale = diameter / max(w, h)
        size = round(w * scale), round(h * scale)
        if not (0 < min(size) <= max(size) <= 512):
            return None
        img = pygame.transform.smoothscale(raw, size)
        px, py = px * size[0] / w, py * size[1] / h
        if mirror:
            img = pygame.transform.flip(img, True, False)
            px = size[0] - px
        return img, px, py
    except (KeyError, TypeError, ValueError, OSError, pygame.error, ZeroDivisionError):
        return None


def _release(n, now, action, facing=False):
    """Track a just-ended windup without mutating a node or using wall time."""
    try:
        previous, old_facing, last, end = _history.get(n, (None, False, now, None))
    except TypeError:  # Unhashable preview nodes have no transition history.
        return None
    if action or now < last or now - last > 0.5:
        if action:
            _history[n] = (action, facing, now, None)
        else:
            _history.pop(n, None)
        return None
    if previous is None:
        return None
    if end is None:
        end = now
    if now - end >= 0.4:
        _history.pop(n, None)
        return None
    _history[n] = (previous, old_facing, now, end)
    return previous, old_facing, now - end


def _forget(n):
    try:
        _history.pop(n, None)
    except TypeError:
        pass


def flash(n, st, now, right, down):
    if down:
        _forget(n)
        return None
    action = st.flash_action
    tail = _release(n, now, action, right)
    if tail:
        last, right, dt = tail
        if dt < 0.13 and last != "dash":
            return frame("0_2" if last == "slash" else "strike", right)
        return frame("0_3" if dt < 0.24 else "recover", right)
    if not action:
        return None
    phase = st.flash_action_phase
    remaining = st.flash_action_t
    if phase == "windup":
        if remaining <= 0.09 and action != "slash":
            return frame("0_1", right)
        return frame("0_0" if remaining > st.flash_action_total * 0.72 else "windup", right)
    if phase == "dash":
        return frame("dash", right)
    if phase == "slash_followup":
        return frame("strike" if remaining > 0.15 else "0_1", right)
    return None


def cast(n, now, group, remaining, diameter=0, mode=None):
    """Groups 1/2 are REFSTORM, 3/4 are intact elites, 5 is artillery."""
    if not group or (group == 5 and remaining > 0 and mode not in ("heavy", "burst")):
        _forget(n)
        return None
    active = 0 < remaining <= (0.9 if group == 5 else 0.70)
    tail = _release(n, now, (group, mode) if active else None)
    if active:
        if group == 5:
            index = 0 if remaining > 0.25 else (1 if mode == "heavy" else 2)
        else:
            index = 0 if remaining > 0.44 else 1
    elif tail and tail[0][0] == group:
        (_, old_mode), _, dt = tail
        index = 3 if dt >= 0.16 else (1 if old_mode == "heavy" else 2)
    else:
        return None
    return frame(f"{group}_{index}", diameter=diameter)

"""Optional #371 renderer. Caller retains gameplay overlays and fallback geometry."""
from pathlib import Path
from functools import lru_cache
import json
import pygame as pg

ROOT = Path(__file__).resolve().parents[2] / 'assets/enemies/new_bosses'


@lru_cache(maxsize=1)
def _manifest():
    return json.loads((ROOT / 'manifest.json').read_text(encoding='utf8'))


def state_for(kind, st):
    if kind == 'GROK_BOSS':
        if st.overheat_t > 0:
            return 'overheat'
        if st.dash_phase in ('windup', 'dash'):
            return 'dash'
    if kind == 'CAPTCHA_BOSS':
        if st.exposed_t > 0:
            return 'exposed'
        if getattr(st.boss, 'stun', 0) <= 0 and 0 < st.atk_t <= .35:
            return 'cast'
    return 'idle'


@lru_cache(maxsize=40)
def _load(key, scale, right):
    entry = _manifest()[key]
    src = pg.image.load(str(ROOT / entry['file']))
    edge = round(entry['max_edge_2k'] * scale)
    size = src.get_rect().fit((0, 0, edge, edge)).size
    pic = pg.transform.smoothscale(src, size)
    if right:
        pic = pg.transform.flip(pic, True, False)
    if not key.startswith('grok_'):
        return pic
    # A thin warm rim separates the dark armor from the arena without covering links.
    tint = (255, 145, 88, 205) if key.endswith('overheat') else (255, 102, 153, 155)
    if key == 'grok_cache_idle':
        tint = (255, 111, 88, 225)
    mask = pg.mask.from_surface(pic, 110)
    rim = mask.to_surface(setcolor=tint, unsetcolor=(0,0,0,0))
    frame = pg.Surface((size[0]+2, size[1]+2), pg.SRCALPHA)
    for pos in [(0,1),(2,1),(1,0),(1,2)]:
        frame.blit(rim,pos)
    frame.blit(pic,(1,1))
    return frame


def draw(surf, kind, st, x, y, scale=1.0, right=False):
    """Use logical scale 1.0 before the game's final screen downscale."""
    try:
        state = state_for(kind, st)
        pic = _load(kind.lower()+'_'+state, scale, right and state=='dash')
    except (OSError, ValueError, TypeError, KeyError, AttributeError, pg.error):
        return False
    surf.blit(pic, pic.get_rect(center=(round(x),round(y))))
    return True


KINDS = {'CAPTCHA_BOSS', 'GROK_BOSS', 'GROK_CACHE'}
# Long edges compensate for transparent margins of each source sprite.
_ELITES = {'SPLITTER': 160, 'GATE': 172, 'LOH': 186, 'GC_CORE': 198}


@lru_cache(maxsize=12)
def gc_frame(closed, size):
    try:
        sheet = pg.image.load(str(ROOT / 'gc_core.png'))
        half = sheet.get_width() // 2
        cell = sheet.subsurface((0 if closed else half, 0, half, sheet.get_height()))
        return pg.transform.smoothscale(cell, (size, size))
    except (ValueError, OSError, pg.error):
        return None


def elite_size(n):
    if getattr(n, 'preview_only', False):
        return None
    if n.kind == 'SPLITTER' and n.data.get('split_gen', 0):
        return None
    size = _ELITES.get(n.kind)
    return max(size, round(n.r * 2)) if size else None


def visual_radius(n):
    size = elite_size(n)
    if size:
        return size // 2
    if n.kind in ('CAPTCHA_BOSS', 'GROK_BOSS'):
        return max(92, n.r)
    return n.r


def _state(b, n):
    return getattr(b, 'captcha_state' if n.kind == 'CAPTCHA_BOSS' else 'grok_state', None)


def draw_node(surf, b, n, x, y):
    st = _state(b, n)
    return draw(surf, n.kind, st, x, y, right=getattr(st, 'dash_tx', n.x) > n.x)


def available(b, n):
    try:
        key = n.kind.lower() + '_' + state_for(n.kind, _state(b, n))
        _load(key, 1.0, False)
        return True
    except (OSError, ValueError, TypeError, KeyError, AttributeError, pg.error):
        return False

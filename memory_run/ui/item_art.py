"""Shared inventory art. Keep vector fallbacks for older installs."""
from functools import lru_cache
from pathlib import Path

import pygame

_ROOT = Path(__file__).resolve().parents[2] / "assets" / "items"
_FILES = {
    "ref": "item_ref.png", "merge": "item_merge.png",
    "revert": "item_revert.png", "shard": "icon_shard.png",
}
for _key in ("memory", "max_hp", "work_cap", "work_regen", "write_power", "speed"):
    _FILES[_key] = f"tuning_{_key}.png"
_ALIASES = {
    "ref_anchor": "ref",
    "jump": "merge",
    "rewind": "revert",
    "crit_rate": "write_power",
    "crit_dmg": "write_power",
    "card_uses": "work_regen",
}


@lru_cache(maxsize=32)
def _load(kind, size):
    try:
        img = pygame.image.load(str(_ROOT / _FILES[kind])).convert_alpha()
        area = img.get_bounding_rect(min_alpha=32)
        if not area:
            return None
        return pygame.transform.smoothscale(
            img.subsurface(area), area.fit((0, 0, size, size)).size)
    except (pygame.error, OSError):
        return None


def draw(screen, kind, x, y, size, dimmed=False):
    key = _ALIASES.get(kind, kind)
    if key not in _FILES:
        return False
    img = _load(key, max(1, round(size)))
    if img is None:
        return False
    if dimmed:
        img = img.copy()
        img.set_alpha(125)
    screen.blit(img, img.get_rect(center=(round(x), round(y))))
    return True

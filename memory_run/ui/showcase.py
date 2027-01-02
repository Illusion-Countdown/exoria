"""Expedition illustrations. Cache scaled surfaces and keep the vector fallback."""
from functools import lru_cache
from pathlib import Path
import math

import pygame

ROOT = Path(__file__).resolve().parents[2] / "assets" / "showcase"
SHEETS = {
    "commands": "CUT STRIKE SHIELD SWEEP HEAL FULL_GC",
    "fracture": "SLICE MARK_NULL CASCADE_ECHO COMPRESS MULTICAST OVERDRIVE",
    "memory": "ECC LOSSY BITCRUSH DEFRAG REGEN AEGIS_BASH",
    "protocol": "CORRODE STASIS_TRAP RECHARGE BIND OVERDUE TIMESTOP",
}
INDEX = {key: (name, i) for name, keys in SHEETS.items()
         for i, key in enumerate(keys.split())}


@lru_cache(4)
def sheet(name):
    try:
        return pygame.image.load(str(ROOT / (name + ".png")))
    except (OSError, pygame.error):
        return None


@lru_cache(96)
def illustration(key, size, muted):
    if key not in INDEX or min(size) < 2:
        return None
    name, index = INDEX[key]
    atlas = sheet(name)
    if atlas is None:
        return None
    w, h = atlas.get_size()
    y = (0, round(h * .333), round(h * .648), h)
    row, col = divmod(index, 2)
    area = pygame.Rect(col * (w // 2), y[row], w // 2, y[row+1] - y[row])
    area.inflate_ip(-14, -18)
    ratio = size[0] / size[1]
    crop = pygame.Rect(0, 0, min(area.w, round(area.h * ratio)),
                       min(area.h, round(area.w / ratio)))
    crop.center = area.center
    art = pygame.Surface(size, pygame.SRCALPHA)
    art.blit(pygame.transform.smoothscale(atlas.subsurface(crop), size), (0, 0))
    mask = pygame.Surface(size, pygame.SRCALPHA)
    v = 125 if muted else 255
    pygame.draw.rect(mask, (v, v, v), mask.get_rect(), border_radius=max(4, size[0] // 20))
    art.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return art


@lru_cache(2)
def stage(gid, w, h, *, entry=False):
    file = {"deepseek": "dive", "claude": "archive"}.get(gid)
    if not file:
        return None
    try:
        src = pygame.image.load(str(ROOT / (file + ".png")))
    except (OSError, pygame.error):
        return None
    # Keep the eyes and hair visible when the square illustration fills the panel.
    crop = pygame.Rect(0, 0, w, h).fit(src.get_rect())
    if not entry:
        crop.scale_by_ip(.82 if gid == "deepseek" else .88)
    crop.topright = src.get_rect().topright
    if entry:
        crop.y = min(src.get_height() - crop.h, round(crop.h * (.20 if gid == "deepseek" else .13)))
    bg = pygame.transform.smoothscale(src.subsurface(crop), (w, h)).convert()
    tint = pygame.Surface((w, h), pygame.SRCALPHA)
    if not entry:
        for y in range(h * 3 // 4, h):
            alpha = round(125 * ((4*y/h) - 3)**2)
            pygame.draw.line(tint, (7, 15, 30, alpha), (0, y), (w, y))
        bg.blit(tint, (0, 0))
        return bg
    # Bake the reading areas into the cached backdrop. Leave the upper portrait clear.
    for x in range(round(w * .56)):
        k = min(1., max(0., (.56 - x / w) / .21))
        pygame.draw.line(tint, (5, 13, 28, round(213 * k)), (x, 0), (x, h))
    bg.blit(tint, (0, 0))
    tint.fill((0, 0, 0, 0))
    for y in range(round(h * .48), h):
        k = min(1., (y / h - .48) / .15)
        pygame.draw.line(tint, (5, 13, 28, round(222 * k)), (0, y), (w, y))
    bg.blit(tint, (0, 0))
    return bg


def motes(dst, t, color):
    for i in range(42):
        x = 1250 + i * 463 % 1290
        y = (i * 301 - t * (13 + i % 11)) % 1100
        if 1710 < x < 2190 and 175 < y < 680:
            continue
        k = (1 + math.sin(i * 7 + t * 1.7)) * .5
        if k > .18:
            pygame.draw.rect(dst, tuple(int(c * k) for c in color),
                             (x, y, 3 + i % 5, 3 + i % 5), 1)



_CHIPS = (
    "STATIC_INLINE INLINE_CACHE", "OPTIMIZER CACHE_WARMUP", "MEM_DEFRAG GC_RECLAIM",
    "WRITE_THROUGH MEMORY_COMPRESS", "OFFLINE_SYNC RECEIPT WATCHDOG", "CRON_WRITE",
    "LOW_MEM_GUARD", "DEBUG_VIEW", "UNATTENDED", "REDUNDANT_COPY DAEMON RING_BUFFER CYCLE_ENGINE",
    "PARITY_BIT", "COPY", "COMPOUND_INTEREST CLEAR_REBATE EVENT_DIVIDEND SHOP_MEMBER VIP_COUPON",
    "FULL_POWER ZERO_COPY CRIT_DYNAMO SHARD_OVERLOAD", "BRANCH_PREDICT L1_PREFETCH RARE_RADAR",
    "SPECULATIVE FATE_REVERSAL",
)
CHIP_INDEX = {"PLG_"+key: i for i, group in enumerate(_CHIPS) for key in group.split()}


@lru_cache(96)
def _chip_frame(i, size, muted):
    src = sheet("silicon")
    if src is None:
        return None
    w, h = src.get_width()//4, src.get_height()//4
    y, x = divmod(i, 4)
    area = src.subsurface((x*w+8, y*h+8, w-16, h-16))
    icon = pygame.transform.smoothscale(area,(size,size)).convert()
    if muted:
        icon.fill((120,120,120),special_flags=pygame.BLEND_RGB_MULT)
    return icon


def chip(dst, key, x, y, size, muted=False):
    icon = _chip_frame(CHIP_INDEX.get(str(key), 2), max(2,round(size)), muted)
    if icon is None:
        return False
    dst.blit(icon,icon.get_rect(center=(x,y)),special_flags=pygame.BLEND_RGB_ADD)
    return True

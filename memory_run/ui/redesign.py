# -*- coding: utf-8 -*-
"""主界面 / 仓库共用：深色玻璃、暗青古玉碎片图标、新 HUD 与节点图标。"""
import math
import random

import pygame
from . import item_art

from pathlib import Path

from memory_run.const import (
    W, H, WHITE, dim, mix, blit_text, text_w, get_font, glow, panel,
)

THEMES = {
    "runtime": {
        "bg_top": (6, 12, 24), "bg_bottom": (4, 8, 16),
        "primary": (92, 224, 255), "secondary": (88, 245, 206),
        "tertiary": (155, 132, 255), "amber": (255, 205, 112),
        "coral": (255, 132, 115), "green": (112, 238, 164),
        "glows": [((0.20, 0.28), (18, 112, 142), 0.55, 0.44),
                  ((0.76, 0.34), (65, 48, 150), 0.46, 0.45),
                  ((0.48, 0.68), (8, 86, 106), 0.38, 0.50)],
    },
    "application": {
        "bg_top": (14, 8, 25), "bg_bottom": (8, 5, 15),
        "primary": (255, 191, 112), "secondary": (255, 121, 209),
        "tertiary": (156, 143, 255), "amber": (255, 206, 116),
        "coral": (255, 125, 150), "green": (111, 235, 181),
        "glows": [((0.22, 0.30), (145, 74, 52), 0.52, 0.46),
                  ((0.78, 0.35), (106, 36, 126), 0.48, 0.46),
                  ((0.48, 0.75), (63, 42, 130), 0.40, 0.52)],
    },
}

TYPE_COLOR = {
    "start": (139, 233, 255),
    "event": (106, 186, 245),       # 天青：常规林海事件
    "reward": (92, 224, 158),       # 翠绿：澄光事件（偏向正面补给）
    "punishment": (216, 112, 232),  # 绯紫：异变事件（高危博弈·可逆转暴击）
    "battle": (255, 136, 120), "boss": (255, 106, 203),
    "guardian": (255, 209, 102), "shop": (255, 189, 96),
}
TYPE_CN = {"start": "起点", "event": "林海事件", "battle": "战斗",
           "boss": "区 BOSS", "guardian": "层守卫", "shop": "商店",
           "reward": "澄光事件", "punishment": "异变事件"}


def theme_for(layer):
    return THEMES.get(str(layer or "runtime"), THEMES["runtime"])


_BG_CACHE = {}
_BG_ART_PATH = Path(__file__).resolve().parents[2] / "assets" / "maps" / "git_constellation_bg.jpg"


def _load_map_art():
    if not _BG_ART_PATH.exists():
        return None
    try:
        raw = pygame.image.load(str(_BG_ART_PATH))
        if pygame.display.get_surface() is not None:
            raw = raw.convert()
        if raw.get_size() != (W, H):
            raw = pygame.transform.smoothscale(raw, (W, H))
        return raw
    except Exception:
        return None


def background(layer):
    """一次生成整张世界背景（星图 Git 脉络底画 + 层级色温 + 中心聚焦暗纱），之后每帧直接 blit。"""
    layer = str(layer or "runtime")
    if layer in _BG_CACHE:
        return _BG_CACHE[layer]
    th = theme_for(layer)
    art = _load_map_art()
    if art is not None:
        surf = art.copy()
        if layer == "application":
            # 第二层（应用层）：明显区别于第一层冷蓝的暖暮绯紫·琥珀星海色调
            mul = pygame.Surface((W, H))
            mul.fill((255, 168, 198))
            surf.blit(mul, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
            tint = pygame.Surface((W, H), pygame.SRCALPHA)
            tint.fill((58, 16, 46, 112))
            surf.blit(tint, (0, 0))
            glow(surf, int(W * 0.24), int(H * 0.30), int(W * 0.42), (172, 76, 52), 0.36)
            glow(surf, int(W * 0.78), int(H * 0.40), int(W * 0.44), (138, 42, 134), 0.38)
            glow(surf, int(W * 0.50), int(H * 0.78), int(W * 0.40), (165, 92, 58), 0.24)
        else:
            # 第一层（运行时层）：清冽午夜青蓝星图（均匀通透，无硬边圆环）
            tint = pygame.Surface((W, H), pygame.SRCALPHA)
            tint.fill((4, 12, 22, 68))
            surf.blit(tint, (0, 0))
        # 顶部 136px 极柔渐变暗纱，供透明无框 HUD 清晰浮现
        top_fade = pygame.Surface((W, 136), pygame.SRCALPHA)
        for yy in range(136):
            a = int(148 * ((1.0 - yy / 136.0) ** 1.65))
            pygame.draw.line(top_fade, (4, 8, 16, a), (0, yy), (W, yy))
        surf.blit(top_fade, (0, 0))
        # 底部 96px 柔和渐暗，托住提示字与左下整备入口
        bot_fade = pygame.Surface((W, 96), pygame.SRCALPHA)
        for yy in range(96):
            a = int(130 * ((yy / 96.0) ** 1.5))
            pygame.draw.line(bot_fade, (4, 8, 16, a), (0, yy), (W, yy))
        surf.blit(bot_fade, (0, H - 96))
        from .signal_field import overlay
        overlay(surf, layer)
        _BG_CACHE[layer] = surf
        return surf

    surf = pygame.Surface((W, H))
    top, bot = th["bg_top"], th["bg_bottom"]
    for y in range(H):
        col = mix(top, bot, y / float(H - 1))
        pygame.draw.line(surf, col, (0, y), (W, y))
    for (cx, cy), col, strength, radius in th["glows"]:
        glow(surf, int(W * cx), int(H * cy), int(W * radius), col, 1.45 * strength)
    overlay = pygame.Surface((W, H), pygame.SRCALPHA)
    primary = th["primary"]
    second = th["secondary"]
    for i, (col, alpha) in enumerate(((primary, 22), (second, 15), (th["tertiary"], 17))):
        pts = []
        phase = i * 1.7
        for xx in range(-80, W + 120, 36):
            t = xx / float(W)
            yy = H * (0.20 + 0.10 * i) + math.sin(t * (2.4 + i * .3) * math.pi + phase) * H * (.075 + i * .018)
            pts.append((int(xx), int(yy)))
        pygame.draw.aalines(overlay, col + (alpha,), False, pts)
    for i in range(4):
        inset = 110 + i * 62
        rr = pygame.Rect(inset, 170 + inset * .2, W - inset * 2, H - 160 - inset * .2)
        pygame.draw.ellipse(overlay, primary + (12,), rr, 1)
    surf.blit(overlay, (0, 0))
    rnd = random.Random(20261223)
    for _ in range(430):
        x, y = rnd.randrange(W), rnd.randrange(H)
        rr = rnd.choice((1, 1, 2, 2, 3))
        col = rnd.choice((primary, second, (220, 238, 255)))
        a = rnd.randrange(28, 105)
        pygame.draw.circle(surf, mix(th["bg_bottom"], col, a / 255.0), (x, y), rr)
    _BG_CACHE[layer] = surf
    return surf


def draw_panel(screen, rect, accent, fill=(8, 17, 29), alpha=226, radius=28,
               width=2, shadow=True):
    panel(screen, rect, fill=fill, line=dim(accent, .42), radius=radius,
          width=width, alpha=alpha)
    # 顶部一条极淡高光
    hi = pygame.Surface((rect.w - 24, max(2, rect.h // 3)), pygame.SRCALPHA)
    pygame.draw.rect(hi, (255, 255, 255, 7), hi.get_rect(), border_radius=radius - 8)
    screen.blit(hi, (rect.x + 12, rect.y + 2))


def draw_jade_shard(screen, cx, cy, scale=1.0):
    if item_art.draw(screen, "shard", cx, cy, 32 * scale):
        return
    pts = [(-4, -13), (6, -11), (11, -3), (8, 6), (3, 13), (-6, 11),
           (-12, 4), (-13, -4), (-8, -10)]
    poly = [(int(cx + x * scale), int(cy + y * scale)) for x, y in pts]
    shadow = [(x + 2, y + 2) for x, y in poly]
    pygame.draw.polygon(screen, (0, 0, 0), shadow)
    pygame.draw.polygon(screen, (25, 67, 64), poly)
    pygame.draw.lines(screen, (125, 159, 143), True, poly, max(1, int(round(scale))))
    hi = [(int(cx - 9 * scale), int(cy - 13 * scale)),
          (int(cx - 2 * scale), int(cy - 16 * scale)),
          (int(cx + 8 * scale), int(cy - 13 * scale))]
    pygame.draw.lines(screen, (159, 187, 166), False, hi, max(1, int(round(scale))))
    inner = [(int(cx - 5 * scale), int(cy - 6 * scale)),
             (int(cx + 3 * scale), int(cy - 6 * scale)),
             (int(cx + 3 * scale), int(cy + 5 * scale)),
             (int(cx - 4 * scale), int(cy + 5 * scale)),
             (int(cx - 4 * scale), int(cy - 1 * scale)),
             (int(cx), int(cy - 1 * scale))]
    pygame.draw.lines(screen, (172, 196, 176), False, inner, max(1, int(round(2 * scale))))
    pygame.draw.line(screen, (125, 62, 52),
                     (int(cx + 4 * scale), int(cy - 11 * scale)),
                     (int(cx + 1 * scale), int(cy - 4 * scale)), 1)


def draw_hud(screen, run=None, map_state=None, layer="runtime"):
    """透明无框顶部 HUD：左上仅显示 碎片 与 内存（REF/MERGE/REVERT 已移入仓库实体道具），右上无框层数。"""
    th = theme_for(layer)
    shards = int(getattr(run, "shards", 0) or 0) if run is not None else 0
    jade = (146, 206, 182)
    primary = th["primary"]

    items = [("碎片", str(shards), "shards", jade)]
    if run is not None and getattr(run, "deck", None) is not None:
        g = run.deck.grid
        items.append(("内存", "%d×%d" % (int(g.w), int(g.h)), "memory", primary))

    x = 58
    cy = 68
    for idx_i, (label, value, kind, col) in enumerate(items):
        if idx_i > 0:
            # 极细竖向半透明分隔线，零矩形方框
            sep = pygame.Surface((2, 30), pygame.SRCALPHA)
            sep.fill((140, 182, 210, 62))
            screen.blit(sep, (x - 24, cy - 15))
        cx = x + 16
        glow(screen, cx, cy, 34, col, 0.24)
        if kind == "shards":
            draw_jade_shard(screen, cx, cy, 0.96)
        elif kind == "memory":
            for rr in range(2):
                for cc in range(2):
                    bx = cx - 9 + cc * 10
                    by = cy - 9 + rr * 10
                    pygame.draw.rect(screen, col, (bx, by, 7, 7), 1, border_radius=2)
        blit_text(screen, label, (cx + 28, cy), 17, (176, 204, 224),
                  anchor="midleft", shadow=1)
        val_x = cx + 28 + int(text_w(label, 17)) + 14
        blit_text(screen, value, (val_x, cy), 28 if kind == "shards" else 24,
                  col, bold=True, mono=True, anchor="midleft", shadow=1)
        x = val_x + int(text_w(value, 28 if kind == "shards" else 24, bold=True, mono=True)) + 48

    # 右上：透明无框 1/2 层数指示
    idx = 1 if str(layer or "runtime") == "runtime" else 2
    right_edge = W - 62
    layer_txt = "运行时层" if idx == 1 else "应用层"
    blit_text(screen, layer_txt, (right_edge, cy), 22, primary, bold=True,
              anchor="midright", shadow=1)
    lt_w = int(text_w(layer_txt, 22, bold=True))
    x2 = right_edge - lt_w - 38
    x1 = x2 - 64
    pygame.draw.line(screen, (96, 134, 158), (x1 + 15, cy), (x2 - 15, cy), 2)
    for i, cx in enumerate((x1, x2)):
        active = (i + 1 == idx)
        col = primary if active else (102, 130, 152)
        rr = 15 if active else 12
        if active:
            glow(screen, cx, cy, 42, primary, .38)
            pygame.draw.circle(screen, (20, 48, 66), (cx, cy), rr)
        pygame.draw.circle(screen, col, (cx, cy), rr, 2)
        blit_text(screen, str(i + 1), (cx, cy), 15,
                  (245, 251, 255) if active else (130, 152, 172),
                  bold=True, mono=True, anchor="center")
    blit_text(screen, "%d / 2" % idx, (x1 - 32, cy + 5), 26, (238, 248, 255),
              bold=True, mono=True, anchor="midright", shadow=1)
    blit_text(screen, "LAYER", (x1 - 32, cy - 17), 11, dim(primary, 0.85),
              bold=True, mono=True, anchor="midright", shadow=1)


def draw_prep_button(screen, rect, theme):
    primary = theme["primary"]
    draw_panel(screen, rect, primary, fill=(8, 22, 34), alpha=226, radius=max(14, rect.h // 3),
               width=2, shadow=True)
    k = rect.h / 64.0
    cx, cy = rect.x + int(34 * k), rect.centery
    rr = 12 * k
    pts = []
    for i in range(6):
        ang = math.radians(30 + i * 60)
        pts.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr))
    pygame.draw.lines(screen, primary, True, pts, max(2, int(round(2.2 * k))))
    pygame.draw.circle(screen, primary, (int(cx), int(cy)), max(2, int(round(3.6 * k))))
    pygame.draw.line(screen, dim(primary, .72), (cx - rr * 1.35, cy - rr * .38),
                     (cx - rr * 1.35, cy + rr * .38), max(1, int(round(1.7 * k))))
    pygame.draw.line(screen, dim(primary, .72), (cx + rr * 1.35, cy - rr * .38),
                     (cx + rr * 1.35, cy + rr * .38), max(1, int(round(1.7 * k))))
    blit_text(screen, "整备", (rect.x + int(62 * k), cy), max(16, int(round(24 * k))),
              (240, 249, 255), bold=True, anchor="midleft")
    blit_text(screen, "PREP", (rect.right - int(18 * k), cy), max(10, int(round(11 * k))),
              dim(primary, .78), mono=True, anchor="midright")


def draw_type_icon(screen, kind, cx, cy, rr, col, width=2):
    """地图节点与图例共用的小图标（线稿几何）。"""
    cx, cy, r = float(cx), float(cy), float(rr)
    if kind == "start":
        pygame.draw.circle(screen, col, (int(cx), int(cy)), int(r * .52), width)
        pygame.draw.circle(screen, col, (int(cx), int(cy)), max(2, int(r * .16)))
    elif kind in ("event", "punishment"):
        # 事件、澄光补给、高危异变统一为菱形「林海事件」图标，以颜色区隔信号倾向
        pts = [(cx, cy - r * .68), (cx + r * .62, cy), (cx, cy + r * .68), (cx - r * .62, cy)]
        pygame.draw.lines(screen, col, True, pts, width)
        pygame.draw.line(screen, col, (cx, cy - r * .30), (cx, cy + r * .12), width)
        pygame.draw.circle(screen, col, (int(cx), int(cy + r * .36)), max(1, int(r * .09)))
    elif kind == "battle":
        pygame.draw.line(screen, col, (cx - r * .45, cy - r * .45), (cx + r * .45, cy + r * .45), width)
        pygame.draw.line(screen, col, (cx + r * .45, cy - r * .45), (cx - r * .45, cy + r * .45), width)
    elif kind == "shop":
        pts = [(cx - r * .48, cy - r * .25), (cx + r * .48, cy - r * .25),
               (cx + r * .36, cy + r * .50), (cx - r * .36, cy + r * .50)]
        pygame.draw.lines(screen, col, True, pts, width)
        pygame.draw.arc(screen, col, pygame.Rect(cx - r * .34, cy - r * .62, r * .68, r * .68),
                        math.radians(180), math.radians(360), width)
        pygame.draw.circle(screen, col, (int(cx), int(cy + r * .16)), max(1, int(r * .10)))
    elif kind == "reward":
        pts = []
        for i in range(8):
            ang = -math.pi / 2 + i * math.pi / 4
            rad = r * (.64 if i % 2 == 0 else .26)
            pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
        pygame.draw.lines(screen, col, True, pts, width)
    elif kind == "boss":
        pygame.draw.circle(screen, col, (int(cx), int(cy)), int(r * .59), width)
        pts = [(cx, cy - r * .38), (cx + r * .34, cy - r * .06),
               (cx + r * .26, cy + r * .35), (cx - r * .26, cy + r * .35), (cx - r * .34, cy - r * .06)]
        pygame.draw.lines(screen, col, True, pts, width)
    elif kind == "guardian":
        pts = [(cx - r * .55, cy + r * .35), (cx - r * .55, cy - r * .05),
               (cx - r * .27, cy - r * .35), (cx, cy - r * .05),
               (cx + r * .27, cy - r * .35), (cx + r * .55, cy - r * .05),
               (cx + r * .55, cy + r * .35)]
        pygame.draw.lines(screen, col, False, pts, width)
        pygame.draw.line(screen, col, pts[0], pts[-1], width)
    else:
        pygame.draw.circle(screen, col, (int(cx), int(cy)), int(r * .45), width)


def wrap_lines(text, font, maxw, max_lines=4):
    lines, cur = [], ""
    for ch in str(text):
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if not cur or font.size(cur + ch)[0] <= maxw:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and len("".join(lines)) < len(str(text)):
        lines[-1] = lines[-1][:-1] + "…"
    return lines

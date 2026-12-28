# -*- coding: utf-8 -*-
"""主界面 / 仓库共用：深色玻璃、暗青古玉碎片图标、新 HUD 与节点图标。"""
import math
import random

import pygame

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


def background(layer):
    """一次生成整张背景（渐变 + 流光 + 星屑），之后每帧直接 blit。"""
    layer = str(layer or "runtime")
    if layer in _BG_CACHE:
        return _BG_CACHE[layer]
    th = theme_for(layer)
    surf = pygame.Surface((W, H))
    top, bot = th["bg_top"], th["bg_bottom"]
    for y in range(H):
        col = mix(top, bot, y / float(H - 1))
        pygame.draw.line(surf, col, (0, y), (W, y))
    for (cx, cy), col, strength, radius in th["glows"]:
        glow(surf, int(W * cx), int(H * cy), int(W * radius), col, 1.45 * strength)
    # 很淡的斜向流光轨道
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
    # 星屑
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
    """左上 碎片 / REF / MERGE / REVERT / 内存，右上只显示 1/2 或 2/2 两层。"""
    from memory_run.run.mapstate import MERGE_LIMIT, REVERT_LIMIT
    from memory_run.run.runstate import REF_MAX
    th = theme_for(layer)
    shards = int(getattr(run, "shards", 0) or 0) if run is not None else 0
    refs = int(getattr(run, "refs", 0) or 0) if run is not None else 0
    merge_left = int(getattr(map_state, "merge_left", 0) or 0) if map_state is not None else 0
    revert_left = int(getattr(map_state, "revert_left", 0) or 0) if map_state is not None else 0
    amber = th["amber"]
    violet = (178, 150, 255)
    gold = (255, 209, 102)
    jade = (137, 181, 163)
    ref_col = amber if refs > 0 else (225, 102, 118)
    items = [("碎片", str(shards), "shards", jade, 178),
             ("REF", "%d/%d" % (refs, REF_MAX), "ref", ref_col, 188),
             ("MERGE", "%d/%d" % (merge_left, MERGE_LIMIT), "merge", gold, 214),
             ("REVERT", "%d/%d" % (revert_left, REVERT_LIMIT), "revert", violet, 224)]
    if run is not None and getattr(run, "deck", None) is not None:
        g = run.deck.grid
        items.append(("内存", "%d×%d" % (int(g.w), int(g.h)), "memory", th["primary"], 188))
    x = 46
    for label, value, kind, col, w in items:
        rect = pygame.Rect(x, 42, w, 82)
        draw_panel(screen, rect, col, fill=(9, 18, 30), alpha=218, radius=24,
                   width=2, shadow=True)
        cx, cy = x + 35, 83
        pygame.draw.circle(screen, dim(col, .22), (cx, cy), 21)
        pygame.draw.circle(screen, dim(col, .62), (cx, cy), 21, 2)
        if kind == "shards":
            draw_jade_shard(screen, cx, cy, 0.92)
        elif kind == "ref":
            # 盾形免死锚点图标
            pts = [(cx, cy - 12), (cx + 10, cy - 6), (cx + 8, cy + 5),
                   (cx, cy + 12), (cx - 8, cy + 5), (cx - 10, cy - 6)]
            pygame.draw.lines(screen, col, True, pts, 3)
            pygame.draw.circle(screen, col, (cx, cy), 3)
        elif kind == "revert":
            pygame.draw.arc(screen, col, pygame.Rect(cx - 12, cy - 12, 24, 24),
                            math.radians(130), math.radians(420), 3)
            pygame.draw.polygon(screen, col, [(cx + 11, cy - 10), (cx + 16, cy + 2),
                                              (cx + 3, cy - 2)])
        elif kind == "memory":
            # 2×2 微型页框图标
            for rr in range(2):
                for cc in range(2):
                    bx = cx - 9 + cc * 10
                    by = cy - 9 + rr * 10
                    pygame.draw.rect(screen, col, (bx, by, 7, 7), 1, border_radius=2)
        else:
            # MERGE 分支合流图标
            pygame.draw.line(screen, col, (cx - 10, cy - 8), (cx + 2, cy), 3)
            pygame.draw.line(screen, col, (cx - 10, cy + 8), (cx + 2, cy), 3)
            pygame.draw.line(screen, col, (cx + 2, cy), (cx + 11, cy), 3)
            pygame.draw.circle(screen, col, (cx - 10, cy - 8), 3)
            pygame.draw.circle(screen, col, (cx - 10, cy + 8), 3)
            pygame.draw.circle(screen, col, (cx + 11, cy), 3)
        blit_text(screen, label, (x + 64, 83), 18, (236, 244, 250), bold=True,
                  anchor="midleft")
        blit_text(screen, value, (x + w - 16, 83), 26 if kind == "shards" else 22,
                  col, bold=True, mono=True, anchor="midright")
        x += w + 12
    # 右上：只有两层的层数指示
    rx, ry, rw, rh = W - 58 - 470, 42, 470, 82
    primary = th["primary"]
    draw_panel(screen, pygame.Rect(rx, ry, rw, rh), primary, fill=(9, 18, 30),
               alpha=218, radius=24, width=2, shadow=True)
    blit_text(screen, "LAYER  /  层数", (rx + 28, ry + 18), 12, primary, bold=True,
              anchor="midleft")
    idx = 1 if str(layer or "runtime") == "runtime" else 2
    blit_text(screen, "%d / 2" % idx, (rx + 28, ry + 51), 34, (244, 250, 255),
              bold=True, mono=True, anchor="midleft")
    x1, x2, cy = rx + 247, rx + 319, ry + 44
    pygame.draw.line(screen, (90, 118, 138), (x1 + 18, cy), (x2 - 18, cy), 2)
    for i, cx in enumerate((x1, x2)):
        active = (i + 1 == idx)
        col = primary if active else (102, 125, 145)
        rr = 18 if active else 15
        if active:
            glow(screen, cx, cy, 48, primary, .34)
        pygame.draw.circle(screen, (24, 50, 65) if active else (10, 17, 26), (cx, cy), rr)
        pygame.draw.circle(screen, col, (cx, cy), rr, 2)
        blit_text(screen, str(i + 1), (cx, cy), 16, (245, 251, 255) if active else (130, 148, 165),
                  bold=True, mono=True, anchor="center")
    blit_text(screen, "运行时层" if idx == 1 else "应用层", (rx + rw - 28, ry + 44),
              21, primary, bold=True, anchor="midright")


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
    elif kind in ("event", "reward", "punishment"):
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

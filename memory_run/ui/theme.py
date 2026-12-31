# -*- coding: utf-8 -*-
"""终端风格 UI 原语（C 目录）。

所有内容仍然由代码绘制：小字号、关闭抗锯齿渲染后按整数倍最近邻放大，
得到类似点阵/终端的像素字效果，不引入任何字体或图片素材。
"""
import math
import os

import pygame

# 全屏是把 1600×900 逻辑画布缩放到显示器；pygame.SCALED 默认用线性过滤，
# 放大后整屏会发虚。这里强制最近邻，保证像素和字边锐利。
os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "0")

from memory_run.const import (
    W, H, AMBER, AMBER_D, CYAN, DIM, DIM2, GOLD, GREEN, RED, WHITE, dim, mix,
    blit_text, glow,
)

# ---------------------------------------------------------------- 调色
INK        = (8, 7, 6)
INK2       = (12, 10, 8)
UI_AMBER   = (255, 186, 92)
UI_AMBER_H = (255, 216, 156)
UI_AMBER_M = (176, 122, 56)
UI_AMBER_L = (104, 72, 34)
UI_AMBER_X = (58, 42, 22)
UI_CYAN    = (108, 222, 255)
UI_WHITE   = (238, 232, 218)
UI_RED     = (255, 92, 74)
UI_GREEN   = (140, 240, 150)

SCALE = 2

# ---------------------------------------------------------------- 像素字
_cache = {}


def _font_ready(size, bold, mono):
    from memory_run.const import get_font
    return get_font(size, bold, mono)


def px_surface(s, size=10, color=UI_AMBER, mono=None, bold=False, scale=SCALE,
               crisp=True):
    """文字表面。

    crisp=True  ：按最终字号直接抗锯齿渲染，中文/数值清晰可读；
    crisp=False ：小字号关抗锯齿后放大，只有装饰性英文标签才用，保留点阵质感。
    """
    s = str(s)
    if mono is None:
        mono = not any(ord(c) > 127 for c in s)
    # Consolas 没有中文字形：等宽字体遇到中文会渲染成方块，自动退回中文字体
    if mono and any(ord(c) > 127 for c in s):
        mono = False
    key = (s, size, color, mono, bold, scale, crisp)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    font = _font_ready(int(round(size * scale)) if crisp else size, bold, mono)
    if crisp:
        surf = font.render(s, True, color)
    else:
        surf = font.render(s, False, color)
        surf = pygame.transform.scale(
            surf, (surf.get_width() * scale, surf.get_height() * scale))
    try:
        surf = surf.convert_alpha()
    except Exception:
        pass
    if len(_cache) > 4096:
        _cache.clear()
    _cache[key] = surf
    return surf


def txt(dst, s, pos, size=10, color=UI_AMBER, scale=SCALE, mono=None,
        anchor="topleft", alpha=255, bloom=0.0, bold=False, crisp=True):
    surf = px_surface(s, size, color, mono, bold, scale, crisp)
    r = surf.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if bloom > 0:
        w, h = surf.get_size()
        base = pygame.Surface((w, h))
        base.fill((0, 0, 0))
        base.blit(surf, (0, 0))
        small = pygame.transform.smoothscale(base, (max(1, w // 4), max(1, h // 4)))
        glow_s = pygame.transform.smoothscale(small, (w, h))
        f = max(0, min(255, int(255 * bloom)))
        glow_s.fill((f, f, f), special_flags=pygame.BLEND_RGB_MULT)
        dst.blit(glow_s, r.topleft, special_flags=pygame.BLEND_RGB_ADD)
    if alpha < 255:
        surf = surf.copy()
        surf.set_alpha(alpha)
    dst.blit(surf, r)
    return r


def txt_px(dst, s, pos, size=9, color=UI_AMBER_M, scale=SCALE, mono=True,
           anchor="topleft", alpha=255, bloom=0.0, bold=False):
    """与正文一致，按最终像素尺寸绘制仪表标签。"""
    return txt(dst, s, pos, size, color, scale, mono, anchor, alpha,
               bloom=bloom, bold=bold, crisp=True)


def txt_w(s, size=10, mono=None, scale=SCALE, bold=False, crisp=True):
    return px_surface(s, size, UI_AMBER, mono, bold, scale, crisp).get_width()


# ---------------------------------------------------------------- 形状
def seg_bar(dst, x, y, w, frac, color, segs=10, h=8, gap=3,
            empty=UI_AMBER_X):
    """点阵进度条：[■■■■-----]。"""
    frac = 0.0 if frac is None else max(0.0, min(1.0, frac))
    cw = (w - gap * (segs - 1)) / max(1, segs)
    filled = frac * segs
    for i in range(segs):
        bx = x + i * (cw + gap)
        pygame.draw.rect(dst, empty, (bx, y, max(1, cw), h))
        f = max(0.0, min(1.0, filled - i))
        if f > 0:
            pygame.draw.rect(dst, color, (bx, y, max(1, cw * f), h))


def corners(dst, rect, color, l=12, w=2, alpha=255):
    """四角括号。"""
    x, y, ww, hh = rect
    c = color if alpha >= 255 else (*color, alpha)
    for (cx, cy, sx, sy) in ((x, y, 1, 1), (x + ww, y, -1, 1),
                             (x, y + hh, 1, -1), (x + ww, y + hh, -1, -1)):
        pygame.draw.line(dst, c, (cx, cy), (cx + sx * l, cy), w)
        pygame.draw.line(dst, c, (cx, cy), (cx, cy + sy * l), w)


def dotted(dst, a, b, color, step=9, dash=3, w=1):
    ax, ay = a
    bx, by = b
    total = math.hypot(bx - ax, by - ay)
    if total < 1:
        return
    ux, uy = (bx - ax) / total, (by - ay) / total
    d = 0.0
    while d < total:
        e = min(d + dash, total)
        pygame.draw.line(dst, color, (ax + ux * d, ay + uy * d),
                         (ax + ux * e, ay + uy * e), w)
        d += step


def box(dst, rect, line=UI_AMBER_L, fill=None, w=1):
    if fill is not None:
        s = pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
        s.fill(fill)
        dst.blit(s, (rect[0], rect[1]))
    pygame.draw.rect(dst, line, rect, w)


def panel_block(dst, rect, fill=(8, 7, 6, 210), line=UI_AMBER_L, corner=True):
    box(dst, rect, line, fill, 1)
    if corner:
        corners(dst, rect, UI_AMBER_M, 10, 1, 190)


def tag(dst, s, x, y, color=UI_AMBER_M, size=8):
    txt(dst, "> " + s, (x, y), size, color, mono=True)


def dashed_rect(dst, rect, color=UI_AMBER_X, step=7, dash=3):
    x, y, w, h = rect
    dotted(dst, (x, y), (x + w, y), color, step, dash)
    dotted(dst, (x + w, y), (x + w, y + h), color, step, dash)
    dotted(dst, (x + w, y + h), (x, y + h), color, step, dash)
    dotted(dst, (x, y + h), (x, y), color, step, dash)


# ---------------------------------------------------------------- 转场
def code_loading(dst, t, dur, lines, hold=1.25, fade_txt=0.17, fade_bg=0.28,
                 bg=(8, 7, 6), tint=(216, 168, 98), accent=(226, 236, 220),
                 x=110, y=296, lh=46, size=18):
    """加载转场：先滚出几行终端代码表示“正在加载”，再整体淡入真实界面。

    时间轴（秒）：
    - 0~hold      黑底 + 逐行打印的加载日志（进度条在这段走满）
    - hold~+fade_txt   代码文字淡出（黑底还在）
    - +fade_txt~+fade_bg 黑底淡出，界面浮现
    没有扫描线，也没有“遮罩被拉下去”的观感。
    """
    if dur <= 0 or not lines:
        return
    if t < 0 or t >= dur:
        return
    if t < hold:
        bg_cover, txt_cover = 1.0, 1.0
    elif t < hold + fade_txt:
        k = (t - hold) / fade_txt
        bg_cover = 1.0
        txt_cover = 1.0 - (k * k * (3 - 2 * k))
    else:
        k = max(0.0, min(1.0, (t - hold - fade_txt) / fade_bg))
        bg_cover = 1.0 - (k * k * (3 - 2 * k))
        txt_cover = 0.0

    if bg_cover > 0:
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        s.fill((*bg, int(255 * bg_cover)))
        dst.blit(s, (0, 0))

    n = len(lines)
    step = 0.26 / max(1, n - 1) if n > 1 else 0.0
    last_y = y - lh
    for i, line in enumerate(lines):
        t0 = 0.04 + i * step
        if t < t0:
            break
        la = max(0.0, min(1.0, (t - t0) / 0.12))
        col = accent if i == n - 1 else tint
        blit_text(dst, line, (x, y + i * lh), size, col, mono=True,
                  alpha=int(248 * la * txt_cover))
        last_y = y + i * lh
    # 闪烁光标
    if t > 0.06 and int(t * 3) % 2 == 0 and last_y >= y:
        cur = pygame.Surface((size - 2, size + 4), pygame.SRCALPHA)
        cur.fill((*accent, int(200 * txt_cover)))
        dst.blit(cur, (x, last_y + size + 8))
    # 加载进度条：在 hold 这段时间里走满
    if txt_cover > 0.02:
        bar = pygame.Rect(x, y + n * lh + 26, 240, 6)
        pygame.draw.rect(dst, dim(UI_AMBER_X, txt_cover), bar, 1)
        frac = max(0.0, min(1.0, t / max(0.35, hold)))
        if frac > 0:
            pygame.draw.rect(dst, dim(tint, txt_cover),
                             (bar.x + 1, bar.y + 1,
                              int((bar.w - 2) * frac), bar.h - 2))


# ---------------------------------------------------------------- 卡面
def card_face(dst, rect, card, selected=False, hover=False, dimmed=False,
              text_scale=1.0):
    """全局统一卡面：竖版比例走统一实体卡牌绘制，兼容旧横向测试矩形。"""
    from memory_run.core.cards import CARD_DEFS, SHAPE_NAMES, RARITY_CN
    r_obj = pygame.Rect(rect)
    if r_obj.h >= r_obj.w:
        from memory_run.ui import item_cards
        item_cards.draw_unified_card(
            dst, r_obj, card.key,
            upgraded=bool(getattr(card, "up", False)),
            work_discount=int(getattr(card, "work_discount", 0) or 0),
            selected=selected, hover=hover, dimmed=dimmed,
            show_desc=(r_obj.h >= 210),
        )
        return

    ts = max(0.6, min(2.0, float(text_scale)))

    def fsize(base):
        return max(5, int(round(base * ts)))

    d = card.d
    col = d["color"]
    up = getattr(card, "up", False)
    c = dim(col, 0.5) if dimmed else col
    border = UI_AMBER if selected else (UI_AMBER_L if hover else dim(c, 0.55))

    dst.fill(INK2, rect)
    if selected:
        glow_s = pygame.Surface((rect.w + 40, rect.h + 40), pygame.SRCALPHA)
        for k in range(7):
            pygame.draw.rect(glow_s, (*UI_AMBER, 10),
                             (20 - k, 20 - k, rect.w + 2 * k, rect.h + 2 * k), 1)
        dst.blit(glow_s, (rect.x - 20, rect.y - 20))
    pygame.draw.rect(dst, border, rect, 2 if selected else 1)
    # 顶部类型色条 + 四角刻度（终端味）
    dst.fill(c, (rect.x + 1, rect.y + 1, rect.w - 2, 3))
    corners(dst, (rect.x, rect.y, rect.w - 1, rect.h - 1), dim(c, 0.85), 9, 1, 200)

    # 每张牌自己的矢量徽记；没有位图依赖，卡面和状态 HUD 共用。
    from memory_run.ui import card_art
    em = max(18, min(60, int(rect.h * 0.26)))
    card_art.draw_emblem(dst, card.key, rect.centerx,
                         rect.y + int(rect.h * 0.17), em, c)

    # 形状缩略（左上）
    gw, gh = d["shape"]
    cell = 7
    ox, oy = rect.x + 9, rect.y + 13
    for yy in range(gh):
        for xx in range(gw):
            r = pygame.Rect(ox + xx * (cell + 1), oy + yy * (cell + 1), cell, cell)
            pygame.draw.rect(dst, dim(c, 0.45), r)
            pygame.draw.rect(dst, c, r, 1)

    # 右上：牌型 key + 工作内存
    txt_px(dst, card.key, (rect.right - 9, rect.y + 7), fsize(7), dim(c, 0.95),
           anchor="topright")
    txt(dst, "W%d" % d["work"], (rect.right - 9, rect.y + 20), fsize(7),
        UI_AMBER_L if not d["work"] else UI_AMBER, mono=True,
        anchor="topright")
    txt(dst, "×%d" % d.get("uses", 2), (rect.right - 9, rect.y + 33),
        fsize(6), dim(c, 0.70), mono=True, anchor="topright")

    # 中文名（卡面中心偏上，保证一眼能看清）
    name = d["cn"] + ("++" if up else "")
    nsize = max(9, min(fsize(11), int(rect.h / 9)))
    txt(dst, name, (rect.centerx, rect.y + int(rect.h * 0.38)), nsize,
        GOLD if up else UI_WHITE, anchor="midtop", bloom=0.25)
    txt(dst, d["en"], (rect.centerx, rect.y + int(rect.h * 0.60)), fsize(6),
        dim(c, 0.85), anchor="midtop", mono=True)

    # 底部：点线 + 目标/形状
    dy = rect.y + int(rect.h * 0.74)
    dotted(dst, (rect.x + 9, dy), (rect.right - 9, dy), UI_AMBER_X, 6, 3)
    tag_cn = {"edge": "划边", "two": "双目标", "node": "点对象",
              "area": "区域", "self": "自身", "dead": "修复"}[d["target"]]
    if getattr(card, "is_token", False):
        tag_line = "划边 · 临时牌 · 不占内存"
    else:
        rarity = RARITY_CN[min(len(RARITY_CN) - 1,
                              max(0, int(d.get("rarity", 0))))]
        tag_line = f"{tag_cn} · {rarity} · {SHAPE_NAMES.get(d['shape'], '?')}格"
    txt(dst, tag_line, (rect.centerx, dy + 5), fsize(6),
        UI_AMBER_M, anchor="midtop")
    if selected:
        corners(dst, (rect.x - 4, rect.y - 4, rect.w + 8, rect.h + 8),
                UI_AMBER, 16, 2)

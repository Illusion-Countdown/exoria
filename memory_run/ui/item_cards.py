# -*- coding: utf-8 -*-
"""全游戏统一的物品外形绘制模块（卡牌 / 插件 / 协议指令与调优道具）。

全局统一视觉规范（预留未来贴图槽位，现阶段基于程序化矢量与 card_art 精绘）：
1. 卡牌（CARD）：标准竖版实体卡牌（约 5:7 竖向比例；内存网格内仍保留独立几何占格形状）。
   - 顶部稀有度色带 + 左上 WORK 费用章 + 右上占格微缩矩阵 + 中央卡图徽记框 + 底部铭牌与词条。
2. 插件（PLUGIN）：八角切角集成电路芯片 / 晶核模块（四周金属引脚 + 稀有度光环 + 底部芯片铭牌）。
3. 其他商品（TUNING / MERGE / REVERT / REF / EXPAND）：双切角协议数据胶囊（六边形/菱形核心图标 + 预览铭牌）。
"""
import math

import pygame
from . import item_art

from memory_run.const import (
    WHITE, DIM, DIM2, CYAN, AMBER, GREEN, GOLD, PURPLE, RED,
    blit_text, dim, mix, glow, get_font,
)
from memory_run.core.cards import CARD_DEFS, RARITY_CN
from memory_run.content.card_defs import CARD_UPGRADES, card_archetype_info
from memory_run.ui import card_art

PLUGIN_RARITY_COL = (GREEN, CYAN, GOLD)


def _wrap(text, size, max_w, max_lines=3):
    font = get_font(max(10, int(size)))
    lines, cur = [], ""
    for ch in str(text or ""):
        if ch == "\n":
            lines.append(cur)
            cur = ""
            if len(lines) >= max_lines:
                break
            continue
        if not cur or font.size(cur + ch)[0] <= max_w:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if lines and len(lines) == max_lines and len("".join(lines)) < len(str(text or "").replace("\n", "")):
        if len(lines[-1]) > 1:
            lines[-1] = lines[-1][:-1] + "…"
    return lines


def _description(dst, rect, text, size, width, top, bottom, color):
    """Fit complete lines above the price or bottom bevel, starting at the preferred size."""
    for font_size in range(size, 9, -1):
        step = max(font_size + 3, get_font(font_size).get_height())
        capacity = max(1, int((bottom - top + step // 2) // step))
        lines = _wrap(text, font_size, width, capacity + 1)
        if len(lines) <= capacity:
            break
    if len(lines) > capacity:
        lines = _wrap(text, font_size, width, capacity)
    for i, line in enumerate(lines):
        blit_text(dst, line, (rect.centerx, top + i * step), font_size, color, anchor="center")


def _chamfer_points(rect, cut):
    x, y, w, h = rect.x, rect.y, rect.w, rect.h
    c = max(4, min(int(cut), w // 3, h // 3))
    return [
        (x + c, y), (x + w - c, y),
        (x + w, y + c), (x + w, y + h - c),
        (x + w - c, y + h), (x + c, y + h),
        (x, y + h - c), (x, y + c),
    ]


def _draw_shape_mini(dst, shape, right_x, top_y, color, cell=9, gap=2):
    sw, sh = int(shape[0]), int(shape[1])
    ox = right_x - (sw * cell + max(0, sw - 1) * gap)
    for rr in range(sh):
        for cc in range(sw):
            bx = ox + cc * (cell + gap)
            by = top_y + rr * (cell + gap)
            pygame.draw.rect(dst, dim(color, 0.36), (bx, by, cell, cell), border_radius=2)
            pygame.draw.rect(dst, color, (bx, by, cell, cell), 1, border_radius=2)


def draw_price_pill(dst, center_x, bottom_y, price, can=True, label=None, width=None):
    """统一的底部价格标签条（供商店货架使用）。"""
    txt = label if label is not None else ("◆ %d" % int(price))
    pw = int(width or max(112, len(txt) * 14 + 34))
    ph = 32
    r = pygame.Rect(int(center_x - pw // 2), int(bottom_y - ph), pw, ph)
    fill = (28, 22, 12) if can else (15, 16, 18)
    line = GOLD if can else (72, 76, 84)
    pygame.draw.rect(dst, fill, r, border_radius=10)
    pygame.draw.rect(dst, line, r, 2 if can else 1, border_radius=10)
    blit_text(dst, txt, r.center, 17, GOLD if can else (196,162,167), bold=True, mono=True, anchor="center")
    return r


# ==================================================================== 1. 竖版统一卡牌
def draw_unified_card(dst, rect, card_key, *, upgraded=False, work_discount=0,
                      selected=False, hover=False, dimmed=False,
                      badge_text=None, price=None, can_buy=True,
                      show_desc=True):
    """全局统一竖版实体卡牌外观（标准约 5:7 竖向卡片，预留中央贴图画框）。"""
    r = pygame.Rect(rect)
    d = CARD_DEFS.get(card_key) or {}
    up_d = CARD_UPGRADES.get(card_key, {}) if upgraded else {}
    arch = card_archetype_info(card_key)
    col = tuple(d.get("color", CYAN)[:3])
    c = dim(col, 0.48) if dimmed else col
    rarity = int(d.get("rarity", 0) or 0)
    base_work = int(up_d.get("work", d.get("work", 0)) or 0)
    work = max(0, base_work - int(work_discount or 0))
    uses = int(up_d.get("uses", d.get("uses", 2)) or 2)
    shape = d.get("shape", (1, 1))
    name = (d.get("cn") or str(card_key)) + ("++" if upgraded else "")
    en = str(d.get("en") or card_key)
    desc = str(up_d.get("desc") if up_d.get("desc") else (d.get("desc") or ""))

    scale = max(0.62, min(1.92 if r.h >= 600 else 1.35, r.w / 220.0))
    radius = max(10, int(round(16 * scale)))

    # 外柔光与阴影
    shadow = r.move(0, max(4, int(round(7 * scale))))
    pygame.draw.rect(dst, (3, 6, 12), shadow, border_radius=radius)
    if selected or hover:
        glow(dst, r.centerx, r.centery, int(max(r.w, r.h) * 0.56),
             GOLD if upgraded else c, 0.24 if selected else 0.14)

    # 卡底与多层边框
    bg = mix((10, 15, 24), c, 0.16 if (selected or hover) else 0.08)
    border = GOLD if upgraded else (WHITE if selected else (c if hover else dim(c, 0.72)))
    pygame.draw.rect(dst, bg, r, border_radius=radius)
    pygame.draw.rect(dst, border, r, 3 if (selected or hover) else 2, border_radius=radius)

    # 顶部稀有度色带
    bar_h = max(5, int(round(7 * scale)))
    pygame.draw.rect(dst, GOLD if upgraded else c,
                     (r.x + 10, r.y + 2, r.w - 20, bar_h), border_radius=3)

    # 左上角 WORK 费用菱形/方章
    cost_sz = max(24, int(round(32 * scale)))
    cost_r = pygame.Rect(r.x + int(10 * scale), r.y + int(14 * scale), cost_sz, cost_sz)
    pygame.draw.rect(dst, (12, 22, 34), cost_r, border_radius=max(5, int(8 * scale)))
    pygame.draw.rect(dst, c, cost_r, 2, border_radius=max(5, int(8 * scale)))
    blit_text(dst, "W%d" % work, cost_r.center, max(10, int(round(13 * scale))),
              WHITE if not dimmed else DIM, bold=True, mono=True, anchor="center")

    # 右上角占格缩略
    _draw_shape_mini(dst, shape, r.right - int(11 * scale), r.y + int(16 * scale),
                     c, cell=max(6, int(round(9 * scale))), gap=max(1, int(round(2 * scale))))

    # 中央卡图画框（将来替换正式卡牌立绘贴图的标准区域）
    art_margin_x = max(10, int(round(14 * scale)))
    art_top = r.y + int(round(52 * scale))
    # Reserve a fourth line for longer effects on the small battle hand.
    art_ratio = 0.35 if r.h <= 250 else 0.37
    art_h = int(round(r.h * (art_ratio if show_desc else 0.45)))
    art_r = pygame.Rect(r.x + art_margin_x, art_top, r.w - art_margin_x * 2, art_h)
    art_bg = mix((7, 11, 18), c, 0.13)
    pygame.draw.rect(dst, art_bg, art_r, border_radius=max(6, int(round(10 * scale))))
    pygame.draw.rect(dst, dim(c, 0.42), art_r, 1, border_radius=max(6, int(round(10 * scale))))
    # 细微内角刻度
    cl = max(6, int(round(10 * scale)))
    for sx, sy in ((art_r.x + 3, art_r.y + 3), (art_r.right - 3 - cl, art_r.y + 3),
                   (art_r.x + 3, art_r.bottom - 3 - cl), (art_r.right - 3 - cl, art_r.bottom - 3 - cl)):
        pygame.draw.rect(dst, dim(c, 0.55), (sx, sy, cl, 2))
    em_sz = max(32, min(int(art_r.h * 0.78), int(art_r.w * 0.62)))
    from memory_run.ui.showcase import illustration
    art = illustration(card_key, art_r.size, dimmed)
    if art is None:
        card_art.draw_emblem(dst, card_key, art_r.centerx, art_r.centery, em_sz, c)
    else:
        dst.blit(art, art_r)

    # 卡名与英文副标
    name_y = art_r.bottom + max(12, int(round(18 * scale)))
    name_sz = max(14, int(round((21 if len(name) <= 5 else 18) * scale)))
    blit_text(dst, name, (r.centerx, name_y), name_sz,
              (GOLD if upgraded else WHITE) if not dimmed else DIM,
              bold=True, anchor="center")

    sub_y = name_y + max(14, int(round(20 * scale)))
    rarity_txt = RARITY_CN[max(0, min(len(RARITY_CN) - 1, rarity))]
    arch_cn = str(arch.get("cn") or "")
    sub_txt = "%s · %s · ×%d" % (arch_cn or en, rarity_txt, uses)
    blit_text(dst, sub_txt, (r.centerx, sub_y), max(9, int(round(11 * scale))),
              dim(c, 0.92), anchor="center")

    # 描述文案
    if show_desc:
        div_y = sub_y + max(10, int(round(13 * scale)))
        pygame.draw.line(dst, dim(c, 0.30), (r.x + art_margin_x, div_y),
                         (r.right - art_margin_x, div_y), 1)
        desc_sz = max(10, int(round(13 * scale)))
        _description(dst, r, desc, desc_sz, r.w - art_margin_x * 2,
                     div_y + max(10, round(14 * scale)),
                     r.bottom - (36 + round(10 * scale) if price is not None else 10),
                     (206, 222, 236) if not dimmed else DIM)

    # 底部价格或选中序号徽标
    if price is not None:
        draw_price_pill(dst, r.centerx, r.bottom - max(8, int(round(10 * scale))),
                        price, can=can_buy, width=min(r.w - 24, int(round(132 * scale))))
    if badge_text:
        br = pygame.Rect(r.right - int(round(44 * scale)), art_r.y + int(round(5 * scale)),
                         int(round(34 * scale)), int(round(26 * scale)))
        pygame.draw.rect(dst, GOLD, br, border_radius=8)
        blit_text(dst, str(badge_text), br.center, max(12, int(round(15 * scale))),
                  (24, 18, 10), bold=True, mono=True, anchor="center")
    return r


# ==================================================================== 2. 芯片统一插件
def draw_unified_plugin(dst, rect, plugin_id, name, desc="", *, rarity=0,
                        archetype=None,
                        selected=False, hover=False, dimmed=False,
                        price=None, can_buy=True, replace_hint=False,
                        badge_text=None):
    """全局统一插件外观：八角切角集成电路芯片模块（带金属引脚 + 芯片铭牌 + 流派联动标）。"""
    from memory_run.content.card_defs import CARD_ARCHETYPES
    r = pygame.Rect(rect)
    rar = max(0, min(2, int(rarity or 0)))
    arch = CARD_ARCHETYPES.get(archetype) if archetype else None
    col = tuple(arch["color"][:3]) if arch else PLUGIN_RARITY_COL[rar]
    c = dim(col, 0.48) if dimmed else col
    scale = max(0.62, min(1.35, r.w / 220.0))

    # 芯片外框（上方正方形八角晶圆区 + 下方底座铭牌，整体保持紧凑协调）
    cut = max(10, int(round(18 * scale)))
    pts = _chamfer_points(r, cut)
    if selected or hover:
        glow(dst, r.centerx, r.centery, int(max(r.w, r.h) * 0.56), c,
             0.24 if selected else 0.14)

    bg = mix((9, 15, 22), c, 0.16 if (selected or hover) else 0.08)
    border = WHITE if selected else (c if hover else dim(c, 0.78))
    pygame.draw.polygon(dst, bg, pts)
    pygame.draw.polygon(dst, border, pts, 3 if (selected or hover) else 2)

    # 顶部类型标签
    blit_text(dst, "PLUGIN // P%d" % (rar + 1), (r.centerx, r.y + int(round(18 * scale))),
              max(9, int(round(11 * scale))), dim(c, 0.92), bold=True, mono=True, anchor="center")

    # 中央硬件芯片实体（带四面金手指引脚，预留未来芯片贴图位）
    chip_sz = max(52, min(int(r.w * 0.44), int(r.h * 0.30)))
    cx = r.centerx
    cy = r.y + int(round(32 * scale)) + chip_sz // 2 + int(round(10 * scale))
    chip_r = pygame.Rect(cx - chip_sz // 2, cy - chip_sz // 2, chip_sz, chip_sz)
    pin_len = max(7, int(round(12 * scale)))
    pin_w = max(2, int(round(3 * scale)))
    for i in range(4):
        off = chip_sz * (0.20 + i * 0.20)
        # 左右引脚
        pygame.draw.line(dst, dim(c, 0.85), (chip_r.x - pin_len, chip_r.y + off),
                         (chip_r.x, chip_r.y + off), pin_w)
        pygame.draw.line(dst, dim(c, 0.85), (chip_r.right, chip_r.y + off),
                         (chip_r.right + pin_len, chip_r.y + off), pin_w)
        # 上下引脚
        pygame.draw.line(dst, dim(c, 0.85), (chip_r.x + off, chip_r.y - pin_len),
                         (chip_r.x + off, chip_r.y), pin_w)
        pygame.draw.line(dst, dim(c, 0.85), (chip_r.x + off, chip_r.bottom),
                         (chip_r.x + off, chip_r.bottom + pin_len), pin_w)

    chip_pts = _chamfer_points(chip_r, max(6, int(chip_sz * 0.18)))
    pygame.draw.polygon(dst, mix((8, 12, 18), c, 0.22), chip_pts)
    pygame.draw.polygon(dst, c, chip_pts, 2)
    # 芯片内部六边形核心
    core_rad = chip_sz * 0.28
    hex_pts = [
        (cx + math.cos(math.radians(30 + i * 60)) * core_rad,
         cy + math.sin(math.radians(30 + i * 60)) * core_rad)
        for i in range(6)
    ]
    pygame.draw.polygon(dst, dim(c, 0.32), hex_pts)
    pygame.draw.polygon(dst, mix(c, WHITE, 0.35), hex_pts, 2)
    from .showcase import chip
    if not chip(dst,plugin_id,cx,cy,chip_sz*.97,dimmed):
        blit_text(dst, "P%d" % (rar + 1), (cx, cy), max(12, int(round(16 * scale))),
                  WHITE if not dimmed else DIM, bold=True, mono=True, anchor="center")

    # 芯片名称与说明
    name_y = chip_r.bottom + pin_len + max(14, int(round(18 * scale)))
    nm = str(name or plugin_id)
    blit_text(dst, nm, (r.centerx, name_y),
              max(14, int(round((20 if len(nm) <= 6 else 17) * scale))),
              WHITE if not dimmed else DIM, bold=True, anchor="center")
    sub_y = name_y + max(14, int(round(19 * scale)))
    rarity_txt = RARITY_CN[max(0, min(len(RARITY_CN) - 1, rar))]
    sub_lbl = ("联动·%s · %s" % (arch["cn"], rarity_txt)) if arch else ("%s芯片" % rarity_txt)
    blit_text(dst, sub_lbl, (r.centerx, sub_y),
              max(10, int(round(12 * scale))), dim(c, 0.90), anchor="center")

    desc_sz = max(10, int(round(13 * scale)))
    top = sub_y + max(16, round(20 * scale))
    _description(dst, r, desc, desc_sz, r.w - round(28 * scale), top,
                 r.bottom - (36 + round(10 * scale) if price is not None else cut),
                 (198, 214, 228) if not dimmed else DIM)

    if price is not None:
        lbl = ("替换 ◆%d" % int(price)) if replace_hint else ("◆ %d" % int(price))
        draw_price_pill(dst, r.centerx, r.bottom - max(8, int(round(10 * scale))),
                        price, can=can_buy, label=lbl,
                        width=min(r.w - 22, int(round(138 * scale))))
    if badge_text:
        br = pygame.Rect(r.right - int(round(44 * scale)), r.y + int(round(12 * scale)),
                         int(round(34 * scale)), int(round(26 * scale)))
        pygame.draw.rect(dst, GOLD, br, border_radius=8)
        blit_text(dst, str(badge_text), br.center, max(12, int(round(15 * scale))),
                  (24, 18, 10), bold=True, mono=True, anchor="center")
    return r


# ==================================================================== 3. 其他商品统一协议胶囊
def _draw_item_icon(dst, icon_kind, cx, cy, rad, col):
    """协议令牌/系统调优道具的专属矢量图标（预留未来贴图位）。"""
    cx, cy, r = float(cx), float(cy), float(rad)
    w = max(2, int(round(r * 0.11)))
    if icon_kind == "rewind":
        pygame.draw.arc(dst, col, pygame.Rect(cx - r * 0.72, cy - r * 0.72, r * 1.44, r * 1.44),
                        math.radians(40), math.radians(330), w + 1)
        ax, ay = cx + r * 0.56, cy - r * 0.46
        pygame.draw.polygon(dst, col, [(ax, ay - r * 0.24), (ax + r * 0.26, ay + r * 0.08),
                                       (ax - r * 0.24, ay + r * 0.08)])
    elif icon_kind == "jump":
        pygame.draw.line(dst, col, (cx - r * 0.65, cy - r * 0.48), (cx + r * 0.08, cy), w + 1)
        pygame.draw.line(dst, col, (cx - r * 0.65, cy + r * 0.48), (cx + r * 0.08, cy), w + 1)
        pygame.draw.line(dst, col, (cx + r * 0.08, cy), (cx + r * 0.72, cy), w + 1)
        for px, py in ((cx - r * 0.65, cy - r * 0.48), (cx - r * 0.65, cy + r * 0.48), (cx + r * 0.72, cy)):
            pygame.draw.circle(dst, WHITE, (int(px), int(py)), max(3, int(r * 0.16)))
    elif icon_kind == "ref_anchor":
        pts = [(cx, cy - r * 0.78), (cx + r * 0.65, cy - r * 0.36),
               (cx + r * 0.52, cy + r * 0.36), (cx, cy + r * 0.80),
               (cx - r * 0.52, cy + r * 0.36), (cx - r * 0.65, cy - r * 0.36)]
        pygame.draw.polygon(dst, dim(col, 0.28), pts)
        pygame.draw.lines(dst, col, True, pts, w + 1)
        pygame.draw.circle(dst, WHITE, (int(cx), int(cy)), max(3, int(r * 0.18)))
    elif icon_kind == "memory":
        cell = max(8, int(r * 0.42))
        gap = max(3, int(r * 0.12))
        span = 3 * cell + 2 * gap
        ox, oy = cx - span / 2, cy - span / 2
        for rr in range(3):
            for cc in range(3):
                bx, by = ox + cc * (cell + gap), oy + rr * (cell + gap)
                hi = (rr == 2 or cc == 2)
                pygame.draw.rect(dst, col if hi else dim(col, 0.35), (bx, by, cell, cell),
                                 0 if hi else 1, border_radius=2)
    elif icon_kind == "max_hp":
        bar = r * 0.26
        pygame.draw.rect(dst, col, (cx - bar, cy - r * 0.68, bar * 2, r * 1.36), border_radius=3)
        pygame.draw.rect(dst, col, (cx - r * 0.68, cy - bar, r * 1.36, bar * 2), border_radius=3)
    elif icon_kind == "work_cap":
        for i in range(3):
            yy = cy + r * 0.48 - i * r * 0.42
            pygame.draw.polygon(dst, col if i == 2 else dim(col, 0.62), [
                (cx - r * 0.56, yy + r * 0.18), (cx, yy - r * 0.22),
                (cx + r * 0.56, yy + r * 0.18), (cx + r * 0.38, yy + r * 0.30),
                (cx, yy - r * 0.02), (cx - r * 0.38, yy + r * 0.30),
            ])
    elif icon_kind == "work_regen":
        pygame.draw.polygon(dst, col, [
            (cx + r * 0.16, cy - r * 0.74), (cx - r * 0.44, cy + r * 0.06),
            (cx + r * 0.04, cy + r * 0.06), (cx - r * 0.16, cy + r * 0.74),
            (cx + r * 0.44, cy - r * 0.06), (cx - r * 0.04, cy - r * 0.06),
        ])
    elif icon_kind == "write_power":
        pygame.draw.circle(dst, col, (int(cx), int(cy)), int(r * 0.60), w)
        for ang in (0, 90, 180, 270):
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            pygame.draw.line(dst, WHITE, (cx + ca * r * 0.32, cy + sa * r * 0.32),
                             (cx + ca * r * 0.82, cy + sa * r * 0.82), w)
    elif icon_kind == "speed":
        for off in (-0.30, 0.08):
            pts = [(cx + (off - 0.26) * r, cy - r * 0.46),
                   (cx + (off + 0.24) * r, cy),
                   (cx + (off - 0.26) * r, cy + r * 0.46)]
            pygame.draw.lines(dst, col, False, pts, w + 1)
    else:
        pts = [(cx, cy - r * 0.72), (cx + r * 0.68, cy),
               (cx, cy + r * 0.72), (cx - r * 0.68, cy)]
        pygame.draw.polygon(dst, col, pts, w)


def draw_unified_item(dst, rect, icon_kind, name, tag_label, desc="", *,
                      color=CYAN, preview="", held_text="",
                      selected=False, hover=False, dimmed=False,
                      price=None, can_buy=True, full_text=None):
    """全局统一其他商品外观（Git 指令 / 系统调优 / REF 免死锚点）：双切角协议数据胶囊。"""
    r = pygame.Rect(rect)
    col = tuple(color[:3])
    c = dim(col, 0.48) if dimmed else col
    scale = max(0.62, min(1.35, r.w / 220.0))

    # 切角胶囊轮廓（左上/右下大斜切，与竖卡和八角芯片一眼区分！）
    cut = max(14, int(round(24 * scale)))
    pts = [
        (r.x + cut, r.y), (r.right, r.y),
        (r.right, r.bottom - cut), (r.right - cut, r.bottom),
        (r.x, r.bottom), (r.x, r.y + cut),
    ]
    if selected or hover:
        glow(dst, r.centerx, r.centery, int(max(r.w, r.h) * 0.56), c,
             0.24 if selected else 0.14)

    bg = mix((10, 14, 22), c, 0.16 if (selected or hover) else 0.08)
    border = WHITE if selected else (c if hover else dim(c, 0.76))
    pygame.draw.polygon(dst, bg, pts)
    pygame.draw.polygon(dst, border, pts, 3 if (selected or hover) else 2)

    # 顶部脉冲能量条与类型字标
    blit_text(dst, str(tag_label), (r.centerx, r.y + int(round(18 * scale))),
              max(9, int(round(11 * scale))), dim(c, 0.94), bold=True, mono=True, anchor="center")

    # 中央六边形图标底座
    hex_r = max(30, min(int(r.w * 0.26), int(r.h * 0.18)))
    cx = r.centerx
    cy = r.y + int(round(36 * scale)) + hex_r + int(round(10 * scale))
    hex_pts = [
        (cx + math.cos(math.radians(-90 + i * 60)) * hex_r,
         cy + math.sin(math.radians(-90 + i * 60)) * hex_r)
        for i in range(6)
    ]
    pygame.draw.polygon(dst, mix((8, 12, 18), c, 0.22), hex_pts)
    pygame.draw.polygon(dst, c, hex_pts, 2)
    from .expedition_art import reward
    if (not reward(dst,icon_kind,cx,cy,hex_r*1.62) and
            not item_art.draw(dst, icon_kind, cx, cy, hex_r * 1.46, dimmed)):
        _draw_item_icon(dst, icon_kind, cx, cy, hex_r * 0.68, c)

    # 道具名 + 实时数值预览 / 持有数
    name_y = int(cy + hex_r + max(16, int(round(20 * scale))))
    nm = str(name)
    blit_text(dst, nm, (r.centerx, name_y),
              max(13, int(round((19 if len(nm) <= 7 else 16) * scale))),
              WHITE if not dimmed else DIM, bold=True, anchor="center")

    sub_txt = preview or held_text
    sub_y = name_y + max(15, int(round(20 * scale)))
    if sub_txt:
        blit_text(dst, str(sub_txt)[:22], (r.centerx, sub_y),
                  max(10, int(round(12 * scale))), c if not dimmed else DIM2,
                  bold=True, mono=True, anchor="center")
        desc_start = sub_y + max(15, int(round(19 * scale)))
    else:
        desc_start = name_y + max(18, int(round(22 * scale)))

    desc_sz = max(10, int(round(12.5 * scale)))
    _description(dst, r, desc, desc_sz, r.w - round(26 * scale), desc_start,
                 r.bottom - (36 + round(10 * scale) if price is not None else cut),
                 (198, 214, 228) if not dimmed else DIM)

    if price is not None:
        lbl = full_text if full_text else ("◆ %d" % int(price))
        draw_price_pill(dst, r.centerx, r.bottom - max(8, int(round(10 * scale))),
                        price, can=(can_buy and not full_text), label=lbl,
                        width=min(r.w - 22, int(round(138 * scale))))
    return r

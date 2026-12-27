# -*- coding: utf-8 -*-
"""事件节点：选法（类型级标签）→ 确认前精确预览 → 确认后人物交互。

只读 RuntimeSession / RunState，返回可点击区域 ``ui``；不推进状态。
"""
import math
import re

import pygame

from memory_run.const import W, H, WHITE, blit_text, glow, text_w
from memory_run.run import event_effects
from memory_run.ui.reward_gallery import wrap

# ---------------------------------------------------------------- 调色
BG = (7, 11, 17)
PANEL = (12, 19, 28)
PANEL_EDGE = (36, 52, 71)
TEXT = (237, 244, 252)
TEXT_MID = (185, 204, 224)
DIM = (127, 150, 177)
FAINT = (103, 122, 145)
ACCENT = (110, 168, 232)
ACCENT_LIGHT = (165, 209, 255)
COST = (255, 156, 144)
GAIN = (124, 238, 186)
CAPACITY = (155, 216, 255)
GOLD = (255, 218, 130)
LAVENDER = (196, 214, 255)
PURPLE = (198, 174, 255)

# 类型级代价 / 收益（不展示数字）
ROUGH_LABELS = {
    "hp": "生命",
    "max_hp": "生命上限",
    "speed": "移速",
    "shards": "碎片",
    "card": "卡牌",
    "card_random": "卡牌",
    "card_draft": "卡牌",
    "lose_card": "卡牌",
    "remove_card": "卡牌",
    "upgrade_card": "升级",
    "repair_dead": "修复",
    "necro": "坏死格",
    "grant_plugin": "插件",
    "grant_set_piece": "套装组件",
    "uninstall_random_plugin": "插件",
    "lose_plugin": "插件",
    "plugin_capacity": "插件容量",
    "work_cap": "工作内存上限",
    "work_regen_pct": "工作内存恢复",
    "write_power": "写入",
    "write_damage_pct": "写入",
    "memory_cells": "内存格",
    "backpack_capacity": "存储扩容",
    "card_work_discount": "卡牌减费",
    "rewind": "回溯",
    "jump": "跳跃",
}


def rough_label(effect):
    """效果类型 → 粗略中文标签；不带数量 / 点数值。"""
    if not isinstance(effect, dict):
        return ""
    return ROUGH_LABELS.get(effect.get("type"), "")


def rough_labels(effects):
    """同一选项内的类型去重并保留顺序；例如两张随机牌仍只显示“卡牌”。"""
    out = []
    for eff in effects or []:
        label = rough_label(eff)
        if label and label not in out:
            out.append(label)
    return out


def _tint(color, k):
    return tuple(max(0, min(255, int(v * k))) for v in color)


def _mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _label_color(label, cost=False):
    if label == "无":
        return (132, 151, 174)
    if cost:
        if label == "移速":
            return (255, 190, 120)
        if label == "碎片":
            return GOLD
        if label == "坏死格":
            return (255, 128, 138)
        return COST
    if label in ("插件", "修复", "生命"):
        return GAIN
    if label == "生命上限":
        return (142, 244, 196)
    if label in ("插件容量", "存储扩容", "内存格"):
        return CAPACITY
    if label == "碎片":
        return GOLD
    if label in ("卡牌", "升级"):
        return LAVENDER
    if label in ("移速", "工作内存上限", "工作内存恢复", "写入", "卡牌减费"):
        return (136, 208, 255)
    if label in ("回溯", "跳跃"):
        return PURPLE
    if label in ("插件", "套装组件"):
        return GAIN
    if label == "坏死格":
        return COST
    return GAIN


# ---------------------------------------------------------------- 基础绘制
def _text(screen, value, x, y, size, color=WHITE, bold=False, mono=False,
          anchor="topleft"):
    return blit_text(screen, value, (x, y), size, color, bold=bold, mono=mono,
                     anchor=anchor)


def _panel(screen, rect, fill, border=None, radius=26, width=2):
    r = pygame.Rect(rect)
    pygame.draw.rect(screen, fill, r, border_radius=radius)
    if border is not None:
        pygame.draw.rect(screen, border, r, width, border_radius=radius)
    return r


def _dashed_v(screen, color, x, y0, y1, dash=10, gap=10, width=2):
    y = y0
    while y < y1:
        pygame.draw.line(screen, color, (x, y), (x, min(y + dash, y1)), width)
        y += dash + gap


def _dashed_h(screen, color, x0, x1, y, dash=10, gap=10, width=2):
    x = x0
    while x < x1:
        pygame.draw.line(screen, color, (x, y), (min(x + dash, x1), y), width)
        x += dash + gap


def _diamond(screen, color, cx, cy, r):
    pygame.draw.polygon(screen, color, [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)])


def _diamond_outline(screen, color, cx, cy, r, width=2):
    pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    pygame.draw.polygon(screen, color, pts, width)


def _fit_size(value, size, max_w, bold=True, min_size=18, mono=False):
    while size > min_size and text_w(value, size, bold=bold, mono=mono) > max_w:
        size -= 1
    return size


def _pill(screen, x, y, label, size, fg, border, fill, h=36, pad=14,
          bold=True, radius=None, mono=False, dot=None):
    tw = text_w(label, size, bold=bold, mono=mono)
    dot_w = (8 + 8) if dot else 0
    w = int(tw + pad * 2 + dot_w)
    r = pygame.Rect(int(x), int(y), w, int(h))
    pygame.draw.rect(screen, fill, r, border_radius=radius if radius is not None else h // 2)
    pygame.draw.rect(screen, border, r, 2, border_radius=radius if radius is not None else h // 2)
    tx = r.x + pad
    if dot:
        pygame.draw.circle(screen, dot, (tx + 4, r.centery), 4)
        tx += 16
    _text(screen, label, tx, r.centery, size, fg, bold=bold, mono=mono, anchor="midleft")
    return r


# ---------------------------------------------------------------- 顶栏 / 状态
def _background(screen, accent):
    screen.fill(BG)
    for x in range(0, W + 1, 96):
        pygame.draw.line(screen, (11, 18, 27), (x, 0), (x, H), 1)
    for y in range(0, H + 1, 96):
        pygame.draw.line(screen, (11, 18, 27), (0, y), (W, y), 1)
    glow(screen, 2050, 25, 950, accent, 0.075)
    glow(screen, 260, H - 40, 760, (92, 228, 255), 0.03)


def _status_pill(screen, x, y, label, value, color, width=None):
    """动态计算宽度，返回 rect。"""
    lw = text_w(label, 18, bold=True)
    vw = text_w(value, 27, bold=True)
    w = width or int(20 + 9 + 12 + lw + 12 + vw + 22)
    r = pygame.Rect(int(x), int(y), w, 64)
    _panel(screen, r, (12, 19, 29), (34, 49, 66), radius=15, width=1)
    pygame.draw.circle(screen, color, (r.x + 25, r.centery), 5)
    _text(screen, label, r.x + 44, r.centery, 18, (129, 151, 176), bold=True, anchor="midleft")
    _text(screen, value, r.x + 44 + lw + 12, r.centery, 27, (237, 244, 252), bold=True,
          anchor="midleft")
    return r


def _draw_header(screen, session, run, accent, stage_label):
    _background(screen, accent)
    # 顶部节拍条
    bx, by = 96, 54
    for i, bw in enumerate((42, 20, 20, 20)):
        c = accent if i == 0 else (38, 56, 76)
        pygame.draw.rect(screen, c, (bx, by, bw, 8), border_radius=4)
        bx += bw + 8
    kicker_x = 242
    _text(screen, "EVENT NODE  //  偶遇事件", kicker_x, by - 2, 23, accent, bold=True)
    kw = text_w("EVENT NODE  //  偶遇事件", 23, bold=True)
    if stage_label:
        _pill(screen, kicker_x + kw + 18, by - 11, stage_label, 19, (179, 216, 255),
              _mix(accent, BG, 0.55), (18, 35, 52), h=36, pad=14, bold=False)
    _text(screen, session.title, 96, 92, 58, TEXT, bold=True)

    if run is not None:
        labels = [
            ("HP", "%.0f/%.0f" % (float(run.hp), float(run.max_hp)), (124, 238, 186)),
            ("碎片", "%d" % int(getattr(run, "shards", 0)), (255, 218, 130)),
            ("移速", "%.0f" % float(getattr(run, "speed", 0)), (92, 228, 255)),
        ]
        widths = []
        for label, value, _c in labels:
            widths.append(int(20 + 9 + 12 + text_w(label, 18, bold=True) + 12 +
                              text_w(value, 27, bold=True) + 22))
        x = W - 96 - sum(widths) - 12 * (len(widths) - 1)
        for (label, value, c), w in zip(labels, widths):
            _status_pill(screen, x, 84, label, value, c, width=w)
            x += w + 12
    pygame.draw.line(screen, _mix(accent, BG, 0.45), (96, 188), (W - 96, 188), 2)


# ---------------------------------------------------------------- 事件示意图
def _npc_name(session):
    chars = session.content.get("characters") or []
    for name in chars:
        if name and name != "我":
            return str(name)
    return ""


def _is_gate(session):
    return "GATE" in str(session.content.get("id", "")).upper() or "GATE" in session.title.upper()


def _stage_label(session):
    return str((getattr(session, "meta", None) or {}).get("stage_label") or "")


def _draw_schematic(screen, rect, session, accent, resolved=False, t=0.0):
    """通用事件示意图：双节点 / 单节点终端蓝图。GATE 保持双锁门图形。"""
    rect = pygame.Rect(rect)
    w, h = rect.size
    _panel(screen, rect, (9, 18, 28), (41, 66, 93), radius=20, width=2)

    old_clip = screen.get_clip()
    screen.set_clip(rect.inflate(-6, -6))
    for gx in range(rect.x + 10, rect.right, 26):
        pygame.draw.line(screen, (16, 36, 51), (gx, rect.y), (gx, rect.bottom), 1)
    for gy in range(rect.y + 10, rect.bottom, 26):
        pygame.draw.line(screen, (16, 36, 51), (rect.x, gy), (rect.right, gy), 1)

    cx = rect.centerx
    cy = rect.y + int(h * 0.50)
    state_color = (124, 238, 186) if resolved else accent
    glow(screen, cx, cy, int(w * 0.44), accent, 0.11)

    # 外框与角标
    fx, fy = rect.x + int(w * 0.147), rect.y + int(h * 0.132)
    fw, fh = int(w * 0.706), int(h * 0.735)
    frame = pygame.Rect(fx, fy, fw, fh)
    _panel(screen, frame, (9, 19, 31), (50, 84, 118), radius=28, width=2)
    inner = frame.inflate(-44, -44)
    _panel(screen, inner, (10, 22, 36), (40, 69, 98), radius=18, width=1)
    corner = (63, 107, 145)
    for px, py, dx, dy in ((fx + 22, fy + 20, 1, 1), (fx + fw - 22, fy + 20, -1, 1),
                           (fx + 22, fy + fh - 20, 1, -1),
                           (fx + fw - 22, fy + fh - 20, -1, -1)):
        pygame.draw.line(screen, corner, (px, py), (px + 30 * dx, py), 1)
        pygame.draw.line(screen, corner, (px, py), (px, py + 22 * dy), 1)

    # 竖向中轴
    seam = _mix(state_color, BG, 0.45)
    if _is_gate(session) and resolved:
        _dashed_v(screen, seam, cx, fy, cy - 60, 9, 11, 2)
        _dashed_v(screen, seam, cx, cy + 60, fy + fh, 9, 11, 2)
    else:
        _dashed_v(screen, _mix(accent, BG, 0.62), cx, fy + 26, fy + fh - 26, 8, 13, 1)

    # 横向连接带
    band = pygame.Rect(fx + 56, cy - 11, fw - 112, 22)
    _panel(screen, band, (13, 32, 51), (49, 91, 132), radius=11, width=1)
    _dashed_h(screen, _mix(accent, BG, 0.55), band.x + 18, band.right - 18, cy, 8, 10, 1)

    chars = session.content.get("characters") or ["我"]
    has_npc = bool(_npc_name(session))
    gate = _is_gate(session)
    ring_color = _mix(accent, WHITE, 0.08)
    if has_npc:
        delta = int(w * 0.187)
        centers = [(cx - delta, cy), (cx + delta, cy)]
        radius = int(h * 0.255)
        labels = ["我", _npc_name(session)]
        for i, ((ccx, ccy), label) in enumerate(zip(centers, labels)):
            glow(screen, ccx, ccy, int(radius * 1.55), accent, 0.08)
            pygame.draw.circle(screen, (10, 26, 42), (ccx, ccy), radius)
            pygame.draw.circle(screen, ring_color, (ccx, ccy), radius, 3)
            # 虚线内环
            for a0 in range(0, 360, 30):
                pygame.draw.arc(screen, (76, 145, 204),
                                pygame.Rect(ccx - (radius - 17), ccy - (radius - 17),
                                            (radius - 17) * 2, (radius - 17) * 2),
                                math.radians(a0), math.radians(a0 + 17), 2)
            pygame.draw.circle(screen, (11, 32, 51), (ccx, ccy), radius - 35)
            pygame.draw.circle(screen, (107, 180, 245), (ccx, ccy), radius - 35, 2)
            if gate:
                # 双锁门钥匙孔
                key_y = ccy - 20
                pygame.draw.circle(screen, (9, 20, 31), (ccx, key_y), 13)
                pygame.draw.circle(screen, (139, 202, 255), (ccx, key_y), 13, 3)
                pygame.draw.polygon(screen, (11, 28, 44),
                                    [(ccx - 10, key_y + 9), (ccx + 10, key_y + 9),
                                     (ccx + 17, key_y + 52), (ccx - 17, key_y + 52)])
                pygame.draw.polygon(screen, (139, 202, 255),
                                    [(ccx - 10, key_y + 9), (ccx + 10, key_y + 9),
                                     (ccx + 17, key_y + 52), (ccx - 17, key_y + 52)], 2)
            else:
                _diamond_outline(screen, (123, 191, 250), ccx, ccy, 26, 2)
                _diamond(screen, state_color, ccx, ccy, 8)
                pygame.draw.circle(screen, ring_color, (ccx, ccy), 40, 1)
            lab = "L-LOCK" if gate and i == 0 else "R-LOCK" if gate else label
            lab = lab if len(lab) <= 12 else lab[:11] + "…"
            _text(screen, lab, ccx, ccy + radius - 12, 16, (123, 178, 230), bold=True,
                  mono=(gate or lab.isascii()), anchor="midbottom")
    else:
        # solo 事件：单核心节点
        radius = int(h * 0.255)
        glow(screen, cx, cy, int(radius * 1.6), accent, 0.09)
        pygame.draw.circle(screen, (10, 26, 42), (cx, cy), radius)
        pygame.draw.circle(screen, ring_color, (cx, cy), radius, 3)
        for a0 in range(0, 360, 30):
            pygame.draw.arc(screen, (76, 145, 204),
                            pygame.Rect(cx - (radius - 17), cy - (radius - 17),
                                        (radius - 17) * 2, (radius - 17) * 2),
                            math.radians(a0), math.radians(a0 + 17), 2)
        pygame.draw.circle(screen, (11, 32, 51), (cx, cy), radius - 35)
        pygame.draw.circle(screen, (107, 180, 245), (cx, cy), radius - 35, 2)
        _diamond_outline(screen, (123, 191, 250), cx, cy, 30, 2)
        _diamond(screen, state_color, cx, cy, 9)
        _text(screen, "我", cx, cy + radius - 12, 16, (123, 178, 230), bold=True,
              anchor="midbottom")

    # 中轴节点
    pygame.draw.circle(screen, (12, 31, 49), (cx, cy), 29)
    pygame.draw.circle(screen, _mix(accent, (255, 255, 255), 0.18), (cx, cy), 29, 2)
    pygame.draw.circle(screen, _mix(accent, state_color, 1.0 if resolved else 0.0),
                       (cx, cy), 7)
    _diamond(screen, state_color, cx, fy + int(fh * 0.18), 12)
    _diamond(screen, _mix(accent, BG, 0.2), cx, fy + int(fh * 0.87), 12)
    # 底部小刻度
    for dx in (-42, -24, 24, 42):
        pygame.draw.line(screen, _mix(accent, BG, 0.45), (cx + dx, fy + int(fh * 0.87)),
                         (cx + dx + (10 if dx < 0 else -10), fy + int(fh * 0.87)), 2)
    screen.set_clip(old_clip)

    # 覆盖文字
    cap_x = rect.x + 26
    pygame.draw.line(screen, accent, (cap_x, rect.y + 28), (cap_x + 26, rect.y + 28), 2)
    if gate:
        caption = "GATE-02  //  DUAL-LOCK"
    elif has_npc:
        caption = "EVENT  //  " + _npc_name(session)
    else:
        caption = "EVENT  //  SOLO"
    caption = caption if len(caption) <= 34 else caption[:33] + "…"
    _text(screen, caption, cap_x + 38, rect.y + 18, 18, (155, 199, 247), bold=True,
          mono=gate)
    if resolved and gate:
        sub = "RESOLVED · PATH OPEN"
    elif resolved:
        sub = "RESOLVED · INTERACTION COMPLETE"
    else:
        sub = "SCHEMATIC · NOT TO SCALE"
    _text(screen, sub, rect.right - 26, rect.y + 19, 17, (135, 169, 205), mono=True,
          anchor="topright")
    if resolved and gate:
        state_txt = "已解 / 屏障已解除"
    elif resolved:
        state_txt = "已结算 / 交互完成"
    else:
        state_txt = "待选择 / 等待决策"
    _text(screen, "状态：", rect.x + 26, rect.bottom - 18, 18, (143, 174, 205),
          anchor="bottomleft")
    sxx = rect.x + 26 + text_w("状态：", 18)
    _text(screen, state_txt, sxx, rect.bottom - 18, 18,
          (124, 238, 186) if resolved else (155, 199, 247), bold=True, anchor="bottomleft")
    right_txt = _stage_label(session) or "LOCAL NODE"
    _text(screen, right_txt, rect.right - 26, rect.bottom - 18, 17, (135, 169, 205),
          mono=False, anchor="bottomright")


# ---------------------------------------------------------------- 选项卡片
def _chip_width(label, size, mono=False):
    return int(text_w(label, size, bold=True, mono=mono) + 62)


def _chip_rows(labels, max_w, size=26, h=52, gap_x=11):
    rows, cur, cur_w = [], [], 0
    for label in labels:
        w = _chip_width(label, size)
        if cur and cur_w + gap_x + w > max_w:
            rows.append(cur)
            cur, cur_w = [], 0
        cur.append(label)
        cur_w += (gap_x if len(cur) > 1 else 0) + w
    if cur:
        rows.append(cur)
    return rows


def _draw_chip(screen, x, y, label, color, size=26, h=52, dim=False, mono=False):
    w = _chip_width(label, size, mono=mono)
    r = pygame.Rect(int(x), int(y), w, int(h))
    if dim:
        color = _mix(color, (102, 122, 146), 0.55)
        fill = (14, 22, 32)
        border = _mix(color, (34, 49, 66), 0.45)
        fg = _mix(color, (168, 186, 207), 0.35)
    else:
        fill = _mix(BG, color, 0.14)
        border = _mix(color, (45, 67, 92), 0.55)
        fg = _mix(color, WHITE, 0.26)
    pygame.draw.rect(screen, fill, r, border_radius=14 if h >= 50 else 12)
    pygame.draw.rect(screen, border, r, 2, border_radius=14 if h >= 50 else 12)
    cx, cy = r.x + 23, r.centery
    pygame.draw.polygon(screen, fg, [(cx, cy - 5), (cx + 5, cy), (cx, cy + 5), (cx - 5, cy)])
    _text(screen, label, r.x + 40, cy, size, fg, bold=True, mono=mono, anchor="midleft")
    return w


def _draw_rough_deal(screen, rect, option, top_y, bottom_y, pad_x=30, dim=False):
    cost_labels = rough_labels(option.get("cost")) or ["无"]
    gain_labels = rough_labels(option.get("gain")) or ["无"]
    inner_w = rect.w - pad_x * 2
    arrow_w = 48 if dim else 54
    cost_w = int((inner_w - arrow_w) * 0.33)
    gain_w = inner_w - arrow_w - cost_w
    chip_h = 44 if dim else 52
    chip_size = 23 if dim else 26
    label_size = 20 if dim else 22
    label_gap = 8 if dim else 10
    row_gap = 8
    c_rows = _chip_rows(cost_labels, cost_w, chip_size, chip_h)
    g_rows = _chip_rows(gain_labels, gain_w, chip_size, chip_h)
    cost_h = len(c_rows) * chip_h + max(0, len(c_rows) - 1) * row_gap
    gain_h = len(g_rows) * chip_h + max(0, len(g_rows) - 1) * row_gap
    group_h = label_size + label_gap + max(cost_h, gain_h)
    y = top_y + max(0, (bottom_y - top_y - group_h) // 2)

    def draw_col(x, label, labels, colors, is_cost, col_w, rows, chip_y):
        col = colors
        _diamond(screen, col, x + 5, y + label_size // 2, 5)
        _text(screen, label, x + 18, y, label_size, col, bold=True)
        cy = chip_y
        for row in rows:
            cx = x
            for lab in row:
                w = _draw_chip(screen, cx, cy, lab, _label_color(lab, cost=is_cost),
                               size=chip_size, h=chip_h, dim=dim)
                cx += w + 11
            cy += chip_h + row_gap

    cost_col = _mix(COST, (112, 130, 150), 0.58) if dim else COST
    gain_col = _mix(GAIN, (112, 130, 150), 0.58) if dim else GAIN
    arrow_col = (63, 82, 104) if dim else (65, 90, 116)
    chip_y = y + label_size + label_gap
    draw_col(rect.x + pad_x, "代价", cost_labels, cost_col, True, cost_w, c_rows, chip_y)
    ax = rect.x + pad_x + cost_w + arrow_w // 2
    _text(screen, "→", ax, chip_y + (chip_h * max(len(c_rows), len(g_rows)) +
                                      row_gap * (max(len(c_rows), len(g_rows)) - 1)) // 2,
          30 if not dim else 25, arrow_col, bold=True, mono=True, anchor="center")
    draw_col(rect.x + pad_x + cost_w + arrow_w, "收益", gain_labels, gain_col, False,
             gain_w, g_rows, chip_y)


def _draw_option_card(screen, rect, index, option, accent, unavailable=False,
                      focused=False, dim=False, deal_bottom=None):
    rect = pygame.Rect(rect)
    if dim:
        fill, edge, edge_w = (13, 21, 32), (29, 43, 58), 2
    elif unavailable:
        fill, edge, edge_w = (12, 17, 24), (49, 60, 75), 2
    elif focused:
        fill, edge, edge_w = (19, 36, 53), accent, 3
    else:
        fill, edge, edge_w = (15, 24, 36), (40, 57, 76), 2
    _panel(screen, rect, fill, edge, radius=20, width=edge_w)

    pad_x = 29 if dim else 30
    pad_y = 21 if dim else 27
    idx_size = 47 if dim else 54
    idx_rect = pygame.Rect(rect.x + pad_x, rect.y + pad_y, idx_size, idx_size)
    if unavailable and not dim:
        idx_fill, idx_edge, idx_fg = (12, 18, 26), (51, 63, 79), (120, 138, 160)
    elif focused and not unavailable:
        idx_fill, idx_edge, idx_fg = accent, (159, 208, 255), (7, 17, 28)
    elif dim:
        idx_fill, idx_edge, idx_fg = (10, 19, 30), (42, 61, 82), (122, 147, 176)
    else:
        idx_fill, idx_edge, idx_fg = (12, 23, 36), (54, 80, 108), (139, 188, 242)
    _panel(screen, idx_rect, idx_fill, idx_edge, radius=14 if not dim else 12, width=2)
    _text(screen, "%02d" % (index + 1), idx_rect.centerx, idx_rect.centery,
          21 if dim else 24, idx_fg, bold=True, mono=True, anchor="center")

    title = str(option.get("label", "?"))
    tx = idx_rect.right + (16 if dim else 19)
    arrow_w = 44 if dim else 52
    max_tw = rect.right - pad_x - arrow_w - tx
    t_size = 32 if dim else 35
    if dim:
        t_color = (184, 202, 220)
    elif unavailable:
        t_color = (112, 130, 151)
    else:
        t_color = (255, 255, 255) if focused else (234, 242, 251)
    t_size = _fit_size(title, t_size, max_tw, bold=True, min_size=23)
    _text(screen, title, tx, idx_rect.centery, t_size, t_color, bold=True, anchor="midleft")

    if unavailable and not dim:
        _text(screen, "当前无法支付", rect.right - pad_x, idx_rect.centery, 20,
              _mix(COST, (175, 110, 108), 0.25), bold=True, anchor="midright")
    elif not dim:
        _text(screen, "›", rect.right - pad_x, idx_rect.centery, 38,
              accent if focused else (95, 120, 147), bold=False, anchor="midright")
    else:
        _text(screen, "›", rect.right - pad_x, idx_rect.centery, 34, (74, 98, 122),
              mono=True, anchor="midright")

    divider_y = idx_rect.bottom + (13 if dim else 20)
    line_color = (27, 39, 54) if dim else (35, 51, 70)
    pygame.draw.line(screen, line_color, (rect.x + pad_x, divider_y),
                     (rect.right - pad_x, divider_y), 1)
    _draw_rough_deal(screen, rect, option,
                     divider_y + (10 if dim else 15),
                     deal_bottom if deal_bottom is not None else rect.bottom - (16 if dim else 24),
                     pad_x=pad_x, dim=dim)


# ---------------------------------------------------------------- 预览 / 交互
def _button(screen, rect, label, primary=False, enabled=True):
    r = pygame.Rect(rect)
    if primary and enabled:
        pygame.draw.rect(screen, (133, 199, 255), r, border_radius=14)
        pygame.draw.rect(screen, (176, 222, 255), r, 2, border_radius=14)
        _text(screen, label, r.centerx, r.centery, 25, (7, 17, 28), bold=True, anchor="center")
    elif primary:
        pygame.draw.rect(screen, (27, 44, 62), r, border_radius=14)
        pygame.draw.rect(screen, (55, 82, 108), r, 2, border_radius=14)
        _text(screen, label, r.centerx, r.centery, 25, (117, 140, 166), bold=True, anchor="center")
    else:
        pygame.draw.rect(screen, (16, 28, 41), r, border_radius=14)
        pygame.draw.rect(screen, (56, 84, 111), r, 2, border_radius=14)
        _text(screen, label, r.centerx, r.centery, 25, (169, 193, 218), bold=True, anchor="center")
    return r


def _info_circle(screen, cx, cy, radius=15):
    pygame.draw.circle(screen, (78, 109, 141), (cx, cy), radius, 2)
    _text(screen, "i", cx, cy - 1, 18, (143, 195, 255), bold=True, mono=True, anchor="center")


def _draw_action_bar(screen, rect, hint, color, confirm_text="确认选择 ›", enabled=False):
    rect = pygame.Rect(rect)
    _panel(screen, rect, (10, 17, 26), (34, 51, 71), radius=18, width=1)
    _info_circle(screen, rect.x + 39, rect.centery)
    _text(screen, hint, rect.x + 64, rect.centery, 22, color, anchor="midleft")
    btn_w = max(186, text_w(confirm_text, 25, bold=True) + 54)
    btn = pygame.Rect(rect.right - 16 - btn_w, rect.centery - 28, btn_w, 56)
    _button(screen, btn, confirm_text, primary=enabled, enabled=enabled)
    return btn


def _draw_preview_box(screen, rect, preview, describe, session):
    rect = pygame.Rect(rect)
    _panel(screen, rect, (6, 12, 20), (44, 69, 96), radius=18, width=2)
    pad = 24
    head_y = rect.y + 20
    pygame.draw.circle(screen, ACCENT, (rect.x + pad + 4, head_y + 12), 4)
    _text(screen, "确认前 · 数值预览", rect.x + pad + 16, head_y + 12, 22, (219, 234, 254),
          bold=True, anchor="midleft")
    _text(screen, "数值以当前状态为准", rect.right - pad, head_y + 12, 20, (129, 152, 178),
          anchor="midright")
    line_y = rect.y + 60
    pygame.draw.line(screen, (34, 55, 77), (rect.x + pad, line_y), (rect.right - pad, line_y), 1)

    buttons_y = rect.bottom - 20 - 58
    actions_line = buttons_y - 15
    pygame.draw.line(screen, (34, 55, 77), (rect.x + pad, actions_line),
                     (rect.right - pad, actions_line), 1)

    text_x = rect.x + pad + 148 + 22
    text_w_max = rect.right - pad - text_x
    cost_text = describe(preview.get("cost") or [])
    gain_text = describe(preview.get("gain") or [])
    c_rows = wrap(cost_text, text_w_max, 29)
    g_rows = wrap(gain_text, text_w_max, 29)
    row_h = 42
    divider_gap = 10
    total_h = len(c_rows) * row_h + divider_gap + 1 + divider_gap + len(g_rows) * row_h
    list_top = line_y + 14
    list_bottom = actions_line - 10
    y = list_top + max(0, (list_bottom - list_top - total_h) // 2)

    _diamond(screen, COST, rect.x + pad + 5, y + 18, 5)
    _text(screen, "代价", rect.x + pad + 18, y + 4, 22, COST, bold=True)
    for i, row in enumerate(c_rows):
        _text(screen, row, text_x, y + i * row_h, 29, (240, 247, 255), bold=True)
    y += len(c_rows) * row_h + divider_gap
    pygame.draw.line(screen, (52, 74, 99), (rect.x + pad, y), (rect.right - pad, y), 1)
    y += divider_gap + 1
    _diamond(screen, GAIN, rect.x + pad + 5, y + 18, 5)
    _text(screen, "收益", rect.x + pad + 18, y + 4, 22, GAIN, bold=True)
    for i, row in enumerate(g_rows):
        _text(screen, row, text_x, y + i * row_h, 29, (240, 247, 255), bold=True)

    hint = session.error or "确认后立即结算，不可撤销。"
    hint_color = (255, 190, 96) if session.error else (145, 165, 189)
    _info_circle(screen, rect.x + pad + 14, buttons_y + 29, 14)
    _text(screen, hint, rect.x + pad + 38, buttons_y + 29, 21, hint_color, anchor="midleft")
    primary_w = 212
    back_w = 172
    confirm_rect = pygame.Rect(rect.right - pad - primary_w, buttons_y, primary_w, 58)
    back_rect = pygame.Rect(confirm_rect.x - 12 - back_w, buttons_y, back_w, 58)
    _button(screen, back_rect, "返回重选", primary=False)
    _button(screen, confirm_rect, "确认选择 ›", primary=True, enabled=True)
    return {"confirm": confirm_rect, "back": back_rect}


# ---------------------------------------------------------------- 交互反馈态
def _split_feedback(feedback, characters):
    """把 NPC 的最后一句长台词从旁白中拆出来；solo 事件整段作为反馈。"""
    text = str(feedback or "").strip()
    npc = next((str(c) for c in characters or [] if c and c != "我"), "")
    if not npc or not text:
        return npc, text, ""
    quotes = re.findall(r"「([^」]*)」", text)
    lyric = next((q for q in reversed(quotes) if len(q) >= 5), "")
    if not lyric:
        return npc, text, ""
    narration = text.replace("「%s」" % lyric, "").strip()
    narration = re.sub(r"[：:，,。；;！!\s]+$", "", narration)
    return npc, lyric, narration


def _speaker_parts(npc):
    parts = str(npc).split(maxsplit=1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return str(npc), "回应"


def _draw_emblem(screen, cx, cy, size=160, accent=ACCENT, resolved=True):
    r = size // 2
    glow(screen, cx, cy, int(r * 1.35), accent, 0.11)
    pygame.draw.circle(screen, (9, 22, 36), (cx, cy), r)
    pygame.draw.circle(screen, _mix(accent, (49, 86, 118), 0.45), (cx, cy), r, 2)
    pygame.draw.circle(screen, (66, 123, 165), (cx, cy), r - 8, 1)
    for a0 in range(0, 360, 30):
        pygame.draw.arc(screen, (76, 145, 204),
                        pygame.Rect(cx - (r - 15), cy - (r - 15), (r - 15) * 2, (r - 15) * 2),
                        math.radians(a0), math.radians(a0 + 17), 2)
    rr = int(r * 0.36)
    pygame.draw.circle(screen, _mix(accent, WHITE, 0.12), (cx - int(rr * 0.66), cy), rr, 4)
    pygame.draw.circle(screen, (139, 202, 255), (cx + int(rr * 0.66), cy), rr, 4)
    _dashed_v(screen, (124, 238, 186) if resolved else accent, cx, cy - int(r * 0.55),
              cy + int(r * 0.55), 5, 7, 2)
    pygame.draw.circle(screen, (124, 238, 186) if resolved else accent, (cx, cy), 7)
    pygame.draw.circle(screen, _mix(accent, WHITE, 0.1), (cx, cy), 19, 2)
    pygame.draw.line(screen, corner_color := _mix(accent, (92, 140, 182), 0.55),
                     (cx - r + 22, cy - r + 24), (cx - r + 46, cy - r + 24), 2)
    pygame.draw.line(screen, corner_color, (cx - r + 22, cy - r + 24),
                     (cx - r + 22, cy - r + 46), 2)
    pygame.draw.line(screen, corner_color, (cx + r - 22, cy + r - 24),
                     (cx + r - 46, cy + r - 24), 2)
    pygame.draw.line(screen, corner_color, (cx + r - 22, cy + r - 24),
                     (cx + r - 22, cy + r - 46), 2)


def _draw_result_strip(screen, rect, preview, describe):
    rect = pygame.Rect(rect)
    _panel(screen, rect, (6, 13, 22), (40, 65, 91), radius=16, width=1)
    x, y = rect.x + 20, rect.y + 14
    pygame.draw.circle(screen, (124, 238, 186), (x + 4, y + 10), 4)
    _text(screen, "结算结果", x + 16, y, 20, (154, 177, 202), bold=True)
    line_x = x + 16 + text_w("结算结果", 20, bold=True) + 14
    pygame.draw.line(screen, (40, 62, 86), (line_x, y + 10), (rect.right - 20, y + 10), 1)
    cx, cy = x, y + 34
    cost_text = "代价：" + describe(preview.get("cost") or [])
    # 代价一个胶囊，收益按效果拆分；第一枚收益带“收益：”前缀。
    chips = [(cost_text, COST, False)]
    for i, eff in enumerate(preview.get("gain") or []):
        txt = describe([eff])
        if i == 0:
            txt = "收益：" + txt
        kind = eff.get("type") if isinstance(eff, dict) else ""
        col = CAPACITY if kind == "plugin_capacity" else GAIN
        if kind in ("shards", "rewind"):
            col = GOLD
        chips.append((txt, col, True))
    for text, color, is_gain in chips:
        cw = _chip_width(text, 25)
        if cx + cw > rect.right - 16:
            break
        _draw_chip(screen, cx, cy, text, color, size=25, h=54)
        cx += cw + 12


def _draw_response(screen, rect, session, run, accent, options, describe, localize):
    """确认后的“人物交互 + 结算结果”卡片。返回 None。"""
    rect = pygame.Rect(rect)
    option = options[session.selected] if isinstance(session.selected, int) and \
        0 <= session.selected < len(options) else {}
    preview = session.preview() or {}
    characters = session.content.get("characters") or ["我"]
    npc, speech, narration = _split_feedback(option.get("feedback", ""), characters)
    solo = not npc
    if solo:
        speaker_full, role = "我", "独自处理"
        speech = str(option.get("feedback", "") or "").strip()
        narration = ""
    else:
        speaker_name, role = _speaker_parts(npc)
        speaker_full = npc
        speech = "「%s」" % speech if speech else ""

    _panel(screen, rect, (15, 29, 44), (45, 74, 102), radius=20, width=2)
    pad_x, pad_y = 28, 26

    # 已选做法条
    idx_rect = pygame.Rect(rect.x + pad_x, rect.y + pad_y, 54, 54)
    _panel(screen, idx_rect, (12, 24, 37), (54, 80, 108), radius=14, width=2)
    _text(screen, "%02d" % ((session.selected or 0) + 1), idx_rect.centerx, idx_rect.centery,
          24, (139, 188, 242), bold=True, mono=True, anchor="center")
    info_x = idx_rect.right + 18
    _text(screen, "你的选择", info_x, rect.y + pad_y - 2, 19, (126, 150, 176), bold=False)
    chosen_label = str(preview.get("label") or option.get("label") or "")
    chosen_size = _fit_size(chosen_label, 33, rect.w - pad_x * 2 - 54 - 18 - 140,
                            bold=True, min_size=23)
    _text(screen, chosen_label, info_x, rect.y + pad_y + 25, chosen_size, (240, 246, 254),
          bold=True)
    done_label = "已确认"
    dw = text_w(done_label, 21, bold=True) + 44
    _pill(screen, rect.right - pad_x - dw, rect.y + pad_y + 8, done_label, 21,
          (185, 243, 216), _mix((124, 238, 186), BG, 0.55),
          _mix(BG, (124, 238, 186), 0.08), h=40, pad=15, bold=True,
          dot=(124, 238, 186))
    strip_line = rect.y + pad_y + 70 + 17
    pygame.draw.line(screen, (36, 58, 80), (rect.x + pad_x, strip_line),
                     (rect.right - pad_x, strip_line), 1)

    result_h = 118
    result_rect = pygame.Rect(rect.x + pad_x, rect.bottom - pad_y - result_h,
                              rect.w - pad_x * 2, result_h)
    stage_top = strip_line + 18
    stage_bottom = result_rect.y - 18
    stage_h = max(120, stage_bottom - stage_top)

    # 角色像卡
    port_rect = pygame.Rect(rect.x + pad_x, stage_top, 238, stage_h)
    _panel(screen, port_rect, (10, 22, 36), (45, 77, 107), radius=18, width=2)
    pcx = port_rect.centerx
    content_h = 266
    top = port_rect.centery - content_h // 2
    _draw_emblem(screen, pcx, top + 80, size=160, accent=accent, resolved=True)
    name_size = 27
    while name_size > 18 and text_w(speaker_full, name_size, bold=True) > port_rect.w - 20:
        name_size -= 1
    _text(screen, speaker_full, pcx, top + 160 + 9, name_size, (238, 246, 255), bold=True,
          anchor="midtop")
    sub = "SOLO · INTERNAL" if solo else ("NPC · " + role.upper() if role.isascii() else "NPC · 回应")
    _text(screen, sub, pcx, top + 160 + 9 + 36, 16, (115, 143, 171), mono=True,
          anchor="midtop")
    status_txt = "已结算" if solo else ("屏障已解除" if _is_gate(session) else "交互完成")
    _pill(screen, pcx - (text_w(status_txt, 17, bold=True) + 42) // 2,
          top + 160 + 9 + 36 + 30, status_txt, 17, (185, 243, 216),
          _mix((124, 238, 186), BG, 0.55), _mix(BG, (124, 238, 186), 0.08),
          h=30, pad=14, bold=True, dot=(124, 238, 186))

    # 对话 / 旁白
    speech_x = port_rect.right + 28
    speech_w = rect.right - pad_x - speech_x
    speaker_size, role_size = 29, 21
    tag_text = "RESPONSE" if not solo else "RESULT"
    tag_w = text_w(tag_text, 17, bold=True, mono=True) + 30

    def layout_text(speech_value, narration_value, sp_size, nar_size):
        sp_rows = wrap(speech_value, speech_w - 58, sp_size) if speech_value else ()
        bubble_h = (20 + 22 + len(sp_rows) * int(sp_size * 1.52) + 20) if sp_rows else 0
        nar_rows = wrap(narration_value, speech_w - 48, nar_size) if narration_value else ()
        nar_h = (len(nar_rows) * int(nar_size * 1.64)) if nar_rows else 0
        total = 30 + (15 if sp_rows else 0) + bubble_h + (14 if nar_rows else 0) + nar_h
        return sp_rows, bubble_h, nar_rows, nar_h, total

    max_h = stage_h - 18
    sp_size, nar_size = (36 if solo else 39), 26
    sp_rows, bubble_h, nar_rows, nar_h, total_h = layout_text(speech, narration, sp_size, nar_size)
    while total_h > max_h and sp_size > 22:
        sp_size -= 2
        nar_size = max(20, nar_size - (1 if sp_size % 2 == 0 else 0))
        sp_rows, bubble_h, nar_rows, nar_h, total_h = layout_text(speech, narration, sp_size, nar_size)

    y = stage_top + max(0, (stage_h - total_h) // 2)
    _text(screen, speaker_name if not solo else "我", speech_x, y + 2, speaker_size,
          (196, 229, 255), bold=True)
    name_actual_w = text_w(speaker_name if not solo else "我", speaker_size, bold=True)
    _text(screen, role, speech_x + name_actual_w + 12, y + 7, role_size, (138, 163, 189))
    tag_rect = pygame.Rect(rect.right - pad_x - tag_w, y - 1, tag_w, 28)
    _panel(screen, tag_rect, (12, 26, 41), (50, 82, 109), radius=14, width=1)
    _text(screen, tag_text, tag_rect.centerx, tag_rect.centery, 17, (141, 198, 245),
          bold=True, mono=True, anchor="center")
    y += 30

    if sp_rows:
        y += 15
        bubble = pygame.Rect(speech_x, y, speech_w, bubble_h)
        _panel(screen, bubble, (17, 36, 55), (59, 98, 135), radius=16, width=2)
        pygame.draw.rect(screen, (110, 168, 232), (bubble.x + 2, bubble.y + 6, 4,
                                                   bubble.h - 12), border_radius=2)
        line_h = int(sp_size * 1.52)
        ty = bubble.y + 20
        for row in sp_rows:
            _text(screen, row, bubble.x + 28, ty, sp_size, (244, 249, 255), bold=True)
            ty += line_h
        y = bubble.bottom + 14

    if nar_rows:
        # 玩家徽章
        bx = speech_x
        badge = pygame.Rect(bx, y + 3, 34, 34)
        pygame.draw.circle(screen, (18, 38, 57), badge.center, 17)
        pygame.draw.circle(screen, (75, 121, 165), badge.center, 17, 2)
        _text(screen, "我", badge.centerx, badge.centery, 19, (185, 220, 255), bold=True,
              anchor="center")
        line_h = int(nar_size * 1.64)
        ty = y + 1
        for row in nar_rows:
            _text(screen, row, speech_x + 48, ty, nar_size, (185, 205, 225))
            ty += line_h

    _draw_result_strip(screen, result_rect, preview, describe)


# ---------------------------------------------------------------- 主入口
def draw(screen, session, run, t=0.0, effects_text=None, localize_log=None, mouse=None):
    """绘制事件页（choose / preview / feedback）；返回可点击区域。"""
    accent = ACCENT
    stage_label = _stage_label(session)
    _draw_header(screen, session, run, accent, stage_label)
    left = pygame.Rect(96, 214, 960, 1154)
    right = pygame.Rect(1084, 214, 1380, 1154)
    _panel(screen, left, PANEL, PANEL_EDGE, radius=26, width=2)
    _panel(screen, right, PANEL, PANEL_EDGE, radius=26, width=2)

    resolved = session.phase == "feedback"
    # 左栏叙事
    art = pygame.Rect(left.x + 34, left.y + 32, left.w - 68, 438)
    _draw_schematic(screen, art, session, accent, resolved=resolved, t=t)

    story_x = left.x + 34
    story_w = left.w - 68
    label_y = art.bottom + 23
    _text(screen, "ENCOUNTER LOG", story_x, label_y, 18, (113, 134, 158), bold=False, mono=True)
    lab_w = text_w("ENCOUNTER LOG", 18, mono=True)
    pygame.draw.line(screen, (37, 55, 76), (story_x + lab_w + 14, label_y + 10),
                     (left.right - 34, label_y + 10), 1)

    paragraphs = session.content.get("body") or []
    if isinstance(paragraphs, str):
        paragraphs = [paragraphs]
    foot_h = 42
    foot_top = left.bottom - 28 - foot_h
    foot_line = foot_top - 18
    text_top = label_y + 24
    avail_h = foot_line - 10 - text_top
    # 动态适配长文案
    chosen = None
    for size in range(28, 19, -1):
        line_h = int(size * 1.58)
        gap = max(8, size // 3)
        total = 0
        blocks = []
        for para in paragraphs:
            rows = wrap(str(para), story_w, size)
            blocks.append(rows)
            total += len(rows) * line_h + gap
        total -= gap if blocks else 0
        if total <= avail_h:
            chosen = (size, line_h, gap, blocks)
            break
    if chosen is None:
        size, line_h, gap = 19, int(19 * 1.58), 8
        blocks = [wrap(str(p), story_w, size) for p in paragraphs]
        chosen = (size, line_h, gap, blocks)
    size, line_h, gap, blocks = chosen
    py = text_top
    for rows in blocks:
        color = (231, 241, 252) if any(q in "".join(rows) for q in "「」") else (208, 223, 238)
        for row in rows:
            _text(screen, row, story_x, py, size, color)
            py += line_h
        py += gap

    # 左栏底：角色
    pygame.draw.line(screen, (29, 43, 59), (story_x, foot_line),
                     (left.right - 34, foot_line), 1)
    _text(screen, "交互对象", story_x, foot_top + foot_h // 2, 19, (111, 132, 156),
          anchor="midleft")
    ax = story_x + text_w("交互对象", 19) + 16
    for name in session.content.get("characters") or ["我"]:
        name = str(name)
        tw = text_w(name, 21, bold=True)
        pill = pygame.Rect(ax, foot_top, 7 + 29 + 9 + tw + 15, 42)
        _panel(screen, pill, (13, 22, 34), (42, 61, 83), radius=21, width=1)
        av = pygame.Rect(pill.x + 7, pill.centery - 14, 29, 29)
        pygame.draw.circle(screen, (26, 48, 70), av.center, 14)
        pygame.draw.circle(screen, (66, 107, 149), av.center, 14, 1)
        initial = name[0].upper() if name else "我"
        _text(screen, initial, av.centerx, av.centery - 1, 16, (185, 220, 255), bold=True,
              mono=True, anchor="center")
        _text(screen, name, pill.x + 44, pill.centery, 21, (202, 220, 240), bold=True,
              anchor="midleft")
        ax = pill.right + 11
    right_label = stage_label or "事件节点"
    _text(screen, right_label, left.right - 34, foot_top + foot_h // 2, 18, (98, 119, 143),
          mono=False, anchor="midright")

    # 右栏
    rx = right.x + 34
    rw = right.w - 68
    hint_y = right.y + 31
    if session.phase == "choose":
        kicker, title, chip_label, hint = "DECISION", "你要怎么做？", "三选一", "代价 / 收益只显示类型"
    elif session.phase == "preview":
        kicker, title, chip_label, hint = "PREVIEW / CONFIRM", "确认前 · 预览", "已选 %02d" % ((session.selected or 0) + 1), "点击其他选项可直接切换"
    else:
        kicker, title, chip_label, hint = "RESPONSE / INTERACTION", "选择后 · 交互", "已结算", ((_npc_name(session) + " · 回应") if _npc_name(session) else "选择结果 · 已完成")
    _text(screen, kicker, rx, hint_y, 17, (124, 238, 186) if session.phase != "choose" else accent,
          bold=True, mono=True)
    _text(screen, title, rx, hint_y + 22, 38, TEXT, bold=True)
    title_w = text_w(title, 38, bold=True)
    _pill(screen, rx + title_w + 16, hint_y + 34, chip_label, 20,
          (181, 243, 215) if session.phase != "choose" else (179, 215, 255),
          _mix((124, 238, 186) if session.phase != "choose" else accent, BG, 0.55),
          _mix(BG, (124, 238, 186) if session.phase != "choose" else accent, 0.075),
          h=36, pad=14, bold=True)
    # 右侧提示：眼睛图标 + 文案
    hx = right.right - 34 - text_w(hint, 21)
    hcx, hcy = hx - 22, hint_y + 54
    pygame.draw.circle(screen, (73, 100, 127), (hcx, hcy), 13, 2)
    pygame.draw.circle(screen, accent, (hcx, hcy), 4)
    _text(screen, hint, hx, hcy, 21, (128, 151, 177), anchor="midleft")

    ui = {"options": [], "confirm": None, "back": None, "continue": None}
    cards_top = right.y + 120
    if session.phase == "choose":
        gap = 18
        card_h = (right.bottom - 28 - 18 - 80 - cards_top - gap * 2) // 3
        for i, option in enumerate(session.options):
            rect = pygame.Rect(rx, cards_top + i * (card_h + gap), rw, card_h)
            unavailable = bool(event_effects.check_option(run, option))
            focused = bool(mouse and rect.collidepoint(mouse) and not unavailable)
            _draw_option_card(screen, rect, i, option, accent, unavailable=unavailable,
                              focused=focused)
            ui["options"].append(rect)
        action = pygame.Rect(rx, right.bottom - 28 - 80, rw, 80)
        hint_text = session.error or "先选一个做法；精确数值会在确认前展开，可返回重选。"
        _draw_action_bar(screen, action, hint_text,
                         (255, 190, 96) if session.error else (145, 165, 189),
                         confirm_text="确认选择 ›", enabled=False)
    elif session.phase == "preview":
        dim_h = 200
        gap = 16
        selected_h = right.bottom - 28 - cards_top - 2 * dim_h - 2 * gap
        for i, option in enumerate(session.options):
            if i == (session.selected or 0):
                rect = pygame.Rect(rx, cards_top, rw, selected_h)
                _draw_option_card(screen, rect, i, option, accent, focused=True,
                                  deal_bottom=rect.y + 200)
                # 已选徽章替换右箭头
                dw = text_w("已选", 21, bold=True) + 44
                _pill(screen, rect.right - 30 - dw, rect.y + 34, "已选", 21,
                      (195, 230, 255), _mix(accent, BG, 0.5), _mix(BG, accent, 0.15),
                      h=40, pad=15, bold=True, dot=(124, 238, 186))
                # rough 叠层已在卡片上；数值预览框
                # 计算预览框与卡片内 divider / rough 组对齐
                # 与 _draw_option_card 的选中文卡布局保持同一坐标系
                preview_top = rect.y + 214
                pbox = pygame.Rect(rect.x + 30, preview_top, rect.w - 60,
                                   rect.bottom - 25 - preview_top)
                controls = _draw_preview_box(screen, pbox, session.preview() or {},
                                             effects_text, session)
                ui["confirm"] = controls["confirm"]
                ui["back"] = controls["back"]
            else:
                rect = pygame.Rect(rx, cards_top + selected_h + gap +
                                   (i - 1 if i > (session.selected or 0) else i) * (dim_h + gap),
                                   rw, dim_h)
                _draw_option_card(screen, rect, i, option, accent, dim=True)
            ui["options"].append(rect)
        # 保持 options 顺序与选项下标一致（上面的 rect 追加顺序在 selected 位于中间时会乱）
        ui["options"] = [None] * len(session.options)
        for i in range(len(session.options)):
            if i == (session.selected or 0):
                ui["options"][i] = pygame.Rect(rx, cards_top, rw, selected_h)
            else:
                pos = i if i < (session.selected or 0) else i - 1
                ui["options"][i] = pygame.Rect(rx, cards_top + selected_h + gap +
                                               pos * (dim_h + gap), rw, dim_h)
    else:
        response_h = right.bottom - 28 - 80 - 16 - cards_top
        response_rect = pygame.Rect(rx, cards_top, rw, response_h)
        _draw_response(screen, response_rect, session, run, accent, session.options,
                       effects_text, localize_log)
        cont = pygame.Rect(rx, right.bottom - 28 - 80, rw, 80)
        hint_text = session.error or "节点完成 · 收益已入库；可以继续前往下一节点。"
        cbtn = _draw_action_bar(screen, cont, hint_text,
                                (255, 190, 96) if session.error else (145, 165, 189),
                                confirm_text="继续前进 ›", enabled=True)
        ui["continue"] = cbtn

    if session.error and session.phase != "choose" and session.phase != "feedback":
        # 预览态错误在预览框内显示；此处无需额外绘制。
        pass
    return ui

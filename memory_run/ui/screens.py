# -*- coding: utf-8 -*-
"""标题、奖励、模块、Boss 规则、暂停、帮助与结局界面。"""
import math
from functools import lru_cache
import os

import pygame

from memory_run.const import *
from memory_run.battle.constants import ENEMY_COLORS
from memory_run.content import GIRLS, GIRL_BY_ID, DEFAULT_GIRL_ID
from memory_run.content.level_schema import (
    KEEP_ENEMIES, enemy_group, enemy_name, node_hp,
)
from memory_run.core.cards import CARD_DEFS, RARITY_CN
from memory_run.ui.render import draw_girl, draw_wrap, wrap
from memory_run.ui import theme as T
from memory_run.ui import card_art
from memory_run.ui import layout as L
from memory_run.ui.deckui import draw_option_cards

# ---------------------------------------------------------------- 可选角色
# v0.6-alpha 范围：首批只做 DeepSeek / Claude。
# GPT / Gemini 的数值与形象数据仍保留在 content/avatars.py（A 的目录），
# 这里只在“选择 AI 娘”界面里不提供入口，等 v0.9 再放开。
ROSTER_IDS = ("deepseek", "claude")


def roster():
    """当前版本可选的 AI 娘。"""
    return [g for g in GIRLS if g["id"] in ROSTER_IDS]


def button(screen, rect, label, color=CYAN, sub="", on=True, size=24):
    r = pygame.Rect(*rect)
    s = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
    fill = (13, 21, 32, 224) if on else (10, 13, 18, 180)
    pygame.draw.rect(s, fill, s.get_rect(), border_radius=14)
    pygame.draw.rect(s, (color if on else (48, 58, 70)) + (210 if on else 120,),
                     s.get_rect(), 2 if on else 1, border_radius=14)
    screen.blit(s, r.topleft)
    if on:
        glow(screen, r.centerx, r.centery, r.w * 0.50, color, 0.10)
    top_off = (14 if size >= 28 else 10) if sub else 0
    sub_off = 28 if size >= 28 else 20
    blit_text(screen, label, (r.centerx, r.centery - top_off),
              size, WHITE if on else DIM, bold=True, anchor="center")
    if sub:
        blit_text(screen, sub, (r.centerx, r.centery + sub_off), 13,
                  (174, 198, 218), anchor="center")
    return r


def draw_title_bg(screen, t):
    screen.fill((6, 8, 12))
    # 透视网格
    for i in range(-8, 24):
        x = 96 + i * 96
        pygame.draw.line(screen, (14, 22, 30), (x, 0), (x + 240, H), 1)
    for y in range(0, H + 1, 60):
        pygame.draw.line(screen, (12, 18, 25), (0, y), (W, y), 1)
    # 复用的引用图背景：节点缓慢漂移，边只连接近邻
    _draw_ref_graph_bg(screen, t)
    from .signal_field import overlay
    overlay(screen)
    # 漂浮内存块
    for i in range(24):
        x = (i * 164 + t * (14 + i % 5)) % (W + 96) - 48
        y = 120 + (i * 100) % 840
        s = 5 + (i % 4) * 4
        c = CYAN if i % 3 else PURPLE
        pygame.draw.rect(screen, dim(c, 0.20), (x, y, s * 3, s), 1)
    # 大光晕
    glow(screen, 1512, 432, 552, CYAN, 0.10)
    glow(screen, 360, 504, 456, MAGENTA, 0.06)


def _draw_ref_graph_bg(screen, t, seed=7):
    """DANGLING 式引用图背景：16 个节点、近邻连线、呼吸光。"""
    import random as _random
    rnd = _random.Random(seed)
    nodes = []
    for i in range(16):
        bx = rnd.uniform(84, W - 84)
        by = rnd.uniform(84, H - 84)
        ph = rnd.uniform(0, math.tau)
        c = (CYAN, CYAN, PURPLE, DIM2)[i % 4]
        x = bx + math.sin(t * 0.17 + ph) * 31
        y = by + math.cos(t * 0.13 + ph * 1.3) * 24
        nodes.append((x, y, c, ph))
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            ax, ay, ac, _ = nodes[i]
            bx, by, bc, _ = nodes[j]
            d = math.hypot(ax - bx, ay - by)
            if d < 360:
                k = 1 - d / 360
                pygame.draw.line(screen, mix(BG, mix(ac, bc, 0.5), 0.22 + 0.25 * k),
                                 (ax, ay), (bx, by), 1)
    for x, y, c, ph in nodes:
        p = 0.5 + 0.5 * math.sin(t * 1.5 + ph)
        glow(screen, x, y, 14 + p * 7, c, 0.16)
        pygame.draw.circle(screen, dim(c, 0.8), (int(x), int(y)),
                           2 + int(p * 2))
        pygame.draw.circle(screen, with_alpha(c, 60), (int(x), int(y)),
                           10 + int(p * 6), 1)


def draw_endgraph(screen, t, color, alive=True, seed=3):
    """复用 DANGLING 的结局引用图。"""
    import random as _random
    rnd = _random.Random(seed)
    pts = [(rnd.randint(180, W - 180), rnd.randint(144, H - 144))
           for _ in range(16)]
    for i in range(13):
        a, b = pts[i], pts[(i * 5 + 3) % len(pts)]
        pygame.draw.line(screen, dim(color, 0.17), a, b, 1)
    for i, p in enumerate(pts):
        if i < 4 and not alive:
            continue
        c = color if i % 3 else dim(color, 0.6)
        glow(screen, p[0], p[1], 36, c, 0.13)
        pygame.draw.circle(screen, dim(c, 0.7), (int(p[0]), int(p[1])),
                           4 + i % 3, 1)
        if not alive and i % 4 == 0:
            pygame.draw.line(screen, dim(RED, 0.5),
                             (p[0] - 7, p[1] - 7), (p[0] + 7, p[1] + 7), 1)
            pygame.draw.line(screen, dim(RED, 0.5),
                             (p[0] + 7, p[1] - 7), (p[0] - 7, p[1] + 7), 1)


def draw_title_terminal(screen, t, girl_id=DEFAULT_GIRL_ID):
    draw_title_bg(screen, t)
    girl = GIRL_BY_ID.get(girl_id, GIRLS[0])
    blit_text(screen, "DANGLING // RUN", (L.sx(108), L.sy(103)), L.ss(16), CYAN,
              mono=True)
    blit_text(screen, "内存远征", (L.sx(103), L.sy(134)), L.F_TITLE, WHITE,
              bold=True, shadow=4)
    blit_text(screen, "把卡组塞进 5×5 的内存，留白就是你的工作内存。",
              (L.sx(110), L.sy(262)), L.F_BODY, DIM)
    blit_text(screen, "剪断引用，让整片对象归零；画质是你的血，也是你的伤害。",
              (L.sx(110), L.sy(298)), L.ss(18), DIM2)
    # 当前自机：AI 娘本人
    draw_girl(screen, L.sx(1488), L.sy(432), 3.0 * L.S, girl["color"],
              girl["hair"], 0, t, portrait=True, gid=girl["id"])
    pygame.draw.rect(screen, (6, 8, 12),
                     pygame.Rect(L.sx(1320), L.sy(655), L.sx(336), L.sy(72)),
                     border_radius=L.ss(6))
    blit_text(screen, girl["name"], (L.sx(1488), L.sy(672)), L.ss(34),
              girl["color"], bold=True, anchor="center")
    role = "你的自机 / 向导" if girl["id"] == "deepseek" else "你的自机"
    blit_text(screen, role, (L.sx(1488), L.sy(708)), L.ss(14), DIM,
              mono=True, anchor="center")

    buttons = {}
    buttons["formal"] = button(
        screen, (L.sx(108), L.sy(392), L.sx(420), L.sy(86)),
        "开始林海远征", CYAN, "第一层 · 运行时层 · 从入口开局", size=L.ss(29))
    buttons["custom"] = button(
        screen, (L.sx(108), L.sy(492), L.sx(420), L.sy(56)),
        "自定义关卡", DIM, "选关 · 自由选卡 · 编辑", size=L.ss(20))
    buttons["help"] = button(screen, (L.sx(108), L.sy(562), L.sx(420), L.sy(50)),
                             "操作与规则", DIM, size=L.ss(19))
    buttons["quit"] = button(screen, (L.sx(108), L.sy(626), L.sx(420), L.sy(46)),
                             "退出", DIM, size=L.ss(19))
    # AI 娘选择：自机不是数据结构
    blit_text(screen, "选择 AI 娘", (L.sx(108), L.sy(720)), L.ss(14), DIM,
              mono=True)
    shown = roster()
    for i, g in enumerate(shown):
        r = pygame.Rect(L.sx(108 + i * 456), L.sy(749), L.sx(420), L.sy(182))
        on = g["id"] == girl_id
        pygame.draw.rect(screen, (13, 17, 25), r, border_radius=L.ss(7))
        pygame.draw.rect(screen, g["color"] if on else (38, 48, 60), r,
                         2 if on else 1, border_radius=L.ss(7))
        if on:
            glow(screen, r.centerx, r.centery, L.sx(180), g["color"], 0.18)
        draw_girl(screen, r.x + L.sx(50), r.y + L.sy(94), 0.62 * L.S,
                  g["color"], g["hair"], 0, t + i, portrait=True, gid=g["id"])
        blit_text(screen, g["name"], (r.x + L.sx(98), r.y + L.sy(14)),
                  L.ss(24), g["color"] if on else WHITE, bold=True)
        draw_wrap(screen, g["line"], (r.x + L.sx(98), r.y + L.sy(53)),
                  L.ss(12), WHITE if on else DIM, r.w - L.sx(113), L.ss(17))
        buttons[f"girl_{g['id']}"] = r
        if on:
            blit_text(screen, "SELECTED",
                      (r.right - L.sx(12), r.bottom - L.sy(17)), L.ss(10),
                      g["color"], mono=True, anchor="topright")
    blit_text(screen,
              "pygame-ce  ·  2560×1440  ·  F11 全屏  ·  M 静音  ·  F2 测试  ·  F3 切设备",
              (L.sx(108), L.sy(974)), L.ss(12), DIM2, mono=True)
    blit_text(screen, "设计依据：08_单人肉鸽_内存远征.md",
              (L.sx(108), L.sy(998)), L.ss(12), DIM2, mono=True)
    return buttons


def draw_title(screen, t, girl_id=DEFAULT_GIRL_ID, mouse=None):
    """标题入口：默认 2.5D 场景菜单；REAI_TITLE_STYLE=terminal 回旧终端版。"""
    style = os.environ.get("REAI_TITLE_STYLE", "scene").lower()
    if style == "terminal":
        return draw_title_terminal(screen, t, girl_id)
    from memory_run.ui import title_scene
    if not title_scene.assets_ready():
        return draw_title_terminal(screen, t, girl_id)
    result = title_scene.draw_title_scene(screen, t, girl_id, mouse=mouse)
    if not result:
        return draw_title_terminal(screen, t, girl_id)
    return result


def draw_level_select(screen, levels, selected, t=0.0):
    """选择一张自定义关卡（2K）。"""
    draw_title_bg(screen, t)
    blit_text(screen, "CUSTOM // LEVELS", (L.sx(108), L.sy(84)), L.ss(14), CYAN,
              mono=True)
    blit_text(screen, "选择自定义关卡", (L.sx(103), L.sy(115)), L.ss(67), WHITE,
              bold=True)
    blit_text(screen, "关卡来自 memory_run/content/levels/*.json",
              (L.sx(108), L.sy(197)), L.ss(16), DIM2, mono=True)
    buttons = {}
    # 列表窗口固定 5 行，避免 7+ 关时盖住下方按钮；↑/↓ 循环自动滚动。
    visible = 5
    total = len(levels)
    if total > visible:
        start = max(0, min(selected - visible // 2, total - visible))
    else:
        start = 0
    for row, i in enumerate(range(start, min(start + visible, total))):
        level = levels[i]
        y = L.sy(252) + row * L.sy(110)
        r = pygame.Rect(L.sx(108), y, L.sx(912), L.sy(94))
        on = i == selected
        pygame.draw.rect(screen, (13, 18, 26) if on else (9, 12, 18), r,
                         border_radius=L.ss(7))
        pygame.draw.rect(screen, CYAN if on else (38, 48, 60), r,
                         2 if on else 1, border_radius=L.ss(7))
        if on:
            glow(screen, r.x + L.sx(36), r.centery, L.sx(144), CYAN, 0.12)
        blit_text(screen, level.get("code", "?"), (r.x + L.sx(26), r.y + L.sy(17)),
                  L.ss(24), CYAN if on else WHITE, bold=True, mono=True)
        blit_text(screen, level.get("cn") or level.get("title", ""),
                  (r.x + L.sx(180), r.y + L.sy(14)), L.ss(26),
                  WHITE if on else DIM, bold=True)
        blit_text(screen, level.get("title", ""),
                  (r.x + L.sx(180), r.y + L.sy(53)), L.ss(13), DIM2, mono=True)
        lv_type = str(level.get("type") or "battle").lower()
        waves = 1 + len(level.get("extra_waves") or [])
        if lv_type == "shop":
            tail, tail_col = "SHOP", GOLD
        elif waves > 1:
            tail, tail_col = "%d WAVES" % waves, DIM
        else:
            tail, tail_col = "%d NODES" % len(level.get("nodes", [])), DIM
        blit_text(screen, tail, (r.right - L.sx(24), r.y + L.sy(19)),
                  L.ss(12), tail_col, mono=True, anchor="topright")
        buttons[i] = r
    if total > visible:
        blit_text(screen, "%d / %d" % (selected + 1, total),
                  (L.sx(1020), L.sy(197)), L.ss(15), CYAN,
                  mono=True, anchor="topright")
    if not levels:
        blit_text(screen, "没有关卡。先运行 tools/level_editor.py 创建 JSON。",
                  (L.sx(108), L.sy(276)), L.ss(22), AMBER)
    if levels:
        _draw_level_enemy_preview(screen, levels[min(selected, len(levels) - 1)])
    right = W - L.sx(108)
    back_w = L.sx(216)
    start_w = L.sx(336)
    gap = L.sx(24)
    back_x = right - back_w
    start_x = back_x - gap - start_w
    buttons["start"] = button(screen, (start_x, L.sy(792), start_w, L.sy(70)),
                              "选卡", CYAN, size=L.ss(26))
    buttons["back"] = button(screen, (back_x, L.sy(792), back_w, L.sy(70)),
                             "返回", DIM, size=L.ss(19))
    buttons["editor"] = button(screen, (start_x, L.sy(886),
                                        right - start_x, L.sy(58)),
                               "编辑当前关卡", GREEN,
                               "选敌人 → 放到战场上 → 保存", size=L.ss(22))
    blit_text(screen, "↑/↓ 选择关卡（自动滚动）  ·  也可以从标题进游戏后再点“编辑当前关卡”",
              (start_x, L.sy(732)), L.ss(14), DIM2, mono=True)
    return buttons


def _level_enemy_entries(level):
    """按 KEEP_ENEMIES 顺序汇总当前关卡（含额外波次）的敌人种类和数量。"""
    counts = {}
    for wave in [level] + list(level.get("extra_waves") or []):
        for node in wave.get("nodes") or []:
            kind = node.get("kind")
            if kind in KEEP_ENEMIES:
                counts[kind] = counts.get(kind, 0) + 1
    return [(kind, counts[kind]) for kind in KEEP_ENEMIES if kind in counts]


def _draw_preview_enemy(screen, kind, x, y, size):
    """选关预览：使用战斗中的旧/新敌人形象映射。"""
    from types import SimpleNamespace

    from memory_run.core.model import Node
    from memory_run.ui import enemy_art
    from memory_run.ui.render_core import BattleRenderer

    if enemy_art.draw_preview(screen, kind, x, y, size):
        return
    # 极少数缺失素材时才回落到旧几何占位。
    node = Node(kind, 0, 0, name=kind, r=float(size) / 2.0)
    fake_b = SimpleNamespace(
        gate_lock_count=lambda n: 2,
        player_node=None,
    )
    renderer = BattleRenderer()
    col = ENEMY_COLORS.get(kind, DIM)
    if kind == "SPLITTER":
        renderer.shape_splitter(screen, node, x, y, col, False, fake_b)
    elif kind == "GATE":
        renderer.shape_gate(screen, node, x, y, col, False, fake_b)
    elif kind == "LOH":
        renderer.shape_loh(screen, node, x, y, col, False, fake_b)


def _draw_level_enemy_preview(screen, level):
    """选关页右侧的本关敌人预览；按当前旧/新敌人形象映射绘制。"""
    x, y, w = L.sx(1074), L.sy(252), L.sx(738)
    is_shop = str(level.get("type") or "battle").lower() == "shop"
    entries = [] if is_shop else _level_enemy_entries(level)
    pad = L.sx(18)
    gap = L.sx(8)
    cols = 4
    card_w = (w - 2 * pad - (cols - 1) * gap) // cols
    card_h = 122
    header = 76
    rows = max(1, (len(entries) + cols - 1) // cols)
    h = (header + rows * card_h + (rows - 1) * gap + 16) if entries else 190
    r = pygame.Rect(x, y, w, h)
    panel(screen, r, (8, 12, 18), (40, 56, 70), L.ss(8), alpha=235)
    blit_text(screen, "敌人预览", (r.x + L.sx(24), r.y + L.sy(16)),
              L.ss(22), CYAN, bold=True)
    blit_text(screen, "本关敌人 · ENEMY PREVIEW",
              (r.x + L.sx(24), r.y + L.sy(45)),
              L.ss(10), DIM2, mono=True)
    if is_shop:
        blit_text(screen, "商店关卡 / SHOP", (r.centerx, r.centery + L.sy(20)),
                  L.ss(16), GOLD, anchor="center", mono=True)
        return
    if not entries:
        blit_text(screen, "当前关卡没有可放置的敌人", (r.centerx, r.centery),
                  L.ss(14), DIM2, anchor="center")
        return
    blit_text(screen, "%d 种敌人" % len(entries),
              (r.right - L.sx(24), r.y + L.sy(28)), L.ss(10), DIM2,
              mono=True, anchor="topright")
    top = r.y + 76
    group_color = {"normal": GREEN, "elite": GOLD, "boss": MAGENTA}
    for i, (kind, count) in enumerate(entries[:16]):
        col, row = i % cols, i // cols
        row_count = min(cols, len(entries) - row * cols)
        row_w = row_count * card_w + (row_count - 1) * gap
        left = r.x + (r.w - row_w) // 2
        cr = pygame.Rect(left + col * (card_w + gap),
                         top + row * (card_h + gap), card_w, card_h)
        if cr.bottom > r.bottom - 8:
            break
        grp = enemy_group(kind)
        border = ENEMY_COLORS.get(kind, DIM)
        pygame.draw.rect(screen, (12, 18, 26), cr, border_radius=L.ss(4))
        pygame.draw.rect(screen, dim(border, 0.75), cr, 1,
                         border_radius=L.ss(4))
        _draw_preview_enemy(screen, kind, cr.x + 44, cr.centery, 74)
        tx = cr.x + 88
        blit_text(screen, kind, (tx, cr.y + 18), L.ss(14),
                  ENEMY_COLORS.get(kind, WHITE), mono=True, bold=True)
        group_cn = {"normal": "普通", "elite": "精英",
                    "boss": "小BOSS"}.get(grp, "普通")
        blit_text(screen, "%s · %s" % (enemy_name(kind), group_cn),
                  (tx, cr.y + 46), L.ss(9), DIM)
        blit_text(screen, "HP %s" % node_hp(kind), (tx, cr.y + 67),
                  L.ss(8), DIM2, mono=True)
        if count > 1:
            blit_text(screen, "x%d" % count,
                      (cr.right - 10, cr.y + 10), L.ss(10),
                      group_color.get(grp, CYAN), mono=True, anchor="topright")


def draw_card_select(screen, counts, level, t=0.0):
    """自由选卡：双列布局，当前卡池全部可见（2K）。"""
    screen.fill((6, 8, 12))
    draw_title_bg(screen, t)
    blit_text(screen, "CUSTOM // DECK", (L.sx(84), L.sy(55)), L.ss(14), CYAN,
              mono=True)
    blit_text(screen, "选择手牌", (L.sx(79), L.sy(84)), L.ss(58), WHITE,
              bold=True)
    blit_text(screen,
              f"{level.get('code', '?')}  ·  "
              f"{level.get('cn') or level.get('title', '')}",
              (L.sx(84), L.sy(151)), L.ss(19), DIM, mono=True)
    blit_text(screen, "可以重复，也可以一张都不选。",
              (L.sx(84), L.sy(182)), L.ss(14), DIM2)
    buttons = {}
    keys = list(CARD_DEFS.keys())
    cols = 3 if len(keys) > 16 else 2
    rows = max(1, (len(keys) + cols - 1) // cols)
    x0 = L.sx(64)
    gap = L.sx(24)
    colw = (W - 2 * x0 - gap * (cols - 1)) // cols
    y0 = L.sy(224)
    # 24 张牌（四大构筑体系）按 3 列 8 行排布，保证底部操作区不重叠。
    row_h = 92
    step = 98
    for i, key in enumerate(keys):
        d = CARD_DEFS[key]
        c, r_i = i % cols, i // cols
        r = pygame.Rect(x0 + c * (colw + gap), y0 + r_i * step, colw, row_h)
        pygame.draw.rect(screen, (11, 15, 22), r, border_radius=L.ss(7))
        pygame.draw.rect(screen, dim(d["color"], 0.45), r, 1,
                         border_radius=L.ss(7))
        card_art.draw_emblem(screen, key, r.x + L.sx(38), r.centery,
                             L.sx(44), d["color"])
        blit_text(screen, d["cn"], (r.x + L.sx(74), r.y + L.sy(10)), L.ss(21),
                  d["color"], bold=True)
        blit_text(screen, "%s / W%d ×%d" % (
                      RARITY_CN[d["rarity"]], d["work"],
                      d.get("uses", 2)),
                  (r.x + L.sx(74), r.y + L.sy(44)), L.ss(11),
                  DIM2, mono=True)
        draw_wrap(screen, d.get("desc", ""),
                  (r.x + L.sx(208), r.y + L.sy(12)), L.ss(11), DIM,
                  max(L.sx(140), colw - L.sx(390)), L.ss(15))
        blit_text(screen, str(counts.get(key, 0)),
                  (r.right - L.sx(96), r.centery), L.ss(26), WHITE,
                  bold=True, anchor="center", mono=True)
        bsize = L.sx(34)
        by = r.centery - bsize // 2
        buttons[f"minus_{key}"] = button(
            screen, (r.right - L.sx(156), by, bsize, bsize),
            "-", DIM, size=L.ss(19))
        buttons[f"plus_{key}"] = button(
            screen, (r.right - L.sx(66), by, bsize, bsize),
            "+", CYAN, size=L.ss(19))
    total = sum(counts.values())
    # 卡少时把底栏上移，避免中间大片空白；卡多时固定在最下方
    bottom = min(L.sy(880), y0 + rows * step + L.sy(40))
    blit_text(screen, f"共 {total} 张", (x0, bottom + L.sy(12)), L.ss(22),
              WHITE, mono=True)
    buttons["start"] = button(screen, (W - L.sx(660), bottom, L.sx(336),
                                       L.sy(70)), "开始战斗", GREEN,
                              size=L.ss(26))
    buttons["back"] = button(screen, (W - L.sx(280), bottom, L.sx(216),
                                      L.sy(70)), "返回", DIM, size=L.ss(19))
    return buttons


def draw_help(screen, mouse=None):
    screen.fill((9, 8, 6))
    draw_title_bg(screen, 1.0)
    frame = pygame.Rect(L.sx(58), L.sy(58), W - L.sx(115), H - L.sy(115))
    T.panel_block(screen, frame, (8, 7, 6, 236), T.UI_AMBER_L)
    T.txt_px(screen, "> ARCHIVE // CONTROLS & RULES", (L.sx(94), L.sy(82)),
             L.ss(11), T.UI_AMBER_M)
    blit_text(screen, "操作速查", (L.sx(89), L.sy(103)), L.ss(46), WHITE,
              bold=True)
    T.txt_px(screen, "引用图 · 卡牌 · 工作内存", (L.sx(94), L.sy(178)),
             L.ss(10), T.UI_AMBER_L)
    back = _tbutton(screen, (L.sx(1560), L.sy(110), L.sx(204), L.sy(48)),
                    "返回  ESC", DIM, L.ss(16))
    from memory_run.ui import codex_ui as _cui
    tabs = _cui.draw_archive_tabs(screen, "help", mouse=mouse, cy=L.sy(134))
    T.dotted(screen, (L.sx(94), L.sy(214)), (W - L.sx(94), L.sy(214)),
             T.UI_AMBER_X, 8, 3)

    left = [
        ("移动 / 冲刺", "WASD / 方向键；E 向鼠标方向冲刺"),
        ("卡片", "1–5 选牌；滚轮 / SHIFT / SPACE 切牌"),
        ("目标", "按住卡拖过引用线/对象；CUT 剪断目标入边"),
        ("释放", "ECC / 压缩等自身卡：左键点战场任意处"),
        ("WRITE", "右键，对射程内的目标打一发，不耗卡；超距离无动作"),
        ("手牌", "初始 3 张（扩容/插件最高 5 张）；用 1 抽 1；G 弃牌"),
        ("减速 / 菜单", "按住中键减速；H 随时查看渐进式教学手册"),
        ("整备 / 商店", "整备按 R 旋转、同名互拖免费 ++；商店含「系统调优」强化基础数值"),
    ]
    right = [
        ("refcount", "只数入边中的 STRONG 数量"),
        ("GC", "refcount 归零立刻级联；清子节点会缩小冲击波"),
        ("WEAK", "弱边不计 refcount；CUT 只认 STRONG 边"),
        ("CUT", "消耗 2 工作内存；鼠标划过的那条边被剪断"),
        ("SWEEP", "在鼠标处横扫，一次剪断最多 3 条边"),
        ("ECC", "修复坏死格，画质会回升"),
        ("COMPRESS", "8 秒内伤害 +30%；结束时恢复 3 工作内存"),
        ("LOSSY", "范围伤害，代价是永久毁掉空闲格"),
    ]
    T.txt_px(screen, "> 操作", (L.sx(96), L.sy(235)), L.ss(11), T.UI_AMBER_M)
    y = L.sy(271)
    for k, v in left:
        T.txt(screen, k, (L.sx(96), y), L.ss(13), CYAN, mono=True)
        draw_wrap(screen, v, (L.sx(286), y + 2), L.ss(19), WHITE, L.sx(624),
                  L.ss(25))
        y += L.sy(50)
    T.txt_px(screen, "> 机制", (L.sx(996), L.sy(235)), L.ss(11), T.UI_AMBER_M)
    y = L.sy(271)
    for k, v in right:
        T.txt(screen, k, (L.sx(996), y), L.ss(13), AMBER, mono=True)
        draw_wrap(screen, v, (L.sx(1142), y + 2), L.ss(19), WHITE, L.sx(672),
                  L.ss(25))
        y += L.sy(70)
    T.txt_px(screen, "> 提示", (L.sx(96), L.sy(684)), L.ss(11), T.UI_AMBER_M)
    tips = [
        ("剪线", "CUT 剪断目标的 STRONG 入边，打断它的引用"),
        ("清场", "把 refcount 打到 0，整条引用链一起级联"),
        ("修画质", "ECC 修坏死格；画质回升后才能继续抽牌"),
    ]
    ty = L.sy(720)
    for k, v in tips:
        T.txt(screen, k, (L.sx(96), ty), L.ss(13), T.UI_AMBER_L, mono=True)
        draw_wrap(screen, v, (L.sx(223), ty + 2), L.ss(19), WHITE, L.sx(744),
                  L.ss(25))
        ty += L.sy(50)
    T.dotted(screen, (L.sx(94), L.sy(898)), (W - L.sx(94), L.sy(898)),
             T.UI_AMBER_X, 8, 3)
    blit_text(screen, "> 画质既是血也是伤害：画质越低伤害加成越高，但拿不到完美。",
              (L.sx(96), L.sy(919)), L.ss(16), T.UI_AMBER_M)
    res = {"back": back}
    res.update(tabs)
    return res


def _pause_item(screen, rect, title, sub, accent, primary=False, hover=False):
    """现代极简圆角玻璃暂停条（去简陋方框，左光条 + 阻尼弹簧悬停右移 + 流光扫过）。"""
    from memory_run.ui import ui_feel
    key = ("pause_item", title)
    k = ui_feel.FX.spring(key, hover, speed=18.0)
    r = pygame.Rect(rect).move(int(round(10 * k)), 0)
    hover = hover or k > 0.5
    s = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
    if primary:
        bg = mix((10, 26, 38), accent, 0.28 if hover else 0.16)
        a = 236 if hover else 212
        bd = accent + (230 if hover else 160,)
    else:
        bg = mix((10, 16, 25), accent, 0.18 if hover else 0.05)
        a = 216 if hover else 158
        bd = accent + (190 if hover else 78,)
    pygame.draw.rect(s, bg + (a,), s.get_rect(), border_radius=16)
    pygame.draw.rect(s, bd, s.get_rect(), 2 if (hover or primary) else 1, border_radius=16)
    pygame.draw.rect(s, accent + (235 if (hover or primary) else 150,),
                     (4, 14, 4, r.h - 28), border_radius=2)
    screen.blit(s, r.topleft)
    if sub:
        blit_text(screen, title, (r.x + 28, r.centery - 11), 22 if primary else 20,
                  WHITE if (hover or primary) else (228, 238, 248), bold=True, anchor="midleft")
        blit_text(screen, sub, (r.x + 28, r.centery + 15), 13,
                  dim(accent, 0.92) if hover else (146, 170, 192), anchor="midleft")
    else:
        blit_text(screen, title, (r.x + 28, r.centery), 23 if primary else 20,
                  WHITE if (hover or primary) else (228, 238, 248), bold=True, anchor="midleft")
    if hover or primary:
        blit_text(screen, "→", (r.right - 26, r.centery), 20, accent, bold=True, anchor="midright")
    ui_feel.FX.draw_sheen(screen, r, key, hover, color=accent, radius=16)
    return r


def draw_pause(screen, t, from_state="battle", has_map=False, mouse=None):
    """精简归一化暂停菜单：合并手册/图鉴/速查为「档案与指南」，现代半透明圆角玻璃形态。"""
    from memory_run.platform import audio as _aud
    ov = pygame.Surface((W, H), pygame.SRCALPHA)
    ov.fill((4, 8, 15, 198))
    screen.blit(ov, (0, 0))

    in_battle = (from_state == "battle")
    fh = 646 if in_battle else 558
    fw = 640
    frame = pygame.Rect(W // 2 - fw // 2, H // 2 - fh // 2, fw, fh)
    glow(screen, frame.centerx, frame.centery, 460, CYAN, 0.11)

    # 现代柔和圆角深色磨砂玻璃面板 + 顶缘渐变青光丝
    bg = pygame.Surface((fw, fh), pygame.SRCALPHA)
    pygame.draw.rect(bg, (8, 15, 25, 236), bg.get_rect(), border_radius=28)
    pygame.draw.rect(bg, dim(CYAN, 0.45) + (140,), bg.get_rect(), 1, border_radius=28)
    lw = fw - 120
    for lx in range(lw):
        f = 1.0 - abs((lx / float(max(1, lw - 1))) * 2.0 - 1.0)
        bg.set_at((60 + lx, 1), CYAN + (int(220 * (f ** 1.2)),))
        bg.set_at((60 + lx, 2), CYAN + (int(120 * (f ** 1.2)),))
    screen.blit(bg, frame.topleft)

    x0 = frame.x + 44
    bw = frame.w - 88
    blit_text(screen, "SYSTEM  //  PAUSED", (x0, frame.y + 38), 13, CYAN, bold=True, mono=True)
    blit_text(screen, "暂停", (x0, frame.y + 62), 48, WHITE, bold=True)
    sub_top = "当前画面已冻结，可随时调整设置或查阅档案。" if in_battle else "系统菜单 · 进度安全保护中。"
    blit_text(screen, sub_top, (x0, frame.y + 124), 15, (154, 180, 202))

    # 右上轻量声音开关胶囊（归一化系统设置，不额外占主按钮行）
    muted = _aud.is_muted()
    mute_r = pygame.Rect(frame.right - 166, frame.y + 52, 122, 42)
    mhov = mouse is not None and mute_r.collidepoint(mouse)
    mcol = RED if muted else GREEN
    ms = pygame.Surface((mute_r.w, mute_r.h), pygame.SRCALPHA)
    pygame.draw.rect(ms, mix((10, 18, 28), mcol, 0.24 if mhov else 0.10) + (215,),
                     ms.get_rect(), border_radius=12)
    pygame.draw.rect(ms, mcol + (200 if mhov else 115,), ms.get_rect(), 1, border_radius=12)
    screen.blit(ms, mute_r.topleft)
    blit_text(screen, "已静音" if muted else "声音开", mute_r.center, 15,
              WHITE if mhov else mcol, bold=True, anchor="center")

    pygame.draw.line(screen, (36, 56, 74), (x0, frame.y + 162), (frame.right - 44, frame.y + 162), 1)

    out = {"mute": mute_r}
    y = frame.y + 188
    items = [
        ("resume", "继续游戏", "按 ESC 立刻返回当前画面", CYAN, True, 78),
        ("archive", "档案与指南", "教学手册 · 敌人图鉴 · 操作速查（可页内切换）", GREEN, False, 74),
        ("menu", "保存并返回主菜单" if has_map else "返回主菜单",
         "自动保存当前林海远征进度" if has_map else "回到 EXORIA 主居室", GOLD, False, 74),
    ]
    if in_battle:
        items.append(("abandon", "放弃本局", "立即结束本次远征并结算", RED, False, 70))

    for key, title, sub, col, is_pri, bh in items:
        r = pygame.Rect(x0, y, bw, bh)
        hov = mouse is not None and r.collidepoint(mouse)
        out[key] = _pause_item(screen, r, title, sub, col, primary=is_pri, hover=hov)
        y += bh + 18

    blit_text(screen, "ESC 继续  ·  H 教学手册  ·  M 静音",
              (frame.centerx, frame.bottom - 30), 13, (124, 150, 174),
              mono=True, anchor="center")
    return out


def _tbutton(screen, rect, label, color=DIM, size=17):
    """终端风按钮：直角 + 左侧色标 + 四角刻度。"""
    r = pygame.Rect(*rect)
    screen.fill((10, 10, 8), r)
    pygame.draw.rect(screen, dim(color, 0.9), r, 1)
    pygame.draw.line(screen, color, (r.x, r.y), (r.x + 6, r.y), 2)
    blit_text(screen, label, r.center, size, WHITE, anchor="center")
    return r


def draw_result_header(screen, run, result, mode="card"):
    band = pygame.Rect(0, 0, W, L.sy(221))
    screen.fill((9, 8, 6), band)
    perfect = bool(result and result.get("perfect"))
    col = GOLD if perfect else GREEN
    title = "PERFECT CLEAR" if perfect else "ROOM CLEARED"
    T.txt_px(screen, "> RESULT // %s" % ("PERFECT" if perfect else "CLEAR"),
             (L.sx(55), L.sy(24)), L.ss(11), T.UI_AMBER_M)
    blit_text(screen, title, (L.sx(50), L.sy(46)), L.ss(38), col, bold=True,
              mono=True)
    T.dotted(screen, (L.sx(53), L.sy(103)), (W - L.sx(53), L.sy(103)),
             T.UI_AMBER_X, 8, 3)
    blit_text(screen, f"{run.room['code']}  {run.room['title']}  /  {run.zone_name}",
              (L.sx(55), L.sy(113)), L.ss(16), DIM, mono=True)
    if result:
        x = L.sx(55)
        chips = [
            ("SCORE", "+%d" % result.get("score", 0), WHITE),
            ("QUALITY", "%d%%" % int(result.get("quality", 0)), WHITE),
            ("DAMAGE", "YES" if result.get("damage", 0) else "NO",
             RED if result.get("damage", 0) else GREEN),
            ("DEAD+", str(result.get("new_dead", 0)),
             RED if result.get("new_dead", 0) else DIM),
            ("SHARDS", "+%d" % result.get("shards", 0), GOLD),
        ]
        for name, val, c in chips:
            T.txt_px(screen, name, (x, L.sy(151)), L.ss(10), T.UI_AMBER_L)
            blit_text(screen, val, (x + L.sx(74), L.sy(146)), L.ss(19), c,
                      mono=True, bold=True)
            x += L.sx(202)
        if perfect:
            T.txt_px(screen, "> 无伤 · 画质≥75 · 无新坏死：额外稀有卡 +2 碎片",
                     (L.sx(55), L.sy(187)), L.ss(10), GOLD)
    hint = {"card": "三选一：选一张带进网格；放不下会进仓库。",
            "module": "三选一模块：规则改变，不是数值。",
            "rule": "Boss 规则：三选一，永久生效。"}[mode]
    T.txt_px(screen, hint, (W - L.sx(55), L.sy(187)), L.ss(10), T.UI_AMBER_L,
             anchor="topright")


def draw_reward(screen, run, result, options, mode="card"):
    screen.fill((9, 8, 6))
    draw_title_bg(screen, 0.5)
    draw_result_header(screen, run, result, mode)
    out = {}
    if mode == "card":
        out["skip"] = _tbutton(screen, (L.sx(780), L.sy(950), L.sx(360),
                                        L.sy(55)), "跳过（无碎片）", DIM,
                               L.ss(17))
        rects = draw_option_cards(screen, options, y=L.sy(266), w=L.sx(432),
                                  h=L.sy(463), gap=L.sx(46))
        out["options"] = rects
        for i, (r, key) in enumerate(zip(rects, options)):
            T.corners(screen, r.inflate(L.ss(12), L.ss(12)),
                      CARD_DEFS[key]["color"], L.ss(22), 2)
            T.txt_px(screen, "推荐 %d" % (i + 1),
                     (r.centerx, r.bottom + L.sy(17)), L.ss(10),
                     T.UI_AMBER_L, anchor="midtop")
    elif mode == "module":
        out["options"] = _choice_panels(screen, options, "MODULE", AMBER,
                                        _module_text, run)
    else:
        out["options"] = _choice_panels(screen, options, "BOSS RULE", GOLD,
                                        _rule_text, run)
    out["deck"] = _tbutton(screen, (L.sx(132), L.sy(950), L.sx(360),
                                    L.sy(55)), "整备 / 商店（先调整）", CYAN,
                           L.ss(17))
    T.txt_px(screen, "> 点击选择  ·  选择后自动继续", (W // 2, L.sy(1034)),
             L.ss(10), T.UI_AMBER_L, anchor="midtop")
    return out


def draw_shop(screen, run, items, title="黑市",
              back_label="返回  ESC",
              subtitle="当前商店只卖手牌；修复请回整备。"):
    screen.fill((9, 8, 6))
    draw_title_bg(screen, 0.7)
    frame = pygame.Rect(L.sx(58), L.sy(58), W - L.sx(115), H - L.sy(115))
    T.panel_block(screen, frame, (8, 7, 6, 232), T.UI_AMBER_L)
    T.txt_px(screen, "> BLACK MARKET // TERMINAL", (L.sx(94), L.sy(70)),
             L.ss(11), T.UI_AMBER_M)
    blit_text(screen, title, (L.sx(89), L.sy(98)), L.ss(48), GOLD,
              bold=True)
    blit_text(screen, subtitle, (L.sx(94), L.sy(168)), L.ss(14), DIM)
    # 右上：碎片余额 + 返回
    T.txt_px(screen, "SHARDS", (L.sx(1500), L.sy(94)), L.ss(10),
             T.UI_AMBER_L, anchor="topright")
    blit_text(screen, str(run.shards), (L.sx(1500), L.sy(115)), L.ss(38), GOLD,
              bold=True, mono=True, anchor="topright")
    back = _tbutton(screen, (L.sx(1560), L.sy(101), L.sx(204), L.sy(48)),
                    back_label, DIM, L.ss(16))
    out = []
    for i, item in enumerate(items):
        r = pygame.Rect(L.sx(94) + (i % 3) * L.sx(576),
                        L.sy(223) + (i // 3) * L.sy(348),
                        L.sx(547), L.sy(322))
        if item["kind"] == "card":
            import memory_run.core.cards as _cards
            d = _cards.CARD_DEFS[item["key"]]
            col, name = d["color"], d["cn"]
            sub = "%s / %s / W%d ×%d" % (
                d["en"], RARITY_CN[d["rarity"]], d["work"],
                d.get("uses", 2))
            desc = d["desc"]
            tag = "CARD"
        else:
            from memory_run.content import MODULE_BY_ID
            d = MODULE_BY_ID[item["id"]]
            col, name = d["color"], d["name"]
            sub = "%s / BOOST" % d["en"]
            desc = d["desc"]
            tag = "MODULE"
        can = run.shards >= item["price"]
        pygame.draw.rect(screen, (10, 9, 7), r)
        pygame.draw.rect(screen, dim(col, 0.85 if can else 0.4), r, 1)
        pygame.draw.rect(screen, dim(col, 0.9 if can else 0.45),
                         (r.x + 1, r.y + 1, r.w - 2, L.ss(4)))
        T.corners(screen, r, dim(col, 0.9 if can else 0.4), L.ss(19), 2)
        T.txt_px(screen, "> %s %02d" % (tag, i + 1),
                 (r.x + L.sx(17), r.y + L.sy(14)), L.ss(11), T.UI_AMBER_M)
        price_box = pygame.Rect(r.right - L.sx(103), r.y + L.sy(10),
                                L.sx(86), L.sy(31))
        pygame.draw.rect(screen, (14, 12, 8), price_box)
        pygame.draw.rect(screen, dim(GOLD if can else DIM2, 0.9), price_box, 1)
        blit_text(screen, "◆%d" % item["price"], price_box.center, L.ss(17),
                  GOLD if can else DIM2, mono=True, bold=True, anchor="center")
        T.dotted(screen, (r.x + L.sx(17), r.y + L.sy(48)),
                 (r.right - L.sx(17), r.y + L.sy(48)), T.UI_AMBER_X, 7, 3)
        blit_text(screen, name, (r.x + L.sx(22), r.y + L.sy(60)), L.ss(31),
                  WHITE, bold=True)
        blit_text(screen, sub, (r.x + L.sx(22), r.y + L.sy(101)), L.ss(12),
                  dim(col, 0.9), mono=True)
        draw_wrap(screen, desc, (r.x + L.sx(22), r.y + L.sy(132)), L.ss(16),
                  WHITE, r.w - L.sx(168), L.ss(23))
        # 右侧预览：卡 = 形状网格，模块 = 符印
        px, py = r.right - L.sx(101), r.y + L.sy(180)
        if item["kind"] == "card":
            gw, gh = d["shape"]
            cell = L.ss(26)
            ox = px - gw * cell / 2
            oy = py - gh * cell / 2
            for yy in range(gh):
                for xx in range(gw):
                    cr = pygame.Rect(ox + xx * cell, oy + yy * cell,
                                     cell - 4, cell - 4)
                    pygame.draw.rect(screen, dim(col, 0.25), cr)
                    pygame.draw.rect(screen, col, cr, 1)
        else:
            _draw_module_sigil(screen, item["id"], px, py, col)
        br = pygame.Rect(r.x + L.sx(22), r.bottom - L.sy(70),
                         r.w - L.sx(43), L.sy(48))
        screen.fill((14, 12, 8) if can else (10, 10, 10), br)
        pygame.draw.rect(screen, dim(col, 0.9 if can else 0.35), br, 1)
        pygame.draw.line(screen, col if can else DIM2, (br.x, br.y),
                         (br.x + 7, br.y), 2)
        blit_text(screen, "购买  %d 碎片" % item["price"],
                  (br.centerx, br.centery), L.ss(17),
                  WHITE if can else DIM2, anchor="center")
        out.append(br)
    T.txt_px(screen, "> 点击购买  ·  ESC 返回", (W // 2, L.sy(967)), L.ss(10),
             T.UI_AMBER_L, anchor="midtop")
    return {"items": out, "back": back}


def _module_text(screen, run, mid):
    from memory_run.content import MODULE_BY_ID
    m = MODULE_BY_ID[mid]
    return m["name"], m["en"], m["desc"], m["color"]


def _draw_module_sigil(screen, mid, cx, cy, color):
    """复用/改写 DANGLING 的模块符印：规则不同，图形语言一致。"""
    if mid == "exception":
        pts = [(cx, cy - 41), (cx + 34, cy - 22), (cx + 26, cy + 26),
               (cx, cy + 41), (cx - 26, cy + 26), (cx - 34, cy - 22)]
        pygame.draw.polygon(screen, color, pts, 2)
        blit_text(screen, "TRY", (cx, cy), 14, color, anchor="center",
                  mono=True, bold=True)
    elif mid == "inline":
        for i in range(3):
            pygame.draw.line(screen, dim(color, 0.4 + i * 0.25),
                             (cx - 41 + i * 12, cy + 26),
                             (cx + 26 - i * 12, cy - 26), 2)
    elif mid == "weak_net":
        for i in range(4):
            pygame.draw.line(screen, dim(color, 0.25 + i * 0.2),
                             (cx - 43, cy - 24 + i * 16),
                             (cx + 43, cy + 10 - i * 8), 1)
    elif mid == "steal":
        pygame.draw.circle(screen, color, (cx - 22, cy), 22, 2)
        pygame.draw.circle(screen, color, (cx + 22, cy), 22, 2)
        pygame.draw.line(screen, color, (cx - 5, cy), (cx + 5, cy), 2)
    elif mid == "cascade_bonus":
        for i in range(3):
            pygame.draw.circle(screen, dim(color, 0.35 + i * 0.3),
                               (cx - 31 + i * 31, cy), 14, 2)
    elif mid == "compressor":
        for i in range(3):
            pygame.draw.rect(screen, color if i < 2 else dim(color, 0.35),
                             (cx - 36 + i * 26, cy - 22, 19, 43), 2,
                             border_radius=2)
    elif mid == "lossless":
        pygame.draw.arc(screen, color, (cx - 41, cy - 24, 82, 48),
                        0.2, 2.9, 3)
        pygame.draw.circle(screen, color, (cx, cy), 8)
    elif mid == "redundancy":
        pygame.draw.rect(screen, color, (cx - 36, cy - 29, 72, 58), 2)
        blit_text(screen, "ECC", (cx, cy), 16, color, anchor="center",
                  mono=True, bold=True)
    elif mid == "wreck":
        for i in range(6):
            a = i * math.tau / 6 + 0.4
            pygame.draw.line(screen, dim(color, 0.4 + i * 0.08),
                             (cx + math.cos(a) * 14, cy + math.sin(a) * 14),
                             (cx + math.cos(a) * 41, cy + math.sin(a) * 41), 2)
    elif mid == "necro_bomb":
        pygame.draw.circle(screen, color, (cx, cy), 29, 2)
        pygame.draw.line(screen, color, (cx, cy - 29), (cx + 10, cy - 43), 2)
        blit_text(screen, "×", (cx, cy), 22, color, anchor="center", bold=True)
    elif mid == "overload":
        pygame.draw.polygon(screen, color,
                            [(cx + 10, cy - 43), (cx - 19, cy + 2),
                             (cx, cy + 2), (cx - 7, cy + 43),
                             (cx + 26, cy - 10), (cx + 5, cy - 10)], 2)
    elif mid == "dead_code":
        for i in range(4):
            pygame.draw.line(screen, dim(color, 0.35),
                             (cx - 43, cy - 26 + i * 17),
                             (cx + 43, cy - 26 + i * 17), 2)
        pygame.draw.line(screen, color, (cx - 43, cy - 41),
                         (cx + 43, cy + 36), 3)
    elif mid == "cow":
        pygame.draw.rect(screen, color, (cx - 36, cy - 26, 43, 53), 2)
        pygame.draw.rect(screen, dim(color, 0.6), (cx - 14, cy - 36, 43, 53), 2)
    elif mid == "tail_rec":
        pygame.draw.arc(screen, color, (cx - 36, cy - 29, 72, 58),
                        0.3, 5.6, 2)
        pygame.draw.polygon(screen, color,
                            [(cx + 24, cy - 29), (cx + 41, cy - 22),
                             (cx + 24, cy - 12)])
    else:
        pygame.draw.circle(screen, color, (cx, cy), 34, 2)
        blit_text(screen, "?", (cx, cy), 26, color, anchor="center",
                  bold=True)


def _rule_text(screen, run, rid):
    from memory_run.content import BOSS_RULES
    r = next(x for x in BOSS_RULES if x["id"] == rid)
    return r["name"], "BOSS RULE", r["desc"], GOLD


def _choice_panels(screen, options, tag, color, textfn, run=None):
    w, h, gap = L.sx(432), L.sy(516), L.sx(46)
    start = (W - (len(options) * w + (len(options) - 1) * gap)) // 2
    rects = []
    for i, oid in enumerate(options):
        r = pygame.Rect(start + i * (w + gap), L.sy(266), w, h)
        T.panel_block(screen, r, (9, 8, 6, 232), dim(color, 0.8))
        name, en, desc, col = textfn(screen, run, oid)
        T.txt_px(screen, "> %s %02d" % (tag, i + 1),
                 (r.x + L.sx(17), r.y + L.sy(14)), L.ss(11), T.UI_AMBER_M)
        T.dotted(screen, (r.x + L.sx(17), r.y + L.sy(38)),
                 (r.right - L.sx(17), r.y + L.sy(38)), T.UI_AMBER_X, 7, 3)
        T.corners(screen, r, dim(col, 0.9), L.ss(19), 2)
        cx, cy = r.centerx, r.y + L.sy(125)
        if tag == "MODULE":
            _draw_module_sigil(screen, oid, cx, cy, col)
        else:
            T.dashed_rect(screen, pygame.Rect(cx - L.sx(55), cy - L.sy(55),
                                              L.sx(110), L.sy(110)),
                          dim(col, 0.6), 7, 3)
            pygame.draw.circle(screen, col, (cx, cy), L.ss(10))
            for k in range(4):
                a = k * math.tau / 4 + 0.4
                pygame.draw.line(screen, dim(col, 0.6),
                                 (cx + math.cos(a) * L.sx(48),
                                  cy + math.sin(a) * L.sy(48)),
                                 (cx + math.cos(a) * L.sx(70),
                                  cy + math.sin(a) * L.sy(70)), 2)
        blit_text(screen, name, (r.centerx, r.y + L.sy(202)), L.ss(29), WHITE,
                  bold=True, anchor="midtop")
        blit_text(screen, en, (r.centerx, r.y + L.sy(242)), L.ss(12),
                  dim(col, 0.9), mono=True, anchor="midtop")
        T.dotted(screen, (r.x + L.sx(24), r.y + L.sy(276)),
                 (r.right - L.sx(24), r.y + L.sy(276)), T.UI_AMBER_X, 7, 3)
        draw_wrap(screen, desc, (r.x + L.sx(26), r.y + L.sy(293)), L.ss(17),
                  WHITE, r.w - L.sx(53), L.ss(24))
        T.txt_px(screen, "[%d] 点击选择" % (i + 1),
                 (r.centerx, r.bottom - L.sy(34)), L.ss(11), col,
                 anchor="center")
        rects.append(r)
    return rects


def _module_text(screen, run, mid):
    from memory_run.content import MODULE_BY_ID
    m = MODULE_BY_ID[mid]
    return m["name"], m["en"], m["desc"], m["color"]


def _draw_module_sigil(screen, mid, cx, cy, color):
    """复用/改写 DANGLING 的模块符印：规则不同，图形语言一致。"""
    if mid == "exception":
        pts = [(cx, cy - 41), (cx + 34, cy - 22), (cx + 26, cy + 26),
               (cx, cy + 41), (cx - 26, cy + 26), (cx - 34, cy - 22)]
        pygame.draw.polygon(screen, color, pts, 2)
        blit_text(screen, "TRY", (cx, cy), 14, color, anchor="center",
                  mono=True, bold=True)
    elif mid == "inline":
        for i in range(3):
            pygame.draw.line(screen, dim(color, 0.4 + i * 0.25),
                             (cx - 41 + i * 12, cy + 26),
                             (cx + 26 - i * 12, cy - 26), 2)
    elif mid == "weak_net":
        for i in range(4):
            pygame.draw.line(screen, dim(color, 0.25 + i * 0.2),
                             (cx - 43, cy - 24 + i * 16),
                             (cx + 43, cy + 10 - i * 8), 1)
    elif mid == "steal":
        pygame.draw.circle(screen, color, (cx - 22, cy), 22, 2)
        pygame.draw.circle(screen, color, (cx + 22, cy), 22, 2)
        pygame.draw.line(screen, color, (cx - 5, cy), (cx + 5, cy), 2)
    elif mid == "cascade_bonus":
        for i in range(3):
            pygame.draw.circle(screen, dim(color, 0.35 + i * 0.3),
                               (cx - 31 + i * 31, cy), 14, 2)
    elif mid == "compressor":
        for i in range(3):
            pygame.draw.rect(screen, color if i < 2 else dim(color, 0.35),
                             (cx - 36 + i * 26, cy - 22, 19, 43), 2,
                             border_radius=2)
    elif mid == "lossless":
        pygame.draw.arc(screen, color, (cx - 41, cy - 24, 82, 48),
                        0.2, 2.9, 3)
        pygame.draw.circle(screen, color, (cx, cy), 8)
    elif mid == "redundancy":
        pygame.draw.rect(screen, color, (cx - 36, cy - 29, 72, 58), 2)
        blit_text(screen, "ECC", (cx, cy), 16, color, anchor="center",
                  mono=True, bold=True)
    elif mid == "wreck":
        for i in range(6):
            a = i * math.tau / 6 + 0.4
            pygame.draw.line(screen, dim(color, 0.4 + i * 0.08),
                             (cx + math.cos(a) * 14, cy + math.sin(a) * 14),
                             (cx + math.cos(a) * 41, cy + math.sin(a) * 41), 2)
    elif mid == "necro_bomb":
        pygame.draw.circle(screen, color, (cx, cy), 29, 2)
        pygame.draw.line(screen, color, (cx, cy - 29), (cx + 10, cy - 43), 2)
        blit_text(screen, "×", (cx, cy), 22, color, anchor="center", bold=True)
    elif mid == "overload":
        pygame.draw.polygon(screen, color,
                            [(cx + 10, cy - 43), (cx - 19, cy + 2),
                             (cx, cy + 2), (cx - 7, cy + 43),
                             (cx + 26, cy - 10), (cx + 5, cy - 10)], 2)
    elif mid == "dead_code":
        for i in range(4):
            pygame.draw.line(screen, dim(color, 0.35),
                             (cx - 43, cy - 26 + i * 17),
                             (cx + 43, cy - 26 + i * 17), 2)
        pygame.draw.line(screen, color, (cx - 43, cy - 41),
                         (cx + 43, cy + 36), 3)
    elif mid == "cow":
        pygame.draw.rect(screen, color, (cx - 36, cy - 26, 43, 53), 2)
        pygame.draw.rect(screen, dim(color, 0.6), (cx - 14, cy - 36, 43, 53), 2)
    elif mid == "tail_rec":
        pygame.draw.arc(screen, color, (cx - 36, cy - 29, 72, 58),
                        0.3, 5.6, 2)
        pygame.draw.polygon(screen, color,
                            [(cx + 24, cy - 29), (cx + 41, cy - 22),
                             (cx + 24, cy - 12)])
    else:
        pygame.draw.circle(screen, color, (cx, cy), 34, 2)
        blit_text(screen, "?", (cx, cy), 26, color, anchor="center",
                  bold=True)


def _rule_text(screen, run, rid):
    from memory_run.content import BOSS_RULES
    r = next(x for x in BOSS_RULES if x["id"] == rid)
    return r["name"], "BOSS RULE", r["desc"], GOLD


def _choice_panels(screen, options, tag, color, textfn, run=None):
    w, h, gap = L.sx(432), L.sy(516), L.sx(46)
    start = (W - (len(options) * w + (len(options) - 1) * gap)) // 2
    rects = []
    for i, oid in enumerate(options):
        r = pygame.Rect(start + i * (w + gap), L.sy(266), w, h)
        T.panel_block(screen, r, (9, 8, 6, 232), dim(color, 0.8))
        name, en, desc, col = textfn(screen, run, oid)
        T.txt_px(screen, "> %s %02d" % (tag, i + 1),
                 (r.x + L.sx(17), r.y + L.sy(14)), L.ss(11), T.UI_AMBER_M)
        T.dotted(screen, (r.x + L.sx(17), r.y + L.sy(38)),
                 (r.right - L.sx(17), r.y + L.sy(38)), T.UI_AMBER_X, 7, 3)
        T.corners(screen, r, dim(col, 0.9), L.ss(19), 2)
        cx, cy = r.centerx, r.y + L.sy(125)
        if tag == "MODULE":
            _draw_module_sigil(screen, oid, cx, cy, col)
        else:
            T.dashed_rect(screen, pygame.Rect(cx - L.sx(55), cy - L.sy(55),
                                              L.sx(110), L.sy(110)),
                          dim(col, 0.6), 7, 3)
            pygame.draw.circle(screen, col, (cx, cy), L.ss(10))
            for k in range(4):
                a = k * math.tau / 4 + 0.4
                pygame.draw.line(screen, dim(col, 0.6),
                                 (cx + math.cos(a) * L.sx(48),
                                  cy + math.sin(a) * L.sy(48)),
                                 (cx + math.cos(a) * L.sx(70),
                                  cy + math.sin(a) * L.sy(70)), 2)
        blit_text(screen, name, (r.centerx, r.y + L.sy(202)), L.ss(29), WHITE,
                  bold=True, anchor="midtop")
        blit_text(screen, en, (r.centerx, r.y + L.sy(242)), L.ss(12),
                  dim(col, 0.9), mono=True, anchor="midtop")
        T.dotted(screen, (r.x + L.sx(24), r.y + L.sy(276)),
                 (r.right - L.sx(24), r.y + L.sy(276)), T.UI_AMBER_X, 7, 3)
        draw_wrap(screen, desc, (r.x + L.sx(26), r.y + L.sy(293)), L.ss(17),
                  WHITE, r.w - L.sx(53), L.ss(24))
        T.txt_px(screen, "[%d] 点击选择" % (i + 1),
                 (r.centerx, r.bottom - L.sy(34)), L.ss(11), col,
                 anchor="center")
        rects.append(r)
    return rects


def _module_text(screen, run, mid):
    from memory_run.content import MODULE_BY_ID
    m = MODULE_BY_ID[mid]
    return m["name"], m["en"], m["desc"], m["color"]


def _draw_module_sigil(screen, mid, cx, cy, color):
    """复用/改写 DANGLING 的模块符印：规则不同，图形语言一致。"""
    if mid == "exception":
        pts = [(cx, cy - 41), (cx + 34, cy - 22), (cx + 26, cy + 26),
               (cx, cy + 41), (cx - 26, cy + 26), (cx - 34, cy - 22)]
        pygame.draw.polygon(screen, color, pts, 2)
        blit_text(screen, "TRY", (cx, cy), 14, color, anchor="center",
                  mono=True, bold=True)
    elif mid == "inline":
        for i in range(3):
            pygame.draw.line(screen, dim(color, 0.4 + i * 0.25),
                             (cx - 41 + i * 12, cy + 26),
                             (cx + 26 - i * 12, cy - 26), 2)
    elif mid == "weak_net":
        for i in range(4):
            pygame.draw.line(screen, dim(color, 0.25 + i * 0.2),
                             (cx - 43, cy - 24 + i * 16),
                             (cx + 43, cy + 10 - i * 8), 1)
    elif mid == "steal":
        pygame.draw.circle(screen, color, (cx - 22, cy), 22, 2)
        pygame.draw.circle(screen, color, (cx + 22, cy), 22, 2)
        pygame.draw.line(screen, color, (cx - 5, cy), (cx + 5, cy), 2)
    elif mid == "cascade_bonus":
        for i in range(3):
            pygame.draw.circle(screen, dim(color, 0.35 + i * 0.3),
                               (cx - 31 + i * 31, cy), 14, 2)
    elif mid == "compressor":
        for i in range(3):
            pygame.draw.rect(screen, color if i < 2 else dim(color, 0.35),
                             (cx - 36 + i * 26, cy - 22, 19, 43), 2,
                             border_radius=2)
    elif mid == "lossless":
        pygame.draw.arc(screen, color, (cx - 41, cy - 24, 82, 48),
                        0.2, 2.9, 3)
        pygame.draw.circle(screen, color, (cx, cy), 8)
    elif mid == "redundancy":
        pygame.draw.rect(screen, color, (cx - 36, cy - 29, 72, 58), 2)
        blit_text(screen, "ECC", (cx, cy), 16, color, anchor="center",
                  mono=True, bold=True)
    elif mid == "wreck":
        for i in range(6):
            a = i * math.tau / 6 + 0.4
            pygame.draw.line(screen, dim(color, 0.4 + i * 0.08),
                             (cx + math.cos(a) * 14, cy + math.sin(a) * 14),
                             (cx + math.cos(a) * 41, cy + math.sin(a) * 41), 2)
    elif mid == "necro_bomb":
        pygame.draw.circle(screen, color, (cx, cy), 29, 2)
        pygame.draw.line(screen, color, (cx, cy - 29), (cx + 10, cy - 43), 2)
        blit_text(screen, "×", (cx, cy), 22, color, anchor="center", bold=True)
    elif mid == "overload":
        pygame.draw.polygon(screen, color,
                            [(cx + 10, cy - 43), (cx - 19, cy + 2),
                             (cx, cy + 2), (cx - 7, cy + 43),
                             (cx + 26, cy - 10), (cx + 5, cy - 10)], 2)
    elif mid == "dead_code":
        for i in range(4):
            pygame.draw.line(screen, dim(color, 0.35),
                             (cx - 43, cy - 26 + i * 17),
                             (cx + 43, cy - 26 + i * 17), 2)
        pygame.draw.line(screen, color, (cx - 43, cy - 41),
                         (cx + 43, cy + 36), 3)
    elif mid == "cow":
        pygame.draw.rect(screen, color, (cx - 36, cy - 26, 43, 53), 2)
        pygame.draw.rect(screen, dim(color, 0.6), (cx - 14, cy - 36, 43, 53), 2)
    elif mid == "tail_rec":
        pygame.draw.arc(screen, color, (cx - 36, cy - 29, 72, 58),
                        0.3, 5.6, 2)
        pygame.draw.polygon(screen, color,
                            [(cx + 24, cy - 29), (cx + 41, cy - 22),
                             (cx + 24, cy - 12)])
    else:
        pygame.draw.circle(screen, color, (cx, cy), 34, 2)
        blit_text(screen, "?", (cx, cy), 26, color, anchor="center",
                  bold=True)


def _rule_text(screen, run, rid):
    from memory_run.content import BOSS_RULES
    r = next(x for x in BOSS_RULES if x["id"] == rid)
    return r["name"], "BOSS RULE", r["desc"], GOLD


def _choice_panels(screen, options, tag, color, textfn, run=None):
    w, h, gap = 432, 516, 46
    start = (W - (len(options) * w + (len(options) - 1) * gap)) // 2
    rects = []
    for i, oid in enumerate(options):
        r = pygame.Rect(start + i * (w + gap), 266, w, h)
        T.panel_block(screen, r, (9, 8, 6, 232), dim(color, 0.8))
        name, en, desc, col = textfn(screen, run, oid)
        T.txt_px(screen, "> %s %02d" % (tag, i + 1), (r.x + 17, r.y + 14), 11,
                 T.UI_AMBER_M)
        T.dotted(screen, (r.x + 17, r.y + 38), (r.right - 17, r.y + 38),
                 T.UI_AMBER_X, 7, 3)
        T.corners(screen, r, dim(col, 0.9), 19, 2)
        cx, cy = r.centerx, r.y + 125
        if tag == "MODULE":
            _draw_module_sigil(screen, oid, cx, cy, col)
        else:
            T.dashed_rect(screen, pygame.Rect(cx - 55, cy - 55, 110, 110),
                          dim(col, 0.6), 7, 3)
            pygame.draw.circle(screen, col, (cx, cy), 10)
            for k in range(4):
                a = k * math.tau / 4 + 0.4
                pygame.draw.line(screen, dim(col, 0.6),
                                 (cx + math.cos(a) * 48, cy + math.sin(a) * 48),
                                 (cx + math.cos(a) * 70, cy + math.sin(a) * 70), 2)
        blit_text(screen, name, (r.centerx, r.y + 202), 29, WHITE,
                  bold=True, anchor="midtop")
        blit_text(screen, en, (r.centerx, r.y + 242), 12, dim(col, 0.9),
                  mono=True, anchor="midtop")
        T.dotted(screen, (r.x + 24, r.y + 276), (r.right - 24, r.y + 276),
                 T.UI_AMBER_X, 7, 3)
        draw_wrap(screen, desc, (r.x + 26, r.y + 293), 17, WHITE,
                  r.w - 53, 24)
        T.txt_px(screen, "[%d] 点击选择" % (i + 1),
                 (r.centerx, r.bottom - 34), 11, col, anchor="center")
        rects.append(r)
    return rects


def _end_fading_line(screen, x, y, w, col, peak=150):
    s = pygame.Surface((max(2, int(w)), 2), pygame.SRCALPHA)
    sw = s.get_width()
    for lx in range(sw):
        f = 1.0 - abs((lx / float(max(1, sw - 1))) * 2.0 - 1.0)
        a = int(peak * (f ** 1.35))
        s.set_at((lx, 0), col + (a,))
        s.set_at((lx, 1), col + (a // 2,))
    screen.blit(s, (int(x), int(y)))


@lru_cache(1)
def _report_plugins():
    from memory_run.content.plugin_pool import load_plugins, PluginError
    try:
        return {p["id"]: p["name"] for p in load_plugins()}
    except (PluginError, KeyError):
        return {}


def draw_end(screen, run, victory, t=0.0, mouse=None):
    """通透现代远征终局结算界面（去重框化 + 状态晶核 + 平衡双栏战绩与构筑回顾）。"""
    col = GREEN if victory else RED
    accent = (108, 240, 176) if victory else (255, 112, 112)
    from .signal_field import paint, flow
    style = "cleared" if victory else "lost"
    from .branch_art import district
    bg = district(2 if victory else 3)
    if bg:
        screen.blit(bg,(0,0))
    else:
        paint(screen, style)
    flow(screen, t, style)
    draw_endgraph(screen, t, col, alive=victory, seed=9)
    # 柔和暗幕与顶部氛围光
    veil = pygame.Surface((W, H), pygame.SRCALPHA)
    veil.fill((6, 10, 18, 66))
    screen.blit(veil, (0, 0))
    glow(screen, 520, 260, 560, accent, 0.16)
    glow(screen, W - 520, H - 300, 520, CYAN if victory else (180, 62, 86), 0.10)

    x, y, w, h = 160, 118, W - 320, H - 236

    # 顶部无框抬头 + 状态菱形徽章
    cx_crest, cy_crest = x + 64, y + 78
    glow(screen, cx_crest, cy_crest, 108, accent, 0.30)
    r_c = 44
    pts_c = [(cx_crest, cy_crest - r_c), (cx_crest + r_c * 0.78, cy_crest),
             (cx_crest, cy_crest + r_c), (cx_crest - r_c * 0.78, cy_crest)]
    cs = pygame.Surface((W, H), pygame.SRCALPHA)
    pygame.draw.polygon(cs, mix((10, 18, 28), accent, 0.28) + (220,), pts_c)
    pygame.draw.polygon(cs, accent + (235,), pts_c, 2)
    screen.blit(cs, (0, 0))
    if victory:
        pygame.draw.lines(screen, WHITE, False,
                          [(cx_crest - 14, cy_crest + 2), (cx_crest - 3, cy_crest + 14),
                           (cx_crest + 16, cy_crest - 12)], 4)
    else:
        pygame.draw.line(screen, WHITE, (cx_crest - 12, cy_crest - 12),
                         (cx_crest + 12, cy_crest + 12), 4)
        pygame.draw.line(screen, WHITE, (cx_crest + 12, cy_crest - 12),
                         (cx_crest - 12, cy_crest + 12), 4)

    tx = x + 136
    blit_text(screen, "EXORIA  //  EXPEDITION COMPLETE" if victory else "EXORIA  //  PROCESS TERMINATED",
              (tx, y + 34), 15, accent, bold=True, mono=True, anchor="midleft")
    title = "远征完成" if victory else "进程终止"
    blit_text(screen, title, (tx - 4, y + 86), 68, (248, 252, 255), bold=True,
              anchor="midleft", shadow=3)
    sub = ("你带着完整的构筑从分支林海平安归来。" if victory else
           "REF 免死锚点已耗尽，或画质归零导致连接中断。")
    blit_text(screen, sub, (tx, y + 146), 21, (186, 206, 222), anchor="midleft")

    # 右上角大号最终得分
    s = run.summary()
    blit_text(screen, "FINAL SCORE  //  最终得分", (x + w - 8, y + 46), 14,
              dim(accent, 0.90), bold=True, mono=True, anchor="midright")
    blit_text(screen, "%d" % int(s["score"]), (x + w - 4, y + 108), 78,
              accent, bold=True, mono=True, anchor="midright", shadow=2)

    _end_fading_line(screen, x, y + 190, w, accent, peak=170)

    # 左栏：战绩统计（去重框化 2×3 开放指标矩阵）
    left_x, left_w = x + 8, 1080
    stats_top = y + 258
    blit_text(screen, "RUN TELEMETRY  //  本局战绩", (left_x, stats_top - 28),
              15, (156, 184, 206), bold=True, mono=True, anchor="midleft")
    metrics = [
        ("清房数量", "%d 间" % int(s["rooms"]), WHITE),
        ("完美通关", "%d 次" % int(s["perfects"]), GOLD if s["perfects"] > 0 else WHITE),
        ("GC 连锁擦除", "%d 次" % int(s["gc"]), CYAN),
        ("引用剪断", "%d 次" % int(s["cuts"]), (182, 212, 238)),
        ("战斗时长", "%d:%02d" % (int(s["time"] // 60), int(s["time"] % 60)), WHITE),
        ("结余碎片", "◆ %d" % int(run.shards), GOLD),
    ]
    cw, ch_row, gap_x, gap_y = 510, 146, 48, 36
    for i, (lab, val, vcol) in enumerate(metrics):
        mx = left_x + (i % 2) * (cw + gap_x)
        my = stats_top + 16 + (i // 2) * (ch_row + gap_y)
        ms = pygame.Surface((cw, ch_row), pygame.SRCALPHA)
        pygame.draw.rect(ms, (10, 18, 30, 148), ms.get_rect(), border_radius=18)
        pygame.draw.rect(ms, dim(vcol, 0.30) + (96,), ms.get_rect(), 1, border_radius=18)
        pygame.draw.rect(ms, vcol + (185,), (0, 26, 4, ch_row - 52), border_radius=2)
        screen.blit(ms, (mx, my))
        blit_text(screen, lab, (mx + 30, my + 42), 18, (162, 188, 210), anchor="midleft")
        blit_text(screen, val, (mx + 30, my + 96), 44, vcol, bold=True, mono=True, anchor="midleft")

    # 右栏：最终内存网格 + 插件与牌组摘要（对称饱满，消除右半大片黑空）
    rx = left_x + left_w + 88
    rw = (x + w) - rx
    blit_text(screen, "FINAL BUILD  //  最终构筑", (rx, stats_top - 28),
              15, (156, 184, 206), bold=True, mono=True, anchor="midleft")
    panel_s = pygame.Surface((rw, 510), pygame.SRCALPHA)
    pygame.draw.rect(panel_s, (10, 18, 30, 152), panel_s.get_rect(), border_radius=22)
    pygame.draw.rect(panel_s, dim(accent, 0.34) + (110,), panel_s.get_rect(), 1, border_radius=22)
    screen.blit(panel_s, (rx, stats_top + 16))

    g = run.deck.grid
    max_grid_w, max_grid_h = 470, 382
    cell = max(32, min(72, min(max_grid_w // max(1, g.w), max_grid_h // max(1, g.h))))
    gap_g = 6
    gw_px = g.w * cell + (g.w - 1) * gap_g
    gh_px = g.h * cell + (g.h - 1) * gap_g
    gx0 = rx + 42
    gy0 = stats_top + 16 + (510 - gh_px) // 2 - 12
    for r in range(g.h):
        for c in range(g.w):
            rr = pygame.Rect(gx0 + c * (cell + gap_g), gy0 + r * (cell + gap_g), cell, cell)
            if (r, c) in g.dead:
                pygame.draw.rect(screen, (52, 16, 22), rr, border_radius=8)
                pygame.draw.rect(screen, dim(RED, 0.85), rr, 2, border_radius=8)
                pygame.draw.line(screen, dim(RED, 0.75), (rr.x + 10, rr.y + 10), (rr.right - 10, rr.bottom - 10), 2)
                pygame.draw.line(screen, dim(RED, 0.75), (rr.right - 10, rr.y + 10), (rr.x + 10, rr.bottom - 10), 2)
            elif (r, c) not in g.owner:
                pygame.draw.rect(screen, (18, 28, 40), rr, border_radius=8)
                pygame.draw.rect(screen, (42, 62, 82), rr, 1, border_radius=8)
    from .warehouse import draw_grid_tile
    from .showcase import chip
    equipped = g.all_cards()
    step = cell + gap_g
    for card in equipped:
        row, col = card.anchor
        cw, ch = card.shape
        tile = pygame.Rect(gx0 + col*step, gy0 + row*step, cw*step-gap_g, ch*step-gap_g)
        draw_grid_tile(screen, tile, card)
    blit_text(screen, "内存网格 %d×%d  ·  空闲 %d  ·  坏死 %d" % (
        g.w, g.h, g.free_count(), len(g.dead)),
        (gx0, stats_top + 486), 16, (166, 194, 214), anchor="midleft")

    # 网格右侧：卡牌数、升级数、插件槽信息
    ix = gx0 + max(gw_px, 340) + 52
    up_n = sum(1 for c in run.deck.cards if getattr(c, "up", False))
    plugins = list(getattr(run, "plugins", []) or [])
    cap = int(getattr(run, "plugin_capacity", 3) or 3)
    for idx_i, (ilab, ival, icol) in enumerate((
        (f"已装 {len(equipped)} 张  ·  仓库 {len(run.deck.vault)} 张", "%d 张（++ %d）" % (len(run.deck.cards), up_n), CYAN),
        ("已装插件", "%d / %d" % (len(plugins), cap), GOLD),
        ("剩余生命", "%d / %d" % (max(0, int(round(run.hp))), int(run.max_hp)), accent),
        ("画质基线", "%d%%" % int(round(run.quality(0.0))), GREEN if run.quality(0.0) >= 70 else AMBER),
    )):
        iy = stats_top + 96 + idx_i * 98
        blit_text(screen, ilab, (ix, iy), 16, (152, 178, 200), anchor="midleft")
        blit_text(screen, ival, (ix, iy + 34), 28, icol, bold=True, mono=True, anchor="midleft")

    # Match the vault and rack order in the loadout, separately from the active grid.
    from .showcase import illustration
    for bx, label, items, slots in (
            (left_x,"已装插件",plugins,cap),
            (rx,"备用卡牌",run.deck.vault,run.deck.vault_limit())):
        by = stats_top + 578
        blit_text(screen, f"{label}   {len(items)} / {slots}", (bx,by), 21,
                  WHITE, bold=True, anchor="midleft",shadow=2)
        rack = bx == left_x
        count = max(1,len(items),slots)
        width = (1054 - 12*(count-1))//count
        for n in range(count):
            box = pygame.Rect(bx+n*(width+12),by+30,width,148)
            panel(screen,box,fill=(6,17,31),line=(45,73,94),radius=15,width=1,alpha=201)
            if n >= len(items):
                blit_text(screen, f"空槽 {n+1:02}",box.center,17,(148,171,194),anchor="center")
                continue
            item = items[n]
            if rack:
                chip(screen,item,box.centerx,box.y+54,94)
                name = _report_plugins().get(item, str(item))
                ink = GOLD
            else:
                art = illustration(item.key,(min(width-24,184),85),False)
                if art:
                    screen.blit(art,art.get_rect(center=(box.centerx,box.y+54)))
                name = item.d["cn"] + ("++" if item.up else "")
                ink = GOLD if item.up else item.color
            blit_text(screen,name,(box.centerx,box.y+120),19,ink,bold=True,anchor="center")
            pygame.draw.line(screen,ink,(box.x+22,box.y),(box.x+60,box.y),3)

    # 底部操作按钮（通透玻璃质感，无简陋实心方框）
    btn_y = y + h - 104
    again_r = pygame.Rect(x + w - 740, btn_y, 350, 78)
    title_r = pygame.Rect(x + w - 358, btn_y, 350, 78)

    ahov = mouse is not None and again_r.collidepoint(mouse)
    a_s = pygame.Surface((again_r.w, again_r.h), pygame.SRCALPHA)
    pygame.draw.rect(a_s, mix((10, 22, 34), accent, 0.30 if ahov else 0.16) + (226 if ahov else 188,),
                     a_s.get_rect(), border_radius=18)
    pygame.draw.rect(a_s, accent + (245 if ahov else 180,), a_s.get_rect(), 2 if ahov else 1, border_radius=18)
    screen.blit(a_s, again_r.topleft)
    glow(screen, again_r.centerx, again_r.centery, 180, accent, 0.22 if ahov else 0.12)
    blit_text(screen, "再来一局", again_r.center, 25, (248, 252, 255), bold=True, anchor="center")

    thov = mouse is not None and title_r.collidepoint(mouse)
    t_s = pygame.Surface((title_r.w, title_r.h), pygame.SRCALPHA)
    pygame.draw.rect(t_s, (16, 26, 38, 205 if thov else 148), t_s.get_rect(), border_radius=18)
    pygame.draw.rect(t_s, (160, 190, 212, 210 if thov else 110), t_s.get_rect(), 1, border_radius=18)
    screen.blit(t_s, title_r.topleft)
    blit_text(screen, "返回标题", title_r.center, 23, WHITE if thov else (204, 222, 236),
              bold=True, anchor="center")

    blit_text(screen, "按 ESC 返回标题界面", (title_r.right, btn_y + 102), 14,
              (136, 162, 184), anchor="topright")
    return {"again": again_r, "title": title_r}


def draw_tutorial_clear(screen, run):
    screen.fill((9, 8, 6))
    draw_title_bg(screen, 0.6)
    frame = pygame.Rect(L.sx(516), L.sy(288), L.sx(888), L.sy(456))
    T.panel_block(screen, frame, (9, 8, 6, 240), T.UI_AMBER_L)
    T.corners(screen, frame, T.UI_AMBER, L.ss(24), 2)
    step = min(run.step + 1, 4)
    T.txt_px(screen, "> TUTORIAL %d/4" % step, (L.sx(547), L.sy(312)),
             L.ss(11), T.UI_AMBER_M)
    blit_text(screen, "这一课过了。", (L.sx(547), L.sy(334)), L.ss(41), WHITE,
              bold=True)
    T.dotted(screen, (L.sx(547), L.sy(403)), (L.sx(1373), L.sy(403)),
             T.UI_AMBER_X, 8, 3)
    draw_wrap(screen, run.room.get("hint", ""), (L.sx(547), L.sy(422)),
              L.ss(18), WHITE, L.sx(816), L.ss(26))
    out = {}
    out["next"] = _tbutton(screen, (L.sx(547), L.sy(600), L.sx(826),
                                    L.sy(60)), "下一课", CYAN, L.ss(19))
    T.txt_px(screen, "> 按 空格 或点击继续", (L.sx(1373), L.sy(682)),
             L.ss(10), T.UI_AMBER_X, anchor="topright")
    return out


def draw_tutorial_end(screen):
    screen.fill((9, 8, 6))
    draw_title_bg(screen, 0.8)
    frame = pygame.Rect(L.sx(360), L.sy(216), L.sx(1200), L.sy(480))
    T.panel_block(screen, frame, (9, 8, 6, 242), T.UI_AMBER_L)
    T.corners(screen, frame, T.UI_AMBER, L.ss(24), 2)
    T.txt_px(screen, "> TUTORIAL COMPLETE", (L.sx(394), L.sy(230)), L.ss(11),
             T.UI_GREEN)
    blit_text(screen, "你已经会改所有权了。", (L.sx(391), L.sy(252)),
              L.ss(41), WHITE, bold=True)
    T.dotted(screen, (L.sx(394), L.sy(317)), (L.sx(1526), L.sy(317)),
             T.UI_AMBER_X, 8, 3)
    draw_wrap(screen,
              "接下来是真正的远征：5 个区、18 个固定房间、5 个 Boss。"
              "每次清房三选一卡牌，每两房三选一模块，Boss 后进入安全屋整备。",
              (L.sx(394), L.sy(336)), L.ss(17), WHITE, L.sx(1080), L.ss(29))
    draw_wrap(screen,
              "卡组会越来越重，画质会越来越低——你要决定带什么、留多少空。",
              (L.sx(394), L.sy(394)), L.ss(17), WHITE, L.sx(1080), L.ss(29))
    blit_text(screen, "> 教程奖励", (L.sx(394), L.sy(446)), L.ss(14),
              T.UI_AMBER_M, mono=True)
    blit_text(screen, "纠错码 ×1    ·    碎片 +1", (L.sx(394), L.sy(475)),
              L.ss(18), GOLD, mono=True)
    T.dotted(screen, (L.sx(394), L.sy(528)), (L.sx(1526), L.sy(528)),
             T.UI_AMBER_X, 8, 3)
    out = {}
    out["run"] = _tbutton(screen, (L.sx(394), L.sy(550), L.sx(516),
                                   L.sy(62)), "进入林海远征", CYAN, L.ss(20))
    out["title"] = _tbutton(screen, (L.sx(938), L.sy(550), L.sx(516),
                                     L.sy(62)), "返回标题", DIM, L.ss(18))
    T.txt_px(screen, "> 进入后可以随时在整备页查看构筑",
             (L.sx(1526), L.sy(648)), L.ss(10), T.UI_AMBER_X,
             anchor="topright")
    return out

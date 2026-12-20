# -*- coding: utf-8 -*-
"""正式游戏入口：第一层简报 + 开局（seed → 骨架地图）。

画面沿用标题界面的语言：深色底、青色网格、引用图背景、硬边面板、
等宽小标签；节点配色与地图预览一致（战斗红 / 事件蓝 / 商店金 /
奖励绿 / 区 Boss 品红 / 层守卫紫）。

数据侧只读：

- ``memory_run.content.mapgen.generate(seed)``：25 commit 骨架 + 按 seed 填类型
- ``memory_run.content.map_schema``：加载 / 校验
- ``memory_run.content.avatars``：自机立绘与配色

本模块不写规则、不结算、不碰 battle；接入由 ``ui/app.py`` 完成。
"""
import math

import pygame

from memory_run.const import (
    W, H, CYAN, DIM, DIM2, WHITE, AMBER, GREEN, RED, PURPLE, MAGENTA,
    BLUE, dim, glow, with_alpha, blit_text, bracket, dashed_line, panel,
)
from memory_run.content import GIRL_BY_ID, GIRLS, DEFAULT_GIRL_ID
from memory_run.content.mapgen import generate, load_fallback
from memory_run.content.map_schema import MapError
from memory_run.ui import layout as L
from memory_run.ui.render import draw_girl, draw_wrap
from memory_run.ui.screens import button, draw_title_bg

NODE_COLOR = {
    "start": CYAN,
    "battle": RED,
    "event": BLUE,
    "shop": AMBER,
    "reward": GREEN,
    "boss": MAGENTA,
    "guardian": PURPLE,
    "punishment": AMBER,
}

NODE_CN = {
    "start": "起点",
    "battle": "战斗",
    "event": "事件",
    "shop": "商店",
    "reward": "奖励",
    "boss": "区 BOSS",
    "guardian": "层守卫",
}

# 章内文案：来自 docs/worldbuilding 设定总稿「第一章 · 运行时层」。
LAW = "法则：无人引用即消失。"
QUESTION = "这一章只回答：谁还引用你？"
GUARDIAN_LINE = "层守卫「全量回收」守在 g00：打不过它，只能赶在它清场前被人引用。"
OBJECTIVE = "抵达 g00，赶在全量回收之前，让某个东西指着你活下去。"
OBJECTIVE_SUB = "阵亡可回滚 3 次（REF）；画质是血，也是伤害。"


# ---------------------------------------------------------------- 数据
def layer_for_seed(seed):
    """按 seed 生成第一层；失败时回退 P0 占位图，保证入口永远能开。"""
    try:
        return generate(seed), False
    except MapError:
        try:
            return load_fallback(), True
        except MapError:
            return None, True


def composition(layer):
    """本局编成：各类型节点数量（不含起点）。"""
    counts = {}
    for commit in (layer or {}).get("commits", []):
        kind = commit.get("type")
        if not kind or kind == "start":
            continue
        counts[kind] = counts.get(kind, 0) + 1
    return counts


def format_seed(seed):
    return "#%06d" % int(seed or 0)


# ---------------------------------------------------------------- 原语
def _divider(screen, x0, x1, y, color=CYAN):
    pygame.draw.line(screen, dim(color, 0.30), (x0, y), (x1, y), 1)
    for x in range(int(x0), int(x1), 14):
        pygame.draw.line(screen, dim(color, 0.55), (x, y), (x + 5, y), 1)


def _stat_chip(screen, rect, value, label, color):
    panel(screen, rect, (9, 13, 20), dim(color, 0.42), 6)
    pygame.draw.rect(screen, dim(color, 0.85),
                     (rect.x, rect.y + L.sy(14), L.sx(3), rect.h - L.sy(28)))
    blit_text(screen, str(value), (rect.x + L.sx(22), rect.centery),
              L.ss(32), WHITE, bold=True, mono=True, anchor="midleft")
    blit_text(screen, label, (rect.right - L.sx(18), rect.centery + L.sy(1)),
              L.ss(12), dim(color, 0.9), mono=True, anchor="midright")


def _count_chip(screen, rect, value, label, color):
    panel(screen, rect, (9, 13, 20), dim(color, 0.35), 5)
    pygame.draw.circle(screen, color, (rect.x + L.sx(20), rect.centery),
                       L.sx(5), 1)
    blit_text(screen, label, (rect.x + L.sx(38), rect.centery), L.ss(12),
              DIM, anchor="midleft")
    blit_text(screen, str(value), (rect.right - L.sx(16), rect.centery),
              L.ss(19), WHITE, bold=True, mono=True, anchor="midright")


# ---------------------------------------------------------------- 路线缩略图
def _draw_route(screen, rect, layer, t, seed_label=""):
    panel(screen, rect, (7, 10, 15), dim(CYAN, 0.22), 8)
    bracket(screen, (rect.x + 1, rect.y + 1, rect.w - 2, rect.h - 2),
            CYAN, L.sx(16), 2, 190)

    blit_text(screen, "ROUTE // LAYER 01",
              (rect.x + L.sx(22), rect.y + L.sy(16)), L.ss(12), CYAN,
              mono=True)
    commits = (layer or {}).get("commits") or []
    lanes = (layer or {}).get("lanes") or ["L1", "L2", "L3"]
    blit_text(screen, "%d COMMITS · %d LANES" % (len(commits), len(lanes)),
              (rect.right - L.sx(22), rect.y + L.sy(16)), L.ss(11), DIM2,
              mono=True, anchor="topright")
    if seed_label:
        blit_text(screen, "SEED " + seed_label,
                  (rect.right - L.sx(22), rect.y + L.sy(38)), L.ss(10),
                  dim(CYAN, 0.55), mono=True, anchor="topright")
    if not commits:
        blit_text(screen, "没有可加载的地图数据", (rect.centerx, rect.centery),
                  L.ss(14), AMBER, anchor="center")
        return

    ranks = [int(c.get("rank", 0)) for c in commits]
    rmin, rmax = min(ranks), max(ranks)
    span = max(1, rmax - rmin)

    top = rect.y + L.sy(96)
    bottom = rect.y + rect.h - L.sy(190)
    left = rect.x + L.sx(62)
    right = rect.right - L.sx(30)

    def x_of(rank):
        return left + (rank - rmin) / float(span) * (right - left)

    def node_pos(commit):
        try:
            lane_i = lanes.index(commit.get("lane"))
        except ValueError:
            lane_i = 1
        lf = (lane_i + 0.5) / float(len(lanes))
        return (x_of(int(commit.get("rank", 0))), top + lf * (bottom - top))

    pos = {c["id"]: node_pos(c) for c in commits}

    # 区 Boss 闸门：竖向虚线切开三段，顶部标注闸门
    for gate, name in ((4, "BOSS A"), (7, "BOSS B")):
        gx = x_of(gate)
        for y in range(int(top - L.sy(14)), int(bottom + L.sy(14)), L.sy(9)):
            pygame.draw.line(screen, dim(MAGENTA, 0.30), (gx, y),
                             (gx, y + L.sy(4)), 1)
        blit_text(screen, name, (gx, top - L.sy(44)), L.ss(9),
                  dim(MAGENTA, 0.75), mono=True, anchor="midtop")

    for rank in range(rmin, rmax + 1):
        x = x_of(rank)
        pygame.draw.line(screen, (14, 20, 29), (x, top - L.sy(6)),
                         (x, bottom + L.sy(8)), 1)
        blit_text(screen, str(rank), (x, top - L.sy(24)), L.ss(10), DIM2,
                  mono=True, anchor="center")

    for i, lane in enumerate(lanes):
        lf = (i + 0.5) / float(len(lanes))
        y = top + lf * (bottom - top)
        pygame.draw.line(screen, (13, 19, 27), (left - L.sx(8), y),
                         (right + L.sx(8), y), 1)
        blit_text(screen, lane, (rect.x + L.sx(18), y), L.ss(11), DIM2,
                  mono=True, anchor="midleft")

    # 边：path 细实线，rung 虚线（同 rank 相邻 lane，双向）
    for link in (layer or {}).get("links") or []:
        a = pos.get(link.get("from"))
        b = pos.get(link.get("to"))
        if not a or not b or link.get("kind") == "rung":
            continue
        pygame.draw.line(screen, dim(CYAN, 0.30), a, b, 1)
    for link in (layer or {}).get("links") or []:
        a = pos.get(link.get("from"))
        b = pos.get(link.get("to"))
        if not a or not b or link.get("kind") != "rung":
            continue
        dashed_line(screen, dim(CYAN, 0.62), a, b, dash=5, gap=5, width=1)

    # 节点
    for commit in commits:
        x, y = pos[commit["id"]]
        kind = commit.get("type")
        color = NODE_COLOR.get(kind, DIM)
        hub = kind in ("start", "boss", "guardian")
        r = L.sx(11 if hub else 8)
        if commit["id"] == (layer or {}).get("start"):
            p = 0.5 + 0.5 * math.sin(t * 2.1)
            glow(screen, x, y, L.sx(28) + p * L.sx(12), color, 0.22)
            pygame.draw.circle(screen, with_alpha(color, 80), (int(x), int(y)),
                               int(r + L.sx(7) + p * 4), 1)
        pygame.draw.circle(screen, dim(color, 0.24), (int(x), int(y)), int(r))
        pygame.draw.circle(screen, color, (int(x), int(y)), int(r),
                           2 if hub else 1)
        if hub:
            pygame.draw.circle(screen, dim(color, 0.85), (int(x), int(y)),
                               max(1, int(r - L.sx(4))))

    # 闸门 / 守卫标注：放在节点右侧，避开穿过的连线
    for commit in commits:
        kind = commit.get("type")
        if kind not in ("boss", "guardian"):
            continue
        x, y = pos[commit["id"]]
        label = "层守卫 " + commit["id"] if kind == "guardian" else "闸门 " + commit["id"]
        blit_text(screen, label, (x + L.sx(18), y - L.sy(1)), L.ss(9),
                  dim(NODE_COLOR[kind], 0.9), mono=True, anchor="midleft")

    # 分段括号：贴着图，不悬空
    bsy = bottom + L.sy(34)
    for lo, hi, label in ((1, 3, "第一段 · 3 rank"), (5, 6, "第二段 · 2 rank"),
                          (8, 9, "第三段 · 2 rank")):
        x0, x1 = x_of(lo), x_of(hi)
        pygame.draw.line(screen, dim(CYAN, 0.34), (x0, bsy), (x1, bsy), 1)
        for x in (x0, x1):
            pygame.draw.line(screen, dim(CYAN, 0.34), (x, bsy - L.sy(4)),
                             (x, bsy + L.sy(4)), 1)
        blit_text(screen, label, ((x0 + x1) / 2, bsy + L.sy(6)), L.ss(10),
                  DIM2, anchor="midtop")

    # 图例
    legend = ["start", "battle", "event", "reward", "shop", "boss", "guardian"]
    per_row = 4
    for i, kind in enumerate(legend):
        row, col = i // per_row, i % per_row
        colw = (rect.w - L.sx(48)) / float(per_row)
        cx = rect.x + L.sx(32) + col * colw
        cy = rect.bottom - L.sy(76) + row * L.sy(28)
        pygame.draw.circle(screen, NODE_COLOR[kind], (int(cx), int(cy)),
                           L.sx(4), 1)
        blit_text(screen, NODE_CN[kind], (cx + L.sx(13), cy), L.ss(11), DIM,
                  anchor="midleft")


# ---------------------------------------------------------------- 右列
def _draw_pilot(screen, rect, girl, t):
    """横向自机卡：左边立绘，右边名字 / 定位 / 台词。"""
    panel(screen, rect, (8, 11, 17), dim(girl["color"], 0.34), 8)
    bracket(screen, (rect.x + 1, rect.y + 1, rect.w - 2, rect.h - 2),
            girl["color"], L.sx(14), 2, 150)
    blit_text(screen, "PILOT // 自机", (rect.x + L.sx(18), rect.y + L.sy(12)),
              L.ss(10), DIM2, mono=True)
    blit_text(screen, girl["en"], (rect.right - L.sx(18), rect.y + L.sy(12)),
              L.ss(10), dim(girl["color"], 0.8), mono=True, anchor="topright")

    s = 2.05 * L.S
    cy = rect.bottom - L.sy(70) - 26 * s
    px = rect.x + L.sx(120)
    glow(screen, px, cy + L.sy(40), L.sx(120), girl["color"], 0.12)
    draw_girl(screen, px, cy, s, girl["color"], girl["hair"], 0, t,
              portrait=True, gid=girl["id"])

    tx = rect.x + L.sx(240)
    blit_text(screen, girl["name"], (tx, rect.y + L.sy(46)), L.ss(30),
              girl["color"], bold=True)
    blit_text(screen, "你的自机", (tx + L.sx(2), rect.y + L.sy(84)), L.ss(11),
              DIM)
    pygame.draw.line(screen, dim(girl["color"], 0.25), (tx, rect.y + L.sy(108)),
                     (rect.right - L.sx(20), rect.y + L.sy(108)), 1)
    draw_wrap(screen, girl["line"], (tx, rect.y + L.sy(126)), L.ss(12), DIM,
              rect.right - tx - L.sx(20), L.ss(18))
    blit_text(screen, "默认牌组  CUT / SWEEP / ECC",
              (tx, rect.bottom - L.sy(42)), L.ss(10), DIM2, mono=True)


def _draw_composition(screen, rect, layer, placeholder=False):
    panel(screen, rect, (8, 11, 17), dim(CYAN, 0.22), 8)
    blit_text(screen, "COMPOSITION // 本局编成",
              (rect.x + L.sx(18), rect.y + L.sy(12)), L.ss(10), DIM2, mono=True)
    counts = composition(layer)
    order = [("battle", "战斗"), ("event", "事件"), ("shop", "商店"),
             ("reward", "奖励"), ("boss", "区 BOSS"), ("guardian", "层守卫")]
    cw = (rect.w - L.sx(36) - L.sx(24)) // 3
    ch = L.sy(46)
    for i, (kind, label) in enumerate(order):
        row, col = i // 3, i % 3
        r = pygame.Rect(rect.x + L.sx(18) + col * (cw + L.sx(12)),
                        rect.y + L.sy(44) + row * (ch + L.sy(12)), cw, ch)
        _count_chip(screen, r, counts.get(kind, 0), label, NODE_COLOR[kind])

    note = "战斗接 rt_01–05；Boss 接 GC_CORE / 最终 BOSS；事件 / 商店 / 奖励暂未开放"
    if placeholder:
        note = "地图数据回退到 P0 占位图"
    pygame.draw.line(screen, dim(CYAN, 0.16), (rect.x + L.sx(18),
                                              rect.bottom - L.sy(52)),
                     (rect.right - L.sx(18), rect.bottom - L.sy(52)), 1)
    blit_text(screen, note, (rect.x + L.sx(18), rect.bottom - L.sy(38)),
              L.ss(9), dim(AMBER if placeholder else DIM2, 0.9), mono=True)
    blit_text(screen, "骨架固定 · 类型按 seed 填 · 同种子同图",
              (rect.x + L.sx(18), rect.bottom - L.sy(22)), L.ss(9), DIM2,
              mono=True)

    links = (layer or {}).get("links") or []
    paths = sum(1 for link in links if link.get("kind") != "rung")
    rungs = sum(1 for link in links if link.get("kind") == "rung")
    sx = rect.x + L.sx(18)
    blit_text(screen, "STRUCTURE // 结构", (sx, rect.y + L.sy(170)),
              L.ss(9), DIM2, mono=True)
    blit_text(screen, "%d commit · %d path · %d rung"
              % (len((layer or {}).get("commits") or []), paths, rungs),
              (sx, rect.y + L.sy(190)), L.ss(10), DIM, mono=True)
    blit_text(screen, "三段 3 / 2 / 2 · 闸门 d4 e7 · 守卫 g00",
              (sx, rect.y + L.sy(210)), L.ss(10), DIM, mono=True)


# ---------------------------------------------------------------- 入口界面
def draw_entry(screen, t, girl_id=DEFAULT_GIRL_ID, seed=0, layer=None,
               has_save=False, progress=None, placeholder=False,
               save_girl=None):
    """正式游戏入口（第一层简报）。返回可点击区域。

    坐标使用 1920×1080 设计基准，由 ``layout`` 换算到 2K。
    """
    girl = GIRL_BY_ID.get(girl_id, GIRLS[0])
    layer = layer if isinstance(layer, dict) else {}

    draw_title_bg(screen, t)
    shade = pygame.Surface((W, H), pygame.SRCALPHA)
    shade.fill((4, 6, 10, 132))
    screen.blit(shade, (0, 0))

    x0 = L.sx(104)
    blit_text(screen, "DANGLING // RUN", (x0, L.sy(56)), L.ss(15), CYAN,
              mono=True)
    blit_text(screen, "CAMPAIGN // FORMAL ENTRY", (x0, L.sy(80)), L.ss(11),
              DIM2, mono=True)

    blit_text(screen, "第一层", (x0 - L.sx(4), L.sy(96)), L.ss(84), WHITE,
              bold=True, shadow=4)
    blit_text(screen, "运行时层", (x0, L.sy(220)), L.ss(33), CYAN, bold=True)
    blit_text(screen, "RUNTIME LAYER", (x0 + L.sx(2), L.sy(262)), L.ss(12),
              DIM2, mono=True)

    _divider(screen, x0, x0 + L.sx(600), L.sy(292))
    blit_text(screen, LAW, (x0, L.sy(310)), L.ss(19), WHITE)
    blit_text(screen, QUESTION, (x0, L.sy(342)), L.ss(13), DIM)
    blit_text(screen, GUARDIAN_LINE, (x0, L.sy(368)), L.ss(12), DIM2)

    commits = layer.get("commits") or []
    boss_count = sum(1 for c in commits if c.get("type") == "boss")
    stats = [
        (len(commits), "COMMITS", CYAN),
        (len(layer.get("lanes") or []), "LANES", DIM),
        (boss_count, "区 BOSS", MAGENTA),
    ]
    for i, (value, label, color) in enumerate(stats):
        rect = pygame.Rect(x0 + i * L.sx(196), L.sy(404), L.sx(182), L.sy(56))
        _stat_chip(screen, rect, value, label, color)

    buttons = {}

    # 种子：开局前最后一次选择，地图按 seed 生成
    seed_rect = pygame.Rect(x0, L.sy(480), L.sx(600), L.sy(88))
    panel(screen, seed_rect, (9, 13, 20), dim(CYAN, 0.26), 6)
    blit_text(screen, "本局种子 // SEED", (seed_rect.x + L.sx(18),
                                          seed_rect.y + L.sy(11)), L.ss(10),
              DIM2, mono=True)
    blit_text(screen, format_seed(seed), (seed_rect.x + L.sx(16),
                                          seed_rect.y + L.sy(30)), L.ss(34),
              WHITE, bold=True, mono=True)
    blit_text(screen, "同种子同地图", (seed_rect.x + L.sx(260),
                                     seed_rect.y + L.sy(38)), L.ss(11), DIM)
    blit_text(screen, "开局后局内固定", (seed_rect.x + L.sx(260),
                                       seed_rect.y + L.sy(60)), L.ss(10), DIM2)
    buttons["reroll"] = button(
        screen, (seed_rect.right - L.sx(128), seed_rect.y + L.sy(22),
                 L.sx(108), L.sy(44)), "重掷", DIM, size=L.ss(16))

    buttons["enter"] = button(
        screen, (x0, L.sy(592), L.sx(358), L.sy(84)),
        "进入第一层", CYAN, "默认牌组 · 从 c00 出发", size=L.ss(29))

    y = L.sy(690)
    if has_save:
        sub = ""
        if progress:
            sub = "HEAD %s · GOP %d" % (progress.get("head", "?"),
                                        int(progress.get("gop", 0)))
        if isinstance(save_girl, dict) and save_girl.get("name"):
            sub = (sub + " · " if sub else "") + save_girl["name"]
        buttons["continue"] = button(
            screen, (x0, y, L.sx(358), L.sy(56)), "继续上次远征", GREEN,
            sub, size=L.ss(20))
        y += L.sy(64)
    buttons["back"] = button(screen, (x0, y, L.sx(358), L.sy(46)),
                             "返回标题", DIM, size=L.ss(16))

    hint = "Enter 开始   ·   R 重掷种子   ·   Esc 返回"
    if has_save:
        hint = "Enter 开始   ·   C 继续   ·   R 重掷   ·   Esc 返回"
    hint_y = y + L.sy(46) + L.sy(12)
    blit_text(screen, hint, (x0, hint_y), L.ss(11), DIM2, mono=True)

    # 本局目标：补住左列下半屏，也交代这一章要去哪
    goal_y = max(L.sy(812), hint_y + L.sy(26))
    goal = pygame.Rect(x0, goal_y, L.sx(600), L.sy(76))
    panel(screen, goal, (8, 11, 17), dim(AMBER, 0.22), 6)
    blit_text(screen, "OBJECTIVE // 本局目标",
              (goal.x + L.sx(16), goal.y + L.sy(9)), L.ss(9),
              dim(AMBER, 0.9), mono=True)
    blit_text(screen, OBJECTIVE, (goal.x + L.sx(16), goal.y + L.sy(26)),
              L.ss(12), DIM)
    blit_text(screen, OBJECTIVE_SUB, (goal.x + L.sx(16), goal.y + L.sy(50)),
              L.ss(10), DIM2)

    # 右上：路线缩略图（11 rank × 3 lane，横向展开）
    route = pygame.Rect(L.sx(760), L.sy(96), L.sx(1052), L.sy(540))
    _draw_route(screen, route, layer, t, format_seed(seed))

    # 右下：自机 + 本局编成
    _draw_pilot(screen, pygame.Rect(L.sx(760), L.sy(660), L.sx(516),
                                    L.sy(336)), girl, t)
    _draw_composition(screen, pygame.Rect(L.sx(1296), L.sy(660), L.sx(516),
                                          L.sy(336)), layer, placeholder)

    # 底部启动日志
    log_x, log_y = x0, goal.bottom + L.sy(28)
    lines = [
        "> mount content/maps/layer_runtime.json .... ok",
        "> generate(%d) → %d commits · %d lanes"
        % (int(seed), len(commits), len(layer.get("lanes") or [])),
        "> pilot %s · deck CUT/SWEEP/ECC · head c00" % girl["id"],
    ]
    if placeholder:
        lines.append("> content: fallback (P0 placeholder)")
    for i, line in enumerate(lines):
        blit_text(screen, line, (log_x, log_y + i * L.sy(22)), L.ss(11),
                  DIM2, mono=True)

    return buttons

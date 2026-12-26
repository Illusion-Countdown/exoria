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
from memory_run.content import expanded_maps
from memory_run.content.mapgen import generate, load_fallback
from memory_run.content.map_schema import MapError
from memory_run.ui import layout as L
from memory_run.ui.render import draw_girl, draw_wrap
from memory_run.ui.screens import button, draw_title_bg
from memory_run.ui.map_layouts import normalized_layout, variant_for_map
from memory_run.ui import redesign as R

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
OBJECTIVE = "抵达 g00，赶在全量回收之前，让某个东西指着你活下去。"
OBJECTIVE_SUB = "阵亡可回滚 3 次（REF）。"


# ---------------------------------------------------------------- 数据
def layer_for_seed(seed):
    """按 seed 生成第一层扩容地图（30 节点）；失败时回退旧 P0 占位图，保证入口永远能开。"""
    try:
        return expanded_maps.generate_default(seed, "runtime"), False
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


# ---------------------------------------------------------------- 路线缩略图
def _draw_route(screen, rect, layer, t):
    panel(screen, rect, (7, 10, 15), dim(CYAN, 0.22), 8)
    bracket(screen, (rect.x + 1, rect.y + 1, rect.w - 2, rect.h - 2),
            CYAN, L.sx(16), 2, 190)

    blit_text(screen, "ROUTE // 第一层路线",
              (rect.x + L.sx(22), rect.y + L.sy(16)), L.ss(13), CYAN,
              mono=True)
    commits = (layer or {}).get("commits") or []
    lanes = (layer or {}).get("lanes") or ["L1", "L2", "L3"]
    if not commits:
        blit_text(screen, "没有可加载的地图数据", (rect.centerx, rect.centery),
                  L.ss(14), AMBER, anchor="center")
        return

    ranks = [int(c.get("rank", 0)) for c in commits]
    rmin, rmax = min(ranks), max(ranks)
    span = max(1, rmax - rmin)

    top = rect.y + L.sy(88)
    bottom = rect.y + rect.h - L.sy(106)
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

    # 区 Boss 闸门：保留极淡的三段分界，但不再叠 gate 标题和 rank 数字。
    for gate in (4, 7):
        gx = x_of(gate)
        for y in range(int(top - L.sy(14)), int(bottom + L.sy(14)), L.sy(9)):
            pygame.draw.line(screen, dim(MAGENTA, 0.30), (gx, y),
                             (gx, y + L.sy(4)), 1)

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

    # 图例压成一行，把主要高度让给路线本身。
    legend = ["start", "battle", "event", "reward", "shop", "boss", "guardian"]
    per_row = len(legend)
    for i, kind in enumerate(legend):
        col = i
        colw = (rect.w - L.sx(48)) / float(per_row)
        cx = rect.x + L.sx(32) + col * colw
        cy = rect.bottom - L.sy(42)
        pygame.draw.circle(screen, NODE_COLOR[kind], (int(cx), int(cy)),
                           L.sx(4), 1)
        blit_text(screen, NODE_CN[kind], (cx + L.sx(13), cy), L.ss(11), DIM,
                  anchor="midleft")


# ---------------------------------------------------------------- 右列
def _draw_route_v2(screen, rect, layer, t):
    """入口右上预览：与正式地图共用五图归一化布局的缩小版。"""
    data = layer if isinstance(layer, dict) else {}
    layer_key = str(data.get("layer") or "runtime")
    layer_cn = "运行时层" if layer_key == "runtime" else "应用层"
    variant = variant_for_map(data)
    theme = R.theme_for(layer_key)
    primary = theme["primary"]
    panel(screen, rect, (7, 10, 16), dim(primary, 0.35), 8)
    bracket(screen, (rect.x + 1, rect.y + 1, rect.w - 2, rect.h - 2),
            primary, L.sx(16), 2, 190)
    # 保留精简入口既有的路线标题，层名与地图名单独靠右显示。
    layer_title = "第一层路线" if layer_key == "runtime" else "第二层路线"
    blit_text(screen, "ROUTE // %s" % layer_title,
              (rect.x + L.sx(22), rect.y + L.sy(16)), L.ss(14), primary,
              mono=True, bold=True)
    blit_text(screen, "%s · %s" % (layer_cn, variant["name"]),
              (rect.right - L.sx(22), rect.y + L.sy(16)), L.ss(14),
              dim(primary, 0.88), bold=True, anchor="topright")
    norm = normalized_layout(data)
    if not norm:
        blit_text(screen, "没有可加载的地图数据", (rect.centerx, rect.centery),
                  L.ss(14), AMBER, anchor="center")
        return
    inner = pygame.Rect(rect.x + L.sx(42), rect.y + L.sy(74),
                        rect.w - L.sx(84), rect.h - L.sy(132))
    pos = {cid: (inner.x + nx * inner.w, inner.y + ny * inner.h)
           for cid, (nx, ny) in norm.items()}

    # 用与正式地图同样的弯曲连线，仅仅是缩小并收进预览框。
    for idx, link in enumerate(data.get("links") or []):
        a = pos.get(link.get("from"))
        b = pos.get(link.get("to"))
        if not a or not b:
            continue
        dx, dy = b[0] - a[0], b[1] - a[1]
        dist = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / dist, dx / dist
        amp = min(L.sx(10), max(L.sx(3), dist * 0.13)) * (1 if idx % 2 == 0 else -1)
        c1 = (a[0] + dx * .28 + nx * amp, a[1] + dy * .28 + ny * amp)
        c2 = (a[0] + dx * .72 - nx * amp * .72, a[1] + dy * .72 - ny * amp * .72)
        pts = []
        for j in range(21):
            k = j / 20.0
            mk = 1 - k
            pts.append((mk ** 3 * a[0] + 3 * mk * mk * k * c1[0] + 3 * mk * k * k * c2[0] + k ** 3 * b[0],
                        mk ** 3 * a[1] + 3 * mk * mk * k * c1[1] + 3 * mk * k * k * c2[1] + k ** 3 * b[1]))
        col = dim(primary, 0.46 if link.get("kind") != "rung" else 0.28)
        pygame.draw.lines(screen, col, False, pts, 1)

    for commit in data.get("commits") or []:
        cid = commit.get("id")
        if cid not in pos:
            continue
        x, y = pos[cid]
        kind = commit.get("type")
        color = NODE_COLOR.get(kind, DIM)
        hub = kind in ("start", "boss", "guardian")
        r = L.sx(8 if hub else 5)
        if cid == data.get("start"):
            pulse = 0.5 + 0.5 * math.sin(t * 2.1)
            glow(screen, x, y, L.sx(18) + pulse * L.sx(7), color, 0.22)
            pygame.draw.circle(screen, with_alpha(color, 90), (int(x), int(y)),
                               int(r + L.sx(4) + pulse * 3), 1)
        pygame.draw.circle(screen, dim(color, 0.28), (int(x), int(y)), int(r))
        pygame.draw.circle(screen, color, (int(x), int(y)), int(r),
                           2 if hub else 1)
        if hub:
            pygame.draw.circle(screen, dim(color, 0.88), (int(x), int(y)),
                               max(1, int(r - L.sx(3))))
        if kind == "guardian":
            blit_text(screen, "终点", (x, y - r - L.sy(10)), L.ss(11),
                      dim(color, .95), bold=True, anchor="center")
        elif kind == "start":
            blit_text(screen, "起点", (x, y + r + L.sy(12)), L.ss(11),
                      dim(color, .95), bold=True, anchor="center")

    # 底部图例保留但压成极淡一行；主视觉交给路线形状。
    legend = ["start", "battle", "event", "reward", "shop", "boss", "guardian"]
    for i, kind in enumerate(legend):
        colw = (rect.w - L.sx(72)) / float(len(legend))
        cx = rect.x + L.sx(40) + i * colw
        cy = rect.bottom - L.sy(28)
        pygame.draw.circle(screen, NODE_COLOR[kind], (int(cx), int(cy)), L.sx(3), 1)
        blit_text(screen, NODE_CN[kind], (cx + L.sx(11), cy), L.ss(10), DIM,
                  anchor="midleft")


def _draw_pilot(screen, rect, girl, t):
    """自机横幅：保留身份、台词和起始牌组；不再塞编成/结构/日志。"""
    panel(screen, rect, (8, 11, 17), dim(girl["color"], 0.34), 8)
    bracket(screen, (rect.x + 1, rect.y + 1, rect.w - 2, rect.h - 2),
            girl["color"], L.sx(14), 2, 150)
    blit_text(screen, "自机 // PILOT", (rect.x + L.sx(20), rect.y + L.sy(14)),
              L.ss(11), DIM2, mono=True)

    s = 2.05 * L.S
    cy = rect.bottom - L.sy(66) - 26 * s
    px = rect.x + L.sx(150)
    glow(screen, px, cy + L.sy(38), L.sx(120), girl["color"], 0.12)
    draw_girl(screen, px, cy, s, girl["color"], girl["hair"], 0, t,
              portrait=True, gid=girl["id"])

    tx = rect.x + L.sx(310)
    blit_text(screen, girl["name"], (tx, rect.y + L.sy(78)), L.ss(40),
              girl["color"], bold=True)
    blit_text(screen, "默认牌组  CUT / SWEEP / ECC",
              (tx, rect.bottom - L.sy(40)), L.ss(11), DIM2, mono=True)

    # 右半屏留给自机的短台词：只放大已有的一句话，不增加新信息。
    qx = rect.x + L.sx(680)
    pygame.draw.line(screen, dim(girl["color"], 0.16),
                     (rect.x + L.sx(620), rect.y + L.sy(54)),
                     (rect.x + L.sx(620), rect.bottom - L.sy(46)), 1)
    draw_wrap(screen, "“%s”" % girl["line"], (qx, rect.y + L.sy(124)),
              L.ss(18), DIM, rect.right - qx - L.sx(36), L.ss(28))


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
    blit_text(screen, "DANGLING // RUN", (x0, L.sy(58)), L.ss(13), CYAN,
              mono=True)
    blit_text(screen, "第一层", (x0 - L.sx(4), L.sy(88)), L.ss(84), WHITE,
              bold=True, shadow=4)
    blit_text(screen, "运行时层", (x0, L.sy(214)), L.ss(33), CYAN, bold=True)

    _divider(screen, x0, x0 + L.sx(600), L.sy(286))
    blit_text(screen, LAW, (x0, L.sy(302)), L.ss(20), WHITE)
    if placeholder:
        blit_text(screen, "地图数据回退为占位图", (x0, L.sy(338)),
                  L.ss(12), AMBER)

    buttons = {}

    # 种子：开局前最后一次选择，地图按 seed 生成。
    seed_rect = pygame.Rect(x0, L.sy(436), L.sx(600), L.sy(82))
    panel(screen, seed_rect, (9, 13, 20), dim(CYAN, 0.26), 6)
    blit_text(screen, "本局种子", (seed_rect.x + L.sx(18),
                                   seed_rect.y + L.sy(9)), L.ss(11),
              DIM2, mono=True)
    blit_text(screen, format_seed(seed), (seed_rect.x + L.sx(16),
                                          seed_rect.y + L.sy(29)), L.ss(34),
              WHITE, bold=True, mono=True)
    blit_text(screen, "同种子同图", (seed_rect.x + L.sx(268),
                                     seed_rect.y + L.sy(42)), L.ss(11), DIM)
    buttons["reroll"] = button(
        screen, (seed_rect.right - L.sx(122), seed_rect.y + L.sy(19),
                 L.sx(104), L.sy(44)), "重掷", DIM, size=L.ss(16))

    y = seed_rect.bottom + L.sy(16)
    buttons["enter"] = button(
        screen, (x0, y, L.sx(358), L.sy(84)),
        "进入第一层", CYAN, "默认牌组 · 从 c00 出发", size=L.ss(28))
    y = buttons["enter"].bottom + L.sy(12)

    if has_save:
        bits = []
        if isinstance(save_girl, dict) and save_girl.get("name"):
            bits.append(save_girl["name"])
        head = (progress or {}).get("head")
        if head:
            bits.append("已到 " + str(head))
        sub = " · ".join(bits) if bits else "读取上次进度"
        buttons["continue"] = button(
            screen, (x0, y, L.sx(358), L.sy(58)), "继续上次远征", GREEN,
            sub, size=L.ss(20))
        y = buttons["continue"].bottom + L.sy(10)

    buttons["back"] = button(screen, (x0, y, L.sx(358), L.sy(48)),
                             "返回标题", DIM, size=L.ss(16))
    hint = "Enter 开始   ·   R 重掷种子   ·   Esc 返回"
    if has_save:
        hint = "Enter 开始   ·   C 继续   ·   R 重掷   ·   Esc 返回"
    hint_y = buttons["back"].bottom + L.sy(16)
    blit_text(screen, hint, (x0, hint_y), L.ss(11), DIM2, mono=True)

    # 本局目标：只保留一句目标 + 一句复活规则。
    goal_y = max(L.sy(812), hint_y + L.sy(42))
    goal = pygame.Rect(x0, goal_y, L.sx(600), L.sy(92))
    panel(screen, goal, (8, 11, 17), dim(AMBER, 0.22), 6)
    blit_text(screen, "本局目标", (goal.x + L.sx(16), goal.y + L.sy(11)),
              L.ss(12), dim(AMBER, 0.95), mono=True)
    blit_text(screen, OBJECTIVE, (goal.x + L.sx(16), goal.y + L.sy(36)),
              L.ss(14), DIM)
    blit_text(screen, OBJECTIVE_SUB, (goal.x + L.sx(16), goal.y + L.sy(65)),
              L.ss(11), DIM2)

    # 右上：路线缩略图（11 rank × 3 lane）。
    route = pygame.Rect(L.sx(760), L.sy(96), L.sx(1052), L.sy(540))
    _draw_route_v2(screen, route, layer, t)

    # 右下：一条宽的自机横幅，取代原先两列「自机 + 编成」密集信息。
    _draw_pilot(screen, pygame.Rect(L.sx(760), L.sy(660), L.sx(1052),
                                    L.sy(336)), girl, t)

    return buttons

# -*- coding: utf-8 -*-
"""正式游戏入口：自机档案 + 主线剧情 + 种子/出发。

画面沿用标题界面的语言：深色底、青色网格、引用图背景、硬边面板。
正式入口不再预览地图路线；出发前只展示这次远征的大体故事、所选
AI 娘的大幅立绘与战斗特性，底部轮播一条「现在可以公布的情报」。

数据侧只读：

- ``memory_run.content.expanded_maps.generate_default(seed, "runtime")``：
  30 节点扩容骨架 + 按 seed 填类型
- ``memory_run.content.map_schema``：加载 / 校验
- ``memory_run.content.avatars``：自机立绘、基础数值与配色
- ``memory_run.content.GIRL_BASE_STATS``：两名可选自机共用的基础面板

本模块不写规则、不结算、不碰 battle；接入由 ``ui/app.py`` 完成。
"""
import random

import pygame

from memory_run.const import (
    W, H, CYAN, DIM, DIM2, WHITE, AMBER, GREEN, dim, glow, blit_text,
    bracket, panel,
)
from memory_run.content import (
    GIRL_BY_ID, GIRLS, DEFAULT_GIRL_ID, GIRL_BASE_STATS,
)
from memory_run.content import expanded_maps
from memory_run.content.mapgen import load_fallback
from memory_run.content.map_schema import MapError
from memory_run.ui import layout as L
from memory_run.ui.render import draw_girl, draw_wrap
from memory_run.ui.screens import button, draw_title_bg

# 章内文案：来自 docs/worldbuilding 设定总稿「第一章 · 运行时层」。
LAW = "法则：无人引用即消失。"

# 主线简报：只说这一局大体会走过什么，不改任何机制/数值。
MAIN_STORY = (
    "这台机器正在换班：应用退出，内存被逐页回收；只有提交过的历史还亮着。",
    "你是被写进这里的 AI 娘，从运行时层的 c00 出发。穿过事件、商店与战斗，\n"
    "越过层守卫，再深入应用 / 运行时混合层，直到最终审核「梁文峰」。",
    "赶在全量回收之前，把断掉的引用接回去：剪断、链接、改写引用图，\n"
    "让某个东西仍然指着你。你只有 3 次 REF 回滚。",
)
INTEL_PREFIX = "现在可以公布的情报:"
INTEL_ROTATE_S = 8.0

# 「现在可以公布的情报」候选。全部只取当前内容/世界观里的事实或小提示；
# 用进入时的种子洗牌后按 8 秒轮播，不依赖网络，也不占战斗状态。
INTEL_TIPS = (
    "悬垂：已经没有人引用，却还没来得及被清走的对象。",
    "运行时层的法则：无人引用即消失。",
    "REF 是本局的回滚次数；阵亡消耗 1 次，3 次用尽后远征终止。",
    "玩家持有的 LINK 不占目标 refcount，但能让它停火并替你分担伤害。",
    "弱引用不计入 refcount；剪断 STRONG 入边，才会触发引用归零的连锁回收。",
    "工作内存不是第三条血条，而是内存网格里还没有被卡牌占住的空格。",
    "卡牌占的格数，就是它在这套内存里的体积。",
    "画质降到低档，敌人和弹道会变慢，但画面也会开始模糊。",
    "第一次层守卫突破后，你会带着同一套牌组进入应用 / 运行时混合层，最大 HP +10 并回满。",
    "同一个种子会长出同一张地图；不满意可以在出发前重掷。",
    "全量回收不会给任何人面子：在它开始前，让某个东西依然引用你。",
    "这台机器不是在死去，它只是在换班；所有东西都在被回收，只有提交过的历史还在。",
    "CUT 只剪引用边；对象是不是还活着，要看你有没有剪掉它最后的 STRONG 入边。",
    "每张卡都来自内存中的一条指令碎片，打出前先读清它的目标。",
    "奖励房和事件房不一定要打：先看代价，再拿收益。",
    "正式远征的第一层有 30 个提交节点；路不是一条直线。",
)

# 可选 AI 娘的「大体技能」。文案只描述当前已实装的特性（不新增规则）。
PILOT_KITS = {
    "deepseek": {
        "name": "深度思考",
        "en": "DEEP THINK",
        "tag": "小蓝鲸同行",
        "lines": (
            "小蓝鲸会跟着你。充能 5 秒后自动冲撞一名敌人，\n"
            "造成 24 点非致命伤害（至少留 1 HP）。",
            "每击倒或 GC 一名敌人，充能时间 -1 秒；每名敌人只算一次，\n"
            "命中后重新充能。",
        ),
    },
    "claude": {
        "name": "未完待续",
        "en": "TO BE CONTINUED",
        "tag": "续写副本",
        "lines": (
            "按 3~4 步「P / C」顺序行动：P = 普攻，C = 出牌；\n"
            "每一步对上位置，才会推进连招。",
            "完成连招后，最后一张 C 位基础牌变成「续写」副本：\n"
            "按 Q 选中再打一次，不占手牌，仍耗工作内存。",
        ),
    },
}
GENERIC_KIT = {
    "name": "共通自机",
    "en": "COMMON KIT",
    "tag": "专属特性未开放",
    "lines": (
        "当前版本的可选自机为 DeepSeek / Claude；在标题界面切换。",
    ),
}


# ---------------------------------------------------------------- 数据
def layer_for_seed(seed):
    """按 seed 生成第一层扩容地图（30 节点）；失败时回退旧 P0 占位图。"""
    try:
        return expanded_maps.generate_default(seed, "runtime"), False
    except MapError:
        try:
            return load_fallback(), True
        except MapError:
            return None, True


def composition(layer):
    """本局编成：各类型节点数量（不含起点）。入口不再展示，数据接口保留。"""
    counts = {}
    for commit in (layer or {}).get("commits", []):
        kind = commit.get("type")
        if not kind or kind == "start":
            continue
        counts[kind] = counts.get(kind, 0) + 1
    return counts


def format_seed(seed):
    return "#%06d" % int(seed or 0)


def pilot_kit(girl):
    """返回当前自机的技能说明；未开放角色给共通回退，不伪造专属技能。"""
    gid = str((girl or {}).get("id") or "")
    return PILOT_KITS.get(gid, GENERIC_KIT)


def intel_order(seed):
    """同一入口种子得到同一份随机播放顺序（测试/截图可复现）。"""
    order = list(range(len(INTEL_TIPS)))
    random.Random((int(seed or 0) + 1) * 2654435761 ^ 0x294A11).shuffle(order)
    return tuple(order)


def intel_for_time(t, seed=0):
    """按时间槽返回 (文案, 槽位, 编号)。每个槽 8 秒，洗牌顺序整轮不重复。"""
    slot = max(0, int(max(0.0, float(t or 0.0)) // INTEL_ROTATE_S))
    order = intel_order(seed)
    idx = order[slot % len(order)]
    return INTEL_TIPS[idx], slot, idx


# ---------------------------------------------------------------- 原语
def _divider(screen, x0, x1, y, color=CYAN):
    pygame.draw.line(screen, dim(color, 0.30), (x0, y), (x1, y), 1)
    for x in range(int(x0), int(x1), 14):
        pygame.draw.line(screen, dim(color, 0.55), (x, y), (x + 5, y), 1)


# ---------------------------------------------------------------- 自机档案
def _draw_pilot(screen, rect, girl, t):
    """大幅自机立绘 + 当前可选角色的真实战斗特性（不再塞地图预览）。"""
    accent = girl["color"]
    kit = pilot_kit(girl)
    panel(screen, rect, (8, 11, 17), dim(accent, 0.42), 8)
    bracket(screen, (rect.x + 1, rect.y + 1, rect.w - 2, rect.h - 2),
            accent, L.sx(18), 2, 180)

    blit_text(screen, "自机档案 // PILOT", (rect.x + L.sx(28), rect.y + L.sy(20)),
              L.ss(13), accent, mono=True)
    blit_text(screen, "SELECTED AI", (rect.right - L.sx(28), rect.y + L.sy(20)),
              L.ss(11), DIM2, mono=True, anchor="topright")

    # 左半：把选择的 AI 娘立绘放大；底部仍留出面板呼吸位。
    s = 3.42 * L.S
    cx = rect.x + L.sx(258)
    bottom = rect.bottom - L.sy(48)
    cy = bottom - 26 * s
    glow(screen, cx, cy + L.sy(160), L.sx(168), accent, 0.11)
    # 立绘脚下的全息底座：两圈很淡的椭圆弧，不挡角色。
    for k in range(2):
        rr = pygame.Rect(cx - L.sx(142 - k * 24), bottom - L.sy(19 - k * 8),
                         L.sx((284 - k * 48) * 2), L.sy(46 - k * 16))
        pygame.draw.ellipse(screen, dim(accent, 0.30 - k * 0.08), rr, 1)
    draw_girl(screen, cx, cy, s, accent, girl["hair"], 0, t,
              portrait=True, gid=girl["id"])
    blit_text(screen, "READY // 自机就绪", (cx, rect.bottom - L.sy(23)),
              L.ss(11), dim(accent, 0.90), mono=True, anchor="center")

    # 右半：名字 / 台词 / 战斗特性。
    div_x = rect.x + L.sx(510)
    pygame.draw.line(screen, dim(accent, 0.22),
                     (div_x, rect.y + L.sy(84)),
                     (div_x, rect.bottom - L.sy(36)), 1)
    tx = rect.x + L.sx(540)
    right = rect.right - L.sx(32)
    name_r = blit_text(screen, girl["name"], (tx, rect.y + L.sy(56)),
                       L.ss(47), accent, bold=True)
    quote_r = blit_text(screen, "“%s”" % girl["line"],
                        (tx, name_r.bottom + L.sy(14)), L.ss(19), DIM)
    line_y = quote_r.bottom + L.sy(18)
    pygame.draw.line(screen, dim(accent, 0.24), (tx, line_y), (right, line_y), 1)

    kit_label = blit_text(screen, "战斗特性 // KIT", (tx, line_y + L.sy(14)),
                          L.ss(13), dim(accent, 0.92), mono=True)
    kit_r = blit_text(screen, kit["name"], (tx, kit_label.bottom + L.sy(7)),
                      L.ss(31), WHITE, bold=True)
    blit_text(screen, kit["tag"], (right, kit_label.bottom + L.sy(20)),
              L.ss(14), accent, anchor="topright")
    blit_text(screen, kit["en"], (right, kit_label.bottom + L.sy(44)),
              L.ss(10), DIM2, mono=True, anchor="topright")

    yy = kit_r.bottom + L.sy(9)
    maxw = right - tx - L.sx(36)
    for i, line in enumerate(kit["lines"]):
        blit_text(screen, "%02d" % (i + 1), (tx, yy + L.sy(2)), L.ss(12),
                  dim(accent, 0.95), mono=True)
        used = draw_wrap(screen, line, (tx + L.sx(32), yy), L.ss(16),
                         (220, 232, 242), maxw, L.ss(27))
        yy += used + L.sy(8)

    # 底部：通用配置 + 基础面板 + 默认牌组。与小蓝鲸/连招无关的共用事实。
    foot_y = rect.bottom - L.sy(150)
    pygame.draw.line(screen, dim(accent, 0.22), (tx, foot_y), (right, foot_y), 1)
    blit_text(screen, "通用配置 // LOADOUT", (tx, foot_y + L.sy(14)),
              L.ss(12), dim(accent, 0.90), mono=True)
    stats = "HP %d   ·   移速 %d   ·   内存 5×4   ·   工作回复 %g秒/点" % (
        int(GIRL_BASE_STATS["hp"]), int(GIRL_BASE_STATS["speed"]),
        float(GIRL_BASE_STATS["regen"]))
    blit_text(screen, stats, (tx, foot_y + L.sy(43)), L.ss(16), WHITE)
    blit_text(screen, "默认牌组  CUT / STRIKE / SHIELD（初始 3 张，可扩容与合成 ++）",
              (tx, foot_y + L.sy(75)), L.ss(14), DIM, mono=True)


# ---------------------------------------------------------------- 主线剧情
def _draw_story(screen, rect):
    panel(screen, rect, (12, 11, 9), dim(AMBER, 0.36), 8)
    bracket(screen, (rect.x + 1, rect.y + 1, rect.w - 2, rect.h - 2),
            AMBER, L.sx(14), 2, 160)
    blit_text(screen, "主线剧情 // 本局简报",
              (rect.x + L.sx(20), rect.y + L.sy(13)), L.ss(13), AMBER,
              bold=True, mono=True)
    blit_text(screen, "MAIN STORY", (rect.right - L.sx(20), rect.y + L.sy(15)),
              L.ss(10), DIM2, mono=True, anchor="topright")
    y = rect.y + L.sy(45)
    maxw = rect.w - L.sx(40)
    for i, para in enumerate(MAIN_STORY):
        color = AMBER if i == len(MAIN_STORY) - 1 else WHITE
        used = draw_wrap(screen, para, (rect.x + L.sx(20), y),
                         L.ss(15), color, maxw, L.ss(25))
        y += used + L.sy(2)


# ---------------------------------------------------------------- 情报条
def _draw_intel(screen, rect, t, seed):
    tip, slot, idx = intel_for_time(t, seed)
    panel(screen, rect, (8, 12, 18), dim(CYAN, 0.25), 6)
    cy = rect.centery
    pr = blit_text(screen, INTEL_PREFIX, (rect.x + L.sx(24), cy),
                   L.ss(16), AMBER, bold=True, anchor="midleft")
    blit_text(screen, tip, (pr.right + L.sx(16), cy), L.ss(16), WHITE,
              anchor="midleft")
    total = len(INTEL_TIPS)
    blit_text(screen, "INTEL  %02d / %02d" % (slot % total + 1, total),
              (rect.right - L.sx(24), cy), L.ss(11), DIM2, mono=True,
              anchor="midright")
    return tip


# ---------------------------------------------------------------- 入口界面
def draw_entry(screen, t, girl_id=DEFAULT_GIRL_ID, seed=0, layer=None,
               has_save=False, progress=None, placeholder=False,
               save_girl=None):
    """正式游戏入口：自机档案、主线剧情、种子与出发按钮。

    ``layer`` 仍由 App 生成（出发后正是这张图），但本页不再画路线预览。
    坐标使用 1920×1080 设计基准，由 ``layout`` 换算到 2K。
    """
    girl = GIRL_BY_ID.get(girl_id, GIRLS[0])
    # 不在这里消费 layer 的地图数据；保留参数供 app / 回调与旧调用兼容。

    draw_title_bg(screen, t)
    shade = pygame.Surface((W, H), pygame.SRCALPHA)
    shade.fill((4, 6, 10, 132))
    screen.blit(shade, (0, 0))

    x0 = L.sx(104)
    blit_text(screen, "DANGLING // RUN", (x0, L.sy(58)), L.ss(13), CYAN,
              mono=True)
    blit_text(screen, "正式远征", (x0 - L.sx(4), L.sy(85)), L.ss(84), WHITE,
              bold=True, shadow=4)
    blit_text(screen, "第一层 · 运行时层", (x0, L.sy(214)), L.ss(33), CYAN,
              bold=True)

    _divider(screen, x0, x0 + L.sx(600), L.sy(286))
    blit_text(screen, LAW, (x0, L.sy(302)), L.ss(20), WHITE)

    # 左侧主线简报取代旧的两行目标；右侧留出大幅自机立绘。
    _draw_story(screen, pygame.Rect(x0, L.sy(346), L.sx(600), L.sy(200)))

    buttons = {}

    # 种子：开局前最后一次选择，地图按 seed 生成。
    seed_rect = pygame.Rect(x0, L.sy(562), L.sx(600), L.sy(82))
    panel(screen, seed_rect, (9, 13, 20), dim(CYAN, 0.26), 6)
    blit_text(screen, "本局种子", (seed_rect.x + L.sx(18),
                                   seed_rect.y + L.sy(9)), L.ss(11),
              DIM2, mono=True)
    blit_text(screen, format_seed(seed), (seed_rect.x + L.sx(16),
                                          seed_rect.y + L.sy(29)), L.ss(34),
              WHITE, bold=True, mono=True)
    seed_note = "占位地图 · 可重掷" if placeholder else "同种子同图"
    blit_text(screen, seed_note, (seed_rect.x + L.sx(268),
                                  seed_rect.y + L.sy(42)), L.ss(11),
              AMBER if placeholder else DIM)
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

    # 右半屏：自机档案。原地图路线预览已整体移除。
    _draw_pilot(screen, pygame.Rect(L.sx(760), L.sy(96), L.sx(1052),
                                    L.sy(840)), girl, t)

    # 最下方：随机播放「现在可以公布的情报」。
    _draw_intel(screen, pygame.Rect(x0, L.sy(966), L.sx(1708), L.sy(78)),
                t, seed)

    return buttons

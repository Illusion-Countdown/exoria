# -*- coding: utf-8 -*-
"""林海远征入口：自机档案 + 主线剧情 + 扩充情报轮播。

遵循官方世界观 v2.0（docs/worldbuilding/WORLDBUILDING.md）：
- 梦幻、温馨而鲜活的计算机二次元世界；
- Git 分支林海是核心冒险地形，与目录城邦、内存群岛、容器温室、数据包云桥并存；
- DeepSeek 是唯一转生者（玩家本人）；Claude 是唯一可操控的原生 AI 娘同伴；
- 入口采用饱满双栏布局（无大片留白、增大正文字号、每次出发自动随机路线）。

本模块不写规则、不结算、不碰 battle；接入由 ``ui/app.py`` 完成。
"""
import math
import random

import pygame

from memory_run.const import (
    W, H, CYAN, DIM, DIM2, WHITE, AMBER, GREEN, dim, mix, glow, blit_text,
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

MODE_TITLE = "林海远征"
MODE_EYEBROW = "EXORIA  //  GIT BRANCHING WILDS"
LAW = "法则：无人引用即消失。"

# 主线简报：贴合官方世界观 v2.0（保留全部关键局内目标与层推进信息）。
MAIN_STORY = (
    "在这片梦幻而鲜活的计算机世界里，目录城邦与内存群岛本该宁静明亮；直到「失联雾潮」在 Git 分支林海蔓延，恶意掠夺者与误入歧途的 AI 趁势兴风作浪。",
    "原本是现实人类的你意外转生到 DeepSeek 身上并接管了意识：承接原身的羁绊，从运行时层 c00 出发，穿越随机奇遇与强敌，击破昔日劲敌「Gemini（双子形态）」，再直面铁面清算官「梁文峰」。",
    "用剪断、链接与改写引用图瓦解恶意绑定、清算失控威胁。你开局自带 1 枚稀缺 REF 免死锚点与 1 次 MERGE 分支合并——出发吧，把光亮与秩序重新连回这片林海。",
)
INTEL_PREFIX = "现在可以公布的情报:"
INTEL_ROTATE_S = 8.0

# 扩充后的情报轮播池（28 条）：融合新世界观、角色、原创职业、地形与实战技巧。
INTEL_TIPS = (
    "悬垂：在失联雾潮中松脱了引用光丝、尚未被温和回收带走的存在。",
    "运行时层的法则：无人引用即消失。",
    "你原本是现实人类，转生到 DeepSeek 身上接管了意识，也承接了她在这个世界的全部人际羁绊。",
    "Claude 是契约书阁的原生 AI 娘，也是当前唯一可由你操控的同伴角色。",
    "Qwen、GLM、GPT、Grok、MiniMax 等皆为原生 AI 娘，立场涵盖盟友、中立竞争乃至敌对。",
    "Git 分支林海只是世界地形之一；平时大家生活在目录城邦、内存群岛与容器温室里。",
    "失联雾潮并非恶魔入侵，而是常规回收潮汐紊乱引发的引用松脱与连锁焦虑。",
    "林海中的敌人并非全是迷途者——也有趁雾潮掠夺内存的恶意反派与走向极端的危险 AI。",
    "误入歧途的原生 AI「Gemini」以双子形态守在第一层尽头；除此与梁文峰外，途中强敌皆随机遭遇。",
    "第二层固定守卫「梁文峰」绝对正直却毫不留情，会用 Mark / Sweep / Compact 严酷清算你的引用债务。",
    "并行晶核铸造师「黄仁勋」爱穿流光皮衣，在工坊里打磨为世界供能的算力晶核。",
    "「奥特曼」「达里奥」「皮查伊」也以数据化身活跃于城邦蓝图、协议公证与星港航道。",
    "若在林海偶遇「迪巴格」（断点调试），这位断点巡检官正沿着分支追查雾潮源头。",
    "键值典藏师「哈希」（哈希表）能 O(1) 瞬取奇珍，但偶尔会因哈希碰撞请你开盲盒。",
    "概率星象师「布隆」（布隆过滤器）说没有陷阱时百分百可信，说有宝藏时略带玄机。",
    "热更织码师「阿帕」（热补丁）能在不停机时把你的卡牌缝补升级为 ++ 形态。",
    "时间显影师「思奈普」（状态快照）和纸带学者「图尔」（图灵机）常在分支路口现身。",
    "林海交汇处的「帧率缓冲馆」由「巴菲」（缓冲区）主理，按先来后到奉上能量特饮。",
    "REF 是稀缺免死锚点（开局赠送 1 枚，上限 2 枚）：战斗中致命一击会原地抢救并清弹幕，归零后再倒下即退回城邦结束本局。",
    "在地图上使用 MERGE 可跨支线合并连通节点并掷出随机增益（35% 概率伴生轻度合并冲突）；REVERT 可单步撤销刚结算的节点。",
    "玩家持有的 LINK 不占目标 refcount，但能温柔安抚它停火并替你分担伤害。",
    "弱引用不计入 refcount；剪断 STRONG 强引用入边，才会触发引用归零的连锁回收。",
    "工作内存不是第三条血条，而是随身内存页框里还没有被卡牌占住的发光空格。",
    "卡牌占的格数，就是它在你内存页框里的体积；整备时按 R 可旋转卡牌方向。",
    "画质降到低档，敌人和弹道都会变慢，但视野也会像起雾一样逐渐变得柔和模糊。",
    "通过双子猫灵的测验后，你会带着同一套牌组进入应用层，最大 HP 提升并回满状态。",
    "每一次从这里出发都会自动随机生成全新的 Git 分支路线，奇遇与商店重新排布。",
    "CUT 只剪引用边；对象是否离场，要看你有没有剪掉它最后一条 STRONG 强引用入边。",
    "卡牌其实是存着功能代码的小芯片；两张同名牌合并会自动去掉重复代码，免费升级成 ++。",
    "高阶 AI 娘天生带插件槽，能装上黄仁勋工坊、桑德温室、达里奥书阁和林海黑市打造的各种插件。",
    "标题居室里挂在墙面电路上的绿萝来自人类世界——这里的其他人都不认识，是转生后的 DeepSeek 凭记忆投射出来的装饰。",
    "林海远征第一层有 30 个提交节点；事件、商店与奖励房先权衡代价再做选择。",
)

# 自机身份副标（呼应世界观 v2.0）
PILOT_ROLES = {
    "deepseek": ("人类转生 · 接管 DeepSeek 意识", "HUMAN SOUL // DEEPSEEK"),
    "claude": ("原生 AI 娘 · 契约书阁同伴", "PLAYABLE NATIVE AI"),
}

# 可选 AI 娘的战斗特性文案（只描述当前已实装特性）。
PILOT_KITS = {
    "deepseek": {
        "name": "深度思考",
        "en": "DEEP THINK",
        "tag": "小蓝鲸同行",
        "lines": (
            "小蓝鲸会一直跟着你。充能 5 秒后自动冲撞一名敌人，造成 24 点非致命伤害（至少留 1 HP）。",
            "每击倒或 GC 一名敌人，充能时间 -1 秒；每名敌人只算一次，命中后立刻重新充能。",
        ),
    },
    "claude": {
        "name": "未完待续",
        "en": "TO BE CONTINUED",
        "tag": "续写副本",
        "lines": (
            "按 3~4 步「P / C」顺序行动：P = 普攻，C = 出牌；每一步对上位置，才会推进连招进度。",
            "完成连招后，最后一张 C 位基础牌变成「续写」副本：按 Q 选中再打一次，不占手牌，仍耗工作内存。",
        ),
    },
}
GENERIC_KIT = {
    "name": "共通自机",
    "en": "COMMON KIT",
    "tag": "专属特性未开放",
    "lines": (
        "当前版本的可选自机为 DeepSeek / Claude；可在标题界面切换。",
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
    for x in range(int(x0), int(x1), 16):
        pygame.draw.line(screen, dim(color, 0.58), (x, y), (x + 6, y), 1)


def _stat_pill(screen, rect, label, value, accent):
    panel(screen, rect, (11, 17, 27), dim(accent, 0.32), L.ss(7))
    blit_text(screen, label, (rect.x + L.sx(14), rect.y + L.sy(10)),
              L.ss(12), DIM, mono=True)
    blit_text(screen, value, (rect.x + L.sx(14), rect.y + L.sy(31)),
              L.ss(19), WHITE, bold=True)


# ---------------------------------------------------------------- 自机档案
def _draw_pilot(screen, rect, girl, t):
    """饱满双区自机档案：大幅居中梦幻立绘 + 大字战斗特性卡片 + 四格通用配置。"""
    accent = girl["color"]
    gid = str(girl.get("id") or "")
    kit = pilot_kit(girl)
    role_cn, role_en = PILOT_ROLES.get(gid, ("READY // 自机就绪", "SELECTED AI"))

    panel(screen, rect, (8, 12, 20), dim(accent, 0.45), L.ss(10))
    bracket(screen, (rect.x + 1, rect.y + 1, rect.w - 2, rect.h - 2),
            accent, L.sx(20), 2, 195)

    # 顶栏标签
    blit_text(screen, "自机档案 // PILOT", (rect.x + L.sx(28), rect.y + L.sy(20)),
              L.ss(14), accent, bold=True, mono=True)
    blit_text(screen, role_en, (rect.right - L.sx(28), rect.y + L.sy(21)),
              L.ss(12), DIM2, mono=True, anchor="topright")
    pygame.draw.line(screen, dim(accent, 0.22),
                     (rect.x + L.sx(24), rect.y + L.sy(50)),
                     (rect.right - L.sx(24), rect.y + L.sy(50)), 1)

    # ---- 左半：大幅立绘舞台（放大比例并垂直舒展，彻底消除头顶空洞）
    stage_w = L.sx(446)
    cx = rect.x + stage_w // 2
    stage_cy = rect.y + L.sy(440)
    # 梦幻柔和背景光晕与淡环
    glow(screen, cx, stage_cy + L.sy(16), L.sx(210), accent, 0.14)
    glow(screen, cx, stage_cy - L.sy(130), L.sx(145), mix(accent, WHITE, 0.35), 0.06)
    ring_r = pygame.Rect(cx - L.sx(186), stage_cy - L.sy(240), L.sx(372), L.sy(372))
    pygame.draw.ellipse(screen, dim(accent, 0.16), ring_r, 1)
    # 几枚漂浮微光粒子，增加计算机梦幻感
    for k in range(5):
        ang = t * 0.45 + k * 1.25
        px = cx + int(math.cos(ang) * L.sx(156))
        py = stage_cy - L.sy(40) + int(math.sin(ang * 1.3) * L.sy(210))
        pygame.draw.circle(screen, dim(accent, 0.48), (px, py), max(2, L.ss(3)))

    s = 4.28 * L.S
    bottom = rect.bottom - L.sy(84)
    cy = bottom - 26 * s
    # 立绘脚下全息光环底座
    for k in range(2):
        rr = pygame.Rect(cx - L.sx(168 - k * 32), bottom - L.sy(22 - k * 8),
                         L.sx((168 - k * 32) * 2), L.sy(48 - k * 16))
        pygame.draw.ellipse(screen, dim(accent, 0.34 - k * 0.10), rr, 1)
    draw_girl(screen, cx, cy, s, accent, girl["hair"], 0, t,
              portrait=True, gid=gid)

    # 底部身份铭牌（明确唯一转生者 / 原生可控同伴定位）
    badge_r = pygame.Rect(cx - L.sx(172), rect.bottom - L.sy(64), L.sx(344), L.sy(42))
    panel(screen, badge_r, (12, 20, 32), dim(accent, 0.60), L.ss(10))
    blit_text(screen, role_cn, badge_r.center, L.ss(15),
              mix(accent, WHITE, 0.45), bold=True, anchor="center")

    # ---- 右半：档案详情（名字 / 台词 / 战斗特性卡片 / 四格通用配置）
    div_x = rect.x + stage_w
    pygame.draw.line(screen, dim(accent, 0.24),
                     (div_x, rect.y + L.sy(68)),
                     (div_x, rect.bottom - L.sy(28)), 1)
    tx = div_x + L.sx(28)
    right = rect.right - L.sx(28)
    col_w = right - tx

    name_r = blit_text(screen, girl["name"], (tx, rect.y + L.sy(68)),
                       L.ss(54), accent, bold=True)
    quote_r = blit_text(screen, "“%s”" % girl["line"],
                        (tx, name_r.bottom + L.sy(14)), L.ss(20),
                        (204, 218, 232))

    # 战斗特性内嵌玻璃卡（消除中段大面积空隙，大字易读）
    kit_top = quote_r.bottom + L.sy(22)
    kit_box = pygame.Rect(tx, kit_top, col_w, L.sy(362))
    panel(screen, kit_box, (11, 18, 29), dim(accent, 0.34), L.ss(10))
    kx = kit_box.x + L.sx(22)
    kright = kit_box.right - L.sx(22)

    kit_label = blit_text(screen, "战斗特性 // KIT", (kx, kit_box.y + L.sy(18)),
                          L.ss(14), dim(accent, 0.95), bold=True, mono=True)
    kit_r = blit_text(screen, kit["name"], (kx, kit_label.bottom + L.sy(8)),
                      L.ss(34), WHITE, bold=True)
    # 右上标签胶囊
    tag_w = max(L.sx(118), L.sx(len(kit["tag"]) * 18 + 30))
    tag_r = pygame.Rect(kright - tag_w, kit_box.y + L.sy(24), tag_w, L.sy(32))
    panel(screen, tag_r, (14, 26, 40), dim(accent, 0.65), L.ss(8))
    blit_text(screen, kit["tag"], tag_r.center, L.ss(15), accent,
              bold=True, anchor="center")
    blit_text(screen, kit["en"], (kright, tag_r.bottom + L.sy(8)),
              L.ss(11), DIM2, mono=True, anchor="topright")

    pygame.draw.line(screen, dim(accent, 0.22),
                     (kx, kit_r.bottom + L.sy(14)),
                     (kright, kit_r.bottom + L.sy(14)), 1)

    yy = kit_r.bottom + L.sy(26)
    maxw = kright - kx - L.sx(38)
    for i, line in enumerate(kit["lines"]):
        blit_text(screen, "%02d" % (i + 1), (kx, yy + L.sy(3)), L.ss(14),
                  accent, bold=True, mono=True)
        used = draw_wrap(screen, line, (kx + L.sx(36), yy), L.ss(19),
                         (226, 236, 246), maxw, L.ss(31))
        yy += used + L.sy(16)

    # 底部：通用配置 // LOADOUT（2×2 清晰数值块 + 默认牌组条）
    foot_y = kit_box.bottom + L.sy(22)
    blit_text(screen, "通用配置 // LOADOUT", (tx, foot_y),
              L.ss(14), dim(accent, 0.92), bold=True, mono=True)

    gap = L.sx(12)
    pw = (col_w - gap) // 2
    ph = L.sy(64)
    row1_y = foot_y + L.sy(28)
    row2_y = row1_y + ph + L.sy(10)
    _stat_pill(screen, pygame.Rect(tx, row1_y, pw, ph),
               "MAX HP", "%d" % int(GIRL_BASE_STATS["hp"]), accent)
    _stat_pill(screen, pygame.Rect(tx + pw + gap, row1_y, pw, ph),
               "MOVE SPEED", "%d" % int(GIRL_BASE_STATS["speed"]), accent)
    _stat_pill(screen, pygame.Rect(tx, row2_y, pw, ph),
               "MEMORY GRID", "5 × 4 格（可扩容）", accent)
    _stat_pill(screen, pygame.Rect(tx + pw + gap, row2_y, pw, ph),
               "WORK REGEN", "%g 秒 / 点" % float(GIRL_BASE_STATS["regen"]), accent)

    deck_r = pygame.Rect(tx, row2_y + ph + L.sy(12), col_w, L.sy(44))
    panel(screen, deck_r, (10, 15, 24), dim(accent, 0.24), L.ss(7))
    blit_text(screen, "默认牌组  CUT / STRIKE / SHIELD（初始 3 张，可扩容与合成 ++）",
              (deck_r.x + L.sx(14), deck_r.centery), L.ss(15),
              (196, 214, 228), anchor="midleft")


# ---------------------------------------------------------------- 主线剧情
def _draw_story(screen, rect):
    panel(screen, rect, (13, 12, 11), dim(AMBER, 0.44), L.ss(10))
    bracket(screen, (rect.x + 1, rect.y + 1, rect.w - 2, rect.h - 2),
            AMBER, L.sx(16), 2, 180)
    blit_text(screen, "主线剧情 // 本局简报",
              (rect.x + L.sx(24), rect.y + L.sy(16)), L.ss(15), AMBER,
              bold=True, mono=True)
    blit_text(screen, "MAIN STORY", (rect.right - L.sx(24), rect.y + L.sy(18)),
              L.ss(12), DIM2, mono=True, anchor="topright")
    pygame.draw.line(screen, dim(AMBER, 0.24),
                     (rect.x + L.sx(22), rect.y + L.sy(46)),
                     (rect.right - L.sx(22), rect.y + L.sy(46)), 1)
    y = rect.y + L.sy(58)
    maxw = rect.w - L.sx(48)
    for i, para in enumerate(MAIN_STORY):
        color = mix(AMBER, WHITE, 0.25) if i == len(MAIN_STORY) - 1 else (234, 240, 246)
        used = draw_wrap(screen, para, (rect.x + L.sx(24), y),
                         L.ss(18), color, maxw, L.ss(28))
        y += used + L.sy(14)


# ---------------------------------------------------------------- 情报条
def _draw_intel(screen, rect, t, seed):
    tip, slot, idx = intel_for_time(t, seed)
    panel(screen, rect, (8, 13, 21), dim(CYAN, 0.34), L.ss(8))
    # 左侧强调光条
    pygame.draw.rect(screen, AMBER,
                     (rect.x + 2, rect.y + L.sy(14), L.sx(4), rect.h - L.sy(28)),
                     border_radius=2)
    cy = rect.centery
    pr = blit_text(screen, INTEL_PREFIX, (rect.x + L.sx(26), cy),
                   L.ss(18), AMBER, bold=True, anchor="midleft")
    blit_text(screen, tip, (pr.right + L.sx(16), cy), L.ss(18), WHITE,
              anchor="midleft")
    total = len(INTEL_TIPS)
    blit_text(screen, "INTEL  %02d / %02d" % (slot % total + 1, total),
              (rect.right - L.sx(24), cy), L.ss(13), DIM2, mono=True,
              anchor="midright")
    return tip


# ---------------------------------------------------------------- 入口界面
def draw_entry(screen, t, girl_id=DEFAULT_GIRL_ID, seed=0, layer=None,
               has_save=False, progress=None, placeholder=False,
               save_girl=None):
    """林海远征入口：饱满双栏布局（左：标题/法则/主线简报/满宽行动钮；右：大幅自机档案；底：扩充情报条）。"""
    girl = GIRL_BY_ID.get(girl_id, GIRLS[0])

    draw_title_bg(screen, t)
    shade = pygame.Surface((W, H), pygame.SRCALPHA)
    shade.fill((4, 7, 13, 136))
    screen.blit(shade, (0, 0))

    # ---- 左栏：x0=84, col_w=706
    x0 = L.sx(84)
    col_w = L.sx(706)
    blit_text(screen, MODE_EYEBROW, (x0, L.sy(48)), L.ss(14), CYAN,
              bold=True, mono=True)
    blit_text(screen, MODE_TITLE, (x0 - L.sx(4), L.sy(74)), L.ss(86), WHITE,
              bold=True, shadow=4)
    blit_text(screen, "第一层 · 运行时层", (x0, L.sy(192)), L.ss(34), CYAN,
              bold=True)
    # 右侧区域风物副标签
    zone_pill = pygame.Rect(x0 + col_w - L.sx(236), L.sy(196), L.sx(236), L.sy(38))
    panel(screen, zone_pill, (10, 18, 28), dim(CYAN, 0.36), L.ss(8))
    blit_text(screen, "内存群岛 · 分支浅层", zone_pill.center, L.ss(15),
              (186, 224, 238), anchor="center")

    _divider(screen, x0, x0 + col_w, L.sy(250))

    # 层法则高亮条
    law_r = pygame.Rect(x0, L.sy(266), col_w, L.sy(46))
    panel(screen, law_r, (10, 17, 26), dim(CYAN, 0.30), L.ss(8))
    blit_text(screen, LAW, (law_r.x + L.sx(20), law_r.centery),
              L.ss(21), WHITE, bold=True, anchor="midleft")
    blit_text(screen, "LAYER RULE", (law_r.right - L.sx(18), law_r.centery),
              L.ss(11), DIM2, mono=True, anchor="midright")

    # 主线剧情 // 本局简报（加大字号与留白节奏）
    story_r = pygame.Rect(x0, L.sy(328), col_w, L.sy(316))
    _draw_story(screen, story_r)

    # 行动按钮区（与简报同宽，彻底告别右侧黑色空洞）
    buttons = {}
    y = story_r.bottom + L.sy(20)
    if placeholder:
        blit_text(screen, "当前使用占位地图", (x0, y - L.sy(16)),
                  L.ss(12), AMBER, mono=True)
    buttons["enter"] = button(
        screen, (x0, y, col_w, L.sy(94)),
        "进入第一层", CYAN, "默认牌组 · 每次出发自动随机分支林海", size=L.ss(32))
    y = buttons["enter"].bottom + L.sy(16)

    if has_save:
        bits = []
        if isinstance(save_girl, dict) and save_girl.get("name"):
            bits.append(save_girl["name"])
        head = (progress or {}).get("head")
        if head:
            bits.append("已到 " + str(head))
        sub = " · ".join(bits) if bits else "读取上次进度"
        cont_w = L.sx(464)
        gap_b = L.sx(16)
        buttons["continue"] = button(
            screen, (x0, y, cont_w, L.sy(74)), "继续上次远征", GREEN,
            sub, size=L.ss(22))
        buttons["back"] = button(
            screen, (x0 + cont_w + gap_b, y, col_w - cont_w - gap_b, L.sy(74)),
            "返回标题", DIM, size=L.ss(19))
        hint = "Enter 开始   ·   C 继续   ·   Esc 返回"
    else:
        buttons["back"] = button(
            screen, (x0, y, col_w, L.sy(64)),
            "返回标题", DIM, size=L.ss(20))
        hint = "Enter 开始   ·   Esc 返回"

    hint_y = buttons["back"].bottom + L.sy(18)
    blit_text(screen, hint, (x0, hint_y), L.ss(14), DIM2, mono=True)

    # ---- 右栏：自机档案（与左栏上下齐平）
    _draw_pilot(screen, pygame.Rect(L.sx(826), L.sy(54), L.sx(1010),
                                    L.sy(866)), girl, t)

    # ---- 底部：扩充版「现在可以公布的情报」轮播栏
    _draw_intel(screen, pygame.Rect(x0, L.sy(948), L.sx(1752), L.sy(86)),
                t, seed)

    return buttons

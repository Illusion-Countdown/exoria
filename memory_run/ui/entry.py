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
from memory_run.core.cards import CARD_DEFS

STARTER_CHOICES = ("STRIKE", "SHIELD", "SWEEP", "HEAL", "COMPRESS", "RECHARGE")
DEFAULT_STARTER_PICKS = ("STRIKE", "SHIELD")
from memory_run.content import expanded_maps
from memory_run.content.mapgen import load_fallback
from memory_run.content.map_schema import MapError
from memory_run.ui import layout as L
from memory_run.ui.render import draw_girl, draw_wrap
from memory_run.ui.screens import button, draw_title_bg

MODE_TITLE = "林海远征"
MODE_EYEBROW = "EXORIA  //  GIT BRANCHING WILDS"
LAW = "法则：无人引用即消失。"

# 精炼版主线简报：保留核心世界观与局内目标，降低阅读负担。
MAIN_STORY = (
    "失联雾潮正沿着 Git 分支林海蔓延。转生到 DeepSeek 身上的你，将从运行时层 c00 出发，穿越随机奇遇与强敌，直面守卫「Gemini（双子）」与终审官「梁文峰」。",
    "用剪断与改写引用图瓦解失控威胁；开局自带 1 枚稀缺 REF 免死锚点与 1 次 MERGE 分支合并——出发，把光亮连回林海。",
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
def _draw_pilot(screen, rect, girl, t, starter_picks=None, mouse=None):
    """开放无框自机档案：去掉多重嵌套方框，采用大气透明光晕舞台 + 清晰排版特性 + 初始 2 张自选牌。"""
    starter_rects = {}
    accent = girl["color"]
    gid = str(girl.get("id") or "")
    kit = pilot_kit(girl)
    role_cn, role_en = PILOT_ROLES.get(gid, ("READY // 自机就绪", "SELECTED AI"))

    # 极柔半透明底纱，不画厚重矩形外框
    bg = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    pygame.draw.rect(bg, (7, 13, 23, 136), bg.get_rect(), border_radius=24)
    screen.blit(bg, rect.topleft)
    # 顶部细渐变光丝
    hl = pygame.Surface((rect.w - 80, 2), pygame.SRCALPHA)
    for lx in range(rect.w - 80):
        f = 1.0 - abs((lx / float(max(1, rect.w - 81))) * 2.0 - 1.0)
        hl.set_at((lx, 0), accent + (int(180 * (f ** 1.3)),))
    screen.blit(hl, (rect.x + 40, rect.y + 1))

    # ---- 左半：大幅立绘舞台（开放通透）
    stage_w = L.sx(446)
    cx = rect.x + stage_w // 2
    stage_cy = rect.y + L.sy(430)
    glow(screen, cx, stage_cy + L.sy(10), L.sx(230), accent, 0.16)
    glow(screen, cx, stage_cy - L.sy(120), L.sx(150), mix(accent, WHITE, 0.35), 0.07)
    for k in range(5):
        ang = t * 0.45 + k * 1.25
        px = cx + int(math.cos(ang) * L.sx(156))
        py = stage_cy - L.sy(40) + int(math.sin(ang * 1.3) * L.sy(205))
        pygame.draw.circle(screen, dim(accent, 0.48), (px, py), max(2, L.ss(3)))

    s = 4.35 * L.S
    bottom = rect.bottom - L.sy(86)
    cy = bottom - 26 * s
    for k in range(2):
        rr = pygame.Rect(cx - L.sx(168 - k * 32), bottom - L.sy(22 - k * 8),
                         L.sx((168 - k * 32) * 2), L.sy(48 - k * 16))
        pygame.draw.ellipse(screen, dim(accent, 0.34 - k * 0.10), rr, 1)
    draw_girl(screen, cx, cy, s, accent, girl["hair"], 0, t,
              portrait=True, gid=gid)

    # 底部无框身份副标（柔暗渐变底，不画方框）
    blit_text(screen, role_cn, (cx, rect.bottom - L.sy(42)), L.ss(16),
              mix(accent, WHITE, 0.45), bold=True, anchor="center", shadow=1)

    # ---- 右半：开放排版式档案详情
    div_x = rect.x + stage_w
    div_s = pygame.Surface((1, rect.h - L.sy(120)), pygame.SRCALPHA)
    for dy in range(div_s.get_height()):
        f = 1.0 - abs((dy / float(max(1, div_s.get_height() - 1))) * 2.0 - 1.0)
        div_s.set_at((0, dy), accent + (int(95 * f),))
    screen.blit(div_s, (div_x, rect.y + L.sy(60)))

    tx = div_x + L.sx(34)
    right = rect.right - L.sx(34)
    col_w = right - tx

    blit_text(screen, "自机档案 // PILOT", (tx, rect.y + L.sy(44)), L.ss(12),
              dim(accent, 0.85), bold=True, mono=True)
    blit_text(screen, role_en, (right, rect.y + L.sy(44)), L.ss(11),
              DIM2, mono=True, anchor="topright")
    name_r = blit_text(screen, girl["name"], (tx, rect.y + L.sy(68)),
                       L.ss(58), accent, bold=True, shadow=2)
    quote_r = blit_text(screen, "“%s”" % girl["line"],
                        (tx, name_r.bottom + L.sy(12)), L.ss(21),
                        (212, 226, 240))

    # 战斗特性：左细竖光条 + 开放排版（无内嵌矩形盒）
    kit_top = quote_r.bottom + L.sy(34)
    pygame.draw.line(screen, dim(accent, 0.25), (tx, kit_top - L.sy(14)), (right, kit_top - L.sy(14)), 1)
    blit_text(screen, "战斗特性 // KIT", (tx, kit_top),
              L.ss(13), dim(accent, 0.92), bold=True, mono=True)
    blit_text(screen, kit["tag"], (right, kit_top),
              L.ss(14), accent, bold=True, anchor="topright")
    kit_r = blit_text(screen, kit["name"], (tx, kit_top + L.sy(26)),
                      L.ss(36), WHITE, bold=True)
    blit_text(screen, kit["en"], (kit_r.right + L.sx(16), kit_r.bottom - L.sy(6)),
              L.ss(12), DIM2, mono=True, anchor="bottomleft")

    yy = kit_r.bottom + L.sy(22)
    maxw = col_w - L.sx(36)
    for i, line in enumerate(kit["lines"]):
        blit_text(screen, "%02d" % (i + 1), (tx, yy + L.sy(3)), L.ss(14),
                  accent, bold=True, mono=True)
        used = draw_wrap(screen, line, (tx + L.sx(34), yy), L.ss(20),
                         (228, 238, 248), maxw, L.ss(32))
        yy += used + L.sy(16)

    # 底部：简洁横向数值行 + 初始自选 2 张卡牌
    foot_y = rect.bottom - L.sy(256)
    pygame.draw.line(screen, dim(accent, 0.25), (tx, foot_y - L.sy(14)), (right, foot_y - L.sy(14)), 1)
    blit_text(screen, "通用配置 // LOADOUT", (tx, foot_y),
              L.ss(13), dim(accent, 0.90), bold=True, mono=True)
    stats = (
        ("HP", "%d" % int(GIRL_BASE_STATS["hp"])),
        ("移速", "%d" % int(GIRL_BASE_STATS["speed"])),
        ("内存格", "5×4"),
        ("工作回充", "%gs/点" % float(GIRL_BASE_STATS["regen"])),
    )
    sw = col_w // len(stats)
    sy = foot_y + L.sy(28)
    for idx_s, (lab, val) in enumerate(stats):
        sx = tx + idx_s * sw
        if idx_s > 0:
            pygame.draw.line(screen, (38, 56, 74), (sx - L.sx(12), sy + 4), (sx - L.sx(12), sy + L.sy(48)), 1)
        blit_text(screen, lab, (sx, sy), L.ss(13), (146, 172, 194))
        blit_text(screen, val, (sx, sy + L.sy(22)), L.ss(24), WHITE, bold=True, mono=True)

    # 初始牌组自选 2 张（CUT 必带 + 从 6 张基础战术牌中任选 2 张）
    picks = list(starter_picks) if starter_picks is not None else list(DEFAULT_STARTER_PICKS)
    pick_y = foot_y + L.sy(106)
    blit_text(screen, "初始牌组 · 必带 CUT + 自选 2 张", (tx, pick_y),
              L.ss(15), WHITE, bold=True)
    blit_text(screen, "已选 %d / 2  ·  点击切换" % len(picks), (right, pick_y + L.sy(2)),
              L.ss(13), accent, mono=True, anchor="topright")

    chip_gap = L.sx(10)
    chip_w = (col_w - chip_gap * (len(STARTER_CHOICES) - 1)) // len(STARTER_CHOICES)
    chip_h = L.sy(76)
    cy0 = pick_y + L.sy(32)
    hov_desc = None
    for idx_c, ckey in enumerate(STARTER_CHOICES):
        cd = CARD_DEFS.get(ckey) or {}
        ccol = tuple(cd.get("color", CYAN)[:3])
        selected = ckey in picks
        cr = pygame.Rect(tx + idx_c * (chip_w + chip_gap), cy0, chip_w, chip_h)
        hov = mouse is not None and cr.collidepoint(mouse)
        starter_rects["starter_" + ckey] = cr
        cs = pygame.Surface((cr.w, cr.h), pygame.SRCALPHA)
        bg_c = mix((10, 18, 28), ccol, 0.34 if selected else (0.18 if hov else 0.06))
        pygame.draw.rect(cs, bg_c + (225 if selected else (188 if hov else 128),),
                         cs.get_rect(), border_radius=12)
        pygame.draw.rect(cs, (ccol if (selected or hov) else dim(ccol, 0.45)) + (240 if selected else 145,),
                         cs.get_rect(), 2 if selected else 1, border_radius=12)
        if selected:
            pygame.draw.rect(cs, ccol, (8, 2, cr.w - 16, 4), border_radius=2)
        screen.blit(cs, cr.topleft)
        cn = cd.get("cn") or ckey
        blit_text(screen, cn, (cr.centerx, cr.y + L.sy(28)), L.ss(17),
                  WHITE if (selected or hov) else (186, 206, 222), bold=True, anchor="center")
        work_v = int(cd.get("work", 0) or 0)
        blit_text(screen, "W%d" % work_v + (" · 已选" if selected else ""),
                  (cr.centerx, cr.y + L.sy(54)), L.ss(12),
                  ccol if selected else (138, 162, 182), mono=False, anchor="center")
        if hov:
            hov_desc = "%s（W%d）：%s" % (cn, work_v, cd.get("desc") or "")

    foot_note = hov_desc or "初始插件槽 3 格 · 仓库上限 4 张 · 悬停上方卡牌查看效果"
    blit_text(screen, foot_note, (tx, rect.bottom - L.sy(26)), L.ss(14),
              (210, 232, 246) if hov_desc else (156, 182, 204))
    return starter_rects


# ---------------------------------------------------------------- 主线剧情（无框渐变）
def _draw_story(screen, rect):
    s = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    for lx in range(rect.w):
        f = 1.0 - (lx / float(max(1, rect.w - 1))) ** 1.8
        a = int(138 * (0.35 + 0.65 * f))
        pygame.draw.line(s, (10, 15, 24, a), (lx, 0), (lx, rect.h - 1))
    screen.blit(s, rect.topleft)
    pygame.draw.rect(screen, AMBER, (rect.x, rect.y + L.sy(8), L.sx(4), rect.h - L.sy(16)), border_radius=2)
    blit_text(screen, "主线剧情 // 本局简报",
              (rect.x + L.sx(22), rect.y + L.sy(14)), L.ss(14), AMBER,
              bold=True, mono=True)
    y = rect.y + L.sy(48)
    maxw = rect.w - L.sx(38)
    for i, para in enumerate(MAIN_STORY):
        color = mix(AMBER, WHITE, 0.30) if i == len(MAIN_STORY) - 1 else (232, 240, 248)
        used = draw_wrap(screen, para, (rect.x + L.sx(22), y),
                         L.ss(20), color, maxw, L.ss(31))
        y += used + L.sy(16)


# ---------------------------------------------------------------- 情报条（无框透明渐变）
def _draw_intel(screen, rect, t, seed):
    tip, slot, idx = intel_for_time(t, seed)
    s = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    for lx in range(rect.w):
        f = min(1.0, lx / 120.0, (rect.w - 1 - lx) / 120.0)
        pygame.draw.line(s, (8, 14, 24, int(156 * (f ** 0.8))), (lx, 0), (lx, rect.h - 1))
    screen.blit(s, rect.topleft)
    pygame.draw.rect(screen, AMBER,
                     (rect.x + L.sx(6), rect.y + L.sy(18), L.sx(4), rect.h - L.sy(36)),
                     border_radius=2)
    cy = rect.centery
    pr = blit_text(screen, INTEL_PREFIX, (rect.x + L.sx(28), cy),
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
               save_girl=None, starter_picks=None, mouse=None):
    """林海远征入口：去框化通透双栏布局（左：标题/简明主线/操作钮；右：开放自机档案；底：无框情报带）。"""
    girl = GIRL_BY_ID.get(girl_id, GIRLS[0])

    draw_title_bg(screen, t)
    shade = pygame.Surface((W, H), pygame.SRCALPHA)
    shade.fill((4, 8, 15, 148))
    screen.blit(shade, (0, 0))

    # ---- 左栏：x0=84, col_w=706
    x0 = L.sx(84)
    col_w = L.sx(706)
    blit_text(screen, MODE_EYEBROW, (x0, L.sy(54)), L.ss(14), CYAN,
              bold=True, mono=True)
    blit_text(screen, MODE_TITLE, (x0 - L.sx(4), L.sy(80)), L.ss(86), WHITE,
              bold=True, shadow=4)
    blit_text(screen, "第一层 · 运行时层", (x0, L.sy(196)), L.ss(32), CYAN,
              bold=True)
    blit_text(screen, "内存群岛 · 分支浅层", (x0 + col_w, L.sy(206)), L.ss(16),
              (170, 210, 228), anchor="topright")

    _divider(screen, x0, x0 + col_w, L.sy(248))

    # 法则一行轻提示（无盒）
    pygame.draw.circle(screen, CYAN, (x0 + L.sx(8), L.sy(282)), max(3, L.ss(4)))
    blit_text(screen, LAW, (x0 + L.sx(24), L.sy(282)), L.ss(21), WHITE,
              bold=True, anchor="midleft")

    # 精简无框主线简报
    story_r = pygame.Rect(x0, L.sy(320), col_w, L.sy(254))
    _draw_story(screen, story_r)

    # 行动按钮区
    buttons = {}
    y = story_r.bottom + L.sy(34)
    if placeholder:
        blit_text(screen, "当前使用占位地图", (x0, y - L.sy(18)),
                  L.ss(12), AMBER, mono=True)
    buttons["enter"] = button(
        screen, (x0, y, col_w, L.sy(96)),
        "进入第一层", CYAN, "每次出发自动随机生成全新 Git 分支林海", size=L.ss(32))
    y = buttons["enter"].bottom + L.sy(18)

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
            screen, (x0, y, cont_w, L.sy(76)), "继续上次远征", GREEN,
            sub, size=L.ss(22))
        buttons["back"] = button(
            screen, (x0 + cont_w + gap_b, y, col_w - cont_w - gap_b, L.sy(76)),
            "返回标题", DIM, size=L.ss(19))
        hint = "Enter 开始   ·   C 继续   ·   Esc 返回"
    else:
        buttons["back"] = button(
            screen, (x0, y, col_w, L.sy(66)),
            "返回标题", DIM, size=L.ss(20))
        hint = "Enter 开始   ·   Esc 返回"

    hint_y = buttons["back"].bottom + L.sy(22)
    blit_text(screen, hint, (x0, hint_y), L.ss(14), DIM2, mono=True)

    # ---- 右栏：开放自机档案（含初始自选 2 张卡牌）
    starter_rects = _draw_pilot(
        screen, pygame.Rect(L.sx(826), L.sy(54), L.sx(1010), L.sy(866)),
        girl, t, starter_picks=starter_picks, mouse=mouse,
    )
    buttons.update(starter_rects)

    # ---- 底部：无框情报轮播带
    _draw_intel(screen, pygame.Rect(x0, L.sy(948), L.sx(1752), L.sy(82)),
                t, seed)

    return buttons

# -*- coding: utf-8 -*-
"""卡牌静态数据。

像素类数值统一按 2K 契约（`docs/2K_MIGRATION.md`）展示：设计基准仍是
1920 宽，逻辑像素 = 设计值 × W/1920，与 `battle/constants.py` 的
`WORLD_SCALE` 同源。
"""
from memory_run.const import (
    W, CYAN, GREEN, RED, GOLD, AMBER, TEAL, PURPLE, MAGENTA, BLUE,
)

# 设计像素基准宽度；改基准时要和 battle/constants.py 一起改。
DESIGN_W = 1920.0


def world_px(value):
    """设计像素 → 当前逻辑像素（2560 基准下 150 → 200）。"""
    return int(round(value * (W / DESIGN_W)))


# 范围牌的设计半径；battle/actions.py 用同源 ws() 结算。
SWEEP_RADIUS = 150
LOSSY_RADIUS = 180
CORRODE_RADIUS = 140
OVERDUE_RADIUS = 220


CARD_DEFS = {
    # ------------------------------------------------------------ 基础牌
    "CUT": {
        "cn": "单剪", "en": "CUT", "category": "basic",
        "shape": (1, 2), "color": CYAN, "target": "edge", "rarity": 0,
        "work": 2,
        "desc": "剪断划到的第一条引用边；引用归零触发 GC 级联。",
    },
    "SWEEP": {
        "cn": "横扫", "en": "SWEEP", "category": "basic",
        "shape": (2, 1), "color": GREEN, "target": "area", "rarity": 1,
        "work": 4,
        "desc": "在鼠标处横扫，剪断半径 %d 内最多 3 条边。"
                % world_px(SWEEP_RADIUS),
    },
    "SLICE": {
        "cn": "连剪", "en": "SLICE", "category": "basic",
        "shape": (1, 2), "color": CYAN, "target": "edge", "rarity": 1,
        "work": 3,
        "desc": "沿划线路径剪断前 2 条引用边；剪满 2 条时返还 1 点工作内存。",
    },
    "COMPRESS": {
        "cn": "压缩", "en": "COMPRESS", "category": "basic",
        "shape": (1, 2), "color": RED, "target": "self", "rarity": 2,
        "work": 3,
        "desc": "8 秒内伤害 +35% 且右键攻速加快；结束后恢复 2 点工作内存。",
    },
    "ECC": {
        "cn": "纠错码", "en": "ECC", "category": "basic",
        "shape": (1, 1), "color": GREEN, "target": "dead", "rarity": 2,
        "work": 1,
        "desc": "修复 1 个坏死格，画质随之回升。",
    },
    "LOSSY": {
        "cn": "有损爆发", "en": "LOSSY BURST", "category": "basic",
        "shape": (1, 2), "color": GOLD, "target": "area", "rarity": 2,
        "work": 2,
        "desc": "半径 %d 内造成 130 伤害（不伤自己）；永久毁掉 1 个空闲格。"
                % world_px(LOSSY_RADIUS),
    },
    "HEAL": {
        "cn": "回血", "en": "HEAL", "category": "basic",
        "shape": (1, 2), "color": GREEN, "target": "self", "rarity": 1,
        "work": 2,
        "desc": "恢复 28 HP；不超过最大生命。",
    },
    "SHIELD": {
        "cn": "护盾", "en": "SHIELD", "category": "basic",
        "shape": (1, 1), "color": BLUE, "target": "self", "rarity": 1,
        "work": 2,
        "desc": "获得 30 点临时护盾，持续 5 秒；优先吸收伤害。",
    },
    "REGEN": {
        "cn": "持续回血", "en": "REGEN", "category": "basic",
        "shape": (1, 2), "color": TEAL, "target": "self", "rarity": 1,
        "work": 2,
        "desc": "5 秒内每秒恢复 8 HP，总 40 HP；重复使用刷新，不叠加。",
    },
    "STRIKE": {
        "cn": "直击", "en": "STRIKE", "category": "basic",
        "shape": (1, 1), "color": AMBER, "target": "node", "rarity": 1,
        "work": 2,
        "desc": "对单个目标造成 60 伤害。",
    },
    "CORRODE": {
        "cn": "腐蚀", "en": "CORRODE", "category": "basic",
        "shape": (1, 2), "color": PURPLE, "target": "area", "rarity": 2,
        "work": 3,
        "desc": "生成 4 秒腐蚀区，每 0.5 秒造成 12 伤害并减速 35%%；半径 %d。"
                % world_px(CORRODE_RADIUS),
    },
    # ------------------------------------------------------------ 特殊牌
    "RECHARGE": {
        "cn": "回充", "en": "RECHARGE", "category": "special",
        "shape": (1, 2), "color": TEAL, "target": "self", "rarity": 2,
        "work": 0,
        "desc": "6 秒内工作内存恢复速度 ×4；不消耗工作内存。",
    },
    "BIND": {
        "cn": "化敌为友", "en": "BIND", "category": "special",
        "shape": (1, 2), "color": PURPLE, "target": "node", "rarity": 2,
        "work": 5,
        "desc": "切断目标所有引用边并役使为高伤友方单位；时限后强制 GC。",
    },
    "OVERDUE": {
        "cn": "定时爆破", "en": "OVERDUE", "category": "special",
        "shape": (1, 2), "color": GOLD, "target": "node", "rarity": 2,
        "work": 4,
        "desc": (
            "选择一名敌对单位，3.5 秒倒计时；期间仅该目标狂暴（伤害 +20%%、"
            "移速 +40%%；Boss 不狂暴）；倒计时结束或目标提前死亡时立刻以目标"
            "位置为中心造成范围爆炸（半径约 %dpx、150 伤害）。"
        ) % world_px(OVERDUE_RADIUS),
    },
    "FULL_GC": {
        "cn": "全量回收", "en": "FULL GC", "category": "special",
        "shape": (1, 2), "color": RED, "target": "self", "rarity": 2,
        "work": 6,
        "desc": "所有非 Boss 且 STRONG 入边 ≤1 的敌人立即强制 GC。",
    },
    "TIMESTOP": {
        "cn": "全场时停", "en": "TIMESTOP", "category": "special",
        "shape": (1, 2), "color": MAGENTA, "target": "self", "rarity": 2,
        "work": 5,
        "desc": "3.5 秒内冻结全场敌方行动；Boss 只停止行动 1.8 秒。",
    },
}

SHAPE_NAMES = {(1, 1): "1×1", (1, 2): "1×2", (2, 1): "2×1",
               (2, 2): "2×2", (2, 3): "2×3"}

# 单场战斗可使用次数；当前每张牌只有基础形态。
CARD_USES = {
    "CUT": 2, "SWEEP": 2, "SLICE": 2, "COMPRESS": 2, "ECC": 2, "LOSSY": 1,
    "HEAL": 2, "SHIELD": 2, "REGEN": 1, "STRIKE": 2, "CORRODE": 2,
    "RECHARGE": 1, "BIND": 1, "OVERDUE": 1, "FULL_GC": 1, "TIMESTOP": 1,
}
for _key, _uses in CARD_USES.items():
    CARD_DEFS[_key]["uses"] = _uses

# 最终 Boss 试炼发放的临时牌。它不是常规牌池的一员，因此不放进 CARD_DEFS；
# 只通过 Card(..., special_def=...) 挂在手牌里，0 工作内存、仅可使用一次。
FINAL_CUT_TOKEN_DEF = {
    "cn": "应急单剪", "en": "EMERGENCY CUT", "category": "token",
    "shape": (1, 2), "color": GOLD, "target": "edge", "rarity": 0,
    "work": 0, "uses": 1,
    "desc": "梁文峰战临时单剪：剪断一条引用边；不占网格、不消耗工作内存，仅可使用一次。",
}

# 双子守卫「！？极其猫？！」的剪牌兜底。只挂在手牌里，0 工作内存、
# 不占网格、一次使用；可被普通 CUT 的目标与操作复用。
TWIN_RESET_CUT_DEF = {
    "cn": "断开对话", "en": "RESET CUT", "category": "token",
    "shape": (1, 2), "color": CYAN, "target": "edge", "rarity": 0,
    "work": 0, "uses": 1,
    "desc": "双子守卫战临时剪牌：剪断一条引用边；不占网格、不消耗工作内存，仅可使用一次。",
}

RARITY_CN = ["基础", "进阶", "稀有"]

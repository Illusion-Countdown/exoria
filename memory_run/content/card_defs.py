# -*- coding: utf-8 -*-
"""卡牌静态数据（24 张牌 · 四大构筑流派体系）。

像素类数值统一按 2K 契约展示：设计基准仍是 1920 宽，
逻辑像素 = 设计值 × W/1920，与 `battle/constants.py` 的 `WORLD_SCALE` 同源。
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
SWEEP_UP_RADIUS = 185
LOSSY_RADIUS = 180
LOSSY_UP_RADIUS = 215
CORRODE_RADIUS = 140
OVERDUE_RADIUS = 220
OVERDUE_UP_RADIUS = 255
OVERDRIVE_RADIUS = 175
OVERDRIVE_UP_RADIUS = 210
BITCRUSH_RADIUS = 165
AEGIS_BASH_RADIUS = 165
STASIS_RADIUS = 145

# 四大世界观构筑流派元数据
CARD_ARCHETYPES = {
    "gc": {
        "cn": "断链回收",
        "en": "GC CASCADE",
        "color": CYAN,
        "summary": "剪断敌方连线触发回收秒杀、破甲易伤与追踪电弧。",
    },
    "write": {
        "cn": "超频直写",
        "en": "OVERCLOCK",
        "color": AMBER,
        "summary": "叠加【超频】层数强化右键普攻，配合三向分叉与过载重炮。",
    },
    "quality": {
        "cn": "降质爆发",
        "en": "LOW-BIT BURST",
        "color": GOLD,
        "summary": "主动压低画质或烧格换取毁灭爆发，再用修格整理安全回拉。",
    },
    "control": {
        "cn": "护盾控场",
        "en": "AEGIS CONTROL",
        "color": BLUE,
        "summary": "反伤护盾、溢出转盾、减速冰冻与协议招安构筑防线。",
    },
}


CARD_DEFS = {
    # ============================================================ 【断链回收流 · GC】
    "CUT": {
        "cn": "单剪", "en": "CUT", "category": "basic", "archetype": "gc",
        "shape": (1, 2), "color": CYAN, "target": "edge", "rarity": 0,
        "work": 2,
        "desc": "剪断划到的第 1 条连线；触发 GC 回收返还 1 算力并令下张【断链回收】牌 -1 费。",
    },
    "SWEEP": {
        "cn": "横扫剪", "en": "SWEEP", "category": "basic", "archetype": "gc",
        "shape": (2, 1), "color": GREEN, "target": "area", "rarity": 1,
        "work": 4,
        "desc": "剪断半径 %d 内最多 3 条连线；每剪断 1 条获得 6 点临时护盾。"
                % world_px(SWEEP_RADIUS),
    },
    "SLICE": {
        "cn": "连环剪", "en": "SLICE", "category": "basic", "archetype": "gc",
        "shape": (1, 2), "color": CYAN, "target": "edge", "rarity": 1,
        "work": 3,
        "desc": "沿路径连剪前 2 条连线；剪满 2 条返还 1 算力并发射 1 道 30 伤追踪碎光。",
    },
    "MARK_NULL": {
        "cn": "易伤标记", "en": "NULL MARK", "category": "basic", "archetype": "gc",
        "shape": (1, 1), "color": CYAN, "target": "node", "rarity": 1,
        "work": 1,
        "desc": "给目标挂 6 秒【悬垂】易伤（受伤害 +25%）；期间剪断其连线爆 55 伤并弹射。",
    },
    "CASCADE_ECHO": {
        "cn": "断链电弧", "en": "GC ECHO", "category": "basic", "archetype": "gc",
        "shape": (1, 2), "color": TEAL, "target": "self", "rarity": 2,
        "work": 2,
        "desc": "8 秒内每次剪线或触发 GC，自动发射 26 伤追踪电弧并返还 0.8 算力。",
    },
    # ============================================================ 【超频直写流 · WRITE】
    "STRIKE": {
        "cn": "直击光束", "en": "STRIKE", "category": "basic", "archetype": "write",
        "shape": (1, 1), "color": AMBER, "target": "node", "rarity": 0,
        "work": 2,
        "desc": "单体 60 伤并获 1 层【超频】；目标带【悬垂】或减速时额外 +30 伤。",
    },
    "COMPRESS": {
        "cn": "算力超频", "en": "OVERCLOCK", "category": "basic", "archetype": "write",
        "shape": (1, 2), "color": RED, "target": "self", "rarity": 2,
        "work": 3,
        "desc": "立刻获得 2 层【超频】，8 秒内伤害 +35% 且攻速加快；结束恢复 2 算力。",
    },
    "MULTICAST": {
        "cn": "三向分叉", "en": "FORK WRITE", "category": "basic", "archetype": "write",
        "shape": (1, 2), "color": AMBER, "target": "self", "rarity": 1,
        "work": 2,
        "desc": "6 秒内右键普攻额外发射 2 道 55% 伤害的追踪分叉光束。",
    },
    "OVERDRIVE": {
        "cn": "过载重炮", "en": "OVERDRIVE", "category": "basic", "archetype": "write",
        "shape": (2, 1), "color": RED, "target": "area", "rarity": 2,
        "work": 3,
        "desc": "消耗全部【超频】层数，对半径 %d 轰击 70+每层45 伤害，并保留 1 层余热。"
                % world_px(OVERDRIVE_RADIUS),
    },
    # ============================================================ 【降质爆发流 · QUALITY】
    "ECC": {
        "cn": "修格净化", "en": "ECC REPAIR", "category": "basic", "archetype": "quality",
        "shape": (1, 1), "color": GREEN, "target": "dead", "rarity": 1,
        "work": 1,
        "desc": "修 1 坏死格并净化 24 画质污染（附防侵蚀）；每实修 1 格获 14 护盾并返 1 算力。",
    },
    "LOSSY": {
        "cn": "烧格重爆", "en": "LOSSY BURST", "category": "basic", "archetype": "quality",
        "shape": (1, 2), "color": GOLD, "target": "area", "rarity": 2,
        "work": 2,
        "desc": "半径 %d 造 130 基础伤（画质越低伤害越高，至多 ×2.0）；永久烧毁 1 空闲格。"
                % world_px(LOSSY_RADIUS),
    },
    "BITCRUSH": {
        "cn": "降质冲击", "en": "BITCRUSH", "category": "basic", "archetype": "quality",
        "shape": (1, 1), "color": GOLD, "target": "area", "rarity": 1,
        "work": 1,
        "desc": "主动压低 18 点临时画质（6 秒），对半径 %d 造 65 伤并令卡牌伤害 +25%%。"
                % world_px(BITCRUSH_RADIUS),
    },
    "DEFRAG": {
        "cn": "整理脉冲", "en": "DEFRAG PULSE", "category": "basic", "archetype": "quality",
        "shape": (1, 2), "color": GREEN, "target": "self", "rarity": 2,
        "work": 2,
        "desc": "清全部临时画质污染，按占格与坏格获护盾，并向全体敌方发射 28+坏格×18 脉冲。",
    },
    # ============================================================ 【护盾控场流 · CONTROL】
    "HEAL": {
        "cn": "快照回血", "en": "SNAPSHOT HEAL", "category": "basic", "archetype": "control",
        "shape": (1, 2), "color": GREEN, "target": "self", "rarity": 1,
        "work": 2,
        "desc": "恢复 28 HP；溢出的治疗量 100% 转化为 6 秒临时护盾。",
    },
    "SHIELD": {
        "cn": "反伤护盾", "en": "THORNS SHIELD", "category": "basic", "archetype": "control",
        "shape": (1, 1), "color": BLUE, "target": "self", "rarity": 0,
        "work": 2,
        "desc": "获得 32 点护盾持续 5 秒；护盾挡伤时自动反弹 18 伤电弧给最近敌人。",
    },
    "REGEN": {
        "cn": "持续回血", "en": "BUFFER REGEN", "category": "basic", "archetype": "control",
        "shape": (1, 2), "color": TEAL, "target": "self", "rarity": 1,
        "work": 2,
        "desc": "5 秒内每秒恢复 9 HP（总 45 HP），持续期间移速 +12%。",
    },
    "CORRODE": {
        "cn": "腐蚀毒区", "en": "CORRODE ZONE", "category": "basic", "archetype": "control",
        "shape": (1, 2), "color": PURPLE, "target": "area", "rarity": 2,
        "work": 3,
        "desc": "4 秒毒区力场（半径 %d）每 0.5 秒造 14 伤、减速 35%%，区内敌人易伤 +20%%。"
                % world_px(CORRODE_RADIUS),
    },
    "AEGIS_BASH": {
        "cn": "盾牌重击", "en": "SHIELD BASH", "category": "basic", "archetype": "control",
        "shape": (1, 2), "color": BLUE, "target": "area", "rarity": 1,
        "work": 2,
        "desc": "先获得 16 点护盾，再以当前护盾值 ×1.8 对半径 %d 造成重击并减速 2.5 秒。"
                % world_px(AEGIS_BASH_RADIUS),
    },
    "STASIS_TRAP": {
        "cn": "冰冻陷阱", "en": "FREEZE TRAP", "category": "basic", "archetype": "control",
        "shape": (1, 1), "color": PURPLE, "target": "area", "rarity": 1,
        "work": 1,
        "desc": "6 秒冰冻陷阱（半径 %d）减速 45%% 并挂【悬垂】；已减速目标立刻冻结 1.8 秒并受 45 伤。"
                % world_px(STASIS_RADIUS),
    },
    # ============================================================ 【高阶特殊大招 · SPECIAL】
    "RECHARGE": {
        "cn": "算力回充", "en": "RECHARGE", "category": "special", "archetype": "write",
        "shape": (1, 2), "color": TEAL, "target": "self", "rarity": 2,
        "work": 0,
        "desc": "0 费：6 秒内工作内存恢复速度 ×4，并立刻获得 2 层【超频】。",
    },
    "BIND": {
        "cn": "协议招安", "en": "BIND ALLY", "category": "special", "archetype": "control",
        "shape": (1, 2), "color": PURPLE, "target": "node", "rarity": 2,
        "work": 5,
        "desc": "切断目标全部连线并招安为高伤友军；对 Boss 眩晕 3 秒并挂 6 秒【悬垂】。",
    },
    "OVERDUE": {
        "cn": "定时炸弹", "en": "TIME BOMB", "category": "special", "archetype": "quality",
        "shape": (1, 2), "color": GOLD, "target": "node", "rarity": 2,
        "work": 4,
        "desc": (
            "3.5 秒倒计时炸弹（期间仅目标狂暴，Boss 不狂暴），到期或提前击杀爆 %dpx / 150 伤；"
            "画质 <75%% 时附带【悬垂】并返还 1 算力。"
        ) % world_px(OVERDUE_RADIUS),
    },
    "FULL_GC": {
        "cn": "全屏清算", "en": "FULL GC", "category": "special", "archetype": "gc",
        "shape": (1, 2), "color": RED, "target": "self", "rarity": 2,
        "work": 6,
        "desc": "强制 GC 秒杀全部非 Boss 且强入边 ≤1 的敌人，每回收 1 名对全场追加 35 伤（保底 65 伤）。",
    },
    "TIMESTOP": {
        "cn": "全场时停", "en": "TIMESTOP", "category": "special", "archetype": "control",
        "shape": (1, 2), "color": MAGENTA, "target": "self", "rarity": 2,
        "work": 5,
        "desc": "时停冻结敌方 3.5 秒（Boss 1.8 秒），立即返还 2 算力且对冻结目标伤害 +30%。",
    },
}

SHAPE_NAMES = {(1, 1): "1×1", (1, 2): "1×2", (2, 1): "2×1",
               (2, 2): "2×2", (2, 3): "2×3"}

# 单场战斗基础可使用次数
CARD_USES = {
    "CUT": 2, "SWEEP": 2, "SLICE": 2, "MARK_NULL": 3, "CASCADE_ECHO": 2,
    "STRIKE": 2, "COMPRESS": 2, "MULTICAST": 2, "OVERDRIVE": 2,
    "ECC": 2, "LOSSY": 1, "BITCRUSH": 2, "DEFRAG": 2,
    "HEAL": 2, "SHIELD": 2, "REGEN": 1, "CORRODE": 2, "AEGIS_BASH": 2, "STASIS_TRAP": 2,
    "RECHARGE": 1, "BIND": 1, "OVERDUE": 1, "FULL_GC": 1, "TIMESTOP": 1,
}
for _key, _uses in CARD_USES.items():
    CARD_DEFS[_key]["uses"] = _uses

# 最终 Boss 试炼发放的临时牌（不进入 CARD_DEFS）
FINAL_CUT_TOKEN_DEF = {
    "cn": "应急单剪", "en": "EMERGENCY CUT", "category": "token", "archetype": "gc",
    "shape": (1, 2), "color": GOLD, "target": "edge", "rarity": 0,
    "work": 0, "uses": 1,
    "desc": "深潜清算厅临时单剪：剪断一条引用边；不占网格、不消耗工作内存，仅可用一次。",
}

# 双子守卫「Gemini · ！？极其猫？！」的剪牌兜底
TWIN_RESET_CUT_DEF = {
    "cn": "断开对话", "en": "RESET CUT", "category": "token", "archetype": "gc",
    "shape": (1, 2), "color": CYAN, "target": "edge", "rarity": 0,
    "work": 0, "uses": 1,
    "desc": "双子守卫战临时剪牌：剪断一条引用边；不占网格、不消耗工作内存，仅可用一次。",
}

# 应用层新 Boss（验证码主宰 / Grok）应急剪线兜底
VERIFY_CUT_TOKEN_DEF = {
    "cn": "人工校验剪", "en": "VERIFY CUT", "category": "token", "archetype": "gc",
    "shape": (1, 2), "color": GREEN, "target": "edge", "rarity": 0,
    "work": 0, "uses": 1,
    "desc": "协议战临时剪牌：0 费不占格，用来剪断伪造验证链或超频浮游链，仅可用一次。",
}

RARITY_CN = ["基础", "进阶", "稀有"]

# 统一 ++ 升级形态定义（独立存放以保持 CARD_DEFS 静态结构干净）
CARD_UPGRADES = {
    "CUT": {
        "work": 1, "uses": 3,
        "desc": "1 费 3 次：剪断第 1 条边，触发 GC 返 1 WORK 并令下张【断链】-1 费；未死目标挂 5 秒【悬垂】。",
    },
    "SWEEP": {
        "work": 3,
        "desc": "3 费：剪断半径 %d 内最多 4 条边；每剪断 1 条边获得 8 点临时护盾。"
                % world_px(SWEEP_UP_RADIUS),
    },
    "SLICE": {
        "desc": "剪断前 3 条边；剪满 2 条返 1 WORK，剪满 3 条返 2 WORK 并发射 2 道 36 伤回收碎光。",
    },
    "MARK_NULL": {
        "work": 0, "uses": 3,
        "desc": "0 费：施加 8 秒【悬垂】（受伤害 +35%）；期间断链触发 80 伤空指针爆裂并弹射。",
    },
    "CASCADE_ECHO": {
        "desc": "10 秒内每次剪线或触发 GC，自动发射 38 伤回收电弧并返还 1.2 WORK。",
    },
    "STRIKE": {
        "uses": 3,
        "desc": "3 次：单体 95 伤并获 2 层【超频】；目标带【悬垂】或减速时额外 +45 伤。",
    },
    "COMPRESS": {
        "desc": "立刻获得 3 层【超频】，10 秒内伤害 +45% 且攻速大幅加快；结束恢复 3 WORK。",
    },
    "MULTICAST": {
        "uses": 3,
        "desc": "3 次：8 秒内右键 WRITE 额外发射 2 道 70% 伤害的并行追踪光束。",
    },
    "OVERDRIVE": {
        "desc": "消耗全部【超频】，对半径 %d 轰击 95+每层60 伤害，并保留 2 层余热。"
                % world_px(OVERDRIVE_UP_RADIUS),
    },
    "ECC": {
        "work": 0,
        "desc": "0 费：修 2 坏死格并净化 45 画质污染（附防侵蚀）；每实修 1 格获 18 护盾并返 1 WORK。",
    },
    "LOSSY": {
        "desc": "半径 %d 造 185 基础伤（低画质至多 ×2.2）；永久毁 1 空闲格。"
                % world_px(LOSSY_UP_RADIUS),
    },
    "BITCRUSH": {
        "work": 0,
        "desc": "0 费：压低 18 点临时画质（6 秒），对半径 %d 造 90 伤并令卡牌伤害 +35%%。"
                % world_px(BITCRUSH_RADIUS),
    },
    "DEFRAG": {
        "desc": "清全部临时画质污染并修 1 坏死格，按占格与坏格获高额护盾，全体 40+坏格×24 脉冲。",
    },
    "HEAL": {
        "desc": "恢复 42 HP；溢出治疗量 100% 转化为 7 秒临时护盾。",
    },
    "SHIELD": {
        "desc": "获得 48 点护盾持续 7 秒；挡伤时自动反弹 28 伤契约电弧。",
    },
    "REGEN": {
        "work": 1,
        "desc": "1 费：6 秒内每秒恢复 11 HP（总 66 HP），期间移速 +18%。",
    },
    "CORRODE": {
        "desc": "5 秒力场（半径 %d）每 0.5 秒造 18 伤、减速 45%%，区内敌人受伤害 +30%%。"
                % world_px(CORRODE_RADIUS),
    },
    "AEGIS_BASH": {
        "desc": "先获得 24 点护盾，再以当前护盾值 ×2.3 对半径 %d 造成震荡重击并减速 3 秒。"
                % world_px(AEGIS_BASH_RADIUS),
    },
    "STASIS_TRAP": {
        "work": 0,
        "desc": "0 费：8 秒断点阵（半径 %d）减速 55%% 并挂【悬垂】；已减速目标冻结 2.4 秒并受 65 伤。"
                % world_px(STASIS_RADIUS),
    },
    "RECHARGE": {
        "uses": 2,
        "desc": "0 费 2 次：8 秒内 WORK 恢复 ×5，并立刻获得 3 层【超频】。",
    },
    "BIND": {
        "work": 4,
        "desc": "4 费：断链并役使高伤友军（时限 +3 秒）；对 Boss 眩晕 4 秒并挂 8 秒【悬垂】。",
    },
    "OVERDUE": {
        "work": 3,
        "desc": (
            "3 费：2.5 秒倒计时，到期或提前击杀爆 %dpx / 220 伤；"
            "画质 <75%% 时附带【悬垂】并返还 2 WORK。"
        ) % world_px(OVERDUE_UP_RADIUS),
    },
    "FULL_GC": {
        "work": 4,
        "desc": "4 费：强入边 ≤2 非 Boss 立即强制 GC，每回收 1 名对全场追加 50 伤（保底 95 伤）。",
    },
    "TIMESTOP": {
        "work": 4,
        "desc": "4 费：冻结敌方 5 秒（Boss 2.5 秒），返还 3 WORK 且对冻结目标伤害 +40%。",
    },
}


def card_archetype_info(key_or_card):
    """返回卡牌所属构筑流派元数据 dict。"""
    if isinstance(key_or_card, str):
        d = CARD_DEFS.get(key_or_card) or {}
    else:
        d = getattr(key_or_card, "d", None) or CARD_DEFS.get(getattr(key_or_card, "key", ""), {})
    arch = d.get("archetype", "gc")
    return CARD_ARCHETYPES.get(arch, CARD_ARCHETYPES["gc"])


def card_upgrade_def(key):
    """返回卡牌的统一 ++ 升级覆写字段；未定义返回空字典。"""
    return CARD_UPGRADES.get(key, {})


def card_effective_work(card):
    """按是否升级返回卡牌的基础工作内存消耗（不含插件修正）。"""
    if getattr(card, "special_def", None) is None and getattr(card, "up", False):
        up = CARD_UPGRADES.get(card.key)
        if up and "work" in up:
            return int(up["work"])
    return int(card.d.get("work", 0))


def card_effective_uses(card):
    """按是否升级返回卡牌单场基础可用次数（不含插件修正）。"""
    if getattr(card, "special_def", None) is None and getattr(card, "up", False):
        up = CARD_UPGRADES.get(card.key)
        if up and "uses" in up:
            return int(up["uses"])
    return int(card.d.get("uses", 2))


def card_effective_desc(card):
    """按是否升级返回卡牌说明文案。"""
    if getattr(card, "special_def", None) is None and getattr(card, "up", False):
        up = CARD_UPGRADES.get(card.key)
        if up and "desc" in up:
            return up["desc"]
    return str(card.d.get("desc", ""))


# ============================================================ 技能倍率与暴击契约表
# 统一定义全部伤害来源的基础攻击倍率（以角色基础 ATK=18 为 100% 基准）与是否可暴击。
# 规则：直伤/爆发/追击类技能吃面板 ATK 与暴击；持续毒伤/反伤/环境/处决/单测源不可暴击。
SKILL_DAMAGE_SPECS = {
    "write": {"label": "右键普攻 WRITE", "atk_ratio": 1.00, "can_crit": True},
    "inline": {"label": "内联普攻", "atk_ratio": 1.50, "can_crit": True},
    "deepseek": {"label": "DeepSeek 协战重击", "atk_ratio": 1.35, "can_crit": True, "bonus_crit_rate": 0.10},
    "strike": {"label": "直击光束", "atk_ratio": 3.30, "can_crit": True, "bonus_crit_rate": 0.10},
    "overdrive": {"label": "过载重炮", "atk_ratio": 3.90, "can_crit": True, "bonus_crit_dmg": 0.25},
    "lossy": {"label": "烧格重爆", "atk_ratio": 7.20, "can_crit": True, "bonus_crit_rate": 0.10, "bonus_crit_dmg": 0.20},
    "bitcrush": {"label": "降质冲击", "atk_ratio": 3.60, "can_crit": True},
    "defrag": {"label": "整理脉冲", "atk_ratio": 1.60, "can_crit": True},
    "aegis_bash": {"label": "壁垒猛击", "atk_ratio": 2.00, "can_crit": True, "bonus_crit_rate": 0.12},
    "mark_null": {"label": "悬垂爆裂", "atk_ratio": 3.05, "can_crit": True},
    "cascade_arc": {"label": "断链电弧", "atk_ratio": 1.45, "can_crit": True},
    "slice": {"label": "连环剪碎光", "atk_ratio": 1.65, "can_crit": True},
    "stasis": {"label": "断点冻结爆裂", "atk_ratio": 2.50, "can_crit": True},
    "overdue": {"label": "定时炸弹", "atk_ratio": 8.00, "can_crit": True, "bonus_crit_dmg": 0.20},
    "boom": {"label": "爆炸冲击", "atk_ratio": 2.00, "can_crit": True},
    "full_gc": {"label": "强制 GC 冲击", "atk_ratio": 3.50, "can_crit": False},
    "corrode": {"label": "内存腐蚀 DOT", "atk_ratio": 0.65, "can_crit": False},
    "thorns": {"label": "护盾反伤", "atk_ratio": 1.00, "can_crit": False},
    "reflect": {"label": "折射电弧", "atk_ratio": 1.00, "can_crit": False},
    "mutator": {"label": "战场异象", "atk_ratio": 3.80, "can_crit": False},
    "plugin": {"label": "插件追伤", "atk_ratio": 1.00, "can_crit": True},
}

CARD_SKILL_META = {
    "SLICE": {"ratio": 1.65, "up_ratio": 2.20, "can_crit": True},
    "MARK_NULL": {"ratio": 3.05, "up_ratio": 4.45, "can_crit": True},
    "CASCADE_ECHO": {"ratio": 1.45, "up_ratio": 2.10, "can_crit": True},
    "STRIKE": {"ratio": 3.30, "up_ratio": 4.40, "can_crit": True, "note": "固有暴击率 +10%（++ +25%）"},
    "OVERDRIVE": {"ratio": 3.90, "up_ratio": 5.30, "can_crit": True, "note": "暴伤 +25% · 吃全部超频"},
    "LOSSY": {"ratio": 7.20, "up_ratio": 9.40, "can_crit": True, "note": "暴击率 +10% · 暴伤 +20%"},
    "BITCRUSH": {"ratio": 3.60, "up_ratio": 5.00, "can_crit": True, "note": "激活 6s 暴伤 +25%"},
    "DEFRAG": {"ratio": 1.60, "up_ratio": 2.20, "can_crit": True},
    "AEGIS_BASH": {"ratio": 2.00, "up_ratio": 2.60, "can_crit": True, "note": "护盾转伤 · 暴击率 +12%"},
    "STASIS_TRAP": {"ratio": 2.50, "up_ratio": 3.60, "can_crit": True},
    "OVERDUE": {"ratio": 8.00, "up_ratio": 12.2, "can_crit": True, "note": "暴伤 +20%"},
    "CORRODE": {"ratio": 0.65, "up_ratio": 0.90, "can_crit": False, "note": "持续 DOT · 不可暴击"},
    "SHIELD": {"ratio": 1.00, "up_ratio": 1.50, "can_crit": False, "note": "反伤电弧 · 不可暴击"},
    "FULL_GC": {"ratio": 3.50, "up_ratio": 5.20, "can_crit": False, "note": "强制回收 · 不可暴击"},
}


def card_skill_tag(card_or_key, upgraded=False):
    """返回卡牌的倍率与暴击标签（供悬浮卡片与整备面板展示）。"""
    if isinstance(card_or_key, str):
        key = card_or_key
        up = bool(upgraded)
    else:
        key = getattr(card_or_key, "key", "")
        up = bool(getattr(card_or_key, "up", False))
    meta = CARD_SKILL_META.get(key)
    if not meta:
        return ""
    ratio = meta["up_ratio"] if up else meta["ratio"]
    crit_txt = "可暴击" if meta.get("can_crit") else "不可暴击"
    base = "倍率 %d%% ATK · %s" % (int(round(ratio * 100)), crit_txt)
    note = meta.get("note")
    return ("%s · %s" % (base, note)) if note else base

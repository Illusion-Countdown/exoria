# -*- coding: utf-8 -*-
"""线性短层新手教学配置（不改动任何正式关卡 JSON 与正式存档）。

核心设计：
- 用一条 6 节点直线小地图，带新玩家亲手走完完整局内+局外闭环：
  起点 → 战斗①（剪蓝线）→ 奖励房（拿牌自动跳整备）→ 商店（买东西）→ 奇遇事件 → 终战（走位/冲刺/坏死弹/修格/画质）
- 彻底去掉专有名词堆砌，全部用最简短的大白话分步提示，并配合战斗内【时停 + 聚光灯箭头】实时引导。
"""
import copy

# 初次进入标题界面时由 DeepSeek 弹出的极简欢迎对话
TUTORIAL_WELCOME = (
    {
        "speaker": "DeepSeek",
        "tag": "新手引导",
        "side": "left",
        "portrait": "deepseek",
        "text": "你好！我是 DeepSeek。这是一款一边划断敌人连线、一边搭配卡牌和插件闯关的动作肉鸽。",
    },
    {
        "speaker": "DeepSeek",
        "tag": "新手引导",
        "side": "left",
        "portrait": "deepseek",
        "text": "要不要先花 2 分钟走一遍【教学短层】？我会用实时【时停提示】，一步步带你玩懂战斗、整备、商店和地图！",
    },
)


def make_tutorial_map():
    """10 节点双支线完整教学短层：
    起点 → 战斗①(2波:右键普攻/工作内存/剪蓝线) → 补给(领牌自动跳整备合++看15级面板)
    → 双分支(小店+奇遇 / 支线补给+紫色异变，体验 MERGE 与 REVERT)
    → 特殊玩法关(13秒弹幕激光躲避试炼) → 战前休整(满血修格领补给进整备) → 终战(2波:坏死弹/修格/画质)。
    """
    return {
        "schema": 2,
        "id": "tutorial_linear_layer",
        "title": "新手教学 · 完整体验层",
        "layer": "runtime",
        "tutorial": True,
        "columns": 8,
        "lanes": ["L1", "L2"],
        "start": "t0",
        "guardian": "t7",
        "commits": [
            {"id": "t0", "lane": "L1", "rank": 0, "y": 0.50, "type": "start",
             "name": "教学起点"},
            {"id": "t1", "lane": "L1", "rank": 1, "y": 0.50, "type": "battle",
             "level": "tut_01", "segment": 1, "name": "战斗① · 普攻/内存/剪线"},
            {"id": "t2", "lane": "L1", "rank": 2, "y": 0.50, "type": "reward",
             "reward": "tut_reward", "segment": 1, "name": "补给 · 领牌合++"},
            {"id": "t3a", "lane": "L1", "rank": 3, "y": 0.34, "type": "shop",
             "pool": "runtime_shop", "segment": 1, "name": "教学小店"},
            {"id": "t3b", "lane": "L2", "rank": 3, "y": 0.68, "type": "reward",
             "reward": "tut_reward_side", "segment": 1, "name": "支线补给（可MERGE）"},
            {"id": "t4a", "lane": "L1", "rank": 4, "y": 0.34, "type": "event",
             "event": "tut_event", "segment": 1, "name": "奇遇 · 做选择"},
            {"id": "t4b", "lane": "L2", "rank": 4, "y": 0.68, "type": "punishment",
             "punishment": "tut_anomaly", "segment": 1, "name": "紫色异变 · 逆转体验"},
            {"id": "t5", "lane": "L1", "rank": 5, "y": 0.50, "type": "battle",
             "level": "tut_special", "segment": 1, "name": "特殊玩法 · 弹幕躲避试炼"},
            {"id": "t6", "lane": "L1", "rank": 6, "y": 0.50, "type": "event",
             "event": "tut_rest", "segment": 1, "name": "战前休整 · 满状态备战"},
            {"id": "t7", "lane": "L1", "rank": 7, "y": 0.50, "type": "guardian",
             "level": "tut_03", "boss": "tut_final", "buff_pool": "runtime",
             "segment": 1, "name": "终战 · 坏死弹与画质"},
        ],
        "links": [
            {"from": "t0", "to": "t1", "kind": "path"},
            {"from": "t1", "to": "t2", "kind": "path"},
            {"from": "t2", "to": "t3a", "kind": "path"},
            {"from": "t2", "to": "t3b", "kind": "path"},
            {"from": "t3a", "to": "t4a", "kind": "path"},
            {"from": "t3b", "to": "t4b", "kind": "path"},
            {"from": "t4a", "to": "t5", "kind": "path"},
            {"from": "t4b", "to": "t5", "kind": "path"},
            {"from": "t5", "to": "t6", "kind": "path"},
            {"from": "t6", "to": "t7", "kind": "path"},
        ],
    }


# 教学专属极简补给房（赠送第 2 张「直击」，方便立刻在整备台体验免费合成 ++！）
TUTORIAL_REWARD = {
    "id": "tut_reward",
    "title": "教学补给 · 领第二张「直击」",
    "segment": 1,
    "pick": 1,
    "text": "绿色补给房完全免费！你身上已经有 1 张「直击」，再领 1 张就能去整备台免费合成「直击++」！",
    "options": [
        {
            "id": "opt_1",
            "label": "拿第二张「直击」（立刻体验合 ++）",
            "gain": [{"type": "card", "key": "STRIKE", "count": 1}],
            "cost": [],
        },
        {
            "id": "opt_2",
            "label": "拿一张「护盾」保命牌",
            "gain": [{"type": "card", "key": "SHIELD", "count": 1}],
            "cost": [],
        },
    ],
}

# 支线补给（供 MERGE 跨线或选下路体验）
TUTORIAL_REWARD_SIDE = {
    "id": "tut_reward_side",
    "title": "支线补给 · 成长强化",
    "segment": 1,
    "pick": 1,
    "text": "支线里的额外补给！选一项直接变强。",
    "options": [
        {
            "id": "opt_1",
            "label": "攻击升 1 级（固定 +4 攻击）",
            "gain": [{"type": "stat_level", "stat": "atk", "delta": 1}],
            "cost": [],
        },
        {
            "id": "opt_2",
            "label": "洗回次数 +1（每张牌多用 1 轮）",
            "gain": [{"type": "card_uses", "delta": 1}],
            "cost": [],
        },
    ],
}

# 支线紫色异变（演示 100% 失败 -> REVERT -> 100% 逆转，界面显示概率固定为 30%）
TUTORIAL_ANOMALY = {
    "id": "tut_anomaly",
    "title": "紫色异变 · 风险博弈体验",
    "body": [
        "紫色菱形是高危异变：选高危项虽有风险，但有概率触发「逆转暴击」，免代价拿顶级奖励！",
        "就算这次手气背也没关系——回到地图用【REVERT】就能撤销上一步重来！",
    ],
    "options": [
        {
            "id": "opt_1",
            "label": "搏一把逆转暴击（免代价爆大奖）",
            "cost": [{"type": "hp", "delta": -6}],
            "gain": [{"type": "shards", "delta": 5}],
            "anomaly_chance": 0.30,
            "anomaly_gain": [{"type": "stat_level", "stat": "crit_rate", "delta": 2}, {"type": "shards", "delta": 8}],
            "feedback": "博弈结束！高风险紫事件经常藏着翻盘神级强化。",
        },
        {
            "id": "opt_2",
            "label": "稳妥止损：领 4 碎片离开",
            "cost": [],
            "gain": [{"type": "shards", "delta": 4}],
            "feedback": "安全撤离！紫色节点永远会留一个稳妥选项给你。",
        },
    ],
}

# 教学专属极简奇遇事件（2 个直白选项）
TUTORIAL_EVENT = {
    "id": "tut_event",
    "title": "路边奇遇 · 神秘补给箱",
    "structure": "choice",
    "body": [
        "你在路边发现一个闪着绿光的小箱子。",
        "地图上的菱形节点都是事件：青色是普通奇遇，紫色高危但可能爆大奖。",
    ],
    "options": [
        {
            "id": "opt_1",
            "label": "打开拿强化：攻击升 1 级",
            "cost": [],
            "gain": [{"type": "stat_level", "stat": "atk", "delta": 1}],
            "feedback": "你的攻击升了 1 级！所有属性都是每升 1 级固定变强，上限 15 级。",
        },
        {
            "id": "opt_2",
            "label": "稳妥收走：领 6 枚碎片 + 回满血",
            "cost": [],
            "gain": [{"type": "shards", "delta": 6}, {"type": "hp", "delta": 50}],
            "feedback": "收好碎片和生命，准备迎接教学最后一战！",
        },
    ],
}


# 最终战前休整站（回满血 + 修坏死格 + 备战强化，离开后自动进整备台做终战前最后整理）
TUTORIAL_REST = {
    "id": "tut_rest",
    "title": "战前休整 · 最终战备营地",
    "structure": "choice",
    "body": [
        "前方就是教学层的最终考核战！正式远征里，打 Boss 前也要记得先休整并整理内存格。",
        "挑一套免费备战补给，离开后会自动带你进整备台把卡牌、++ 合成和插件都调整到最佳状态！",
    ],
    "options": [
        {
            "id": "opt_1",
            "label": "满状态整备：回满血 + 清空坏死格 + 领「纠错」牌",
            "cost": [],
            "gain": [
                {"type": "hp", "delta": 999},
                {"type": "repair_dead", "count": 4},
                {"type": "card", "key": "ECC", "count": 1},
            ],
            "feedback": "生命已回满、坏死格已修复，还拿到「纠错」修格牌！去整备台把牌摆好就迎战吧。",
        },
        {
            "id": "opt_2",
            "label": "火力冲刺：回满血 + 攻击升 1 级 + 领 6 枚碎片",
            "cost": [],
            "gain": [
                {"type": "hp", "delta": 999},
                {"type": "stat_level", "stat": "atk", "delta": 1},
                {"type": "shards", "delta": 6},
            ],
            "feedback": "满血且攻击再升 1 级！终战会自动保底带一张「纠错」，去整备台做最后调整吧。",
        },
    ],
}


def _lesson_01_level():
    """教学战斗 ①（2 波次）：第 1 波时停教右键普攻、工作内存与剪蓝线；第 2 波让玩家自主实战操作。"""
    return {
        "code": "tut_01",
        "title": "ATTACK, WORK & CUT",
        "cn": "教学战斗 ① · 普攻、工作内存与剪线",
        "zone": 1,
        "danger": 1,
        "boss": False,
        "tutorial": True,
        "hint": "【右键】随时普攻不耗内存 · 【左键划蓝线】整串秒杀 · 【1-5/滚轮】切手牌！",
        "nodes": [
            {"id": "scope", "kind": "ROOT", "p": [0.50, 0.14], "name": "起点核心"},
            {"id": "w1", "kind": "WORKER", "p": [0.50, 0.40], "name": "小怪 A", "hp": 46},
            {"id": "w2", "kind": "WORKER", "p": [0.34, 0.58], "name": "小怪 B", "hp": 42},
            {"id": "w3", "kind": "WORKER", "p": [0.66, 0.58], "name": "小怪 C", "hp": 42},
        ],
        "edges": [
            ["scope", "w1", "STRONG"],
            ["w1", "w2", "STRONG"],
            ["w1", "w3", "STRONG"],
        ],
        "extra_waves": [
            {
                "name": "WAVE 2 · 自主实战演练",
                "wait": 0.9,
                "spawn": "batch",
                "hint": "第 2 波自主练习：先左键划断蓝线清小怪，再用【右键普攻】或切牌干掉右边硬怪！",
                "nodes": [
                    {"id": "scope2", "kind": "ROOT", "p": [0.34, 0.14], "name": "起点核心"},
                    {"id": "w4", "kind": "WORKER", "p": [0.32, 0.44], "name": "连线小怪 A", "hp": 44},
                    {"id": "w5", "kind": "WORKER", "p": [0.22, 0.62], "name": "连线小怪 B", "hp": 40},
                    {"id": "w6", "kind": "RUNNER", "p": [0.70, 0.48], "name": "练手目标（右键打）", "hp": 62},
                ],
                "edges": [
                    ["scope2", "w4", "STRONG"],
                    ["w4", "w5", "STRONG"],
                    ["scope2", "w6", "STRONG"],
                ],
            },
        ],
    }


def _lesson_special_level():
    """教学特殊玩法关：13 秒防火墙弹幕躲避试炼（非战斗关，吃绿球与穿激光缺口可缩短时间）。"""
    return {
        "code": "tut_special",
        "title": "SPECIAL · DODGE TRIAL",
        "cn": "特殊玩法 · 防火墙弹幕试炼",
        "zone": 1,
        "danger": 1,
        "boss": False,
        "tutorial": True,
        "special_mode": "BULLET_DODGE",
        "special_tier": 1,
        "special_duration": 13.0,
        "intro": "非战斗特殊玩法！无需击杀敌人，用 WASD + E 冲刺撑过 13 秒即可通关！",
        "hint": "碰绿色加速球缩短 2.5s 并回血，按【E】冲过激光绿色缺口再减 2.0s！",
        "objective": {"mode": "ANNIHILATE", "core_targets": []},
        "nodes": [
            {"id": "scope", "kind": "ROOT", "p": [0.50, 0.08], "name": "SCOPE"},
            {"id": "emit_c", "kind": "PYLON", "p": [0.50, 0.34], "name": "弹幕发射塔",
             "hp": 100, "special_emitter": True},
        ],
        "edges": [
            ["scope", "emit_c", "STRONG"],
        ],
        "extra_waves": [],
    }


def _lesson_02_level():
    """兼容旧课程接口：移动、冲刺、右键普攻与切牌。"""
    return {
        "code": "tut_02",
        "title": "MOVE & CARDS",
        "cn": "教学战斗 ② · 走位与用牌",
        "zone": 1,
        "danger": 1,
        "boss": False,
        "tutorial": True,
        "hint": "【WASD】移动 · 【E】冲刺穿弹幕 · 【右键】普攻 · 【1-5/滚轮】切换手牌！",
        "nodes": [
            {"id": "root", "kind": "ROOT", "p": [0.50, 0.14], "name": "起点核心"},
            {"id": "r1", "kind": "RUNNER", "p": [0.35, 0.42], "name": "突进怪", "hp": 52},
            {"id": "w1", "kind": "WORKER", "p": [0.65, 0.42], "name": "远程怪", "hp": 48},
        ],
        "edges": [
            ["root", "r1", "STRONG"],
            ["root", "w1", "STRONG"],
            ["r1", "w1", "WEAK"],
        ],
    }


def _lesson_03_level():
    """教学终战（2 波次）：第 1 波时停教坏死格修格、紫红坏死弹与画质；第 2 波自主毕业考核。"""
    return {
        "code": "tut_03",
        "title": "DODGE & REPAIR",
        "cn": "教学终战 · 坏死弹、修格与画质",
        "zone": 1,
        "danger": 1,
        "boss": False,
        "tutorial": True,
        "hint": "切【纠错】修好红叉坏死格 · 按【E】躲紫红坏死弹 · 【右键】普攻稳住画质！",
        "nodes": [
            {"id": "scope", "kind": "ROOT", "p": [0.50, 0.12], "name": "起点核心"},
            {"id": "ward", "kind": "WARD", "p": [0.32, 0.36], "name": "套盾怪", "hp": 44},
            {"id": "w1", "kind": "WORKER", "p": [0.64, 0.36], "name": "小怪", "hp": 50},
            {"id": "leak", "kind": "LEAK", "p": [0.50, 0.56], "name": "坏死弹怪", "hp": 48},
        ],
        "edges": [
            ["scope", "ward", "STRONG"],
            ["scope", "w1", "STRONG"],
            ["ward", "w1", "STRONG"],
            ["w1", "leak", "STRONG"],
        ],
        "extra_waves": [
            {
                "name": "WAVE 2 · 毕业自主实战",
                "wait": 0.9,
                "spawn": "batch",
                "hint": "最终第 2 波！灵活运用【左键剪线 + 右键普攻 + E 冲刺 + 纠错修格】拿下毕业胜利！",
                "nodes": [
                    {"id": "scope2", "kind": "ROOT", "p": [0.50, 0.12], "name": "起点核心"},
                    {"id": "w2", "kind": "WORKER", "p": [0.34, 0.42], "name": "小怪", "hp": 54},
                    {"id": "r1", "kind": "RUNNER", "p": [0.68, 0.42], "name": "突进怪", "hp": 56},
                    {"id": "leak2", "kind": "LEAK", "p": [0.50, 0.58], "name": "坏死弹怪", "hp": 56},
                ],
                "edges": [
                    ["scope2", "w2", "STRONG"],
                    ["w2", "leak2", "STRONG"],
                    ["scope2", "r1", "STRONG"],
                ],
            },
        ],
    }


def tutorial_level_by_code(code):
    if code == "tut_01":
        return _lesson_01_level()
    if code == "tut_02":
        return _lesson_02_level()
    if code == "tut_03":
        return _lesson_03_level()
    if code == "tut_special":
        return _lesson_special_level()
    return None


# 保留 TUTORIAL_LESSONS 兼容旧引用与无头测试
TUTORIAL_LESSONS = (
    {
        "id": "tut_01",
        "step": 1,
        "total": 3,
        "title": "第 1 课 · 剪断蓝线秒杀小怪",
        "subtitle": "划断蓝线就能整串清空",
        "deck": ["CUT", "CUT", "CUT"],
        "dead_cells": [],
        "showcase_enemy": "WORKER",
        "level_fn": _lesson_01_level,
        "hud_tip": "按住【左键】划过敌人头上的蓝色连线，松手一刀清屏！",
        "pre_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学 1/3",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "WORKER",
                "text": "敌人靠头上的【蓝色连线】活着——按住【左键】划断它，整串小怪都会直接消失！",
            },
        ),
        "post_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学 1/3 · 完成",
                "side": "left",
                "portrait": "deepseek",
                "text": "太棒了！剪蓝线不仅省力，还不会烧坏你的内存格。",
            },
        ),
    },
    {
        "id": "tut_02",
        "step": 2,
        "total": 3,
        "title": "第 2 课 · 走位、冲刺与出牌",
        "subtitle": "灵活走位，随时普攻",
        "deck": ["CUT", "STRIKE", "SHIELD", "STRIKE"],
        "dead_cells": [],
        "showcase_enemy": "RUNNER",
        "level_fn": _lesson_02_level,
        "hud_tip": "【WASD】走位 · 【E】冲刺穿弹幕 · 【右键】普攻 · 【1-5/滚轮】切手牌！",
        "pre_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学 2/3",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "RUNNER",
                "text": "记住三个操作：【WASD】走位、【按 E】无敌冲刺穿弹幕、【右键】随时普攻不耗费！",
            },
        ),
        "post_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学 2/3 · 完成",
                "side": "left",
                "portrait": "deepseek",
                "text": "手感很稳！最后去认识「红叉坏死格」和「紫红坏死弹」。",
            },
        ),
    },
    {
        "id": "tut_03",
        "step": 3,
        "total": 3,
        "title": "第 3 课 · 坏死格、坏死弹与画质",
        "subtitle": "修红格、躲紫红弹、控画质",
        "deck": ["CUT", "STRIKE", "SHIELD", "ECC", "HEAL"],
        "dead_cells": [(3, 4)],
        "showcase_enemy": "LEAK",
        "level_fn": _lesson_03_level,
        "hud_tip": "切【纠错】修好左边红叉坏死格，躲开紫红带叉的【坏死弹】，留意右上【画质】！",
        "pre_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学 3/3",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "LEAK",
                "text": "左边红叉会占空格、拉低右上角【画质】！切【纠错】修好它，再小心躲开紫红带叉的【坏死弹】！",
            },
        ),
        "post_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学完成",
                "side": "left",
                "portrait": "deepseek",
                "text": "全部学会啦！随时按【H】都能回看说明书与敌人图鉴，出发远征吧！",
            },
        ),
    },
)


def make_lesson_level(index):
    lesson = TUTORIAL_LESSONS[max(0, min(len(TUTORIAL_LESSONS) - 1, int(index)))]
    return copy.deepcopy(lesson["level_fn"]())

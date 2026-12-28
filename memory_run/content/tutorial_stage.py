# -*- coding: utf-8 -*-
"""独立新手教学层配置（不改动任何正式战斗关卡 JSON）。

由 DeepSeek 亲自以 AVG 对话形式引导玩家完成 3 场循序渐进的实战演练：
1. 剪断 STRONG 引用边与 GC 级联回收；
2. 右键 WRITE 补伤、直击/护盾用牌、E 冲刺与中键慢放；
3. 工作内存、坏死格修复（ECC）与综合实战演练。
"""
import copy

# 初次进入标题界面时由 DeepSeek 弹出的欢迎引导对话
TUTORIAL_WELCOME = (
    {
        "speaker": "DeepSeek",
        "tag": "AI 协理 // 运行时层接入",
        "side": "left",
        "portrait": "deepseek",
        "text": "你好，新接入的调度员！我是 DeepSeek，旁边这只是我的同行搭档「小蓝鲸」。",
    },
    {
        "speaker": "DeepSeek",
        "tag": "AI 协理 // 运行时层接入",
        "side": "left",
        "portrait": "deepseek",
        "text": "欢迎来到这片梦幻的计算机世界！由于「失联雾潮」在 Git 分支林海蔓延，这里遵循一条核心法则：『无人引用即消失』。在开启「林海远征」前，要不要先花 2 分钟进「新手教学层」，我亲自带你走一遍核心操作？",
    },
)


def _lesson_01_level():
    """第 1 课：剪断引用与 GC 级联（最简 3 敌人引用链，无压力弹幕）。"""
    return {
        "code": "tut_01",
        "title": "GC CASCADE",
        "cn": "教学 01 · 剪断引用与 GC 级联",
        "zone": 1,
        "danger": 1,
        "boss": False,
        "hint": "按住鼠标左键，拖过连接 ROOT 与敌人的青色连线，用「单剪 CUT」剪断它！",
        "nodes": [
            {"id": "root", "kind": "ROOT", "p": [0.50, 0.14], "name": "ROOT"},
            {"id": "w1", "kind": "WORKER", "p": [0.50, 0.38], "name": "WORKER.01", "hp": 45},
            {"id": "w2", "kind": "WORKER", "p": [0.34, 0.56], "name": "CHILD.A", "hp": 40},
            {"id": "w3", "kind": "WORKER", "p": [0.66, 0.56], "name": "CHILD.B", "hp": 40},
        ],
        "edges": [
            ["root", "w1", "STRONG"],
            ["w1", "w2", "STRONG"],
            ["w1", "w3", "STRONG"],
        ],
    }


def _lesson_02_level():
    """第 2 课：WRITE 补伤、直击/护盾、冲刺与慢放（引入弱引用与移动怪 RUNNER）。"""
    return {
        "code": "tut_02",
        "title": "WRITE & CARDS",
        "cn": "教学 02 · WRITE 普攻、卡牌与冲刺",
        "zone": 1,
        "danger": 1,
        "boss": False,
        "hint": "右键对射程内敌人发射 WRITE；按 1–5/滚轮切牌，选「直击」点击敌人，选「护盾」点击空地，按 E 向鼠标冲刺！",
        "nodes": [
            {"id": "root", "kind": "ROOT", "p": [0.50, 0.14], "name": "ROOT"},
            {"id": "r1", "kind": "RUNNER", "p": [0.35, 0.42], "name": "RUNNER.01", "hp": 52},
            {"id": "w1", "kind": "WORKER", "p": [0.65, 0.42], "name": "WORKER.02", "hp": 48},
        ],
        "edges": [
            ["root", "r1", "STRONG"],
            ["root", "w1", "STRONG"],
            ["r1", "w1", "WEAK"],
        ],
    }


def _lesson_03_level():
    """第 3 课：工作内存、坏死格修复与综合实战（含 WARD 支援节点与 2 个初始坏死格）。"""
    return {
        "code": "tut_03",
        "title": "MEMORY & ECC",
        "cn": "教学 03 · 工作内存、坏死格与综合实战",
        "zone": 1,
        "danger": 1,
        "boss": False,
        "hint": "优先剪断或打掉蓝色 WARD 支援节点；用「纠错 ECC」修复红色坏死格，留意左侧 WORK 槽与右上角画质 QUAL！",
        "nodes": [
            {"id": "root", "kind": "ROOT", "p": [0.50, 0.12], "name": "ROOT"},
            {"id": "ward", "kind": "WARD", "p": [0.32, 0.36], "name": "WARD.01", "hp": 44},
            {"id": "w1", "kind": "WORKER", "p": [0.64, 0.36], "name": "WORKER.03", "hp": 52},
            {"id": "leak", "kind": "LEAK", "p": [0.50, 0.56], "name": "LEAK.01", "hp": 46},
        ],
        "edges": [
            ["root", "ward", "STRONG"],
            ["root", "w1", "STRONG"],
            ["ward", "w1", "STRONG"],
            ["w1", "leak", "STRONG"],
        ],
    }


TUTORIAL_LESSONS = (
    {
        "id": "tut_01",
        "step": 1,
        "total": 3,
        "title": "第 1 课 · 剪断引用与 GC 级联",
        "subtitle": "别急着打血条，先看谁指着谁",
        "deck": ["CUT", "CUT", "CUT"],
        "dead_cells": [],
        "showcase_enemy": "WORKER",
        "level_fn": _lesson_01_level,
        "hud_tip": "教学目标：按住【左键】划过 ROOT → WORKER.01 的青色连线，用「单剪 CUT」一刀触发连锁 GC！",
        "pre_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学 1/3 · 引用图与 GC",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "WORKER",
                "text": "欢迎来到独立教学沙盒！先看清战场里最重要的一条规则：所有敌人都是靠青色「STRONG 强引用」挂在顶部 ROOT 上的。",
            },
            {
                "speaker": "DeepSeek",
                "tag": "教学 1/3 · 引用图与 GC",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "WORKER",
                "text": "当一个敌人身上的 STRONG 入边变成 0 时，无论它还剩多少血，都会瞬间触发【GC 垃圾回收】并把挂在它下游的子节点一串全收掉！",
            },
            {
                "speaker": "DeepSeek",
                "tag": "教学 1/3 · 引用图与 GC",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "WORKER",
                "text": "实战试试看：当前手牌已选中「单剪 CUT」。直接【按住鼠标左键】划过 ROOT 连向 WORKER.01 的那条青色连线，松手剪断！",
            },
        ),
        "post_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学 1/3 · 通过！",
                "side": "left",
                "portrait": "deepseek",
                "text": "漂亮！一剪下去整条引用链瞬间清空——这就是最省力、最高效的清场方式。顺带一提，我的小蓝鲸也会随战斗自动充能帮你撞击敌人。",
            },
            {
                "speaker": "DeepSeek",
                "tag": "教学 1/3 · 通过！",
                "side": "left",
                "portrait": "deepseek",
                "text": "接下来进入第 2 课：如果遇到剪不断或需要直接输出的场景，我们来试试【右键 WRITE 普攻】、【攻击/护盾牌】与【冲刺躲弹】！",
            },
        ),
    },
    {
        "id": "tut_02",
        "step": 2,
        "total": 3,
        "title": "第 2 课 · WRITE 补伤、用牌与走位",
        "subtitle": "自由切换手牌，攻守兼备",
        "deck": ["CUT", "STRIKE", "SHIELD", "STRIKE"],
        "dead_cells": [],
        "showcase_enemy": "RUNNER",
        "level_fn": _lesson_02_level,
        "hud_tip": "教学目标：【WASD】走位、【E】冲刺、【右键】WRITE 普攻、【1-5/滚轮】切换「直击/护盾/单剪」清场！",
        "pre_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学 2/3 · 战斗操作",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "RUNNER",
                "text": "第 2 课你会遇到灵活的「游走进程 RUNNER」。先记住三个救命键：【WASD】移动、【E】向鼠标方向短距无敌冲刺、【按住中键】进入慢放看清弹幕。",
            },
            {
                "speaker": "DeepSeek",
                "tag": "教学 2/3 · 战斗操作",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "RUNNER",
                "text": "除了剪线，【点击鼠标右键】可以随时朝射程内的敌人发射「WRITE 普攻」，不耗卡牌也不耗工作内存，非常适合补伤！",
            },
            {
                "speaker": "DeepSeek",
                "tag": "教学 2/3 · 战斗操作",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "RUNNER",
                "text": "屏幕底部是你的弧形手牌：按【数字键 1–5】或【滚轮 / Space】切牌。选「直击 STRIKE」左键点敌人重击，选「护盾 SHIELD」左键点战场即可开盾。上吧！",
            },
        ),
        "post_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学 2/3 · 通过！",
                "side": "left",
                "portrait": "deepseek",
                "text": "走位和出牌都很稳！你已经掌握了战斗里的移动、冲刺、WRITE 补伤和手牌切换。",
            },
            {
                "speaker": "DeepSeek",
                "tag": "教学 2/3 · 通过！",
                "side": "left",
                "portrait": "deepseek",
                "text": "最后一课，我们来看看左侧的【5×4 内存网格】、【工作内存 WORK】与【坏死格】是怎么配合运作的！",
            },
        ),
    },
    {
        "id": "tut_03",
        "step": 3,
        "total": 3,
        "title": "第 3 课 · 内存网格、坏死格与综合实战",
        "subtitle": "管理你的工作内存与画质",
        "deck": ["CUT", "STRIKE", "SHIELD", "ECC", "HEAL"],
        "dead_cells": [(3, 3), (3, 4)],
        "showcase_enemy": "WARD",
        "level_fn": _lesson_03_level,
        "hud_tip": "教学目标：先用「纠错 ECC」修好左侧红色坏死格，优先解决 WARD/引用链，留意 WORK 消耗与画质！",
        "pre_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学 3/3 · 内存与工作区",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "WARD",
                "text": "看屏幕左侧的【MEMORY_GRID 内存网格】：空着的格子就是你的「工作内存 WORK」上限，每次出牌都会临时占用它，随后按固定速度慢慢恢复。",
            },
            {
                "speaker": "DeepSeek",
                "tag": "教学 3/3 · 内存与工作区",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "WARD",
                "text": "这次我故意在网格右下角留了 2 个红色「坏死格」——坏死格既不能放牌，还会拉低你的【画质 QUAL】和工作内存！用「纠错 ECC」就能在战场上直接修好它。",
            },
            {
                "speaker": "DeepSeek",
                "tag": "教学 3/3 · 内存与工作区",
                "side": "left",
                "portrait": "deepseek",
                "enemy": "WARD",
                "text": "前方还有一枚会保护队友的「WARD 支援节点」和「LEAK 泄漏怪」。结合【CUT 剪线 + WRITE + 护盾/回血 + ECC 修格】完成最终毕业考吧！",
            },
        ),
        "post_dialogue": (
            {
                "speaker": "DeepSeek",
                "tag": "教学完成 // 准备远征",
                "side": "left",
                "portrait": "deepseek",
                "text": "恭喜毕业！林海远征中你会在 Git 分支林海里穿行：记得随时点左下角【整备】拖牌进内存（按 R 旋转、同名牌互拖免费合 ++），或在商店【系统调优】扩容内存与强化基础属性！",
            },
            {
                "speaker": "DeepSeek",
                "tag": "教学完成 // 准备远征",
                "side": "left",
                "portrait": "deepseek",
                "text": "以后随时按【H】键都能打开《系统教学手册》回看已遇到的机制，按【ESC】可随时暂停。准备好进入第一层「运行时层」了吗？",
            },
        ),
    },
)


def make_lesson_level(index):
    lesson = TUTORIAL_LESSONS[max(0, min(len(TUTORIAL_LESSONS) - 1, int(index)))]
    return copy.deepcopy(lesson["level_fn"]())

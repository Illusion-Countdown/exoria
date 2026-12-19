# -*- coding: utf-8 -*-
"""音效路由自检：战斗事件 → 音效名，不依赖真实声卡。"""
import os
import sys
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: F401  （audio_feedback 间接依赖）

from memory_run import events
from memory_run.platform import audio
from memory_run.platform import audio_feedback

# 拦截真正播放，只记录被请求的音效名
played = []
audio.play = lambda name, vol=1.0, gap=0.045: played.append(name)

bus = events.EventBus()
audio_feedback.BattleAudio(bus)


def cue(ev, **payload):
    played.clear()
    bus.emit(ev, **payload)
    return list(played)


cases = [
    ("护盾生成", events.BATTLE_WARD, {"target": None}, ["shield_up"]),
    ("护盾受击", events.BATTLE_SHIELD_ABSORB, {"node": None}, ["shield_hit"]),
    ("护盾破裂", events.BATTLE_SHIELD_BREAK, {"node": None}, ["shield_break"]),
    ("Boss 二阶段", events.BATTLE_BOSS_PHASE, {"node": None}, ["boss_phase"]),
    ("塔架全破", events.BATTLE_PYLON_DOWN, {"node": None}, ["pylon_down"]),
    ("全屏弹幕", events.BATTLE_BOSS_RING, {"node": None}, ["ring_fire"]),
    ("核心暴露", events.BATTLE_BOSS_EXPOSED, {"node": None}, ["core_burst"]),
    ("无敌受击", events.BATTLE_DAMAGE, {"node": None, "dmg": 1, "mode": "immune"},
     ["boss_invuln"]),
    ("普通伤害不响无敌音", events.BATTLE_DAMAGE,
     {"node": None, "dmg": 1, "mode": "hit"}, []),
    # 新基础牌：用卡事件按卡 key 分发，不改战斗事件
    ("连剪", events.BATTLE_CARD_CAST,
     {"card": SimpleNamespace(key="SLICE"), "player": None, "work": 3},
     ["slice"]),
    ("回血", events.BATTLE_CARD_CAST,
     {"card": SimpleNamespace(key="HEAL"), "player": None, "work": 2},
     ["heal"]),
    ("护盾", events.BATTLE_CARD_CAST,
     {"card": SimpleNamespace(key="SHIELD"), "player": None, "work": 2},
     ["shield_up"]),
    ("持续回血", events.BATTLE_CARD_CAST,
     {"card": SimpleNamespace(key="REGEN"), "player": None, "work": 2},
     ["regen"]),
    ("直击", events.BATTLE_CARD_CAST,
     {"card": SimpleNamespace(key="STRIKE"), "player": None, "work": 2},
     ["strike"]),
    ("腐蚀", events.BATTLE_CARD_CAST,
     {"card": SimpleNamespace(key="CORRODE"), "player": None, "work": 4},
     ["corrode"]),
    ("回充", events.BATTLE_CARD_CAST,
     {"card": SimpleNamespace(key="RECHARGE"), "player": None, "work": 0},
     ["recharge"]),
    ("化敌为友", events.BATTLE_CARD_CAST,
     {"card": SimpleNamespace(key="BIND"), "player": None, "work": 6},
     ["bind"]),
    ("定时爆破", events.BATTLE_CARD_CAST,
     {"card": SimpleNamespace(key="OVERDUE"), "player": None, "work": 5},
     ["overdue"]),
    ("全量回收", events.BATTLE_CARD_CAST,
     {"card": SimpleNamespace(key="FULL_GC"), "player": None, "work": 8},
     ["full_gc"]),
    ("全场时停", events.BATTLE_CARD_CAST,
     {"card": SimpleNamespace(key="TIMESTOP"), "player": None, "work": 7},
     ["timestop"]),
    ("役使到期", events.BATTLE_NODE_KILLED,
     {"node": None, "source": "bind"}, ["bind_expire"]),
    # G 弃牌：离手、重抽、空牌堆与最后次数淘汰分别反馈。
    ("弃牌回堆", events.BATTLE_CARD_DISCARD,
     {"card": SimpleNamespace(key="CUT"), "player": None,
      "drawn": SimpleNamespace(key="STRIKE"), "returned": True,
      "uses_left": 1}, ["place", "select"]),
    ("弃牌最后使用", events.BATTLE_CARD_DISCARD,
     {"card": SimpleNamespace(key="CUT"), "player": None,
      "drawn": SimpleNamespace(key="STRIKE"), "returned": False,
      "uses_left": 0}, ["place", "select", "gc"]),
    ("弃牌牌堆为空", events.BATTLE_CARD_DISCARD,
     {"card": SimpleNamespace(key="CUT"), "player": None,
      "drawn": None, "returned": True, "uses_left": 1},
     ["place", "deny"]),
]
for label, ev, payload, expected in cases:
    got = cue(ev, **payload)
    assert got == expected, f"{label}: 期望 {expected}，实际 {got}"
    print(f"[ok] {label} -> {expected or '（静默）'}")

# 每个新音效都必须被某个事件路由到，避免"做了没用上"
routed = set()
for _label, ev, payload, _expected in cases:
    routed.update(cue(ev, **payload))
required = {"shield_up", "shield_hit", "shield_break", "boss_phase",
            "boss_invuln", "ring_fire", "core_burst", "pylon_down",
            "heal", "regen", "strike", "corrode", "slice",
            "recharge", "bind", "overdue", "full_gc", "timestop",
            "bind_expire"}
missing = required - routed
assert not missing, f"这些音效没有事件触发: {missing}"
print(f"[ok] {len(required)} 个音效全部有事件触发（ring_warn 暂无预警帧，未接）")

print("AUDIO CUE OK")

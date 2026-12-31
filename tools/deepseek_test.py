# -*- coding: utf-8 -*-
"""DeepSeek「深度思考」：5 秒充能后自动冲撞；命中非致命，不再由出牌触发。"""
import math
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.const import W, H
from memory_run import events
from memory_run.battle.constants import ws
from memory_run.core.model import Node, STRONG
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle


DT = 1.0 / 60.0


def make_battle(girl_id="deepseek"):
    level = {
        "code": "deepseek_unit", "title": "DEEPSEEK UNIT", "cn": "深测测试",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }
    run = RunState(level=level, deck_keys=[], girl_id=girl_id)
    run.base_crit_rate = 0.0
    run.crit_rate_bonus = -1.0
    battle = create_battle(run)
    battle.state = "playing"
    battle.intro_t = 0.0
    return run, battle


def add_enemy(b, x=None, y=None, hp=100.0, kind="MINION"):
    x = b.player_node.x + ws(80) if x is None else x
    y = b.player_node.y if y is None else y
    n = Node(kind, x, y, "DS." + kind, hp=hp)
    n.hostile = True
    n.targetable = True
    b.graph.add_node(n)
    root = b.root
    if root is not None:
        b.graph.add_edge(root, n, STRONG, unique=False)
    return n


def far_enemy(b, hp=100.0):
    return add_enemy(b, x=b.player_node.x + ws(300),
                     y=b.player_node.y - ws(100), hp=hp)


def run_charge(b, frames=600):
    """只推进跟班；不推进充能计时器，返回首个命中所需帧数。"""
    b.deepseek_ready = True
    b.deepseek_t = 0.0
    start = (b.deepseek_whale_x, b.deepseek_whale_y)
    moved = 0.0
    charged = False
    for i in range(frames):
        b.time += DT
        before = (b.deepseek_whale_x, b.deepseek_whale_y)
        b.update_deepseek_whale(DT)
        moved = max(moved, math.hypot(b.deepseek_whale_x - before[0],
                                      b.deepseek_whale_y - before[1]))
        charged = charged or bool(b.deepseek_whale_charging)
        if b.deepseek_last_strike is not None:
            return i + 1, moved, charged, start
        if b.deepseek_ready is False:
            raise AssertionError("charge consumed without a strike")
    raise AssertionError("whale never reached the enemy")


def test_timer_and_isolation():
    _, b = make_battle()
    ready_events = []
    b.bus.subscribe(events.BATTLE_DEEPSEEK_READY,
                    lambda p: ready_events.append(p))
    assert b.deepseek_ready is False
    b.update_status(4.9)
    assert b.deepseek_ready is False
    b.update_status(0.2)
    assert b.deepseek_ready is True
    assert len(ready_events) == 1
    assert b.deepseek_t == 0.0

    _, claude = make_battle("claude")
    claude.update_status(6.0)
    assert claude.deepseek_ready is False
    assert claude.deepseek_t == 5.0


def test_kill_shortens_and_dedup():
    _, b = make_battle()
    b.deepseek_t = 5.0
    n1 = add_enemy(b, hp=10.0)
    b.apply_damage(n1, 999.0, source="test")
    assert b.deepseek_t == 4.0, b.deepseek_t
    # 同一敌人只计一次
    b.deepseek_note_kill(n1)
    assert b.deepseek_t == 4.0
    n2 = add_enemy(b, hp=10.0)
    b.apply_damage(n2, 999.0, source="test")
    assert b.deepseek_t == 3.0
    # 准备中击杀 → 立即准备好
    b.deepseek_t = 1.0
    n3 = add_enemy(b, hp=10.0)
    ready_events = []
    b.bus.subscribe(events.BATTLE_DEEPSEEK_READY,
                    lambda p: ready_events.append(p))
    b.apply_damage(n3, 999.0, source="test")
    assert b.deepseek_ready is True
    assert len(ready_events) == 1
    # 准备好后击杀不累计下一次
    b.deepseek_t = 0.0
    n4 = add_enemy(b, hp=10.0)
    b.apply_damage(n4, 999.0, source="test")
    assert b.deepseek_t == 0.0 and b.deepseek_ready is True


def test_chain_gc_counts():
    _, b = make_battle()
    b.deepseek_t = 5.0
    a = add_enemy(b, hp=100.0)
    child = Node("MINION", a.x + ws(40), a.y, "GC.CHILD", hp=30.0)
    child.hostile = True
    child.targetable = True
    child.collectible = True
    b.graph.add_node(child)
    b.graph.add_edge(a, child, STRONG, unique=False)
    b.apply_damage(a, 999.0, source="test")
    assert not a.alive and not child.alive, (a.alive, child.alive)
    # 击杀 A + 引用回收 child，各缩短 1 秒
    assert b.deepseek_t == 3.0, b.deepseek_t


def test_auto_charge_after_ready():
    _, b = make_battle()
    n = far_enemy(b, hp=100.0)
    strike_events = []
    b.bus.subscribe(events.BATTLE_DEEPSEEK_STRIKE,
                    lambda p: strike_events.append(p))
    frames, moved, charged, start = run_charge(b)
    assert frames > 1
    assert charged, "whale should accelerate during the charge phase"
    assert moved > 1.0, "whale did not move toward the target"
    assert abs(n.hp - 76.0) < 0.01, n.hp
    assert n.alive
    assert b.deepseek_ready is False
    assert b.deepseek_t == 5.0
    assert b.deepseek_last_strike == b.time
    assert isinstance(b.deepseek_last_strike, float)
    info = b.deepseek_last_strike_info
    assert info["target"] is n and info["x"] == n.x and info["y"] == n.y
    assert abs(info["damage"] - 24.0) < 0.01
    assert len(strike_events) == 1
    assert strike_events[0]["target"] is n
    assert strike_events[0]["x"] == n.x and strike_events[0]["y"] == n.y
    assert b.deepseek_whale_charging is False
    assert b.deepseek_whale_target is None
    assert math.hypot(b.deepseek_whale_x - (start[0]),
                      b.deepseek_whale_y - start[1]) > 1.0


def test_nonlethal_leaves_one_hp():
    _, b = make_battle()
    n = far_enemy(b, hp=9.0)
    run_charge(b)
    assert n.alive, "nonlethal charge must not kill"
    assert n.hp == 1.0, n.hp
    assert b.deepseek_last_strike_info["target"] is n
    assert abs(b.deepseek_last_strike_info["damage"] - 8.0) < 0.01
    assert b.deepseek_ready is False


def test_charge_waits_without_enemy():
    _, b = make_battle()
    b.deepseek_ready = True
    b.deepseek_t = 0.0
    x0, y0 = b.deepseek_whale_x, b.deepseek_whale_y
    for _ in range(30):
        b.update_deepseek_whale(DT)
    assert b.deepseek_ready is True
    assert b.deepseek_last_strike is None
    assert b.deepseek_whale_charging is False
    assert math.hypot(b.deepseek_whale_x - x0, b.deepseek_whale_y - y0) <= 300


def test_damage_card_no_longer_consumes_charge():
    _, b = make_battle()
    n = add_enemy(b, hp=200.0)
    b.deepseek_ready = True
    b.deepseek_t = 0.0
    b.mouse = (n.x, n.y)
    b.write_cd = 0.0
    before = n.hp
    dmg = b.WRITE_POWER * b.damage_mult()
    b.write_attack()
    assert abs((before - n.hp) - dmg) < 0.02, n.hp
    assert b.deepseek_ready is True
    assert b.deepseek_last_strike is None
    # 旧钩子也已空操作，不能借出牌再补一次伤害。
    b.deepseek_begin_action()
    b.deepseek_end_action()
    assert b.deepseek_ready is True
    assert abs((before - n.hp) - dmg) < 0.02


def test_write_out_of_range_silent():
    _, b = make_battle()
    far = add_enemy(b, x=b.player_node.x + ws(400),
                    y=b.player_node.y, hp=200.0)
    b.mouse = (far.x, far.y)
    b.write_cd = 0.0
    seen = []
    b.bus.subscribe(events.BATTLE_WRITE,
                    lambda p: seen.append("write"))
    b.bus.subscribe(events.BATTLE_WRITE_HIT,
                    lambda p: seen.append("write_hit"))
    before = far.hp
    b.write_attack()
    assert b.write_cd == 0.0, b.write_cd
    assert seen == [], seen
    assert far.hp == before

    near = add_enemy(b, x=b.player_node.x + ws(80),
                     y=b.player_node.y, hp=200.0)
    b.mouse = (near.x, near.y)
    b.write_cd = 0.0
    seen.clear()
    b.write_attack()
    assert b.write_cd == getattr(b, "interval", 0.44)
    assert seen == ["write", "write_hit"], seen
    print("[ok] DeepSeek 超距离右键无动作/音效/冷却，射程内正常")


def main():
    test_timer_and_isolation()
    test_kill_shortens_and_dedup()
    test_chain_gc_counts()
    test_auto_charge_after_ready()
    test_nonlethal_leaves_one_hp()
    test_charge_waits_without_enemy()
    test_damage_card_no_longer_consumes_charge()
    test_write_out_of_range_silent()
    print("DEEPSEEK PASSIVE OK")


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((W, H))
    main()
    pygame.quit()

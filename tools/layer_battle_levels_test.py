# -*- coding: utf-8 -*-
"""两层 17 场战斗关卡（#300/#301）+ 现有敌人与手感优化（#284）综合验收测试。"""
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from memory_run.battle.constants import PLAY, WRITE_RANGE, ws  # noqa: E402
from memory_run.battle.entities import Projectile  # noqa: E402
from memory_run.battle.objective import CORE_MODES, TIMED_MODES, normalize_objective  # noqa: E402
from memory_run.content.level_schema import load_levels, new_level, validate_level  # noqa: E402
from memory_run.core.cards import Card  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402

FORBIDDEN_KINDS = {"AUTH_GATE", "LOGIN", "CAPTCHA", "REQUEST", "ENDPOINT", "WORKER"}

LAYER1_EXPECTED = [
    ("l1_01_c1l", "c1l", "ANNIHILATE", None, []),
    ("l1_02_c2l", "c2l", "ANNIHILATE", None, []),
    ("l1_03_c4u", "c4u", "ANNIHILATE", None, []),
    ("l1_04_c5u", "c5u", "TIMED_CLEAR", 45.0, []),
    ("l1_05_c7l", "c7l", "TIMED_CLEAR", 50.0, []),
    ("l1_06_c8l", "c8l", "TIMED_CLEAR", 40.0, []),
    ("l1_07_c10l", "c10l", "BREAK_CORE", None, ["core_loh"]),
    ("l1_08_c11l", "c11l", "BREAK_CORE", None, ["core_gate"]),
    ("l1_09_c13l", "c13l", "BREAK_CORE", None, ["core_splitter"]),
]

LAYER2_EXPECTED = [
    ("l2_01_c1l", "c1l", "ANNIHILATE", None, []),
    ("l2_02_c4u", "c4u", "ANNIHILATE", None, []),
    ("l2_03_c5l", "c5l", "TIMED_CLEAR", 45.0, []),
    ("l2_04_c8u", "c8u", "TIMED_CLEAR", 50.0, []),
    ("l2_05_c9u", "c9u", "TIMED_CLEAR", 50.0, []),
    ("l2_06_c10u", "c10u", "TIMED_BREAK_CORE", 45.0, ["core_ad_server"]),
    ("l2_07_c12u", "c12u", "TIMED_BREAK_CORE", 50.0, ["core_gate_l", "core_gate_r"]),
    ("l2_08_c14l", "c14l", "TIMED_BREAK_CORE", 65.0, ["core_loh_1", "core_loh_2", "core_splitter"]),
]


def _inp():
    return {"mvx": 0, "mvy": 0, "dash": False, "plan": False, "mouse": (960, 540)}


def _start(level, deck=None):
    b = create_battle(RunState(
        level=level,
        deck_keys=deck if deck is not None else ["CUT", "STRIKE", "LOSSY", "SWEEP"],
        seed=7,
    ))
    b.state = "playing"
    b.intro_t = 0.0
    b.player_node.x, b.player_node.y = 60.0, 960.0
    return b


def _clear_all_waves(b):
    for _ in range(1800):
        for n in list(b.graph.nodes):
            if n.alive and n.hostile:
                b.apply_damage(n, 99999.0, source="test")
        b.update(1 / 60, _inp())
        if b.state in ("clear", "dead"):
            break


def _kill_only_cores(b):
    for _ in range(1800):
        cores = [n for n in list(b.graph.nodes) if n.alive and b.is_core_node(n)]
        for c in cores:
            b.apply_damage(c, 99999.0, source="test")
        b.update(1 / 60, _inp())
        if b.state in ("clear", "dead"):
            break


def test_all_17_levels():
    by = {lv["code"]: lv for lv in load_levels()}
    all_specs = LAYER1_EXPECTED + LAYER2_EXPECTED
    assert len(all_specs) == 17

    for code, slot, mode, limit, targets in all_specs:
        assert code in by, f"missing level {code}"
        lv = by[code]
        errors = validate_level(lv)
        assert not errors, (code, errors)
        assert lv.get("slot") == slot, (code, lv.get("slot"))
        assert not lv.get("boss"), code
        # 确认不包含已废弃的登录验证组和换皮应用怪
        for w in [lv] + list(lv.get("extra_waves") or []):
            for sp in w.get("nodes") or []:
                assert sp["kind"] not in FORBIDDEN_KINDS, (code, sp["kind"])
        obj = normalize_objective(lv.get("objective"))
        assert obj["mode"] == mode, (code, obj)
        assert obj["time_limit_s"] == limit, (code, obj)
        assert obj["core_targets"] == targets, (code, obj)

        # 1. 胜利验证
        b = _start(lv)
        if mode in CORE_MODES:
            if code == "l1_08_c11l":
                assert b.gate_lock_count(b.by_id["core_gate"]) == 2
            elif code == "l2_06_c10u":
                assert b.contract is None
                assert any(getattr(e, "ad_feed", False) for e in b.graph.edges)
                assert any(getattr(e, "ad_close", False) for e in b.graph.edges)
            elif code == "l2_07_c12u":
                assert b.gate_lock_count(b.by_id["core_gate_l"]) == 2
                assert b.gate_lock_count(b.by_id["core_gate_r"]) == 2
            elif code == "l2_08_c14l":
                b.apply_damage(b.by_id["core_loh_1"], 99999.0, source="test")
                assert b.state == "playing" and b.wave_wait > 0.0

            _kill_only_cores(b)
            assert b.state == "clear" and b.ending == "clear", (code, b.state, b.ending)
            non_cores_alive = [
                n for n in b.graph.nodes
                if n.alive and n.hostile and not b.is_core_node(n)
            ]
            assert len(non_cores_alive) >= 1, (code, "expected non-core enemies left alive")
        else:
            if code == "l2_04_c8u":
                assert b.contract is None
                assert any(getattr(e, "ad_feed", False) for e in b.graph.edges)
            _clear_all_waves(b)
            assert b.state == "clear" and b.ending == "clear", (code, b.state, b.ending)

        # 2. 限时超时失败验证
        if mode in TIMED_MODES:
            bt = _start(lv)
            bt.time = float(limit) - 0.05
            bt.update(0.1, _inp())
            assert bt.state == "dead" and bt.ending == "timeout", (code, bt.state, bt.ending)

        # 3. 玩家死亡失败验证
        bd = _start(lv)
        bd.damage_player(99999.0, force=True)
        assert bd.state == "dead" and bd.ending == "hp", (code, bd.state, bd.ending)

    # 4. SPLITTER 核心 1-9：母体死不能提前胜，整族清完即胜
    b_sp = _start(by["l1_09_c13l"])
    b_sp.apply_damage(b_sp.by_id["core_splitter"], 99999.0, source="test")
    assert b_sp.state == "playing" and b_sp.objective_state["core_remaining_count"] == 2
    _kill_only_cores(b_sp)
    assert b_sp.state == "clear"

    # 5. App 渲染回归
    app = App(headless=True)
    for sample_code in ("l1_05_c7l", "l1_08_c11l", "l2_04_c8u", "l2_07_c12u", "l2_08_c14l"):
        app.new_run(by[sample_code], ["CUT", "STRIKE", "LOSSY", "SHIELD"])
        app.battle.state = "playing"
        app.battle.intro_t = 0.0
        app.update(1 / 60)
        app.draw()

    print("[ok] 两层 17 场正式战斗关卡全部校验通过（零废弃应用怪）")


def test_284_enemy_and_combat_feel():
    lv = new_level("unit_284", "UNIT 284", "敌人与手感测试")
    lv["nodes"].extend([
        {"id": "s1", "kind": "SHORT", "p": [0.5, 0.5], "name": "S1"},
        {"id": "b1", "kind": "BRUTE", "p": [0.1, 0.5], "name": "B1"},
        {"id": "l1", "kind": "LOH", "p": [0.7, 0.3], "name": "L1"},
        {"id": "r1", "kind": "RUNNER", "p": [0.5, 0.3], "name": "R1"},
    ])
    lv["edges"].extend([
        ["scope", "b1", "STRONG"], ["scope", "l1", "STRONG"], ["scope", "r1", "STRONG"],
    ])
    b = _start(lv)
    assert WRITE_RANGE == ws(220)

    # 1. 冲刺无敌帧穿弹免伤；普通受击后 0.40s 内保护防同帧叠伤
    hp0 = b.hp
    b.dash_t = 0.14
    b.iframe = 0.0
    b.projectiles.append(Projectile(
        b.player_node.x, b.player_node.y, 0.0, 0.0, 12.0, 20.0, (255, 0, 0)))
    b.update_projectiles(0.02)
    assert b.hp == hp0 and len(b.projectiles) == 1, "冲刺应无伤穿弹"
    b.dash_t = 0.0
    b.update_projectiles(0.02)
    assert b.hp == hp0 - 20.0 and math.isclose(b.iframe, 0.40, abs_tol=1e-6)
    b.projectiles.append(Projectile(
        b.player_node.x, b.player_node.y, 0.0, 0.0, 12.0, 20.0, (255, 0, 0)))
    b.update_projectiles(0.02)
    assert b.hp == hp0 - 20.0, "受击保护期内不应被连续弹幕秒杀"

    # 2. SHORT 引爆检查实际距离：逃出爆炸圈外应 0 伤且不烧坏死格
    short = b.by_id["s1"]
    short.x, short.y = PLAY.centerx, PLAY.centery
    b.player_node.x, b.player_node.y = PLAY.left + 30.0, PLAY.bottom - 30.0
    short.data["fuse"] = 0.01
    b.iframe = 0.0
    hp_before = b.hp
    dead_before = len(b.deck.grid.dead)
    b.update_short(short, 0.05)
    assert not short.alive
    assert b.hp == hp_before and len(b.deck.grid.dead) == dead_before

    # 3. BRUTE 撞墙硬直附带易伤窗口
    brute = b.by_id["b1"]
    brute.x = PLAY.left + brute.r + 1.0
    brute.data["charge_t"] = 0.5
    brute.data["charge_vx"] = -500.0
    brute.data["charge_vy"] = 0.0
    b.update_brute(brute, 0.1)
    assert brute.data["charge_stun"] > 1.0 and brute.data.get("vuln_t", 0.0) >= 2.0

    # 4. LOH 放完环形弹幕进入过热易伤窗口
    loh = b.by_id["l1"]
    loh.data["heavy_windup"] = 0.01
    loh.data["loh_mode"] = "burst"
    b.update_loh(loh, 0.05)
    assert loh.data.get("vuln_t", 0.0) >= 2.0

    # 5. CORRODE 区域对范围内敌人施加减速
    runner = b.by_id["r1"]
    b.apply_card(Card("CORRODE"), (runner.x, runner.y))
    b.update_zones(0.05)
    assert runner.data.get("corrode_slow_t", 0.0) > 0.0

    print("[ok] #284 冲刺无敌、SHORT 距离判定、BRUTE/LOH 易伤窗口与 CORRODE 减速全部通过")


def test_p1_marked_enemies_and_debts():
    """#145 梁文峰一阶段标记敌人：17 关全覆盖 + CUT 干净无债 / 伤害击杀留债 / 核心胜利残留留债。"""
    by = {lv["code"]: lv for lv in load_levels()}
    immortal_kinds = {"LOH", "SHORT", "POPUP", "ROOT"}
    all_codes = [c for c, *_ in (LAYER1_EXPECTED + LAYER2_EXPECTED)]
    for code in all_codes:
        lv = by[code]
        waves = [lv] + list(lv.get("extra_waves") or [])
        marked_specs = []
        for w in waves:
            by_id = {sp["id"]: sp for sp in w.get("nodes") or []}
            for sp in w.get("nodes") or []:
                if not sp.get("marked"):
                    continue
                assert sp.get("mark_source") == "boss_scan", (code, sp)
                assert sp.get("echo_candidate") is True, (code, sp)
                assert sp["kind"] not in immortal_kinds, (code, sp)
                # 不应被 LOH 的不可剪强边锁死
                for e in w.get("edges") or []:
                    if e[1] == sp["id"] and e[2] == "STRONG":
                        assert by_id[e[0]]["kind"] != "LOH", (code, sp["id"])
                marked_specs.append(sp)
        assert len(marked_specs) >= 1, f"{code} 缺少梁文峰一阶段 marked 敌人"

    # 1. CUT/GC 干净回收 -> 0 债务
    b_clean = _start(by["l1_01_c1l"])
    m1 = b_clean.by_id["m1"]
    assert m1.data.get("marked") is True
    for e in list(b_clean.graph.incoming(m1, "STRONG")):
        b_clean.cut_edge(e)
    assert not m1.alive and m1.data.get("clean") is True
    b_clean.finalize(True)
    assert b_clean.run.final_debt.unresolved_count() == 0

    # 2. 伤害击杀标记敌人 -> 记入 damage_killed 债务，进入 P1 回声候选
    b_dmg = _start(by["l1_01_c1l"])
    m1_d = b_dmg.by_id["m1"]
    b_dmg.apply_damage(m1_d, 9999.0, source="strike")
    assert not m1_d.alive and m1_d.data.get("debt_type") == "damage_killed"
    b_dmg.finalize(True)
    assert b_dmg.run.final_debt.unresolved_count() == 1
    assert b_dmg.run.final_debt.records[0].source == "damage_killed"

    # 3. BREAK_CORE 击破核心提前胜利，未击杀的标记非核心敌人 -> 记入 unvisited 债务
    b_skip = _start(by["l1_07_c10l"])
    p1 = b_skip.by_id["p1"]
    assert p1.data.get("marked") is True and p1.alive
    b_skip.apply_damage(b_skip.by_id["core_loh"], 99999.0, source="strike")
    assert b_skip.state == "clear" and p1.alive
    b_skip.finalize(True)
    assert b_skip.run.final_debt.unresolved_count() == 1
    assert b_skip.run.final_debt.records[0].source == "unvisited"
    assert b_skip.run.final_debt.records[0].kind == "PYLON"
    print("[ok] #145 梁文峰一阶段标记敌人与三种债务路径（CUT干净/伤害击杀/核心胜利残留）全部通过")


def main():
    test_all_17_levels()
    test_284_enemy_and_combat_feel()
    test_p1_marked_enemies_and_debts()
    print("LAYER BATTLE LEVELS & 284 OK")
    pygame.quit()


if __name__ == "__main__":
    main()

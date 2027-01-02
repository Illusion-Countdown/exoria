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
    ("l1_05_c7l", "c7l", "TIMED_CLEAR", 38.0, []),
    ("l1_06_c8l", "c8l", "TIMED_CLEAR", 45.0, []),
    ("l1_07_c10l", "c10l", "BREAK_CORE", None, ["core_loh"]),
    ("l1_08_c11l", "c11l", "BREAK_CORE", None, ["core_gate"]),
    ("l1_09_c13l", "c13l", "BREAK_CORE", None, ["core_splitter"]),
]

LAYER2_EXPECTED = [
    ("l2_01_c1l", "c1l", "ANNIHILATE", None, []),
    ("l2_02_c4u", "c4u", "ANNIHILATE", None, []),
    ("l2_03_c5l", "c5l", "TIMED_CLEAR", 50.0, []),
    ("l2_04_c8u", "c8u", "TIMED_CLEAR", 55.0, []),
    ("l2_05_c9u", "c9u", "TIMED_CLEAR", 55.0, []),
    ("l2_06_c10u", "c10u", "TIMED_BREAK_CORE", 45.0, ["core_ad_server"]),
    ("l2_07_c12u", "c12u", "TIMED_BREAK_CORE", 55.0, ["core_gate_l", "core_gate_r"]),
    ("l2_08_c14l", "c14l", "TIMED_BREAK_CORE", 75.0, ["core_loh_1", "core_loh_2", "core_splitter"]),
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


def test_quality_drain_and_no_necro_instadeath():
    by = {lv["code"]: lv for lv in load_levels()}
    b = _start(by["l1_01_c1l"])
    # 1. 坏死格 >= 50% 不再触发 necro 即死（保持存活）
    total = b.deck.grid.w * b.deck.grid.h
    need = total // 2 + 2
    for idx in range(need):
        x, y = idx % b.deck.grid.w, idx // b.deck.grid.w
        b.deck.grid.dead.add((x, y))
    b.quality_drain = 0.0
    b.quality_penalty = 0.0
    b.work_used = 0.0
    hp0 = b.hp
    b.update_quality(0.5)
    assert b.state == "playing" and b.ending != "necro", (b.state, b.ending)

    # 2. 画质归零 0.8s 内有缓冲不掉血；超过 0.8s 改为持续掉血（不触发瞬死，且不给受击无敌帧）
    b.quality_penalty = 120.0
    assert b.quality() == 0.0
    b.crash_t = 0.0
    b.crash_tick_t = 0.0
    b.hp = hp0
    b.iframe = 0.0
    b.update_quality(0.7)
    assert b.state == "playing" and abs(b.hp - hp0) < 1e-6, b.hp
    # 再经过 1.0s：不再在 1.2s 瞬死，而是持续掉血，且不给 iframe
    for _ in range(10):
        b.update_quality(0.1)
    assert b.state == "playing", "画质归零 1.7s 不应瞬间判死"
    assert b.hp < hp0 and b.iframe == 0.0, (b.hp, hp0, b.iframe)
    # 持续失血至 0 HP 时走 render 失败结算
    for _ in range(250):
        if b.state != "playing":
            break
        b.update_quality(0.1)
    assert b.state == "dead" and b.ending == "render", (b.state, b.ending)
    print("[ok] 已移除 necro 即死，画质归零改为 0.8s 缓冲后持续掉血并可正常结算")


def test_unified_card_upgrades():
    from memory_run.content.card_defs import (
        CARD_DEFS, CARD_UPGRADES, card_effective_work,
        card_effective_uses, card_effective_desc,
        SWEEP_UP_RADIUS, OVERDUE_UP_RADIUS,
    )
    from memory_run.core.cards import Card, card_max_uses
    from memory_run.core.model import Node, STRONG

    # 全部 16 张牌均具备唯一 ++ 升级定义，且不污染 CARD_DEFS 原始键
    assert set(CARD_UPGRADES) == set(CARD_DEFS)
    for k, d in CARD_DEFS.items():
        assert "up" not in d and "uses_up" not in d
        base_c = Card(k, up=False)
        up_c = Card(k, up=True)
        assert card_effective_desc(up_c) != card_effective_desc(base_c), k

    by = {lv["code"]: lv for lv in load_levels()}
    b = _start(by["l1_01_c1l"])

    # 费用与次数覆盖校验
    assert b.card_work(Card("CUT", up=True)) == 1
    assert card_max_uses(Card("CUT", up=True)) == 3
    assert b.card_work(Card("SWEEP", up=True)) == 3
    assert b.card_work(Card("ECC", up=True)) == 0
    assert b.card_work(Card("REGEN", up=True)) == 1
    assert card_max_uses(Card("STRIKE", up=True)) == 3
    assert card_max_uses(Card("RECHARGE", up=True)) == 2
    assert b.card_work(Card("BIND", up=True)) == 4
    assert b.card_work(Card("OVERDUE", up=True)) == 3
    assert b.card_work(Card("FULL_GC", up=True)) == 4
    assert b.card_work(Card("TIMESTOP", up=True)) == 4

    # HEAL++ / SHIELD++ / REGEN++ / COMPRESS++ / RECHARGE++ / TIMESTOP++
    b.hp = 30.0
    assert b.apply_card(Card("HEAL", up=True), None) is True
    assert abs(b.hp - 72.0) < 1e-6
    assert b.apply_card(Card("SHIELD", up=True), None) is True
    assert b.player_shield == 48.0 and b.player_shield_t == 7.0
    assert b.apply_card(Card("REGEN", up=True), None) is True
    assert b.regen_t == 6.0 and b.regen_rate == 11.0
    assert b.apply_card(Card("COMPRESS", up=True), None) is True
    assert b.compress_t == 10.0 and b.compress_up is True
    assert b.apply_card(Card("RECHARGE", up=True), None) is True
    assert b.recharge_t == 8.0 and b.recharge_mult == 5.0
    assert b.apply_card(Card("TIMESTOP", up=True), None) is True
    assert b.timestop_t == 5.0 and abs(b.timestop_boss_cutoff - 2.5) < 1e-6

    # ECC++ 修 2 个坏死格并可净化临时画质污染
    b.deck.grid.dead.add((0, 0))
    b.deck.grid.dead.add((0, 1))
    b.deck.grid.dead.add((0, 2))
    b.twin_praise_penalty = 50.0
    b.twin_praise_t = 5.0
    assert b.apply_card(Card("ECC", up=True), None) is True
    assert len(b.deck.grid.dead) == 1
    assert abs(b.twin_praise_penalty - 5.0) < 1e-6

    # STRIKE++ 95 伤（且在 TIMESTOP++ 冻结期间享受 +40% = 133 非暴击基准伤）
    b.run.base_crit_rate = 0.0
    b.run.crit_rate_bonus = -1.0
    target = next(n for n in b.graph.hostiles() if n.alive)
    target.hp = target.max_hp = 500.0
    assert b.apply_card(Card("STRIKE", up=True), target) is True
    assert abs(target.hp - (500.0 - 95.0 * 1.4)) < 1e-4, target.hp
    assert b.apply_card(Card("CORRODE", up=True), (target.x, target.y)) is True
    z = b.area_zones[-1]
    assert z["t"] == 5.0 and z["dmg"] == 18.0 and abs(z["slow_mult"] - 0.55) < 1e-6
    assert b.apply_card(Card("OVERDUE", up=True), target) is True
    ob = b.delayed_blasts[-1]
    assert ob["t"] == 2.5 and ob["damage"] == 220.0 and abs(ob["radius"] - ws(OVERDUE_UP_RADIUS)) < 1e-6

    # SLICE++ 剪 3 条边返 2 点工作内存（给虚拟节点多挂 1 条保底边，隔离 GC 额外回能）
    b2 = _start(by["l1_01_c1l"])
    root = next(n for n in b2.graph.nodes if n.kind == "ROOT")
    edges = []
    for i in range(3):
        dn = Node("PYLON", root.x + ws(120 + i * 30), root.y + ws(80), f"D{i}", hp=100.0)
        b2.graph.add_node(dn)
        edges.append(b2.graph.add_edge(root, dn, STRONG, unique=False))
        b2.graph.add_edge(root, dn, STRONG, unique=False)
    b2.work_used = 4.0
    assert b2.apply_card(Card("SLICE", up=True), edges) is True
    assert abs(b2.work_used - 2.0) < 1e-6, b2.work_used

    # FULL_GC++ 回收 STRONG 入边 <= 2 的非 Boss 敌人；SWEEP++ 可剪 4 边
    b3 = _start(by["l1_01_c1l"])
    r3 = next(n for n in b3.graph.nodes if n.kind == "ROOT")
    t2 = Node("PYLON", r3.x + ws(140), r3.y + ws(100), "TWO_REF", hp=100.0)
    b3.graph.add_node(t2)
    b3.graph.add_edge(r3, t2, STRONG, unique=False)
    b3.graph.add_edge(r3, t2, STRONG, unique=False)
    assert b3.graph.refcount(t2) == 2
    assert b3.apply_card(Card("FULL_GC", up=True), None) is True
    assert not t2.alive

    # BIND++ 普通敌人役使时限 +3s（8 -> 11s）
    b4 = _start(by["l1_01_c1l"])
    tn = next(n for n in b4.graph.hostiles() if n.alive)
    assert b4.apply_card(Card("BIND", up=True), tn) is True
    assert tn.data["bind_t"] == 11.0
    print("[ok] 全部 16 张卡牌统一 ++ 升级形态校验与实战效果测试全部通过")


def test_map_position_enemy_scaling():
    by = {lv["code"]: lv for lv in load_levels()}
    b1 = _start(by["l1_01_c1l"])   # danger=1 -> 1.00x HP / 1.00x dmg
    b5 = _start(by["l2_01_c1l"])   # danger=5 -> 3.92x HP / 1.26x dmg
    b9 = _start(by["l2_08_c14l"])  # danger=9 -> 7.68x HP / 1.52x dmg

    assert abs(b1.enemy_hp_scale() - 1.00) < 1e-6
    assert abs(b1.enemy_damage_scale() - 1.00) < 1e-6
    assert abs(b5.enemy_hp_scale() - 3.92) < 1e-6
    assert abs(b5.enemy_damage_scale() - 1.26) < 1e-6
    assert abs(b9.enemy_hp_scale() - 7.68) < 1e-6
    assert abs(b9.enemy_damage_scale() - 1.52) < 1e-6

    # l2_08_c14l 中 BRUTE 基础 140 HP * 7.68 = 1075 HP；伤害 10 -> 15.2
    brute = next(n for n in b9.graph.hostiles() if n.kind == "BRUTE")
    assert brute.max_hp == round(140.0 * 7.68), brute.max_hp
    assert abs(b9.enemy_out_damage(brute, 10.0) - 15.2) < 1e-6
    # Boss 房不受普通关地图缩放影响
    b_boss = _start(by["twin_cat_demo"])
    assert b_boss.enemy_hp_scale() == 1.0 and b_boss.enemy_damage_scale() == 1.0
    print("[ok] 普通战斗按地图深度（danger 1→9）自动提升敌人 HP 与伤害通过")


def test_partial_variation_and_warehouse_merge():
    from memory_run.ui.warehouse import WarehouseScene
    from memory_run.content import expanded_maps

    # 1. 4 位中 Boss 按本局种子跨两层随机分配（每局 4 位全覆盖且不重复，不同种子出场时机有变化）
    orders_seen = set()
    for seed in range(1, 15):
        m1 = expanded_maps.generate(seed, "runtime")
        m2 = expanded_maps.generate(seed, "application")
        b1 = [c["boss"] for c in sorted((c for c in m1["commits"] if c.get("type") == "boss"), key=lambda x: x["rank"])]
        b2 = [c["boss"] for c in sorted((c for c in m2["commits"] if c.get("type") == "boss"), key=lambda x: x["rank"])]
        assert len(b1) == 2 and len(b2) == 2
        assert set(b1 + b2) == {"refstorm", "gc_core", "captcha_vault", "grok_rival"}, (seed, b1, b2)
        orders_seen.add(tuple(b1 + b2))
    assert len(orders_seen) >= 4, f"4 位中 Boss 出场顺序应随种子随机变化，实际仅 {orders_seen}"

    # 1b. 第一层前段（rank==1）严格零精英、只出现入门基础敌种
    for seed in range(6):
        m = expanded_maps.generate_default(seed, "runtime")
        for c in m["commits"]:
            if c.get("type") == "battle" and int(c.get("rank", 0)) == 1:
                assert c["level"] in ("l1_01_c1l", "l1_02_c2l", "l1_10_chain_gc"), (seed, c)

    # 2. 正式普通关按 seed 轻随机化：同 seed 可复现，不同 seed 敌种有变化，骨架/核心/标记保持稳定
    by = {lv["code"]: lv for lv in load_levels()}
    lv = by["l1_02_c2l"]
    sigs = set()
    for seed in range(1, 15):
        b = create_battle(RunState(level=lv, deck_keys=["CUT", "SWEEP"], seed=seed))
        sigs.add(tuple(n.kind for n in b.graph.hostiles()))
    assert len(sigs) >= 2, f"expected seed variation, got {sigs}"
    # 同 seed 完全一致
    b_a = create_battle(RunState(level=lv, deck_keys=["CUT", "SWEEP"], seed=9))
    b_b = create_battle(RunState(level=lv, deck_keys=["CUT", "SWEEP"], seed=9))
    assert [n.kind for n in b_a.graph.hostiles()] == [n.kind for n in b_b.graph.hostiles()]

    # 3. 整备界面同名二合一 ++（支持一键合成 + 拖拽跨区合成，且保留最大减费）
    run = RunState(level=lv, deck_keys=["CUT", "CUT", "STRIKE", "STRIKE"])
    c_cut_0, c_cut_1 = [c for c in run.deck.cards if c.key == "CUT"]
    c_cut_1.work_discount = 1
    ws_scene = WarehouseScene(run)
    assert len(ws_scene.mergeable_pairs()) == 2
    assert ws_scene.merge_one(preferred_key="CUT") is True
    cuts = [c for c in run.deck.cards if c.key == "CUT"]
    assert len(cuts) == 1 and cuts[0].up is True and cuts[0].work_discount == 1
    # 拖拽合成：把仓库里的 STRIKE 拖到网格里的 STRIKE 上松手
    s0, s1 = [c for c in run.deck.cards if c.key == "STRIKE"]
    run.deck.grid.remove(s1)
    run.deck.vault.append(s1)
    surf = pygame.Surface((2560, 1440))
    ws_scene.draw(surf, 0.0, mouse=(0, 0))
    target_rect = next(r for r, c in ws_scene._grid_card_rects if c is s0)
    ws_scene.held = s1
    run.deck.vault.remove(s1)
    ws_scene.release(target_rect.center)
    assert ws_scene.last_merge_ok is True
    strikes = [c for c in run.deck.cards if c.key == "STRIKE"]
    assert len(strikes) == 1 and strikes[0].up is True

    # 4. 战斗外获卡与手动修坏死格不再自动装配入网格（统一留在仓库待整备）
    r_manual = RunState(level=lv, deck_keys=["CUT"])
    assert len(r_manual.deck.grid.all_cards()) == 1 and len(r_manual.deck.vault) == 0
    new_c = r_manual.add_card("STRIKE")
    assert new_c.anchor is None and new_c in r_manual.deck.vault
    assert len(r_manual.deck.grid.all_cards()) == 1
    r_manual.add_dead_cells(1)
    r_manual.shards = 10
    assert r_manual.repair_dead(1, 2) == 1
    assert new_c.anchor is None and new_c in r_manual.deck.vault
    print("[ok] 小 Boss 顺序对调、正式关部分敌人轻随机化、整备同名二合一 ++ 与仓库手动装配全部通过")


def main():
    test_all_17_levels()
    test_284_enemy_and_combat_feel()
    test_p1_marked_enemies_and_debts()
    test_quality_drain_and_no_necro_instadeath()
    test_unified_card_upgrades()
    test_map_position_enemy_scaling()
    test_partial_variation_and_warehouse_merge()
    print("LAYER BATTLE LEVELS & 284 OK")
    pygame.quit()


if __name__ == "__main__":
    main()

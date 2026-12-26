# -*- coding: utf-8 -*-
"""第一层路线：#128 收尾 + #239 e7 REFSTORM；5 普通战斗 / 双子守卫 / P1 债务回声。"""
import copy
import os
import sys
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory_run.content import mapgen  # noqa: E402
from memory_run.content.level_schema import (  # noqa: E402
    ENEMY_GROUPS, load_levels,
)
from memory_run.run.mapsave import capture_run, restore_run  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402

MAP_BATTLES = ["custom_02", "custom_04", "custom_03", "custom_05", "custom_07"]
L2_ROUTE = ["c00", "b1", "b2", "b3", "d4", "b5", "b6", "e7", "b8", "b9",
            "g00"]


def _battle_kinds(level):
    waves = [level] + list(level.get("extra_waves") or [])
    return {node["kind"] for wave in waves for node in wave.get("nodes", [])}


def test_level_selection_and_boss_routes():
    skeleton = mapgen.load_skeleton()
    rules = mapgen.load_rules()
    assert rules["payload"]["battle"]["levels"] == MAP_BATTLES
    fixed = {c["id"]: c for c in skeleton["commits"]
             if c.get("role") in ("boss", "guardian")}
    assert fixed["d4"]["boss"] == "gc_core"
    assert fixed["e7"]["boss"] == "refstorm"
    assert fixed["g00"]["boss"] == "twin_cat"

    by = {lv["code"]: lv for lv in load_levels()}
    elite_hits = set()
    normal_slots = []
    for code in MAP_BATTLES:
        level = by[code]
        kinds = _battle_kinds(level)
        elites = {k for k in kinds if ENEMY_GROUPS.get(k) == "elite"}
        if elites:
            elite_hits |= elites
        else:
            normal_slots.append(code)
    assert elite_hits == {"GATE", "SPLITTER", "LOH"}, elite_hits
    assert normal_slots == ["custom_02", "custom_04"], normal_slots
    # 其余非 Boss 普通关也都不能夹带精英（或者混装多类精英）。
    for code in ("custom_03", "custom_05", "custom_07"):
        elites = {k for k in _battle_kinds(by[code])
                  if ENEMY_GROUPS.get(k) == "elite"}
        assert len(elites) == 1, (code, elites)
    for code in ("custom_06", "custom_08"):
        assert not ({k for k in _battle_kinds(by[code])
                     if ENEMY_GROUPS.get(k) == "elite"}), code

    fake = SimpleNamespace(levels=list(by.values()))
    def route(commit):
        lv = App._level_for_commit(fake, commit)
        return lv and lv.get("code")
    assert route({"type": "boss", "boss": "gc_core"}) == "custom_01"
    assert route({"type": "boss", "boss": "refstorm"}) == "rt_08_refstorm"
    assert route({"type": "guardian", "boss": "twin_cat"}) == "twin_cat_guardian"
    assert route({"type": "guardian", "boss": "runtime_layer_boss"}) == "rt_07"
    assert route({"type": "boss", "boss": "not_a_real_boss"}) == "custom_01"
    assert route({"type": "boss", "boss": "auditor"}) == "custom_01"
    assert by["rt_08_refstorm"]["boss"] is True
    assert any(n["kind"] == "REFSTORM" for n in by["rt_08_refstorm"]["nodes"])
    assert by["rt_07"]["id"] == "final_boss_p1_mark"
    assert by["custom_01"]["boss"] is True
    assert any(n["kind"] == "GC_CORE" for n in by["custom_01"]["nodes"])
    print("[ok] 五场战斗精英覆盖 / 纯普通关 / d4 GC_CORE / e7 REFSTORM / 第一层双子守卫")


def test_e7_enters_refstorm_battle():
    """#239：第一层地图 e7 真实进入 REFSTORM 战斗，而不是 GC_CORE。"""
    app = App(fullscreen=False, headless=True)
    app.run = RunState(level=app.levels[0], deck_keys=["CUT"] * 5, seed=1)
    assert app.start_map(mapgen.generate(0))
    state = app.map_state
    route = ["b1", "b2", "b3", "d4", "b5", "b6", "e7"]
    for cid in route:
        assert state.arrive(cid), (cid, state.last_error)
        if cid != "e7":
            assert state.complete(), (cid, state.last_error)
    assert state.head == "e7"
    assert state.enter("e7").get("boss") == "refstorm"
    assert app.map_enter_node()
    assert app.state == "battle", app.state
    battle = app.battle
    assert battle.room["code"] == "rt_08_refstorm", battle.room["code"]
    boss = next(n for n in battle.graph.nodes if n.kind == "REFSTORM")
    assert boss.alive and boss.hp == boss.max_hp == 420.0
    assert boss.data.get("boss") == "refstorm"
    assert battle.refstorm_layers(boss) == 3
    assert len(battle.refstorm_anchors(boss)) == 2
    assert not any(n.kind == "GC_CORE" for n in battle.graph.nodes)
    print("[ok] e7 进入 rt_08_refstorm：420 HP / 初始 3 层 / 2 个引用锚")


def test_unvisited_marked_enemies_become_p1_echoes():
    app = App(fullscreen=False, headless=True)
    app.run = RunState(level=app.levels[0], deck_keys=["CUT"], seed=1)
    # 旧 25 节点兼容图的第一层 g00 已改为双子猫；这里保留原 5 场自定义战斗
    # 的未访问标记敌人样本，临时使用第二层最终守卫 id 验证梁文峰 P1 债务回声。
    legacy = mapgen.generate(0)
    for commit in legacy["commits"]:
        if commit.get("type") == "guardian":
            commit["boss"] = "runtime_layer_boss"
    assert app.start_map(legacy)
    state = app.map_state
    for cid in L2_ROUTE[1:]:
        assert state.arrive(cid), (cid, state.last_error)
        if cid != "g00":
            assert state.complete(), (cid, state.last_error)
    assert state.head == "g00"
    assert app.map_enter_node()
    b = app.battle
    assert b.final_state.active
    echoes = [n for n in b.graph.nodes if n.data.get("final_echo_source")]
    assert {n.kind for n in echoes} == {"LOH", "MARKSMAN", "WARD"}, \
        [(n.kind, n.data.get("final_echo_source")) for n in echoes]
    assert sum(1 for n in echoes if n.data.get("final_echo_elite")) == 1
    sources = {n.data["final_echo_source"] for n in echoes}
    assert sources == {"a1:marksman", "c6:ward", "a9:loh"}, sources
    assert app.run.final_debt.unresolved_count() == 3
    print("[ok] 未访问战斗节点的 marked 敌人进入梁文峰 P1 债务回声")


def test_damage_killed_marked_enemy_records_after_clear_only():
    app = App(fullscreen=False, headless=True)
    app.run = RunState(level=app.levels[0], deck_keys=["CUT", "STRIKE"],
                       seed=1)
    assert app.start_map(mapgen.generate(0))
    assert app.map_arrive("b1")
    assert app.map_enter_node()
    b = app.battle
    assert b.room["code"] == "custom_04"
    b.state = "playing"
    b.intro_t = 0.0
    marked = [n for n in b.graph.nodes if n.data.get("marked")]
    assert len(marked) == 1 and marked[0].data["_level_id"] == "c"
    b.apply_damage(marked[0], 99999.0, source="strike")
    assert marked[0].data["clean"] is False
    assert marked[0].data["debt_type"] == "damage_killed"
    assert b._marked_debt_pending, "marked 伤害击杀应先进入待提交列表"
    assert not app.run.final_debt.records, "未清场前不能把债务落到 run"
    b.finalize(True)
    records = app.run.final_debt.records
    assert len(records) == 1
    rec = records[0]
    assert rec.node_id == "b1:c"
    assert rec.kind == "CYCLER" and rec.elite is False
    assert rec.source == "damage_killed" and rec.battle_id == "b1"

    snap = copy.deepcopy(capture_run(app.run))
    restored = RunState(level=app.levels[0], deck_keys=[])
    restore_run(restored, snap)
    assert restored.final_debt.snapshot() == app.run.final_debt.snapshot()

    # 失败战斗不提交 pending。
    app2 = App(fullscreen=False, headless=True)
    app2.run = RunState(level=app2.levels[0], deck_keys=["CUT", "STRIKE"],
                        seed=1)
    assert app2.start_map(mapgen.generate(0))
    assert app2.map_arrive("b1") and app2.map_enter_node()
    b2 = app2.battle
    b2.state = "playing"; b2.intro_t = 0.0
    m2 = next(n for n in b2.graph.nodes if n.data.get("marked"))
    b2.apply_damage(m2, 99999.0, source="strike")
    b2.finalize(False)
    assert not app2.run.final_debt.records

    # 干净 GC 同样不记债。
    standalone = create_battle(RunState(level=app.levels[1], deck_keys=[]))
    standalone.state = "playing"; standalone.intro_t = 0.0
    m3 = next(n for n in standalone.graph.nodes if n.data.get("marked"))
    standalone.gc_erase(m3)
    assert m3.data["clean"] is True and m3.data["debt_type"] is None
    standalone.finalize(True)
    assert not standalone.run.final_debt.records
    print("[ok] 伤害击杀清场后记债 / 失败不记 / GC 干净不记 / 快照可还原")


def main():
    test_level_selection_and_boss_routes()
    test_e7_enters_refstorm_battle()
    test_unvisited_marked_enemies_become_p1_echoes()
    test_damage_killed_marked_enemy_records_after_clear_only()
    print("FIRST LAYER ROUTE 128 OK")


if __name__ == "__main__":
    main()

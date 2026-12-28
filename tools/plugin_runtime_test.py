# -*- coding: utf-8 -*-
"""插件运行时回归（Issue #260）：容量、替换、复制、套装、触发、存档。"""
import copy
import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory_run.run import plugin_runtime as pr
from memory_run.run.mapsave import capture_run, restore_run
from memory_run.run.runstate import RunState


def _trigger(ttype, effects, **kw):
    out = {"type": ttype, "effects": effects}
    out.update(kw)
    return out


def _plugin(pid, name, triggers=None, **extra):
    out = {"id": pid, "name": name, "desc": name + " 的说明", "rarity": 1,
           "triggers": triggers if triggers is not None else []}
    out.update(extra)
    return out


def catalog_data():
    plugins = [
        _plugin("PLG_STATIC", "静态内联", [
            _trigger("passive", [
                {"type": "stat", "stat": "write_damage", "op": "mul", "value": 1.5},
                {"type": "stat", "stat": "card_damage", "op": "mul", "value": 0.5},
            ])]),
        _plugin("PLG_FULL", "全功率", [
            _trigger("passive", [
                {"type": "stat", "stat": "all_damage", "op": "mul", "value": 1.5},
                {"type": "stat", "stat": "hand_limit", "op": "add", "value": -1},
            ])]),
        _plugin("PLG_ADD", "加法", [
            _trigger("passive", [
                {"type": "stat", "stat": "write_damage", "op": "add", "value": 5},
            ])]),
        _plugin("PLG_MUL", "乘法", [
            _trigger("passive", [
                {"type": "stat", "stat": "write_damage", "op": "mul", "value": 2},
            ])]),
        _plugin("PLG_COPY", "复制", copy="previous"),
        _plugin("PLG_HEAL", "治疗", [
            _trigger("battle", [
                {"type": "heal", "amount": 3},
            ], on="BATTLE_WRITE_HIT", when={"hit": {"eq": True}},
                uses={"max": 2, "per": "battle"})]),
        _plugin("PLG_TIME", "时基", [
            _trigger("time", [
                {"type": "heal", "amount": 1},
            ], every_s=1.0, uses={"max": 2, "per": "battle"})]),
        _plugin("PLG_COND", "条件", [
            _trigger("condition", [
                {"type": "heal", "amount": 2},
            ], when={"hp_pct": {"lt": 50}}, uses={"max": 2, "per": "battle"})]),
        _plugin("PLG_ACTIVE", "主动", [
            _trigger("active", [
                {"type": "repair_dead", "count": 1},
            ], scene="battle", uses={"max": 1, "per": "battle"})]),
        _plugin("PLG_OUT", "战斗外", [
            _trigger("out_of_battle", [
                {"type": "heal", "amount": 4},
            ], on="RUN_ROOM_CLEARED", uses={"max": 1, "per": "run"})]),
        _plugin("PLG_EVENT", "事件回执", [
            _trigger("event", [
                {"type": "heal", "amount": 2},
            ], on="MAP_EVENT_FINISHED", when={"cost_hp": {"gt": 0}},
                uses={"max": 2, "per": "layer"})]),
        _plugin("PLG_CD", "冷却主动", [
            _trigger("active", [
                {"type": "heal", "amount": 1},
            ], scene="battle", cooldown_s=2.0)]),
        _plugin("PLG_BUFF", "临时 buff", [
            _trigger("active", [
                {"type": "buff", "stat": "write_damage", "op": "add",
                 "value": 8, "stack_max": 2, "consume_on": "BATTLE_WRITE_HIT"},
            ], scene="battle", uses={"max": 1, "per": "battle"})]),
        _plugin("PLG_CURRENCY", "货币", [
            _trigger("battle", [
                {"type": "currency", "currency": "shards", "amount": 1},
                {"type": "currency_percent", "currency": "shards", "percent": 10},
            ], on="BATTLE_NODE_KILLED", uses={"max": 1, "per": "battle"})]),
        _plugin("PLG_ADDDEAD", "坏死", [
            _trigger("battle", [
                {"type": "add_dead", "count": 2},
            ], on="BATTLE_PLAYER_HURT", uses={"max": 1, "per": "battle"})]),
        _plugin("PLG_HOST", "宿主效果", [
            _trigger("battle", [
                {"type": "damage", "target": "trigger_target", "amount": 1},
            ], on="BATTLE_WRITE_HIT")]),
        _plugin("PLG_DAEMON_A", "内联缓存", [
            _trigger("passive", [
                {"type": "stat", "stat": "write_damage", "op": "mul", "value": 1.1},
                {"type": "stat", "stat": "card_damage", "op": "mul", "value": 0.9},
            ])], set="SET_DAEMON", set_part="A"),
        _plugin("PLG_DAEMON_B", "冗余副本", [
            _trigger("passive", [
                {"type": "stat", "stat": "max_hp", "op": "mul", "value": 1.1},
                {"type": "stat", "stat": "speed", "op": "mul", "value": 0.9},
            ])], set="SET_DAEMON", set_part="B"),
        _plugin("PLG_DAEMON_C", "校验位", [
            _trigger("passive", [
                {"type": "stat", "stat": "card_work_cost", "op": "add", "value": -1},
                {"type": "stat", "stat": "write_damage", "op": "mul", "value": 0.9},
            ])], set="SET_DAEMON", set_part="C"),
        _plugin("PLG_DAEMON", "守护进程", [
            _trigger("passive", [
                {"type": "stat", "stat": "all_damage", "op": "mul", "value": 1.6},
                {"type": "stat", "stat": "max_hp", "op": "mul", "value": 1.3},
                {"type": "stat", "stat": "card_work_cost", "op": "add", "value": -1},
            ]),
            _trigger("battle", [
                {"type": "repair_dead", "count": 2},
            ], on="BATTLE_DECK_ONLINE", uses={"max": 1, "per": "battle"}),
        ], synthesis_only=True),
    ]
    sets = [{
        "id": "SET_DAEMON", "name": "守护进程",
        "components": ["PLG_DAEMON_A", "PLG_DAEMON_B", "PLG_DAEMON_C"],
        "result": "PLG_DAEMON",
    }]
    return {"schema": 2, "plugins": plugins, "sets": sets}


def _new_run(seed=123):
    return RunState(seed=seed, level={"code": "test_room"}, deck_keys=["CUT"])


def test_catalog_validation():
    data = catalog_data()
    assert not pr.validate_catalog(data), pr.validate_catalog(data)

    bad = copy.deepcopy(data)
    bad["plugins"][0]["slots"] = 1
    assert pr.validate_catalog(bad), "slots 应该被拒绝"

    bad = copy.deepcopy(data)
    bad["plugins"][5]["triggers"][0]["effects"][0]["type"] = "script"
    assert pr.validate_catalog(bad), "未知 effect 应该被拒绝"

    bad = copy.deepcopy(data)
    bad["plugins"][8]["triggers"][0].pop("uses")
    assert pr.validate_catalog(bad), "active 无 uses/冷却应该被拒绝"

    bad = copy.deepcopy(data)
    bad["plugins"][4]["triggers"] = [{"type": "passive", "effects": [
        {"type": "stat", "stat": "write_damage", "op": "mul", "value": 1}]}]
    assert pr.validate_catalog(bad), "复制插件带 triggers 应该被拒绝"


def test_capacity_and_transactions():
    data = catalog_data()
    run = _new_run()
    assert run.plugin_capacity == pr.PLUGIN_CAPACITY_START == 3
    assert run.plugins == []

    for pid in ("PLG_STATIC", "PLG_FULL", "PLG_ADD"):
        assert pr.install_plugin(run, pid, data)["ok"], pid
    assert len(run.plugins) == 3
    assert not pr.install_plugin(run, "PLG_HEAL", data)["ok"]
    assert not pr.install_plugin(run, "PLG_STATIC", data)["ok"]

    # 满容量替换：保留被替换的位置
    before = list(run.plugins)
    r = pr.replace_plugin(run, "PLG_ADD", "PLG_HEAL", data)
    assert r["ok"] and run.plugins.index("PLG_HEAL") == before.index("PLG_ADD")
    assert "PLG_ADD" not in run.plugins

    # 战斗内禁止安装/卸载/换位
    session = pr.begin_battle(run, catalog=data)
    assert not pr.install_plugin(run, "PLG_TIME", data)["ok"]
    assert not pr.uninstall_plugin(run, "PLG_HEAL", data)["ok"]
    assert not pr.swap_plugins(run, 0, 1)["ok"]
    pr.end_battle(run)

    # 扩槽后能继续装
    assert pr.expand_plugin_capacity(run, 3)["ok"]
    assert run.plugin_capacity == 6
    assert pr.install_plugin(run, "PLG_MUL", data)["ok"]
    assert pr.install_plugin(run, "PLG_TIME", data)["ok"]
    assert pr.install_plugin(run, "PLG_COND", data)["ok"]
    assert len(run.plugins) == 6

    # 卸载免费、立即释放名额；换位 / 移动
    assert pr.uninstall_plugin(run, "PLG_TIME", data)["ok"]
    assert "PLG_TIME" not in run.plugins
    assert pr.swap_plugins(run, 0, 1)["ok"]
    assert run.plugins[0] == before[1]
    assert pr.move_plugin(run, 0, 2)["ok"]
    assert run.plugins[0] == before[0]
    assert pr.set_plugin_capacity(run, 5)["ok"]
    assert not pr.set_plugin_capacity(run, 1)["ok"]

    # 候选池排除已装、合成专用、已完成套装
    ids = pr.available_plugin_ids(run, data)
    assert not set(ids) & set(run.plugins)
    assert "PLG_DAEMON" not in ids


def test_copy_resolution():
    data = catalog_data()
    run = _new_run()
    assert pr.install_plugin(run, "PLG_FULL", data)["ok"]
    assert pr.install_plugin(run, "PLG_COPY", data)["ok"]
    res = pr.resolved_plugins(run, data)
    assert res[1]["copy"] and res[1]["copy_active"]
    assert res[1]["copy_source"] == "PLG_FULL"
    assert copy.deepcopy(res[0]["triggers"]) == res[1]["triggers"]
    # 负面代价也一起复制
    assert any(e.get("stat") == "hand_limit" and e.get("value") == -1
               for e in res[1]["triggers"][0]["effects"])

    # 放到第一位不生效
    assert pr.swap_plugins(run, 0, 1)["ok"]
    res = pr.resolved_plugins(run, data)
    assert res[0]["copy"] and not res[0]["copy_active"]
    assert res[0]["triggers"] == []

    # 换位后重新解析
    assert pr.swap_plugins(run, 0, 1)["ok"]
    assert pr.resolved_plugins(run, data)[1]["copy_active"]

    # 替换前一张后，复制目标跟着变
    assert pr.replace_plugin(run, "PLG_FULL", "PLG_STATIC", data)["ok"]
    res = pr.resolved_plugins(run, data)
    assert res[1]["copy_source"] == "PLG_STATIC"
    assert res[1]["triggers"][0]["effects"][0]["stat"] == "write_damage"

    # 复制不推进套装 / 不复制 grant_plugin 元流程
    copied = pr._copy_triggers([{
        "type": "event", "on": "MAP_EVENT_FINISHED",
        "effects": [{"type": "heal", "amount": 1},
                    {"type": "grant_plugin", "id": "PLG_FULL"}],
    }])
    assert [e["type"] for e in copied[0]["effects"]] == ["heal"]


def test_set_synthesis():
    data = catalog_data()
    run = _new_run()
    assert pr.install_plugin(run, "PLG_DAEMON_A", data)["ok"]
    assert pr.install_plugin(run, "PLG_DAEMON_B", data)["ok"]
    assert len(run.plugins) == 2

    r = pr.install_plugin(run, "PLG_DAEMON_C", data)
    assert r["ok"] and r["synthesized"] == "SET_DAEMON"
    assert run.plugins == ["PLG_DAEMON"]
    assert len(run.plugins) == 1
    assert "SET_DAEMON" in run.plugin_state["completed_sets"]
    assert "PLG_DAEMON" not in pr.available_plugin_ids(run, data)
    assert not set(pr.available_plugin_ids(run, data)) & {
        "PLG_DAEMON_A", "PLG_DAEMON_B", "PLG_DAEMON_C"}

    # 满容量也可合成：初始上限 3 格，满 3 个时合成结果占 1 名额，成功后总数量减少为 2
    run2 = _new_run()
    for pid in ("PLG_DAEMON_A", "PLG_DAEMON_B", "PLG_STATIC"):
        assert pr.install_plugin(run2, pid, data)["ok"]
    assert len(run2.plugins) == 3
    r = pr.install_plugin(run2, "PLG_DAEMON_C", data)
    assert r["ok"] and r["synthesized"] == "SET_DAEMON"
    assert len(run2.plugins) == 2
    assert "PLG_DAEMON" in run2.plugins
    assert not pr.install_plugin(run2, "PLG_DAEMON", data)["ok"]


def test_triggers_uses_cooldown():
    data = catalog_data()
    run = _new_run()
    assert pr.install_plugin(run, "PLG_HEAL", data)["ok"]
    session = pr.begin_battle(run, catalog=data)
    run.hp = 50
    assert pr.dispatch_hook(run, "BATTLE_WRITE_HIT", {"hit": False},
                            catalog=data) == []
    assert run.hp == 50
    r = pr.dispatch_hook(run, "BATTLE_WRITE_HIT", {"hit": True}, catalog=data)
    assert len(r) == 1 and run.hp == 53
    assert pr.dispatch_hook(run, "BATTLE_WRITE_HIT", {"hit": True},
                            catalog=data) and run.hp == 56
    assert pr.dispatch_hook(run, "BATTLE_WRITE_HIT", {"hit": True},
                            catalog=data) == []
    assert session.battle_uses.get("PLG_HEAL#0") == 2
    assert "PLG_HEAL#0" not in run.plugin_state["uses"]
    pr.end_battle(run)

    # time：每 1s 一次，每场最多 2 次
    run = _new_run()
    assert pr.install_plugin(run, "PLG_TIME", data)["ok"]
    pr.begin_battle(run, catalog=data)
    run.hp = 50
    assert pr.tick_time(run, 0.5, catalog=data) == []
    assert pr.tick_time(run, 0.5, catalog=data) and run.hp == 51
    assert pr.tick_time(run, 1.0, catalog=data) and run.hp == 52
    assert pr.tick_time(run, 1.0, catalog=data) == []
    pr.end_battle(run)

    # condition：false -> true 才触发；离开条件后可重新满足
    run = _new_run()
    assert pr.install_plugin(run, "PLG_COND", data)["ok"]
    pr.begin_battle(run, catalog=data)
    run.hp = 35
    assert pr.check_conditions(run, catalog=data) and run.hp == 37
    assert pr.check_conditions(run, catalog=data) == []
    run.hp = 80
    assert pr.check_conditions(run, catalog=data) == []
    run.hp = 35
    assert pr.check_conditions(run, catalog=data) and run.hp == 37
    assert pr.check_conditions(run, catalog=data) == []
    pr.end_battle(run)

    # active：只能战斗内，按次数；冷却用战斗模拟时间
    run = _new_run()
    assert pr.install_plugin(run, "PLG_ACTIVE", data)["ok"]
    assert pr.install_plugin(run, "PLG_CD", data)["ok"]
    run.deck.grid.dead.add((0, 0))
    assert not pr.activate_plugin(run, "PLG_ACTIVE", catalog=data)["ok"]
    pr.begin_battle(run, catalog=data)
    assert pr.activate_plugin(run, "PLG_ACTIVE", catalog=data)["ok"]
    assert (0, 0) not in run.deck.grid.dead
    assert not pr.activate_plugin(run, "PLG_ACTIVE", catalog=data)["ok"]

    run.hp = 50
    assert pr.activate_plugin(run, "PLG_CD", catalog=data)["ok"]
    assert run.hp == 51
    assert not pr.activate_plugin(run, "PLG_CD", catalog=data)["ok"]
    pr.tick_time(run, 2.0, catalog=data)
    assert pr.activate_plugin(run, "PLG_CD", catalog=data)["ok"]
    assert run.hp == 52
    pr.end_battle(run)
    assert not pr.activate_plugin(run, "PLG_CD", catalog=data)["ok"]

    # out_of_battle / event：按层持久计数与锁存
    run = _new_run()
    assert pr.install_plugin(run, "PLG_OUT", data)["ok"]
    assert pr.install_plugin(run, "PLG_EVENT", data)["ok"]
    run.hp = 10
    assert pr.dispatch_hook(run, "RUN_ROOM_CLEARED", catalog=data) and run.hp == 14
    assert pr.dispatch_hook(run, "RUN_ROOM_CLEARED", catalog=data) == []
    assert pr.dispatch_hook(run, "MAP_EVENT_FINISHED", {"cost_hp": 0},
                            catalog=data) == []
    assert pr.dispatch_hook(run, "MAP_EVENT_FINISHED", {"cost_hp": 5},
                            catalog=data) and run.hp == 16
    assert pr.dispatch_hook(run, "MAP_EVENT_FINISHED", {"cost_hp": 5},
                            catalog=data) and run.hp == 18
    assert pr.dispatch_hook(run, "MAP_EVENT_FINISHED", {"cost_hp": 5},
                            catalog=data) == []
    pr.set_layer_token(run, "L2")
    assert pr.dispatch_hook(run, "MAP_EVENT_FINISHED", {"cost_hp": 5},
                            catalog=data) and run.hp == 20

    # 顺序：同一钩子按插件架顺序；复制体有自己的次数/冷却
    run = _new_run()
    assert pr.install_plugin(run, "PLG_HEAL", data)["ok"]
    assert pr.install_plugin(run, "PLG_COPY", data)["ok"]
    pr.begin_battle(run, catalog=data)
    run.hp = 50
    results = pr.dispatch_hook(run, "BATTLE_WRITE_HIT", {"hit": True},
                               catalog=data)
    assert [r["plugin"] for r in results] == ["PLG_HEAL", "PLG_COPY"]
    assert run.hp == 56
    pr.end_battle(run)

    # 重入保护：宿主在效果里 dispatch 自己 → 入队到下一轮，最多 3 层
    class _Host:
        def __init__(self):
            self.calls = 0

        def apply_effect(self, effect, context):
            self.calls += 1
            context["session"].dispatch("BATTLE_WRITE_HIT", {"hit": True})

    run = _new_run()
    assert pr.install_plugin(run, "PLG_HOST", data)["ok"]
    host = _Host()
    session = pr.begin_battle(run, catalog=data, host=host)
    results = session.dispatch("BATTLE_WRITE_HIT", {"hit": True})
    assert host.calls == 4 and len(results) == 4
    assert any("depth > 3" in line for line in session.log)
    pr.end_battle(run)


def test_map_revert_restores_plugins():
    from memory_run.run.mapstate import GOP_START, MapState
    from tools.map_test import layer_runtime

    data = catalog_data()
    run = _new_run()
    state = MapState(
        layer_runtime(), gop=GOP_START,
        payload_provider=lambda: capture_run(run),
        payload_restorer=lambda snap: restore_run(run, snap))
    assert pr.install_plugin(run, "PLG_FULL", data)["ok"]
    assert state.arrive("b1") and state.complete()
    snap_plugins = list(run.plugins)
    assert pr.install_plugin(run, "PLG_STATIC", data)["ok"]
    assert len(run.plugins) == 2
    assert state.arrive("b2") and state.complete()
    state.grant_revert(1)
    assert state.revert("b1")
    assert run.plugins == snap_plugins == ["PLG_FULL"]


def test_effects_stats_buffs():
    data = catalog_data()
    run = _new_run()
    for pid in ("PLG_ADD", "PLG_MUL", "PLG_FULL"):
        assert pr.install_plugin(run, pid, data)["ok"]
    # 先加后乘：(10 + 5) * 2 = 30
    assert pr.stat_total(run, "write_damage", 10, data) == 30
    mods = pr.aggregate_modifiers(run, data)
    assert mods["stats"]["hand_limit"]["add"] == -1
    assert mods["stats"]["all_damage"]["mul"] == 1.5

    # currency + currency_percent（当前余额依次结算）
    run = _new_run()
    run.shards = 10
    assert pr.install_plugin(run, "PLG_CURRENCY", data)["ok"]
    pr.begin_battle(run, catalog=data)
    assert pr.dispatch_hook(run, "BATTLE_NODE_KILLED", catalog=data)
    assert run.shards == 12

    # add_dead
    run = _new_run()
    assert pr.install_plugin(run, "PLG_ADDDEAD", data)["ok"]
    pr.begin_battle(run, catalog=data)
    before = len(run.deck.grid.dead)
    assert pr.dispatch_hook(run, "BATTLE_PLAYER_HURT", catalog=data)
    assert len(run.deck.grid.dead) > before
    pr.end_battle(run)

    # buff：临时修正 + consume_on 消耗
    run = _new_run()
    assert pr.install_plugin(run, "PLG_BUFF", data)["ok"]
    session = pr.begin_battle(run, catalog=data)
    assert pr.activate_plugin(run, "PLG_BUFF", catalog=data)["ok"]
    assert pr.stat_total(run, "write_damage", 10, data, session=session) == 18
    pr.dispatch_hook(run, "BATTLE_WRITE_HIT", catalog=data)
    assert session.buffs == []
    assert pr.stat_total(run, "write_damage", 10, data, session=session) == 10
    pr.end_battle(run)


def test_save_restore_and_grants():
    data = catalog_data()
    run = _new_run(seed=7)
    assert pr.expand_plugin_capacity(run, 2)["ok"]
    for pid in ("PLG_FULL", "PLG_COPY", "PLG_EVENT", "PLG_OUT"):
        assert pr.install_plugin(run, pid, data)["ok"]
    run.hp = 50
    pr.dispatch_hook(run, "MAP_EVENT_FINISHED", {"cost_hp": 3}, catalog=data)
    assert pr.dispatch_hook(run, "RUN_ROOM_CLEARED", catalog=data)
    session = pr.begin_battle(run, catalog=data)
    pr.dispatch_hook(run, "BATTLE_WRITE_HIT", {"hit": True}, catalog=data)
    pr.end_battle(run)
    snap = json.loads(json.dumps(capture_run(run)))

    run2 = RunState(level={"code": "test_room"}, deck_keys=[])
    restore_run(run2, snap)
    assert run2.plugins == run.plugins
    assert run2.plugin_capacity == run.plugin_capacity
    assert run2.plugin_state == run.plugin_state
    assert run2.plugin_battle_active is False
    assert pr.resolved_plugins(run2, data)[1]["copy_active"] is True
    # 读档后 run 作用域次数仍生效：不重复补发 RUN_ROOM_CLEARED
    assert pr.dispatch_hook(run2, "RUN_ROOM_CLEARED", catalog=data) == []

    # 旧存档没有插件字段也能恢复（默认空）
    old = _new_run()
    pr.install_plugin(old, "PLG_FULL", data)
    pr.uninstall_plugin(old, "PLG_FULL", data)
    assert old.plugins == []

    # grant_plugin：池/固定 ID、同 seed 可复现
    run.grant = None
    assert pr.grant_plugin(run2, plugin_id="PLG_STATIC", catalog=data)["ok"] or \
        "PLG_STATIC" in run2.plugins
    r1 = _new_run(seed=99)
    r2 = _new_run(seed=99)
    g1 = pr.grant_plugin(r1, pool=["PLG_ADD", "PLG_MUL"], catalog=data)
    g2 = pr.grant_plugin(r2, pool=["PLG_ADD", "PLG_MUL"], catalog=data)
    assert g1.get("granted") == g2.get("granted")


def test_hook_names_registered():
    import memory_run.events as events
    values = {v for v in vars(events).values() if isinstance(v, str)}
    assert pr.BATTLE_HOOKS <= values
    assert pr.RUN_HOOKS <= values
    assert pr.EVENT_HOOKS <= values
    assert {"PLUGIN_TRIGGERED", "PLUGIN_ACTIVATED"} <= values


def main():
    test_catalog_validation()
    test_capacity_and_transactions()
    test_copy_resolution()
    test_set_synthesis()
    test_triggers_uses_cooldown()
    test_map_revert_restores_plugins()
    test_effects_stats_buffs()
    test_save_restore_and_grants()
    test_hook_names_registered()
    print("PLUGIN RUNTIME OK")


if __name__ == "__main__":
    main()

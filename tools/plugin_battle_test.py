# -*- coding: utf-8 -*-
"""#259 插件与战斗结算接口回归：钩子、常驻修正、宿主效果、时间与闪避。"""
import copy
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory_run import events  # noqa: E402
from memory_run.battle.constants import wf, ws  # noqa: E402
from memory_run.core.cards import memory_grid_size  # noqa: E402
from memory_run.core.model import Node  # noqa: E402
from memory_run.run import plugin_runtime as pr  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402
from tools.plugin_runtime_test import catalog_data  # noqa: E402


def _level():
    return {
        "code": "plugin_test", "title": "PLUGIN TEST", "cn": "插件接口测试",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }


def _plugin(pid, name, triggers):
    return {"id": pid, "name": name, "desc": name, "rarity": 1,
            "triggers": triggers}


def _trigger(ttype, effects, **kw):
    out = {"type": ttype, "effects": effects}
    out.update(kw)
    return out


def _data_with_extra():
    data = copy.deepcopy(catalog_data())
    data["plugins"].extend([
        _plugin("PLG_TEST_WORK", "测试费用", [_trigger("passive", [
            {"type": "stat", "stat": "card_work_cost", "op": "add",
             "value": -1, "filter": {"card_key": "STRIKE"}},
            {"type": "stat", "stat": "card_uses", "op": "add", "value": -1},
        ])]),
        _plugin("PLG_TEST_DODGE", "测试闪避", [_trigger("passive", [
            {"type": "stat", "stat": "dodge_chance", "op": "add", "value": 0.5},
        ])]),
        _plugin("PLG_TEST_CAP", "测试上限", [_trigger("passive", [
            {"type": "stat", "stat": "max_hp", "op": "mul", "value": 1.5},
            {"type": "stat", "stat": "speed", "op": "mul", "value": 0.5},
        ])]),
        _plugin("PLG_TEST_DECK", "测试牌组", [_trigger(
            "battle", [
                {"type": "upgrade_card", "key": "STRIKE"},
                {"type": "remove_card", "key": "ECC"},
            ], on="BATTLE_CARD_CAST",
            when={"card_key": {"eq": "STRIKE"}})]),
    ])
    assert not pr.validate_catalog(data), pr.validate_catalog(data)
    return data


def _run(data=None, keys=("STRIKE",) * 6, seed=123):
    run = RunState(level=_level(), deck_keys=list(keys), seed=seed,
                   girl_id="gpt")
    if data is not None:
        run.plugin_catalog = data
    return run


def _install(run, *ids):
    for pid in ids:
        r = pr.install_plugin(
            run, pid, getattr(run, "plugin_catalog", None))
        assert r["ok"], (pid, r)


def _playing(run):
    b = create_battle(run)
    b.state = "playing"
    b.intro_t = 0.0
    b.iframe = 0.0
    return b


def _enemy(b, hp=1000.0, kind="MINION"):
    n = Node(kind, b.player_node.x + ws(80), b.player_node.y, "TEST", hp=hp)
    n.hostile = True
    n.targetable = True
    b.graph.add_node(n)
    return n


def _find(b, key):
    for i, card in enumerate(b.hand.slots):
        if card is not None and card.key == key:
            return i, card
    raise AssertionError("no card " + key)


def test_seven_battle_hooks():
    calls = []
    original = pr.PluginSession.dispatch

    def spy(session, hook, payload=None):
        calls.append(hook)
        return original(session, hook, payload)

    pr.PluginSession.dispatch = spy
    try:
        run = _run()
        b = _playing(run)
        n = _enemy(b)
        idx, card = _find(b, "STRIKE")
        assert b.use_card(card, ("slot", idx), target=n)
        b.mouse = (n.x, n.y)
        b.write_cd = 0.0
        b.write_attack()
        b.iframe = 0.0
        b.damage_player(5.0, force=True)
        b.apply_shockwave(n, 0, 0)
        b.apply_damage(n, 9999.0, source="test")
    finally:
        pr.PluginSession.dispatch = original

    expected = {
        "BATTLE_DECK_ONLINE", "BATTLE_CARD_CAST", "BATTLE_WRITE_HIT",
        "BATTLE_NODE_KILLED", "BATTLE_PLAYER_HURT", "BATTLE_GC_SHOCKWAVE",
        "BATTLE_ROOM_CLEAR",
    }
    assert expected <= set(calls), sorted(set(calls))
    print("[ok] 七个战斗结算点均直接触发插件 hook")


def test_stat_queries_and_damage_scopes():
    data = _data_with_extra()
    run = _run(data)
    _install(run, "PLG_STATIC", "PLG_FULL", "PLG_TEST_WORK")
    b = _playing(run)
    assert b.hand_limit == 2 and len(b.hand.slots) == 2
    assert b.hand.total() == 2
    card = b.hand.slots[0]
    assert card.key == "STRIKE"
    assert b.card_work(card) == 1
    assert b.plugin_card_max_uses(card) == 1

    n = _enemy(b, hp=1000.0)
    base = getattr(b, "power", b.WRITE_POWER) * b.damage_mult()
    write_dmg = b.plugin_stat("write_damage", base, {"enemy_kind": n.kind})
    all_mult = b.plugin_stat("all_damage", 1.0, {"enemy_kind": n.kind})
    b.mouse = (n.x, n.y)
    b.write_cd = 0.0
    before = n.hp
    b.write_attack()
    assert abs((before - n.hp) - write_dmg * all_mult) < 1e-5

    before = n.hp
    assert b.use_card(card, ("slot", 0), target=n)
    assert abs((before - n.hp) - 60.0 * 0.5 * 1.5) < 1e-5
    assert b.work_used == 1
    print("[ok] write_damage / card_damage / all_damage 与 hand_limit / work / uses")


def test_capacity_clamps_and_boss_recalc():
    run = _run(keys=["STRIKE"] * 24)
    _install(run, "PLG_FULL_POWER", "PLG_MEMORY_COMPRESS")
    b = _playing(run)
    assert b.hand_limit == 2 and b.hand.total() == 2
    assert (b.deck.grid.w, b.deck.grid.h) == (5, 2)
    assert len(b.deck.cards) == 24
    assert all(
        (not c.anchor) or (c.anchor[0] + c.shape[1] <= 2
                           and c.anchor[1] + c.shape[0] <= 5)
        for c in b.deck.cards)

    run.bosses_cleared = 1
    run._expand_after_boss()
    assert run.plugin_base_grid == (5, 5)
    expected = memory_grid_size(5, 5, int(5 * 5 * 0.5))
    assert (b.deck.grid.w, b.deck.grid.h) == expected
    b.plugin_end_battle()

    # 60% 上限插件与两倍内存压缩：乘到 6 格后不再缩小。
    run2 = _run()
    _install(run2, "PLG_MEMORY_COMPRESS", "PLG_COPY")
    b2 = _playing(run2)
    assert (b2.deck.grid.w, b2.deck.grid.h) == (3, 2)
    print("[ok] 手牌最低 1 / 内存 5×5→4×3→6 格 / Boss 扩格重算")


def test_effect_host_damage_heal_buff_and_time():
    data = _data_with_extra()
    run = _run(data)
    run.plugin_capacity = 4
    _install(run, "PLG_HOST", "PLG_HEAL", "PLG_BUFF", "PLG_TIME")
    b = _playing(run)
    n = _enemy(b, hp=1000.0)
    b.hp = b.run.hp = 50.0
    base = getattr(b, "power", b.WRITE_POWER) * b.damage_mult()
    assert b.plugin_session.activate("PLG_BUFF")["ok"]
    assert b.plugin_stat("write_damage", base, {}) == base + 8
    b.mouse = (n.x, n.y)
    b.write_cd = 0.0
    before = n.hp
    b.write_attack()
    assert abs((before - n.hp) - ((base + 8.0) + 1.0)) < 1e-5
    assert b.hp == 53.0, (b.hp, b.run.hp)
    assert not any(x.get("stat") == "write_damage"
                   for x in b.plugin_session.buffs)

    # 战斗有效时间 1 秒触发 PLG_TIME 的 heal 1。
    b.plugin_tick(0.5)
    assert b.hp == 53.0
    b.plugin_tick(0.5)
    assert b.hp == 54.0, (b.hp, b.run.hp)
    print("[ok] 宿主 damage/trigger_target、heal、临时 buff 消耗与 time tick")


def test_dodge_uses_run_rng_and_skips_hurt():
    import random
    data = _data_with_extra()
    run = _run(data)
    _install(run, "PLG_TEST_DODGE")
    b = _playing(run)
    assert b.plugin_dodge_chance() == 0.5
    for seed, should_dodge in ((7, True), (2, False)):
        b.hp = b.run.hp = 70.0
        b.iframe = 0.0
        b.run.rng = random.Random(seed)
        expected = random.Random(seed).random() < 0.5
        assert expected is should_dodge
        b.damage_player(10.0, force=True)
        assert (b.hp == 70.0) is should_dodge
        assert b.hp == (70.0 if should_dodge else 60.0)
    print("[ok] dodge_chance 由本局种子 RNG 判定，闪避时 HP 不变")


def test_caps_and_hand_floor():
    data = _data_with_extra()
    run = _run(data)
    base_hp, base_speed = run.max_hp, run.speed
    _install(run, "PLG_TEST_CAP")
    b = _playing(run)
    assert b.max_hp == base_hp * 1.5
    assert abs(b.speed - wf(max(40.0, base_speed * 0.5))) < 1e-6
    assert b.run.max_hp == b.max_hp
    b.plugin_end_battle()
    assert run.max_hp == base_hp

    run2 = _run(data)
    _install(run2, "PLG_FULL", "PLG_COPY")
    b2 = _playing(run2)
    assert b2.hand_limit == 1
    assert len(b2.hand.slots) == 1 and b2.hand.total() == 1
    print("[ok] max_hp / speed 修正、战斗后 max_hp 还原、hand_limit 最低 1")


def test_condition_and_status_effects():
    data = _data_with_extra()
    run = _run(data)
    _install(run, "PLG_COND", "PLG_ADDDEAD", "PLG_ACTIVE")
    b = _playing(run)
    b.hp = b.run.hp = 35.0
    b.plugin_hook("BATTLE_WRITE_HIT", {"hit": True})
    assert b.hp == 37.0, (b.hp, b.run.hp)
    before_dead = len(b.deck.grid.dead)
    b.iframe = 0.0
    b.hp = b.run.hp = 70.0
    b.damage_player(5.0, force=True)
    assert len(b.deck.grid.dead) >= min(16, before_dead + 2)
    if b.deck.grid.dead:
        before = len(b.deck.grid.dead)
        assert b.plugin_session.activate("PLG_ACTIVE")["ok"]
        assert len(b.deck.grid.dead) < before
    print("[ok] condition false→true、add_dead、active repair_dead / buff")


def test_deck_effects_in_host():
    data = _data_with_extra()
    run = _run(data, keys=("STRIKE", "STRIKE", "STRIKE",
                           "ECC", "ECC", "ECC"))
    _install(run, "PLG_TEST_DECK")
    b = _playing(run)
    assert len(b.deck.cards_of("ECC")) == 3
    idx, card = _find(b, "STRIKE")
    n = _enemy(b)
    assert b.use_card(card, ("slot", idx), target=n)
    assert len(b.deck.cards_of("ECC")) == 2
    assert any(c.key == "STRIKE" and c.up for c in b.deck.cards)
    print("[ok] 战斗钩子宿主 upgrade_card / remove_card 牌组操作")


def test_custom_level_waves_keep_plugin_state():
    data = _data_with_extra()
    level = _level()
    level["nodes"].append({
        "id": "base", "kind": "MINION", "p": [0.5, 0.5],
        "name": "BASE", "hp": 24,
    })
    level["edges"].append(["scope", "base", "STRONG"])
    level["extra_waves"] = [{
        "wait": 0.2,
        "nodes": [{"id": "w2", "kind": "MINION", "p": [0.4, 0.5],
                   "name": "WAVE.02", "hp": 24}],
        "edges": [],
    }]
    run = RunState(level=level, deck_keys=["STRIKE"] * 4, seed=123,
                   girl_id="gpt")
    run.plugin_catalog = data
    _install(run, "PLG_FULL")
    b = _playing(run)
    assert b.hand_limit == 2
    for node in list(b.graph.hostiles()):
        b.apply_damage(node, 99999.0, source="test")
    for _ in range(120):
        b.update(1 / 60, {"mouse": (0, 0), "mvx": 0, "mvy": 0})
        if b.wave_index > 1:
            break
    assert b.wave_index > 1
    assert any(n.name == "WAVE.02" for n in b.graph.nodes)
    assert b.hand_limit == 2
    assert abs(b.plugin_stat("all_damage", 1.0, {}) - 1.5) < 1e-9
    for node in list(b.graph.hostiles()):
        b.apply_damage(node, 99999.0, source="test")
    b.check_clear()
    assert b.state == "clear"
    print("[ok] 自定义关卡多波次保留插件会话与常驻修正，不绕过清场钩子")


def main():
    test_seven_battle_hooks()
    test_stat_queries_and_damage_scopes()
    test_capacity_clamps_and_boss_recalc()
    test_effect_host_damage_heal_buff_and_time()
    test_dodge_uses_run_rng_and_skips_hurt()
    test_caps_and_hand_floor()
    test_condition_and_status_effects()
    test_deck_effects_in_host()
    test_custom_level_waves_keep_plugin_state()
    print("PLUGIN BATTLE OK")


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""四目标基础判定 + 战斗结算奖励界面（普通/完美/Boss/层守卫）+ 防重复。"""
import copy
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from memory_run.battle.objective import ObjectiveConfigError, normalize_objective  # noqa: E402
from memory_run.content.level_schema import new_level  # noqa: E402
from memory_run.run import battle_rewards as BR  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui import app as app_module  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402


class DummyBattle:
    def __init__(self, cleared=True, hp=50.0, mode="ANNIHILATE", hp_spent=0.0):
        self.hp = hp
        self.result = {"cleared": bool(cleared), "objective_mode": mode,
                       "hp_spent": float(hp_spent), "perfect": hp_spent <= 0}
        self.ending = "clear" if cleared else "hp"
        self.finished = True


def _battle_level(objective, nodes):
    level = new_level("unit_settle_" + objective["mode"].lower(),
                      "UNIT SETTLE", "结算单元测试")
    for spec in nodes:
        level["nodes"].append(spec)
        level["edges"].append(["scope", spec["id"], "STRONG"])
    level["objective"] = objective
    return level


def test_objective_rules():
    assert normalize_objective(None)["mode"] == "ANNIHILATE"
    for bad in ({"mode": "TIMED_CLEAR"},
                {"mode": "TIMED_BREAK_CORE", "time_limit_s": 30},
                {"mode": "BREAK_CORE"},
                {"mode": "UNKNOWN"}):
        try:
            normalize_objective(bad)
        except ObjectiveConfigError:
            pass
        else:
            raise AssertionError("invalid objective accepted: %r" % (bad,))
    # 核心破坏：核心死亡时非核心还活着也立即胜利。
    level = _battle_level({"mode": "BREAK_CORE", "core_targets": ["LOH"]}, [
        {"id": "core", "kind": "LOH", "p": [0.5, 0.5], "name": "LOH.01", "hp": 80},
        {"id": "small", "kind": "MINION", "p": [0.3, 0.5], "name": "MINION.01", "hp": 30},
    ])
    b = create_battle(RunState(level=level, deck_keys=[]))
    b.state, b.intro_t = "playing", 0.0
    core = next(n for n in b.graph.nodes if n.kind == "LOH")
    small = next(n for n in b.graph.nodes if n.kind == "MINION")
    b.apply_damage(core, 99999, source="test")
    b.check_clear()
    assert b.state == "clear" and small.alive
    # 限时：超时 failed(timeout)，即使敌人还活着。
    level = _battle_level({"mode": "TIMED_CLEAR", "time_limit_s": 10}, [
        {"id": "small", "kind": "MINION", "p": [0.5, 0.5], "name": "M", "hp": 100},
    ])
    b = create_battle(RunState(level=level, deck_keys=[]))
    b.state, b.intro_t = "playing", 0.0
    b.time = 10.01
    b.check_clear()
    assert b.state == "dead" and b.ending == "timeout"
    # 限时清场：未超时且清光则胜。
    level = _battle_level({"mode": "TIMED_CLEAR", "time_limit_s": 40}, [
        {"id": "small", "kind": "MINION", "p": [0.5, 0.5], "name": "M", "hp": 20},
    ])
    b = create_battle(RunState(level=level, deck_keys=[]))
    b.state, b.intro_t = "playing", 0.0
    b.time = 5.0
    for n in list(b.graph.nodes):
        if n.alive and n.hostile:
            b.apply_damage(n, 99999, source="test")
    b.check_clear()
    assert b.state == "clear"
    # 完美只由 hp_spent 决定：旧 quality/new_dead 不再影响。
    rs = RunState(level=level, deck_keys=[])
    p0 = rs.complete_room(True, 1.0, 999.0, 5, 2.0, hp_spent=0.0)
    assert p0["perfect"] is True and p0["hp_spent"] == 0.0
    p1 = rs.complete_room(True, 100.0, 0.0, 0, 2.0, hp_spent=1.0)
    assert p1["perfect"] is False and p1["hp_spent"] == 1.0
    # 受伤路径实际记账。
    b = create_battle(RunState(level=_battle_level({"mode": "ANNIHILATE"}, [
        {"id": "m", "kind": "MINION", "p": [0.4, 0.5], "name": "M", "hp": 10}]), deck_keys=[]))
    b.state, b.intro_t = "playing", 0.0
    b.damage_player(7.0)
    assert b.hp_spent >= 7.0 - 1e-6
    # finalize 把新模式 / hp_spent 写入 result，App 才能据此走新结算分支。
    b2 = create_battle(RunState(level=_battle_level({"mode": "TIMED_CLEAR", "time_limit_s": 40}, [
        {"id": "m", "kind": "MINION", "p": [0.4, 0.5], "name": "M", "hp": 10}]), deck_keys=[]))
    b2.state, b2.intro_t = "playing", 0.0
    b2.time = 5.0
    b2.finalize(True)
    assert b2.result["objective_mode"] == "TIMED_CLEAR" and b2.result["hp_spent"] == 0.0
    assert b2.result["perfect"] is True


def test_reward_rules():
    assert [(m, BR.make_settlement(m, "battle", 0.0)["shards"])
            for m in ("ANNIHILATE", "TIMED_CLEAR", "BREAK_CORE", "TIMED_BREAK_CORE")] == [
        ("ANNIHILATE", 4), ("TIMED_CLEAR", 6), ("BREAK_CORE", 6), ("TIMED_BREAK_CORE", 7)]
    perfect = BR.make_settlement("TIMED_CLEAR", "battle", 0.0)
    non = BR.make_settlement("TIMED_CLEAR", "battle", 3.0)
    assert perfect["perfect"] and perfect["shards"] == 6 and perfect["heal_hp"] == 0 and perfect["repair_dead"] == 1
    assert (not non["perfect"]) and non["shards"] == 4 and non["heal_hp"] == 15 and non["repair_dead"] == 0
    boss = BR.make_settlement("ANNIHILATE", "boss", hp_spent=0.0)
    assert boss["shards"] == 8 and boss["heal_hp"] == 35 and boss["card_pick"] == 2 and not boss["perfect"]
    guard0 = BR.make_settlement("ANNIHILATE", "guardian", hp_spent=12.0, layer_index=0)
    assert guard0["kind"] == "guardian_enter_next" and guard0["shards"] == 5 and guard0["card_pick"] == 0
    guard1 = BR.make_settlement("ANNIHILATE", "guardian", hp_spent=12.0, layer_index=1)
    assert guard1["kind"] == "guardian_final" and guard1["max_hp_add"] == 0
    # apply：普通非完美 +15 capped；完美不 heal 但修 1 格；Boss +35/+8；守卫 max+16/满血/+5 碎片。
    run = RunState(level=None, deck_keys=[])
    run.hp, run.max_hp, run.shards = 98, 100, 0
    out = BR.apply_settlement(run, non)
    assert run.hp == 100 and run.shards == 4 and out["heal_hp"] == 2
    run.hp, run.shards = 60, 0
    run.add_dead_cells(2)
    d0 = len(run.deck.grid.dead)
    out = BR.apply_settlement(run, perfect)
    assert run.hp == 60 and run.shards == 6 and len(run.deck.grid.dead) == d0 - 1
    run.hp, run.shards = 40, 0
    out = BR.apply_settlement(run, boss)
    assert run.hp == 75 and run.shards == 8
    run.hp, run.max_hp, run.shards = 40, 100, 5
    out = BR.apply_settlement(run, guard0)
    assert run.hp == 116 and run.max_hp == 116 and run.shards == 10
    # 回溯/读档：结算入账和快照一致（简化验证 RunState 捕获/恢复）。
    from memory_run.run.mapsave import capture_run, restore_run
    run2 = RunState(level=None, deck_keys=[])
    run2.hp, run2.max_hp, run2.shards = 50, 100, 10
    snap = copy.deepcopy(capture_run(run2))
    BR.apply_settlement(run2, BR.make_settlement("ANNIHILATE", "battle", 0.0))
    assert run2.shards == 14
    restore_run(run2, snap)
    assert run2.shards == 10 and run2.hp == 50


def _settle_app(image_path=None):
    app = App(headless=True)
    assert app.reroll_entry(seed=1)
    assert app.start_formal_run()
    app.save_map_session = lambda: True
    return app


def _enter_fake_settlement(app, node_type, hp=50.0, mode="ANNIHILATE", hp_spent=0.0):
    st = app.map_state
    cid = next(cid for cid, c in st.commits.items()
               if c.get("type") == node_type and cid not in st.cleared)
    st.head = cid
    st.visited.add(cid)
    app._finished_handled = False
    app.battle = DummyBattle(True, hp, mode, hp_spent)
    app.on_battle_finished()
    return cid


def test_app_settlement_flow():
    # 普通完美：+50% 碎片、修 1 格、不回血；独立结算界面可点返回地图。
    app = _settle_app()
    app.run.hp = 50
    app.run.max_hp = 100
    app.run.shards = 0
    app.run.add_dead_cells(1)
    d0 = len(app.run.deck.grid.dead)
    cid = _enter_fake_settlement(app, "battle", hp=50.0, hp_spent=0.0)
    assert app.state == "settlement" and app.settlement["kind"] == "battle"
    assert app.settlement["perfect"] and app.run.shards == 4
    assert app.run.hp == 50 and len(app.run.deck.grid.dead) == d0 - 1
    app.draw()
    assert app.ui.get("confirm") is not None
    click_pos = app.ui["confirm"].center
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=click_pos))
    assert app.state == "map" and cid in app.map_state.cleared
    # 普通非完美：+15 HP capped，只基础碎片、不修格。
    app = _settle_app()
    app.run.hp, app.run.max_hp, app.run.shards = 90, 100, 0
    _enter_fake_settlement(app, "battle", hp=90.0, hp_spent=4.0)
    assert app.run.hp == 100 and app.run.shards == 3
    app.draw()
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=app.ui["confirm"].center))
    assert app.state == "map"
    # Boss：+35 HP、+8 碎片、5 选 2 张牌（进入仓库待整备）；选牌界面真实点击；确认后加牌。
    app = _settle_app()
    app.run.hp, app.run.max_hp, app.run.shards = 40, 100, 0
    before_cards = len(app.run.deck.cards)
    _enter_fake_settlement(app, "boss", hp=40.0, hp_spent=10.0)
    assert app.state == "settlement" and app.settlement["kind"] == "boss"
    assert app.run.hp == 75 and app.run.shards == 8
    assert len(app.settlement_cards) == 5
    app.draw()
    cards = app.ui["cards"]
    for idx in (0, 2):
        app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=cards[idx].center))
    assert app.settlement_picked == [0, 2]
    app.draw()
    assert app.ui.get("confirm") is not None
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=app.ui["confirm"].center))
    assert app.state == "map" and len(app.run.deck.cards) == before_cards + 2
    # 第一层守卫：最大 HP +16、回满、+5 碎片；确认后进入第二层新地图且保留已有资源。
    app = _settle_app()
    app.run.max_hp, app.run.hp, app.run.shards = 100, 40, 9
    before_cards = len(app.run.deck.cards)
    _enter_fake_settlement(app, "guardian", hp=40.0, hp_spent=30.0)
    assert app.settlement["kind"] == "guardian_enter_next"
    assert app.run.max_hp == 116 and app.run.hp == 116 and app.run.shards == 14
    assert app.state == "settlement"
    app.draw()
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=app.ui["confirm"].center))
    assert app.map_layer_index == 1 and app.state == "map"
    assert app.map_state.data.get("layer") == "application"
    assert app.run.max_hp == 116 and app.run.hp == 116 and app.run.shards == 14
    assert len(app.run.deck.cards) == before_cards
    # 第二层最终守卫：不再 +max/碎片；确认结束远征。
    app.map_layer_index = 1
    app.run.max_hp, app.run.hp, app.run.shards = 110, 60, 14
    _enter_fake_settlement(app, "guardian", hp=60.0, hp_spent=20.0)
    assert app.settlement["kind"] == "guardian_final"
    assert app.run.max_hp == 110 and app.run.shards == 14
    app.draw()
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=app.ui["confirm"].center))
    assert app.state == "end" and app.run.victory is True


def main():
    test_objective_rules()
    test_reward_rules()
    test_app_settlement_flow()
    print("BATTLE SETTLEMENT OK")
    pygame.quit()


if __name__ == "__main__":
    main()

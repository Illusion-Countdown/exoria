# -*- coding: utf-8 -*-
"""2×2 商店：分段分类/稀有概率、4 次刷新、插件替换、回溯/跳跃库存与地图行动。"""
import copy
import os
import sys
import tempfile
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from memory_run.content.level_schema import load_levels  # noqa: E402
from memory_run.content.map_schema import load_map_file  # noqa: E402
from memory_run.content import mapgen  # noqa: E402
from memory_run.content import expanded_maps as em  # noqa: E402
from memory_run.content.shop_names import shop_name  # noqa: E402
from memory_run.core.cards import CARD_DEFS  # noqa: E402
from memory_run.run import mapsave  # noqa: E402
from memory_run.run import plugin_runtime as pr  # noqa: E402
from memory_run.run.mapstate import MapState, REWIND_LIMIT, JUMP_LIMIT  # noqa: E402
from memory_run.run.runstate import RunState, DEFAULT_DECK  # noqa: E402
from memory_run.run.shop import ShopSession, infer_shop_segment  # noqa: E402
from memory_run.ui import app as app_module  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui import map_scene as ms  # noqa: E402


def _run(seed=1):
    return RunState(level=load_levels()[0], deck_keys=[], seed=seed)


def _map():
    return MapState(load_map_file(ROOT / "memory_run" / "content" / "maps" /
                                  "layer_runtime.json"))


def _click(app, pos):
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                        pos=pos))


def test_stock_rules_and_probabilities():
    assert ShopSession.SLOT_COUNT == 4
    assert ShopSession.REFRESH_LIMIT == 4 and ShopSession.REFRESH_COST == 1
    assert ShopSession.REWIND_PRICE == 2 and ShopSession.JUMP_PRICE == 3
    expected_weights = {
        1: {"card": 55, "plugin": 15, "rewind": 15, "jump": 15},
        2: {"card": 45, "plugin": 25, "rewind": 15, "jump": 15},
        3: {"card": 35, "plugin": 35, "rewind": 15, "jump": 15},
    }
    assert {segment: dict(weights) for segment, weights
            in ShopSession.TYPE_WEIGHTS_BY_SEGMENT.items()} == expected_weights
    assert ShopSession.RARE_CHANCE_BY_SEGMENT == {1: 0.40, 2: 0.55, 3: 0.70}
    samples = 600
    for segment, expected in expected_weights.items():
        first = {kind: 0 for kind in expected}
        for seed in range(samples):
            session = ShopSession(_run(seed), _map(), "runtime", "测试店",
                                  segment=segment)
            assert session.segment == segment
            assert dict(session.type_weights()) == expected
            assert len(session.items) == 4
            kinds = [it["kind"] for it in session.items]
            assert kinds[0] in first
            first[kinds[0]] += 1
            assert kinds.count("rewind") <= 1, kinds
            assert kinds.count("jump") <= 1, kinds
            cards = [it["key"] for it in session.items if it["kind"] == "card"]
            plugins = [it["id"] for it in session.items if it["kind"] == "plugin"]
            assert len(cards) == len(set(cards)), cards
            assert len(plugins) == len(set(plugins)), plugins
        for kind, pct in expected.items():
            got = first[kind] / float(samples)
            assert abs(got - pct / 100.0) < 0.07, (segment, kind, got, pct)
    seed2 = ShopSession(_run(2), _map(), "runtime", "测试店", segment=2)
    assert {it["kind"] for it in seed2.items} == {
        "card", "plugin", "rewind", "jump"}
    plugin = next(it for it in seed2.items if it["kind"] == "plugin")
    assert plugin["rarity"] in (0, 1, 2) and plugin["name"] and plugin["desc"]
    print("[ok] 4 格/三段分类权重 55-45-35 与插件 15-25-35/同轮回退跳跃各最多1次/"
          "卡牌与插件不重复")


def test_rare_card_chances_by_segment():
    expected = {1: 0.40, 2: 0.55, 3: 0.70}
    level = load_levels()[0]
    all_rares = [key for key, data in CARD_DEFS.items()
                 if data.get("rarity", 0) == 2]
    decks = (
        [],
        list(DEFAULT_DECK),
        ["ECC", "COMPRESS", "LOSSY", "CORRODE", "CUT", "SWEEP"],
        list(DEFAULT_DECK) + all_rares,
    )
    # 权重口径：无论持有多少卡，稀有档在“抽到卡牌”条件下都精确等于目标概率。
    for deck in decks:
        run = RunState(level=level, deck_keys=list(deck), seed=11)
        for segment, chance in expected.items():
            session = ShopSession(run, _map(), "runtime", "测试店",
                                  segment=segment)
            assert session.rare_chance() == chance
            pairs = session._weighted_card_pairs(set())
            rare_total = sum(weight for key, weight in pairs
                             if CARD_DEFS[key].get("rarity", 0) == 2)
            total = sum(weight for _key, weight in pairs)
            assert abs(rare_total / total - chance) < 1e-9, (
                segment, len(deck), rare_total / total, chance)
    # 实际抽取口径：默认牌组与高稀有持有牌组分别抽样，三段都要落在目标附近且递增。
    for deck in (list(DEFAULT_DECK),
                 ["ECC", "COMPRESS", "LOSSY", "CORRODE", "CUT", "SWEEP"]):
        run = RunState(level=level, deck_keys=list(deck), seed=20261227)
        got = {}
        for segment, chance in expected.items():
            session = ShopSession(run, _map(), "runtime", "测试店",
                                  segment=segment)
            draws = 4000
            rare = 0
            for _ in range(draws):
                item = session._choose_card(set())
                assert item is not None and item["kind"] == "card"
                if CARD_DEFS[item["key"]].get("rarity", 0) == 2:
                    rare += 1
            got[segment] = rare / float(draws)
            assert abs(got[segment] - chance) < 0.04, (
                len(deck), segment, got[segment], chance)
        assert got[1] < got[2] < got[3], got
    print("[ok] 卡牌内稀有档条件概率 40%/55%/70%，持有权重不改变目标占比")


def test_shop_segment_persistence_and_inference():
    run = _run(5)
    for layer in ("runtime", "application"):
        for key in em.map_keys(layer):
            state = MapState(em.generate(3, layer, key))
            assert infer_shop_segment(state) == 1
            bosses = sorted((c for c in state.commits.values()
                             if c["type"] == "boss"), key=lambda c: c["rank"])
            assert len(bosses) == 2
            state.head = bosses[0]["id"]
            assert infer_shop_segment(state) == 2
            state.head = bosses[1]["id"]
            assert infer_shop_segment(state) == 3
            state.head = state.guardian
            assert infer_shop_segment(state) == 3
    data = em.generate_default(1, "runtime")
    state = MapState(data)
    shop = next(c for c in state.commits.values() if c["type"] == "shop")
    session = ShopSession(run, state, "runtime", shop["name"],
                          segment=shop["segment"])
    saved = session.to_dict()
    assert saved["segment"] == shop["segment"]
    restored = ShopSession.from_dict(saved, run, state)
    assert restored.segment == session.segment
    assert restored.type_weights() == session.type_weights()
    assert restored.rare_chance() == session.rare_chance()
    # 旧存档没有 segment：按存档 HEAD 所在位置推导。
    state2 = MapState(data)
    state2.head = shop["id"]
    legacy = dict(saved)
    legacy.pop("segment", None)
    restored2 = ShopSession.from_dict(legacy, run, state2)
    assert restored2.segment == shop["segment"]
    assert infer_shop_segment(_map()) == 1
    print("[ok] 商店段位随会话存档，旧存档/整备商店可按地图进度回退推导")


def test_refresh_cap_cost_and_sold_slots():
    run = _run(2)
    run.shards = 20
    session = ShopSession(run, _map(), "runtime", "测试店")
    sold = next(i for i, it in enumerate(session.items)
                if it["kind"] == "card")
    ok, _msg = session.buy(sold)
    assert ok and session.items[sold] is None
    for n in range(1, 5):
        before = run.shards
        ok, msg = session.refresh()
        assert ok, msg
        assert run.shards == before - 1
        assert session.refresh_left == 4 - n
        assert session.items[sold] is None, "已售出格子刷新后应保持售罄"
    before = run.shards
    ok, msg = session.refresh()
    assert not ok and "已用完" in msg and run.shards == before
    poor = _run(1)
    poor.shards = 0
    s0 = ShopSession(poor, _map(), "runtime", "测试店")
    ok, msg = s0.refresh()
    assert not ok and "碎片不足" in msg and poor.shards == 0
    print("[ok] 刷新每次1碎片/最多4次/售罄格不回填/余额不足与用尽拒绝")


def test_action_purchase_caps_and_plugin_replace():
    run = _run(1)
    run.shards = 10
    state = _map()
    session = ShopSession(run, state, "runtime", "测试店")
    session.items = [
        {"kind": "rewind", "id": "rewind", "name": "回溯", "price": 2},
        {"kind": "jump", "id": "jump", "name": "跳跃", "price": 3},
        {"kind": "card", "key": "CUT", "price": 2},
        None,
    ]
    ok, msg = session.buy(0)
    assert ok and state.rewind_left == 1 and run.shards == 8
    assert session.items[0] is None
    ok, msg = session.buy(1)
    assert ok and state.jump_left == 1 and run.shards == 5
    assert session.items[1] is None
    state.grant_rewind(9)
    assert state.rewind_left == REWIND_LIMIT
    session.items[0] = {"kind": "rewind", "id": "rewind", "name": "回溯",
                        "price": 2}
    before = run.shards
    ok, msg = session.buy(0)
    assert not ok and "上限" in msg and run.shards == before
    state.grant_jump(9)
    assert state.jump_left == JUMP_LIMIT
    session.items[1] = {"kind": "jump", "id": "jump", "name": "跳跃",
                        "price": 3}
    ok, msg = session.buy(1)
    assert not ok and "上限" in msg and run.shards == before

    full = _run(3)
    full.shards = 60
    for pid in ("PLG_OPTIMIZER", "PLG_FULL_POWER", "PLG_DEBUG_VIEW", "PLG_COPY"):
        assert pr.install_plugin(full, pid)["ok"]
    fs = ShopSession(full, state, "runtime", "测试店")
    new_item = {"kind": "plugin", "id": "PLG_WRITE_THROUGH", "price": 5,
                "rarity": 0, "name": "直写", "desc": "测试插件"}
    fs.items = [copy.deepcopy(new_item), None, None, None]
    good = 0
    assert ShopSession.needs_plugin_replacement(new_item, full)
    before = (full.shards, list(full.plugins))
    ok, msg = fs.buy(good)
    assert not ok and "替换" in msg and (full.shards, full.plugins) == before
    ok, msg = fs.buy(good, replace_id="PLG_OPTIMIZER")
    assert ok, msg
    assert full.plugins[0] == "PLG_WRITE_THROUGH"
    assert full.shards == 60 - 5 and fs.items[good] is None
    print("[ok] 回溯2/跳跃3入账与持有上限3/2/满插件架替换购买")


def test_mapstate_rewind_and_jump_mechanics():
    state = MapState(mapgen.generate(1))
    payload = {"hp": 100, "shards": 0}
    state = MapState(mapgen.generate(1),
                     payload_provider=lambda: copy.deepcopy(payload),
                     payload_restorer=lambda data: payload.update(data))
    assert state.rewind_left == 0 and state.jump_left == 0
    assert not state.can_rewind()[0]
    assert not state.rewind()
    assert state.grant_rewind(9) == REWIND_LIMIT
    assert state.arrive("a1")
    payload["hp"], payload["shards"] = 60, 9
    assert state.complete()
    assert state.history[-2:] == [state.start, "a1"]
    assert state.can_rewind()[0]
    rw_before = state.rewind_left
    assert state.rewind()
    assert state.head == state.start and state.rewind_left == rw_before - 1
    assert payload == {"hp": 100, "shards": 0}, payload
    assert state.snapshots.get("a1") is None

    # 重新完成事件房后测试跳跃：只从已结算事件起跳，到同 rank 另一支线。
    assert state.arrive("a1")
    assert state.complete()
    assert state.grant_jump(9) == JUMP_LIMIT
    targets = [cid for cid in state.commits if state.can_jump(cid)[0]]
    assert targets, "事件房结算后应有合法跳跃目标"
    target = targets[0]
    assert state.jump(target)
    assert state.head == target and state.jump_left == JUMP_LIMIT - 1
    assert target in state.visited and target not in state.cleared
    assert state.jump_left == 1
    assert not state.can_jump(target)[0]
    print("[ok] MapState：0初始库存/回溯恢复RunState快照/事件房跳出并扣库存")


def test_app_shop_ui_and_map_actions():
    old_save = mapsave.SAVE_PATH
    old_app_save = app_module.SAVE_PATH
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "run.json"
        mapsave.SAVE_PATH = path
        app_module.SAVE_PATH = path
        try:
            app = App(fullscreen=False, headless=True)
            assert app.reroll_entry(seed=2)
            assert app.start_formal_run()
            app.run.shards = 30
            app.enter_shop("deck")
            session = app.shop_session
            assert session is not None and app.shop_from == "deck"
            assert session.name == "野指针暗栈", session.name
            assert session.segment == 1 and session.rare_chance() == 0.40
            assert len(session.items) == 4
            app.update(0.05)
            app.draw()
            assert {"refresh", "back", 0, 1, 2, 3} <= set(app.ui)
            before = app.run.shards
            _click(app, app.ui["refresh"].center)
            assert app.run.shards == before - 1
            assert session.refresh_used == 1 and session.refresh_left == 3
            saved_items = copy.deepcopy(session.items)
            reloaded = App(fullscreen=False, headless=True)
            assert reloaded.load_map_session()
            reloaded.enter_shop("deck")
            rs = reloaded.shop_session
            assert rs is not None and rs.refresh_used == 1
            assert rs.refresh_left == 3 and rs.items == saved_items
            assert rs.segment == 1 and rs.rare_chance() == 0.40
            pygame.event.clear()
            app.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                                key=pygame.K_ESCAPE))
            assert app.state == "deck" and app.shop_from == "deck"

            # 满插件架购买 -> 打开替换选择框并画出取消/替换项。
            app.run.shards = 40
            for pid in ("PLG_OPTIMIZER", "PLG_FULL_POWER",
                        "PLG_DEBUG_VIEW", "PLG_COPY"):
                assert pr.install_plugin(app.run, pid)["ok"]
            app.enter_shop("deck")
            session = app.shop_session
            session.items[0] = {
                "kind": "plugin", "id": "PLG_WRITE_THROUGH", "price": 5,
                "rarity": 0, "name": "直写", "desc": "测试插件"}
            app.draw()
            _click(app, app.ui[0].center)
            assert app.shop_replace_item is not None
            app.draw()
            assert "replace_0" in app.ui and "replace_cancel" in app.ui
            _click(app, app.ui["replace_0"].center)
            assert app.shop_replace_item is None
            assert app.run.plugins[0] == "PLG_WRITE_THROUGH"
            assert session.items[0] is None

            # 商店卖卡弹窗与修复坏死格测试
            app.run.deck.grid.dead.add((0, 0))
            app.run.shards = 10
            app.draw()
            assert "sell_open" in app.ui and "repair_dead" in app.ui
            _click(app, app.ui["repair_dead"].center)
            assert len(app.run.deck.grid.dead) == 0 and app.run.shards == 8
            before_cards = len(app.run.deck.cards)
            _click(app, app.ui["sell_open"].center)
            assert app.shop_sell_open is True
            app.draw()
            assert "sell_card_0" in app.ui
            _click(app, app.ui["sell_card_0"].center)
            assert len(app.run.deck.cards) == before_cards - 1 and app.run.shards > 8
            app.draw()
            _click(app, app.ui["sell_close"].center)
            assert app.shop_sell_open is False

            # App 地图回调：发库存 -> 完成 -> 回溯恢复；事件房 -> 跳跃。
            app2 = App(fullscreen=False, headless=True)
            first = None
            for cand_seed in range(20):
                assert app2.reroll_entry(seed=cand_seed)
                assert app2.start_formal_run()
                ev_cids = [cid for cid in app2.map_state.reachable()
                           if app2.map_state.commit(cid)["type"] == "event"]
                if ev_cids:
                    first = ev_cids[0]
                    break
            assert first is not None and len(app2.map_state.commits) == 30
            app2.map_state.grant_rewind(1)
            assert app2.map_state.arrive(first)
            app2.run.shards = 7
            assert app2.map_complete()
            scene = ms.MapScene(app2.map_state,
                                rewind_fn=lambda: True, jump_fn=lambda c: True)
            assert "rewind" in [a[0] for a in scene._preview_actions(first)]
            assert app2.map_rewind()
            assert app2.map_state.head == app2.map_state.start
            assert app2.run.shards == 0 and app2.map_state.rewind_left == 0
            assert app2.map_state.arrive(first) and app2.map_complete()
            app2.map_state.grant_jump(1)
            targets = [cid for cid in app2.map_state.commits
                       if app2.map_state.can_jump(cid)[0]]
            while not targets:
                # 新地图按 seed 随机类型：若同 rank 兄弟节点不可跳，沿路再完成一个事件房。
                next_events = [cid for cid in app2.map_state.reachable()
                               if app2.map_state.commit(cid)["type"] == "event"]
                assert next_events, "路线后续应仍有可跳跃的事件房"
                nxt = next_events[0]
                assert app2.map_state.arrive(nxt) and app2.map_complete()
                targets = [cid for cid in app2.map_state.commits
                           if app2.map_state.can_jump(cid)[0]]
            assert targets
            scene = ms.MapScene(app2.map_state,
                                rewind_fn=lambda: True, jump_fn=lambda c: True)
            assert "jump" in [a[0] for a in scene._preview_actions(targets[0])]
            assert app2.map_jump(targets[0])
            assert app2.map_state.head == targets[0]
            assert app2.map_state.jump_left == 0

            # 地图商店节点：到达即按节点名开店，离开结算该节点回地图。
            app3 = App(fullscreen=False, headless=True)
            assert app3.reroll_entry(seed=1)
            assert app3.start_formal_run()
            app3.run.shards = 12
            state3 = app3.map_state
            parents = {state3.start: None}
            queue = [state3.start]
            while queue:
                cur = queue.pop(0)
                for child in state3._path_children(cur):
                    if child not in parents:
                        parents[child] = cur
                        queue.append(child)
            assert any(c["type"] == "shop" for c in state3.commits.values())
            shop_cid = next(cid for cid in parents if state3.commit(cid)["type"] == "shop")
            route = []
            cur = shop_cid
            while cur != state3.start:
                route.append(cur)
                cur = parents[cur]
            route.reverse()
            for cid in route[:-1]:
                assert state3.arrive(cid) and app3.map_complete()
            assert app3.map_enter_node(shop_cid), "路线上的商店节点应能进入"
            assert app3.state == "shop" and app3.shop_from == "map_shop"
            assert app3.shop_session is not None
            shop_ids = [cid for cid, c in state3.commits.items() if c["type"] == "shop"]
            assert app3.shop_session.name == shop_name("runtime", shop_ids.index(shop_cid))
            assert app3.shop_session.name == state3.commit(shop_cid)["name"]
            assert app3.shop_session.segment == state3.commit(shop_cid)["segment"]
            assert len(app3.shop_items) == 4
            app3.handle_event(pygame.event.Event(pygame.KEYDOWN,
                                                 key=pygame.K_ESCAPE))
            assert app3.state == "map" and shop_cid in app3.map_state.cleared
        finally:
            mapsave.SAVE_PATH = old_save
            app_module.SAVE_PATH = old_app_save
    print("[ok] App：商店2x2绘制/刷新按钮/满插替换弹窗/地图回溯跳跃回调")


def main():
    test_stock_rules_and_probabilities()
    test_rare_card_chances_by_segment()
    test_shop_segment_persistence_and_inference()
    test_refresh_cap_cost_and_sold_slots()
    test_action_purchase_caps_and_plugin_replace()
    test_mapstate_rewind_and_jump_mechanics()
    test_app_shop_ui_and_map_actions()
    print("SHOP REWIND JUMP OK")
    pygame.quit()


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""2×2 商店：分类概率、4 次刷新、插件替换、回溯/跳跃库存与地图行动。"""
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
from memory_run.content.shop_names import shop_name  # noqa: E402
from memory_run.run import mapsave  # noqa: E402
from memory_run.run import plugin_runtime as pr  # noqa: E402
from memory_run.run.mapstate import MapState, REWIND_LIMIT, JUMP_LIMIT  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.run.shop import ShopSession  # noqa: E402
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
    assert dict(ShopSession.TYPE_WEIGHTS) == {
        "card": 45, "plugin": 25, "rewind": 15, "jump": 15}
    first = {"card": 0, "plugin": 0, "rewind": 0, "jump": 0}
    samples = 600
    for seed in range(samples):
        session = ShopSession(_run(seed), _map(), "runtime", "测试店")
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
    for kind, expected in (("card", .45), ("plugin", .25),
                           ("rewind", .15), ("jump", .15)):
        got = first[kind] / float(samples)
        assert abs(got - expected) < 0.07, (kind, got, expected)
    seed2 = ShopSession(_run(2), _map(), "runtime", "测试店")
    assert {it["kind"] for it in seed2.items} == {
        "card", "plugin", "rewind", "jump"}
    plugin = next(it for it in seed2.items if it["kind"] == "plugin")
    assert plugin["rarity"] in (0, 1, 2) and plugin["name"] and plugin["desc"]
    print("[ok] 4 格/分类权重/同轮回退跳跃各最多1次/卡牌与插件不重复")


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

            # App 地图回调：发库存 -> 完成 -> 回溯恢复；事件房 -> 跳跃。
            app2 = App(fullscreen=False, headless=True)
            # seed=1 的 30 节点布局首步有可达事件房（固定奖励段位后 seed=0 首步为 3 场战斗）。
            assert app2.reroll_entry(seed=1)
            assert app2.start_formal_run()
            assert len(app2.map_state.commits) == 30
            first = next(cid for cid in app2.map_state.reachable()
                         if app2.map_state.commit(cid)["type"] == "event")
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
    test_refresh_cap_cost_and_sold_slots()
    test_action_purchase_caps_and_plugin_replace()
    test_mapstate_rewind_and_jump_mechanics()
    test_app_shop_ui_and_map_actions()
    print("SHOP REWIND JUMP OK")
    pygame.quit()


if __name__ == "__main__":
    main()

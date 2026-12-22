# -*- coding: utf-8 -*-
"""#290 两层地图池、均衡随机、回溯/跳跃与 App 接线回归。"""
import copy
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memory_run.content import map_pool  # noqa: E402
from memory_run.content.map_schema import validate_map  # noqa: E402
from memory_run.content.level_schema import load_levels  # noqa: E402
from memory_run.run.mapsave import capture_run  # noqa: E402
from memory_run.run.mapstate import (  # noqa: E402
    JUMP_LIMIT, REWIND_LIMIT, MapState,
)
from memory_run.run.runstate import RunState  # noqa: E402


def test_skeleton_pool_contract():
    for layer in map_pool.LAYER_ORDER:
        assert len(map_pool.SKELETONS[layer]) == 4
        for map_id in map_pool.SKELETONS[layer]:
            sk = map_pool.load_skeleton(map_id)
            assert len(sk["commits"]) == 25
            slots = [c for c in sk["commits"] if c.get("role") == "slot"]
            assert len(slots) == 21
            assert not [l for l in sk["links"] if l.get("kind") == "rung"], \
                "%s 仍带横移虚线" % map_id
            assert all(l.get("kind") == "path" for l in sk["links"])
            fixed = sorted(c["id"] for c in slots
                           if c.get("fixed_type") == "battle")
            assert fixed == sorted(map_pool.fixed_battle_ids(sk)), map_id
            assert len(fixed) == 9
            assert all(c["rank"] in (2, 6, 9) for c in slots
                       if c["id"] in fixed)
            assert len(map_pool.random_slot_ids(sk)) == 12
    print("[ok] 两层各 4 骨架：25 节点 / 21 槽 / 无 rung / 9 固定战斗位")


def test_generation_balance_and_content():
    levels = {lv["code"] for lv in load_levels()}
    for layer in map_pool.LAYER_ORDER:
        seen_skeletons = set()
        seen_type_layouts = set()
        seen_events = set()
        budget = map_pool.TYPE_BUDGETS[layer]
        for seed in range(80):
            data = map_pool.generate_layer(layer, seed)
            again = map_pool.generate_layer(layer, seed)
            assert data == again, "同 layer/seed 必须可复现"
            assert not validate_map(data), validate_map(data)
            assert data["pool_version"] == 2
            assert data["layer"] == layer
            assert data["skeleton_key"] in map_pool.SKELETONS[layer]
            seen_skeletons.add(data["skeleton_key"])
            by_id = {c["id"]: c for c in data["commits"]}
            counts = Counter(c["type"] for c in data["commits"])
            for typ, n in budget.items():
                assert counts[typ] == n, (layer, seed, typ, counts[typ], n)
            assert counts["start"] == 1 and counts["boss"] == 2 \
                and counts["guardian"] == 1
            # 每条 path 路线固定 3 战，其他类型在各 lane 上最大差 ≤1。
            sk = map_pool.load_skeleton(data["skeleton_key"])
            types = {c["id"]: c["type"] for c in data["commits"]}
            for route in map_pool.forward_routes(sk):
                assert sum(types.get(cid) == "battle" for cid in route) == 3
            for typ in ("event", "shop", "reward"):
                per_lane = Counter(by_id[cid]["lane"] for cid, t in types.items()
                                   if t == typ)
                vals = [per_lane.get(lane, 0) for lane in sk["lanes"]]
                assert max(vals) - min(vals) <= 1, (layer, seed, typ, vals)
            # 事件不重复；奖励不重复；敌人关卡真实存在。
            ev = [c["event"] for c in data["commits"] if c["type"] == "event"]
            rw = [c["reward"] for c in data["commits"] if c["type"] == "reward"]
            assert len(ev) == 7 and len(set(ev)) == 7
            assert len(rw) == budget["reward"] and len(set(rw)) == len(rw)
            for c in data["commits"]:
                if c["type"] == "battle":
                    assert c.get("level") in levels, c
                if c["type"] == "shop":
                    assert c.get("status") == "placeholder"
            seen_events.add(tuple(ev))
            seen_type_layouts.add(tuple(c["type"] for c in data["commits"]))
        assert seen_skeletons == set(map_pool.SKELETONS[layer])
        assert len(seen_type_layouts) > 1 and len(seen_events) > 1
    print("[ok] 两层生成：配额 / 三线平衡 / 每路 3 战 / 事件奖励唯一且可复现")


def _new_state(seed=0, layer="runtime", payload=None):
    data = map_pool.generate_layer(layer, seed)
    box = {"hp": 100, "shards": 0, "log": []}
    if payload is not None:
        box = payload
    return MapState(data, payload_provider=lambda: box,
                    payload_restorer=lambda value: box.update(value)), data, box


def test_rewind_restores_everything_and_has_limit():
    state, data, box = _new_state(0)
    first = next(c for c in data["commits"] if c["rank"] == 1
                 and c["type"] == "event")["id"]
    start_snapshot = copy.deepcopy(box)
    for used in range(REWIND_LIMIT):
        assert state.rewind_left == REWIND_LIMIT - used
        assert state.arrive(first)
        box["hp"] -= 7
        box["shards"] += 3
        box["log"].append("reward %d" % used)
        assert state.complete()
        assert state.head == first and first in state.cleared
        assert state.rewind(), state.last_error
        assert state.head == "c00"
        assert state.cleared == {"c00"} and state.visited == {"c00"}
        assert box == start_snapshot
        assert state.rewind_left == REWIND_LIMIT - used - 1
    assert state.rewind_left == 0
    assert state.arrive(first) and state.complete()
    ok, reason = state.can_rewind()
    assert not ok and "用完" in reason
    assert not state.rewind()
    print("[ok] 回溯：退回上一位置、奖励/惩罚恢复、每层 3 次用完拒绝")


def test_jump_rules_snapshot_and_limit():
    state, data, box = _new_state(0)
    # seed 0 第一层 rank1 三路都是事件房：可体验连续两次跳跃。
    assert state.arrive("a1")
    box["hp"] = 61
    box["shards"] = 9
    assert state.complete()
    after_event = copy.deepcopy(box)
    # 起点/未结算 HEAD 不能跳。
    ok, reason = _new_state(0)[0].can_jump("b1")
    assert not ok and "事件房" in reason
    assert state.can_jump("b1")[0] and state.can_jump("c1")[0]
    ok, reason = state.can_jump("b2")
    assert not ok and reason
    ok, reason = state.can_jump("a1")
    assert not ok
    assert state.jump("b1"), state.last_error
    assert state.head == "b1" and "b1" in state.visited
    assert "b1" not in state.cleared and "a1" in state.cleared
    assert box == after_event, "跳跃应保留事件房奖励"
    assert state.jump_left == JUMP_LIMIT - 1
    ok, reason = state.can_jump("c1")
    assert not ok and "事件房" in reason
    assert state.rewind() is False
    # 完成落地事件后可以再跳一次；次数用完不能再跳。
    box["hp"] = 55
    assert state.complete()
    assert state.head == "b1"
    assert state.can_jump("c1")[0]
    assert state.jump("c1"), state.last_error
    assert state.jump_left == 0 and state.head == "c1"
    ok, reason = state.can_jump("b1")
    assert not ok and "用完" in reason
    box["hp"] = 44
    assert state.complete()
    # 回溯回到 b1，payload 恢复到完成 b1 后、进入 c1 前。
    assert state.rewind(), state.last_error
    assert state.head == "b1" and box["hp"] == 55
    assert "c1" not in state.cleared and "a1" in state.cleared
    assert state.jump_left == 0 and state.rewind_left == REWIND_LIMIT - 1

    # 从非事件房完成：不能起跳（用第二层 rank1 的奖励/事件排布检查）。
    data3 = map_pool.generate_layer("application", 1)
    state3 = MapState(data3)
    assert state3.arrive("a1") and state3.complete()  # seed1 rank1 a1 为奖励
    ok, reason = state3.can_jump("b1")
    assert not ok and "事件房" in reason
    # 事件房 HEAD 不能跳到固定战斗排，也不能跳到已通关/起点。
    state4 = MapState(map_pool.generate_layer("runtime", 0))
    assert state4.arrive("a1") and state4.complete()
    for bad in ("a2", "b2", "c2", "c00", "d4", "g00"):
        assert not state4.can_jump(bad)[0], bad
    print("[ok] 跳跃：仅事件房结算后可用、保留奖励、同 rank 另一支线、每层 2 次")


def test_save_restore_counters_and_history():
    state, data, box = _new_state(0)
    assert state.arrive("a1")
    box["shards"] = 5
    assert state.complete()
    assert state.rewind()
    assert state.arrive("a1") and state.complete()
    assert state.jump("b1")
    dumped = state.to_dict()
    rebuilt = MapState.from_dict(dumped)
    assert rebuilt.head == "b1"
    assert rebuilt.rewind_left == state.rewind_left == 2
    assert rebuilt.jump_left == state.jump_left == 1
    assert rebuilt.history == state.history == ["c00", "a1"]
    assert rebuilt.cleared == {"c00", "a1"}
    assert rebuilt.visited == {"c00", "a1", "b1"}
    print("[ok] 存档：回溯/跳跃剩余次数与历史保留")


def test_app_integration_and_modern_scene():
    import pygame
    from memory_run.run import mapsave
    from memory_run.ui import app as app_module
    from memory_run.ui import map_scene as ms
    from memory_run.ui.app import App, BOSS_LEVEL_CODES

    assert BOSS_LEVEL_CODES["liang_wenfeng"] == "rt_07"
    assert BOSS_LEVEL_CODES["app_popup_ad"] == "rt_08_app_popup_ad"
    assert BOSS_LEVEL_CODES["app_login_verify"] == "rt_09_app_login_verify"

    old_save = mapsave.SAVE_PATH
    old_app_save = app_module.SAVE_PATH
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "run.json"
        mapsave.SAVE_PATH = path
        app_module.SAVE_PATH = path
        try:
            app = App(fullscreen=False, headless=True)
            assert app.reroll_entry(seed=0)
            assert app.entry_layer["pool_version"] == 2
            assert app.start_formal_run()
            state = app.map_state
            assert state.data["pool_version"] == 2 and state.data["layer"] == "runtime"
            assert (state.rewind_left, state.jump_left) == (3, 2)
            before = capture_run(app.run)
            assert app.map_enter_node("a1") and app.state == "runtime_room"
            session = app.runtime_session
            picked = None
            for i in range(len(session.options)):
                if session.choose(app.run, i):
                    picked = i
                    break
            assert picked is not None, "初始 run 应至少能选一个事件选项"
            assert session.confirm_event(app.run)
            assert app.finish_runtime_session()
            assert app.state == "map" and "a1" in state.cleared
            after_event = capture_run(app.run)
            assert after_event != before, "事件应改变奖励/惩罚状态"

            # 回溯：刚完成的事件房退回起点，奖励/惩罚原子恢复，扣 1 次。
            assert app.map_rewind()
            assert state.head == "c00" and state.rewind_left == 2
            assert capture_run(app.run) == before, "回溯必须原子恢复事件结算"
            assert "a1" not in state.cleared and state.jump_left == 2
            # 重新完成同一事件，准备从事件房起跳。
            assert app.map_enter_node("a1") and app.state == "runtime_room"
            session = app.runtime_session
            picked = None
            for i in range(len(session.options)):
                if session.choose(app.run, i):
                    picked = i
                    break
            assert picked is not None and session.confirm_event(app.run)
            assert app.finish_runtime_session()
            after_event = capture_run(app.run)

            # UI 现代路径：按钮走真实 App 回调；实线地图无 Merge/Revert。
            scene = ms.MapScene(state, enter_fn=app.map_enter_node,
                                rewind_fn=app.map_rewind, jump_fn=app.map_jump)
            assert scene.modern
            surf = pygame.Surface((ms.W, ms.H))
            scene.selected = "a1"
            scene.draw(surf, 0.2, 0.016)
            assert "rewind" in scene._action_rects
            assert all(key not in scene._action_rects for key in ("merge", "revert"))
            scene.selected = "b1"
            scene._focus_on("b1", ahead=0)
            scene.draw(surf, 0.2, 0.016)
            assert "jump" in scene._action_rects
            # 跳跃到 b1：保留事件奖励，扣一次跳跃。
            scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                            pos=scene._action_rects["jump"].center))
            assert state.head == "b1" and state.jump_left == 1
            assert capture_run(app.run) == after_event
            assert path.exists()

            # 存档/读档保留次数、历史和恢复后的 RunState。
            assert app.save_map_session()
            app2 = App(fullscreen=False, headless=True)
            assert app2.load_map_session(path)
            assert app2.map_layer_index == 0
            assert app2.map_state.head == "b1"
            assert app2.map_state.cleared == {"c00", "a1"}
            assert app2.map_state.rewind_left == 2
            assert app2.map_state.jump_left == 1
            assert app2.map_state.history == ["c00", "a1"]
            assert capture_run(app2.run) == after_event

            # 守卫后进入第二层：新地图/新次数，保留同一 RunState。
            run_obj = app.run
            assert app._start_next_formal_layer()
            assert app.map_layer_index == 1 and app.run is run_obj
            assert app.map_state.data["layer"] == "application"
            assert app.map_state.data["pool_version"] == 2
            assert app.map_state.head == "c00"
            assert (app.map_state.rewind_left, app.map_state.jump_left) == (3, 2)
            assert app.state == "map"
            pygame.quit()
        finally:
            mapsave.SAVE_PATH = old_save
            app_module.SAVE_PATH = old_app_save
    print("[ok] App/UI：事件后跳跃、回溯撤销奖励、存读档、进第二层重置次数")


def main():
    test_skeleton_pool_contract()
    test_generation_balance_and_content()
    test_rewind_restores_everything_and_has_limit()
    test_jump_rules_snapshot_and_limit()
    test_save_restore_counters_and_history()
    test_app_integration_and_modern_scene()
    print("\nTWO LAYER MAP MECHANICS OK")


if __name__ == "__main__":
    main()

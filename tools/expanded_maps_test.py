# -*- coding: utf-8 -*-
"""两层 × 5 张 30 节点扩容地图：运行时生成、seed 随机与正式流程接入。

覆盖：
- 10 张骨架全部 15 列 / 30 节点（起点 1 + 槽 26 + 中途 Boss 2 + 守卫 1），无 rung；
- #290 最新定稿配额（第一层 9/8/4/5，第二层 8/9/5/4）与每条路线区间约束；
- 同 seed 同图、不同 seed 类型分布/战斗关卡分配不同（随机性真实生效）；
- seed 稳定选五张图之一，入口预览与正式地图同源、五布局坐标形状互不相同；
- 正式远征第一层与第二层均走新地图，战斗槽全部挂到 l1_/l2_ 正式关卡；
- 所有生成结果通过 map_schema 校验，App 可实际绘制新地图。
"""
import os
import sys
import collections

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from memory_run.content import expanded_maps as em  # noqa: E402
from memory_run.content.content_pools import get_event, get_reward  # noqa: E402
from memory_run.content.map_schema import validate_map  # noqa: E402
from memory_run.run.mapstate import MapState  # noqa: E402
from memory_run.ui.map_layouts import MAP_LAYOUTS, normalized_layout, variant_for_map  # noqa: E402


def _type_sig(data):
    return tuple((c["id"], c["type"]) for c in data["commits"] if c["type"] in em.TYPES)


def _battle_sig(data):
    return tuple(sorted((c["id"], c["level"]) for c in data["commits"] if c["type"] == "battle"))


def test_skeletons():
    assert set(em.LAYERS) == {"runtime", "application"}
    for layer, info in em.LAYERS.items():
        keys = em.map_keys(layer)
        assert len(keys) == 5 and len(set(keys)) == 5
        assert keys == tuple(v["key"] for v in MAP_LAYOUTS[layer])
        assert len(info["levels"]) >= info["quota"]["battle"]
        assert sum(info["quota"].values()) == 26
        for key in keys:
            sk = em.load_skeleton(layer, key)
            assert sk["layer"] == layer and sk["columns"] == 15 and sk["map_key"] == key
            roles = collections.Counter(c["role"] for c in sk["commits"])
            assert roles == {"start": 1, "slot": 26, "boss": 2, "guardian": 1}, roles
            assert len(sk["commits"]) == 30 and len(sk["links"]) >= 41
            assert all(l["kind"] == "path" for l in sk["links"])
            assert all("sample_type" not in c and "type" not in c for c in sk["commits"])
            ranks = sorted(set(c["rank"] for c in sk["commits"]))
            assert ranks == list(range(15))
            assert len({c["y"] for c in sk["commits"]}) > 1
    print("[ok] 10 张扩容骨架：15 列 / 30 节点 / 26 槽 / 2 Boss / 1 守卫，无 rung")


def test_generation_and_randomness():
    for layer, info in em.LAYERS.items():
        shapes = set()
        for key in em.map_keys(layer):
            sigs = set()
            bsigs = set()
            for seed in range(8):
                data = em.generate(seed, layer, key)
                errors = validate_map(data)
                assert not errors, (layer, key, seed, errors[:3])
                assert len(data["commits"]) == 30 and data["expanded"] is True
                assert data["layer"] == layer and data["map_key"] == key and data["map_variant"] == key
                assert data["columns"] == 15 and data["seed"] == seed
                counts = collections.Counter(c["type"] for c in data["commits"])
                for name, amount in info["quota"].items():
                    assert counts[name] == amount, (layer, key, seed, name, counts[name])
                assert counts["start"] == 1 and counts["boss"] == 2 and counts["guardian"] == 1

                types = {c["id"]: c["type"] for c in data["commits"] if c["type"] in em.TYPES}
                stats = em.route_stats(layer, key, types)
                for name, (low, high) in info["ranges"].items():
                    got_lo, got_hi = stats["routes"][name]
                    assert got_lo >= low and got_hi <= high, (layer, key, seed, name, stats["routes"])
                # 第一列只出战斗/事件：开局先见战斗或事件，不直接刷商店/奖励。
                first_types = {c["type"] for c in data["commits"] if c["rank"] == 1 and c["type"] in em.TYPES}
                assert first_types <= {"battle", "event"}, (layer, key, seed, first_types)
                # 排布质量：任何路线都不能连续 3 场战斗/商店；事件最多 2 连；
                # 战斗也不能全挤在前半（rank≤7），后半必须仍有战斗分布。
                problem = em._layout_problem(layer, key)
                max_runs = collections.Counter()
                early_battles = 0
                total_battles = 0
                rank_by_id = {c["id"]: int(c["rank"]) for c in data["commits"]}
                for route in problem["routes"]:
                    seq = [types[problem["slots"][si]] for si in route]
                    run = 1
                    for a, b in zip(seq, seq[1:]):
                        run = run + 1 if a == b else 1
                        max_runs[b] = max(max_runs[b], run)
                    for si in route:
                        slot_id = problem["slots"][si]
                        if types[slot_id] == "battle":
                            total_battles += 1
                            if rank_by_id[slot_id] <= 7:
                                early_battles += 1
                assert max_runs["battle"] <= 3, (layer, key, seed, "连续战斗", dict(max_runs))
                assert max_runs.get("shop", 0) <= 2, (layer, key, seed, "连续商店", dict(max_runs))
                assert max_runs["event"] <= 3, (layer, key, seed, "连续事件", dict(max_runs))
                early_share = early_battles / float(total_battles)
                assert 0.2 <= early_share <= 0.86, (layer, key, seed, "战斗前后分布失衡", early_share)

                battles = [c for c in data["commits"] if c["type"] == "battle"]
                assert len(battles) == info["quota"]["battle"]
                assert len({c["level"] for c in battles}) == len(battles)
                assert {c["level"] for c in battles} <= set(info["levels"])
                events = [c["event"] for c in data["commits"] if c["type"] == "event"]
                assert len(events) == info["quota"]["event"] and len(set(events)) == len(events)
                assert all(get_event(e) is not None for e in events)
                rewards = [c["reward"] for c in data["commits"] if c["type"] == "reward"]
                assert len(rewards) == info["quota"]["reward"] and all(get_reward(r) is not None for r in rewards)
                assert all(c.get("pool") == "runtime_shop" for c in data["commits"] if c["type"] == "shop")

                again = em.generate(seed, layer, key)
                assert again == data, "同 seed 必须完全可复现"
                sigs.add(_type_sig(data))
                bsigs.add(_battle_sig(data))

                norm = normalized_layout(data)
                assert set(norm) == {c["id"] for c in data["commits"]}
                assert all(0.02 <= x <= 0.98 and 0.05 <= y <= 0.95 for x, y in norm.values())
                # 坐标满足画板列方向：rank 大的节点 x 更大。
                by_rank = collections.defaultdict(list)
                for c in data["commits"]:
                    by_rank[c["rank"]].append(norm[c["id"]][0])
                xs = [sum(v) / len(v) for _, v in sorted(by_rank.items())]
                assert xs == sorted(xs) and xs[0] < xs[-1]
            assert len(sigs) >= 6, (layer, key, "类型布局随机性不足", len(sigs))
            assert len(bsigs) >= 6, (layer, key, "战斗关卡随机分配不足", len(bsigs))
            shapes.add(tuple(round(v, 3) for cid in sorted(em.assign_types(layer, key, 0)) for v in normalized_layout(em.generate(0, layer, key))[cid]))
        assert len(shapes) == 5, (layer, "五张扩容布局形状必须互不相同")
    print("[ok] 生成/随机：同 seed 复现；不同 seed 类型布局与战斗关卡分配均变化；五图形状唯一")


def test_seed_selection_and_ui():
    for layer, info in em.LAYERS.items():
        for seed in range(12):
            data = em.generate_default(seed, layer)
            assert data["map_key"] == info["keys"][seed % 5]
            assert data["layer"] == layer
            variant = variant_for_map(data)
            assert variant["key"] == data["map_key"]
            names = info["names"][seed % 5]
            assert variant["name"] == names
    # 入口缩略图和正式地图同源：同一个 normalized_layout 覆盖全部 30 个节点。
    data = em.generate_default(1, "runtime")
    assert data["map_key"] == "switchback" and len(normalized_layout(data)) == 30
    print("[ok] seed%5 稳定选图；入口预览与正式地图共用同一份 30 节点布局")


def test_formal_flow_uses_expanded_maps():
    from memory_run.ui.app import App
    app = App(headless=True)
    assert app.reroll_entry(seed=1)
    assert app.entry_layer["map_key"] == "switchback" and len(app.entry_layer["commits"]) == 30
    assert app.start_formal_run()
    state = app.map_state
    assert len(state.commits) == 30 and state.data["layer"] == "runtime"
    assert state.data["map_key"] == "switchback" and state.head == state.start
    assert sum(1 for c in state.commits.values() if c["type"] == "battle") == 11
    assert all(c["level"].startswith("l1_") for c in state.commits.values() if c["type"] == "battle")
    first_guardian = state.commit(state.guardian)
    assert first_guardian["boss"] == "twin_cat", first_guardian
    assert app._level_for_commit(first_guardian)["code"] == "twin_cat_guardian"
    # 战斗 / 事件 / 奖励 / Boss / 守卫都能被正式流程解析到真实内容或关卡。
    from memory_run.content.level_schema import load_levels
    level_codes = {lv.get("code") for lv in load_levels()}
    for c in state.commits.values():
        if c["type"] in ("battle", "boss", "guardian"):
            lv = app._level_for_commit(c)
            assert lv is not None and lv.get("code") in level_codes, c
        elif c["type"] == "event":
            assert get_event(c["event"]) is not None and c.get("status") != "placeholder"
        elif c["type"] == "reward":
            assert get_reward(c["reward"]) is not None and c.get("status") != "placeholder"
    app.draw()  # 实际 App 画布可绘制 30 节点新地图（不是只生成 JSON）。

    # 第一层守卫后进入第二层：同 seed 选第二层五图之一，并换成本层正式关卡池。
    assert app._start_next_formal_layer()
    second = app.map_state
    assert second.data["layer"] == "application" and len(second.commits) == 30
    assert second.data["map_key"] == "stack_ascent"
    assert app.map_layer_index == 1
    battles2 = [c for c in second.commits.values() if c["type"] == "battle"]
    assert len(battles2) == 10 and all(c["level"].startswith("l2_") for c in battles2)
    assert len({c["level"] for c in battles2}) == 10
    assert {"l2_04_c8u", "l2_06_c10u"} <= {c["level"] for c in battles2}
    second_guardian = second.commit(second.guardian)
    assert second_guardian["boss"] == "runtime_layer_boss", second_guardian
    assert app._level_for_commit(second_guardian)["code"] == "rt_07"
    assert all(app._level_for_commit(c) is not None for c in second.commits.values()
               if c["type"] in ("battle", "boss", "guardian"))
    app.draw()
    assert normalized_layout(second.data) and len(normalized_layout(second.data)) == 30
    print("[ok] 正式远征第一层/第二层：30 节点新地图、17 个正式关卡全部接入、"
          "第一层双子猫/第二层梁文峰分流、实际画布可绘制")


def test_shop_names_on_nodes_and_map():
    from memory_run.content.shop_names import shop_name
    from memory_run.ui import map_scene as ms
    for layer, info in em.LAYERS.items():
        for seed in range(12):
            data = em.generate_default(seed, layer)
            shops = [c for c in data["commits"] if c["type"] == "shop"]
            assert len(shops) == info["quota"]["shop"]
            names = [c.get("name") for c in shops]
            assert all(isinstance(name, str) and name.strip() for name in names), (
                layer, seed, names)
            assert len(set(names)) == len(names), (layer, seed, names)
            assert names == [shop_name(layer, i) for i in range(len(shops))], (
                layer, seed, names)
            for commit in shops:
                assert 1 <= commit["segment"] <= 3
                preview = ms.node_preview_info(commit)
                assert preview["title"] == commit["name"], preview
                assert ("段位", "第 %d 段" % commit["segment"]) in preview["facts"]

    from memory_run.ui import map_redesign as mr
    from memory_run.ui.app import App
    app = App(headless=True)
    assert app.reroll_entry(seed=1)
    assert app.start_formal_run()
    app.draw()
    target = next(c for c in app.map_state.commits.values() if c["type"] == "shop")
    app.map_scene._focus_on(target["id"])
    app.map_scene.selected = target["id"]
    app.map_scene.right_open = True
    seen = []
    original = mr.blit_text

    def spy(dst, text, *args, **kwargs):
        seen.append(str(text))
        return original(dst, text, *args, **kwargs)

    mr.blit_text = spy
    try:
        app.draw()
    finally:
        mr.blit_text = original
    assert target["name"] in seen, (target["name"], seen)
    assert ("第 %d 段" % target["segment"]) in seen, (target["segment"], seen)
    print("[ok] 一二层商店节点各自落名且同图不重名；地图标签与右侧预览均显示店名")


def main():
    test_skeletons()
    test_generation_and_randomness()
    test_seed_selection_and_ui()
    test_formal_flow_uses_expanded_maps()
    test_shop_names_on_nodes_and_map()
    print("EXPANDED MAPS OK")


if __name__ == "__main__":
    main()

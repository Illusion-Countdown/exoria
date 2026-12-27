# -*- coding: utf-8 -*-
"""第一层地图生成器回归：骨架 / 规则 / 配额 / 约束 / 确定性 / 反例。"""
import json
import random
import sys
import types
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# mapgen / map_schema 只依赖标准库，但 memory_run.content.__init__ 会间接
# import pygame。这里用空壳包绕开它，保证本测试在没有 pygame 的环境也能跑。
for _name, _path in (("memory_run", ROOT / "memory_run"),
                     ("memory_run.content", ROOT / "memory_run" / "content")):
    if _name not in sys.modules:
        _mod = types.ModuleType(_name)
        _mod.__path__ = [str(_path)]
        sys.modules[_name] = _mod

from memory_run.content import mapgen  # noqa: E402
from memory_run.content.map_schema import (  # noqa: E402
    MapError, load_map_file, validate_map,
)

SEEDS = 200


def check_skeleton(skeleton):
    commits = skeleton["commits"]
    assert len(commits) == 25, "节点数应为 25，实际 %d" % len(commits)

    slots = [c for c in commits if c.get("role") == "slot"]
    assert len(slots) == 21, "内容槽应为 21，实际 %d" % len(slots)

    fixed = [c for c in commits if c.get("role") in ("start", "boss", "guardian")]
    assert len(fixed) == 4, "固定节点应为 4（start / boss×2 / guardian）"
    assert {c["id"] for c in fixed} == {"c00", "d4", "e7", "g00"}
    fixed_boss = {c["id"]: c.get("boss") for c in fixed}
    assert fixed_boss == {"c00": None, "d4": "gc_core", "e7": "refstorm",
                          "g00": "twin_cat"}, fixed_boss

    assert all("type" not in c for c in commits), "骨架里不允许出现 type"
    assert all("segment" in c for c in slots), "每个 slot 必须带 segment"

    by_seg = Counter(c["segment"] for c in slots)
    assert dict(by_seg) == {1: 9, 2: 6, 3: 6}, "分段槽位数不对: %r" % dict(by_seg)

    paths = [l for l in skeleton["links"] if l["kind"] == "path"]
    rungs = [l for l in skeleton["links"] if l["kind"] == "rung"]
    assert len(paths) == 30, "path 应为 30，实际 %d" % len(paths)
    assert len(rungs) == 3, "rung 应为 3，实际 %d" % len(rungs)

    rung_pairs = {(l["from"], l["to"]) for l in rungs}
    assert rung_pairs == {("a1", "b1"), ("b5", "c5"), ("a8", "b8")}, \
        "rung 端点不对: %r" % (rung_pairs,)


def check_rules(skeleton, rules):
    slots = [c for c in skeleton["commits"] if c.get("role") == "slot"]
    total = sum(rules["types"].values())
    assert total == len(slots), "类型总数 %d 与槽位 %d 不一致" % (total, len(slots))
    for segment in rules["segments"]:
        want = sum(segment["types"].values())
        have = sum(1 for c in slots if c["segment"] == segment["segment"])
        assert want == have, "第 %s 段配额 %d 与槽位 %d 不一致" % (
            segment["segment"], want, have)


def check_generated(seed, data, skeleton, rules):
    errors = validate_map(data)
    assert not errors, "seed %d 生成结果不合法: %r" % (seed, errors[:4])

    commits = data["commits"]
    assert len(commits) == 25
    assert data.get("seed") == seed
    assert isinstance(data.get("rules_version"), int)

    by_id = {c["id"]: c for c in commits}
    assert by_id["d4"]["boss"] == "gc_core", by_id["d4"]
    assert by_id["e7"]["boss"] == "refstorm", by_id["e7"]
    assert by_id["g00"]["boss"] == "twin_cat", by_id["g00"]

    # 类型配额：逐段与规则比对
    slots = [c for c in skeleton["commits"] if c.get("role") == "slot"]
    for segment in rules["segments"]:
        ids = [c["id"] for c in slots if c["segment"] == segment["segment"]]
        kinds = Counter(by_id[cid]["type"] for cid in ids)
        assert dict(kinds) == dict(segment["types"]), \
            "seed %d 第 %s 段配额不符: %r != %r" % (
                seed, segment["segment"], dict(kinds), segment["types"])

    # rank 1 不许出商店
    for cid, commit in by_id.items():
        if commit.get("rank") == 1 and commit["type"] == "shop":
            raise AssertionError("seed %d: rank 1 出现了商店 %s" % (seed, cid))

    # 商店不相邻（path 或 rung）
    adj = mapgen.adjacency(skeleton)
    for cid, commit in by_id.items():
        if commit["type"] != "shop":
            continue
        for other in adj.get(cid, ()):
            if by_id[other]["type"] == "shop":
                raise AssertionError("seed %d: %s 与 %s 两家商店相邻" % (seed, cid, other))

    # 事件 / 奖励必须解析成具体内容；商店暂不接入，继续占位。
    slot_segment = {c["id"]: c.get("segment") for c in skeleton["commits"]}
    event_ids = []
    for commit in commits:
        ctype = commit["type"]
        if ctype == "event":
            assert commit.get("status") != "placeholder"
            assert commit.get("event") in mapgen.content_pools.pool_event_ids()
            event_ids.append(commit["event"])
        elif ctype == "reward":
            assert commit.get("status") != "placeholder"
            reward = mapgen.content_pools.get_reward(commit.get("reward"))
            assert reward is not None and int(reward["segment"]) == int(slot_segment[commit["id"]])
        elif ctype == "shop":
            assert commit.get("status") == "placeholder", "商店暂不接入，应保留占位"
        elif ctype == "guardian":
            assert not commit.get("event"), "重写版没有固定无分支出口事件"
    assert len(event_ids) == 6 and len(set(event_ids)) == 6
    assert len(mapgen.content_pools.pool_event_ids()) == 18


def check_p0(path):
    data = load_map_file(path)
    assert len(data["commits"]) == 25
    assert data["id"] == mapgen.MAP_ID
    p0_by = {c["id"]: c for c in data["commits"]}
    assert p0_by["d4"]["boss"] == "gc_core", p0_by["d4"]
    assert p0_by["e7"]["boss"] == "refstorm", p0_by["e7"]
    assert p0_by["g00"]["boss"] == "twin_cat", p0_by["g00"]
    for commit in data["commits"]:
        if commit["type"] == "reward":
            assert mapgen.content_pools.get_reward(commit.get("reward")) is not None
            assert commit.get("status") != "placeholder"
        elif commit["type"] == "event":
            assert commit.get("event") in mapgen.content_pools.pool_event_ids()
            assert commit.get("status") != "placeholder"


def main():
    skeleton = mapgen.load_skeleton()
    rules = mapgen.load_rules()
    check_skeleton(skeleton)
    check_rules(skeleton, rules)
    print("骨架 OK：25 节点 / 21 槽 / 30 path / 3 rung")

    check_p0(mapgen.MAP_FILE)
    print("P0 占位图 OK：%s" % mapgen.MAP_FILE.name)

    for seed in range(SEEDS):
        first = mapgen.generate(seed, skeleton, rules)
        again = mapgen.generate(seed, skeleton, rules)
        assert json.dumps(first, sort_keys=True, ensure_ascii=False) == \
               json.dumps(again, sort_keys=True, ensure_ascii=False), \
               "seed %d 两次生成结果不同" % seed
        check_generated(seed, first, skeleton, rules)
    print("%d 个 seed 全部通过（含同 seed 复现）" % SEEDS)

    # 容错：内容缺失回退占位。
    good_file = mapgen.content_pools.EVENT_FILE
    try:
        mapgen.content_pools.EVENT_FILE = ROOT / "no_such_events.json"
        fallback = mapgen.generate(0, skeleton, rules)
        assert not validate_map(fallback)
        assert all(c.get("status") == "placeholder" for c in fallback["commits"] if c["type"] == "event")
    finally:
        mapgen.content_pools.EVENT_FILE = good_file
    print("容错 OK：内容缺失回退占位")

    # 反例：配额与槽位不匹配必须报错
    bad = json.loads(json.dumps(rules))
    bad["segments"][0]["types"]["shop"] += 1
    try:
        mapgen.sample_types(skeleton, bad, random.Random(0))
    except MapError:
        print("反例 OK：配额不匹配会抛 MapError")
    else:
        raise AssertionError("配额不匹配居然没报错")

    print("\nMAPGEN OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

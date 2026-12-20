# -*- coding: utf-8 -*-
"""第一层地图生成器（骨架 + 规则 + seed → 具体地图）。

契约见 Issue #130：

- 骨架固定：节点 / 边 / 段 / 槽位，**不带 type**
- 规则决定：类型预算、分段配额、相邻限制、payload
- 同 seed 同结果；每局一次，局内固定
- 按段打乱类型袋 → 按 (rank, lane) 分配 → 检查约束 → 失败重试 → 仍失败回退 P0 占位图

本模块只依赖标准库与 :mod:`memory_run.content.map_schema`，不 import battle / ui / run。
"""
import argparse
import copy
import json
import random
from collections import Counter
from pathlib import Path

from memory_run.content.map_schema import (
    MAP_DIR,
    PLACEHOLDER,
    SCHEMA_VERSION,
    MapError,
    load_map_file,
    normalize_map,
    save_map,
    validate_map,
)
from memory_run.content import content_pools

SRC_DIR = MAP_DIR / "_src"
SKELETON_FILE = SRC_DIR / "layer_runtime.skeleton.json"
RULES_FILE = SRC_DIR / "layer_runtime.rules.json"
MAP_ID = "layer_runtime"
MAP_FILE = MAP_DIR / (MAP_ID + ".json")

ATTEMPTS = 200
RNG_PREFIX = MAP_ID
CONTENT_TYPES = ("battle", "event", "shop", "reward")


# ---------------------------------------------------------------- 读取
def load_json(path):
    path = Path(path)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise MapError("%s: 读取失败: %s" % (path.name, exc))
    except json.JSONDecodeError as exc:
        raise MapError("%s: JSON 解析失败: %s" % (path.name, exc))


def load_skeleton(path=None):
    """读取骨架；校验必需字段。"""
    data = load_json(path or SKELETON_FILE)
    for key in ("map", "lanes", "commits", "links", "start", "guardian"):
        if key not in data:
            raise MapError("骨架缺少字段: %s" % key)
    return data


def load_rules(path=None):
    """读取规则；校验配额与槽位数一致。"""
    data = load_json(path or RULES_FILE)
    for key in ("segments", "payload"):
        if key not in data:
            raise MapError("规则缺少字段: %s" % key)
    return data


# ---------------------------------------------------------------- 结构工具
def slots(skeleton):
    return [c for c in skeleton["commits"] if c.get("role") == "slot"]


def adjacency(skeleton):
    """无向邻接表：path 与 rung 都算相邻。"""
    adj = {}
    for link in skeleton["links"]:
        a, b = link["from"], link["to"]
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    return adj


def slot_order(skeleton, lane_order):
    """返回按 (rank, lane) 排序的槽位列表，保证同 seed 同分配。"""
    def key(commit):
        lane = commit.get("lane")
        idx = lane_order.index(lane) if lane in lane_order else len(lane_order)
        return (int(commit.get("rank", 0)), idx)
    return sorted(slots(skeleton), key=key)


# ---------------------------------------------------------------- 生成
def sample_types(skeleton, rules, rng):
    """按段打乱类型袋并分配到该段的槽位。"""
    lanes = list(skeleton.get("lanes") or [])
    ordered = slot_order(skeleton, lanes)
    types = {}
    for segment in rules["segments"]:
        seg_id = segment.get("segment")
        bag = []
        for name, count in segment["types"].items():
            bag.extend([name] * int(count))
        rng.shuffle(bag)
        ids = [c["id"] for c in ordered if c.get("segment") == seg_id]
        if len(ids) != len(bag):
            raise MapError("第 %s 段：槽位 %d 个，配额 %d 个"
                           % (seg_id, len(ids), len(bag)))
        for cid, name in zip(ids, bag):
            types[cid] = name
    return types


def check_constraints(skeleton, rules, types):
    """返回 True 表示满足全部约束。"""
    cons = rules.get("constraints") or {}

    banned = set(cons.get("no_shop_at_rank") or [])
    for commit in skeleton["commits"]:
        if commit.get("role") != "slot":
            continue
        if commit.get("rank") in banned and types.get(commit["id"]) == "shop":
            return False

    if cons.get("no_adjacent_shop"):
        adj = adjacency(skeleton)
        for cid, name in types.items():
            if name != "shop":
                continue
            for other in adj.get(cid, ()):
                if types.get(other) == "shop":
                    return False

    if cons.get("no_same_type_on_path"):
        by_id = {c["id"]: c for c in skeleton["commits"]}
        for cid, name in types.items():
            for other in adjacency(skeleton).get(cid, ()):
                nxt = by_id.get(other) or {}
                if nxt.get("role") != "slot":
                    continue
                if other in types and types[other] == name:
                    return False
    return True


def _content_assignments(skeleton, types, seed):
    """按固定内容 RNG 给事件/奖励槽分配具体内容；内容缺失时返回空表回退占位。"""
    slots = []
    for commit in skeleton["commits"]:
        if commit.get("role") != "slot":
            continue
        name = types.get(commit["id"])
        if name in content_pools.CONTENT_TYPES:
            slots.append({"id": commit["id"], "type": name,
                          "segment": commit.get("segment")})
    try:
        rng = random.Random("%s:content:%d" % (RNG_PREFIX, int(seed)))
        return content_pools.draw_layer_slots(slots, rng)
    except (content_pools.ContentError, OSError, ValueError, KeyError):
        return {}


def build(skeleton, rules, types, seed, assignments=None):
    """把类型与具体内容写进骨架，产出可过 validate_map 的地图。"""
    payload = rules.get("payload") or {}
    battle_payload = payload.get("battle") or {}
    battle_levels = [
        str(code) for code in (battle_payload.get("levels") or [])
        if isinstance(code, str) and code.strip()
    ]
    battle_i = 0
    assignments = assignments or {}
    commits = []
    for commit in skeleton["commits"]:
        item = {
            "id": commit["id"],
            "lane": commit["lane"],
            "rank": commit["rank"],
        }
        role = commit.get("role")
        if role == "slot":
            name = types[commit["id"]]
            item["type"] = name
            slot_payload = copy.deepcopy(payload.get(name) or {})
            if name == "battle" and battle_levels:
                # 五场战斗依次拿不同的战斗关；旧的单一 level 配置仍兼容。
                slot_payload.pop("levels", None)
                slot_payload["level"] = battle_levels[
                    battle_i % len(battle_levels)]
                battle_i += 1
            item.update(slot_payload)
            assigned = assignments.get(commit["id"])
            if assigned:
                item.update(copy.deepcopy(assigned))
                item.pop("status", None)
            elif name != "battle":
                item["status"] = PLACEHOLDER
        elif role == "start":
            item["type"] = "start"
        elif role in ("boss", "guardian"):
            item["type"] = role
            item["boss"] = commit.get("boss")
            item["buff_pool"] = commit.get("buff_pool") or "runtime"
            if role == "guardian" and rules.get("exit_event"):
                item["event"] = rules["exit_event"]
        else:
            raise MapError("未知 role: %r（%s）" % (role, commit["id"]))
        commits.append(item)

    links = [{"from": l["from"], "to": l["to"], "kind": l["kind"]}
             for l in skeleton["links"]]

    return {
        "schema": SCHEMA_VERSION,
        "id": skeleton.get("map") or MAP_ID,
        "title": skeleton.get("title") or "运行时层 · 第一层",
        "layer": skeleton.get("layer") or "runtime",
        "lanes": list(skeleton["lanes"]),
        "start": skeleton["start"],
        "guardian": skeleton["guardian"],
        "commits": commits,
        "links": links,
        "seed": int(seed),
        "rules_version": int(rules.get("schema", 1)),
    }


def generate(seed, skeleton=None, rules=None, attempts=ATTEMPTS):
    """按 seed 生成一张地图；失败回退 P0 占位图。"""
    skeleton = skeleton if skeleton is not None else load_skeleton()
    rules = rules if rules is not None else load_rules()
    rng = random.Random("%s:%d" % (RNG_PREFIX, int(seed)))
    for _ in range(int(attempts)):
        types = sample_types(skeleton, rules, rng)
        if not check_constraints(skeleton, rules, types):
            continue
        assignments = _content_assignments(skeleton, types, seed)
        data = build(skeleton, rules, types, seed, assignments)
        errors = validate_map(data)
        if errors:
            raise MapError("生成结果不合法: %s" % "；".join(errors))
        return data
    return load_fallback()


def load_fallback(path=None):
    """回退用的 P0 占位图。"""
    path = Path(path or MAP_FILE)
    if not path.exists():
        raise MapError("找不到 P0 占位图: %s" % path)
    return load_map_file(path)


def generate_layer_runtime(seed):
    """便捷入口：用包内骨架与规则生成。"""
    return generate(seed)


def write_p0(seed=0, path=None):
    """生成并保存 P0 占位图（固定 seed）。"""
    data = generate(seed)
    target = save_map(data, path or MAP_FILE)
    return target


# ---------------------------------------------------------------- CLI
def main(argv=None):
    parser = argparse.ArgumentParser(description="第一层地图生成器")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", default=None)
    parser.add_argument("--p0", action="store_true", help="写出 P0 占位图")
    parser.add_argument("--count", type=int, default=1, help="批量校验 seeds 0..count-1")
    args = parser.parse_args(argv)

    if args.count and args.count > 1:
        for seed in range(args.count):
            data = generate(seed)
            print("seed %d ok: %d commits" % (seed, len(data["commits"])))
        return 0

    data = generate(args.seed)
    kind = Counter(c["type"] for c in data["commits"]
                   if c["type"] in CONTENT_TYPES)
    print("seed %d: %s" % (args.seed, dict(kind)))
    if args.p0:
        target = save_map(data, args.out or MAP_FILE)
        print("P0 已写入: %s" % target)
    elif args.out:
        target = save_map(data, args.out)
        print("已写入: %s" % target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

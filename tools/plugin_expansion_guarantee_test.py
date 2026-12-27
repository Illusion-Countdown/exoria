# -*- coding: utf-8 -*-
"""第一层后段保底：至少一个事件或奖励模板包含插件扩容（plugin_capacity > 0）。"""
import collections
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memory_run.content import content_pools as cp  # noqa: E402
from memory_run.content import expanded_maps as em  # noqa: E402


def late_expansion_types(out, slots, segment=3):
    hits = set()
    for slot in slots:
        if int(slot.get("segment") or 0) != segment or slot.get("type") not in ("event", "reward"):
            continue
        got = out.get(slot["id"]) or {}
        if "event" in got and cp.content_has_plugin_expansion("event", got["event"]):
            hits.add("event")
        if "reward" in got and cp.content_has_plugin_expansion("reward", got["reward"]):
            hits.add("reward")
    return hits


def make_slots(late_events=3):
    slots = [
        {"id": "e1", "type": "event", "segment": 1},
        {"id": "e2", "type": "event", "segment": 1},
        {"id": "e3", "type": "event", "segment": 2},
        {"id": "e4", "type": "event", "segment": 2},
        {"id": "e5", "type": "event", "segment": 2},
        {"id": "r1", "type": "reward", "segment": 2},
        {"id": "r2", "type": "reward", "segment": 2},
        {"id": "r3", "type": "reward", "segment": 2},
        {"id": "r4", "type": "reward", "segment": 3},
        {"id": "r5", "type": "reward", "segment": 3},
    ]
    for i in range(late_events):
        slots.append({"id": "late_e%d" % i, "type": "event", "segment": 3})
    return slots


def check_contents(slots, out):
    for slot in slots:
        if slot["id"] not in out:
            raise AssertionError(("未分配", slot))
        got = out[slot["id"]]
        if slot["type"] == "event":
            assert got.get("event") in cp.pool_event_ids(), got
        else:
            ref = got.get("reward") or ""
            base, seg = cp.parse_reward_ref(ref)
            assert seg == slot["segment"], (slot, got)
            assert base in cp.reward_ids(seg), (slot, got)
    # 奖励同段不重复；事件全图不重复。
    for seg in (2, 3):
        bases = [cp.parse_reward_ref(out[s["id"]]["reward"])[0]
                 for s in slots if s["type"] == "reward" and s["segment"] == seg]
        assert len(bases) == len(set(bases)), (seg, bases)
    events = [out[s["id"]]["event"] for s in slots if s["type"] == "event"]
    assert len(events) == len(set(events)), events


def test_guarantee_with_event_slots():
    slots = make_slots(late_events=3)
    seen = collections.Counter()
    for seed in range(120):
        out = cp.draw_layer_slots(slots, random.Random(seed), guarantee_plugin_segment=3)
        check_contents(slots, out)
        hits = late_expansion_types(out, slots, 3)
        assert hits, ("后段没有插件扩容", seed, out)
        for h in hits:
            seen[h] += 1
    assert seen["event"] > 0 and seen["reward"] > 0, ("后段事件/奖励两条路径都应可触发", seen)
    print("[ok] 带后段事件槽：120 个抽样全部保底；事件与奖励保底路径均出现", dict(seen))


def test_guarantee_reward_fallback():
    slots = make_slots(late_events=0)
    for seed in range(60):
        out = cp.draw_layer_slots(slots, random.Random(seed), guarantee_plugin_segment=3)
        check_contents(slots, out)
        hits = late_expansion_types(out, slots, 3)
        assert "reward" in hits, ("无后段事件槽时应由后段奖励保底", seed, out)
    print("[ok] 无后段事件槽：自动回退到可用奖励模板保底")


def test_gate_and_content():
    assert cp.content_has_plugin_expansion("event", "EV_PLUGIN_EXPANSION")
    assert cp.content_has_plugin_expansion("reward", "reward_final_throne@3")
    assert cp.content_has_plugin_expansion("reward", "reward_spirit_sanctum@2")
    assert not cp.content_has_plugin_expansion("reward", "reward_echo_origin@3")
    assert not cp.content_has_plugin_expansion("unknown", "whatever")
    print("[ok] 内容标记：识别含正面 plugin_capacity 的事件 / 奖励模板")


def test_actual_runtime_maps():
    for key in em.LAYERS["runtime"]["keys"]:
        data = em.generate(0, "runtime", key)
        late = [c for c in data["commits"]
                if c.get("segment") == 3 and c.get("type") in ("event", "reward")]
        hits = []
        for commit in late:
            kind = commit["type"]
            ref = commit["event"] if kind == "event" else commit["reward"]
            if cp.content_has_plugin_expansion(kind, ref):
                hits.append((kind, ref))
        assert hits, (key, [(c["type"], c.get("event") or c.get("reward")) for c in late])
    print("[ok] 五张第一层正式地图：seed 0 后段全部至少有一个插件扩容事件 / 奖励")


def main():
    test_gate_and_content()
    test_guarantee_with_event_slots()
    test_guarantee_reward_fallback()
    test_actual_runtime_maps()
    print("\nPLUGIN EXPANSION GUARANTEE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

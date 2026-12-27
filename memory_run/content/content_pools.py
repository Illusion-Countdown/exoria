# -*- coding: utf-8 -*-
"""运行层事件 / 奖励内容池。

- 读取 ``content/events/events.json``、``content/rewards/rewards.json``。
- 地图生成时按 seed 给事件槽、奖励槽分配具体内容 id。
- 运行时按 id 查内容。

只依赖标准库，不 import battle / ui / run / pygame。
"""
import copy
import json
import random
from pathlib import Path

CONTENT_DIR = Path(__file__).resolve().parent
EVENT_FILE = CONTENT_DIR / "events" / "events.json"
REWARD_FILE = CONTENT_DIR / "rewards" / "rewards.json"

EVENT_POOL_ID = "runtime_event_pool"
REWARD_POOL_ID = "runtime_reward"

CONTENT_TYPES = ("event", "reward")


class ContentError(ValueError):
    """内容池数据缺失或不合法。"""


# ---------------------------------------------------------------- 读取
def _read(path):
    path = Path(path)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ContentError("%s: 读取失败: %s" % (path.name, exc))
    except json.JSONDecodeError as exc:
        raise ContentError("%s: JSON 解析失败: %s" % (path.name, exc))


def _load_event_data(path=None):
    data = _read(path or EVENT_FILE)
    events = data.get("events") if isinstance(data, dict) else None
    if not isinstance(events, list) or not events:
        raise ContentError("events.json 没有 events 列表")
    return data, events


def load_events(path=None):
    return _load_event_data(path)[1]


def load_rewards(path=None):
    data = _read(path or REWARD_FILE)
    rewards = data.get("rewards") if isinstance(data, dict) else None
    if not isinstance(rewards, list) or not rewards:
        raise ContentError("rewards.json 没有 rewards 列表")
    return rewards


def event_ids():
    """全部事件 id（含出口固定事件）。"""
    return [event["id"] for event in load_events()]


def pool_event_ids():
    """可进入随机事件槽的事件 id；``in_pool: false`` 的出口固定事件不参与。"""
    return [event["id"] for event in load_events()
            if event.get("in_pool", True)]


def event_segments(event):
    """事件模板可出现的段位（1 前 / 2 中 / 3 后）；未配置表示三段可用。"""
    raw = event.get("segments")
    if isinstance(raw, list):
        return tuple(int(x) for x in raw if isinstance(x, int) and not isinstance(x, bool))
    legacy = event.get("segment")
    return (int(legacy),) if isinstance(legacy, int) and not isinstance(legacy, bool) else ()


def reward_segments(reward):
    """奖励模板可出现的段位列表（1 前 / 2 中 / 3 后）。"""
    raw = reward.get("segments")
    if isinstance(raw, list):
        return tuple(int(x) for x in raw if isinstance(x, int) and not isinstance(x, bool))
    legacy = reward.get("segment")
    return (int(legacy),) if isinstance(legacy, int) and not isinstance(legacy, bool) else ()


def reward_ids(segment=None):
    """奖励模板 id；给了 segment 就只返回该段可出现的模板。"""
    out = []
    for reward in load_rewards():
        if segment is not None and int(segment) not in reward_segments(reward):
            continue
        out.append(reward["id"])
    return out


def get_event(event_id):
    for event in load_events():
        if event.get("id") == event_id:
            return event
    return None


def parse_reward_ref(reward_id):
    """拆分 ``<template_id>@<segment>``；旧的无后缀 id 返回 (id, None)。"""
    if not isinstance(reward_id, str):
        return None, None
    if "@" not in reward_id:
        return reward_id, None
    base, _, raw = reward_id.rpartition("@")
    if not base or not raw.isdigit():
        return reward_id, None
    return base, int(raw)


def _resolve_stage_gains(reward, segment):
    """按段位把 ``stage_values`` 落成具体 delta/count，返回独立副本。

    前五个数值奖励关用一段三值数组保存前/中/后三档（前=100%、中=150%、
    后=200% 的最终数值）；中段/后段专属奖励没有这个字段，原样返回。
    """
    out = copy.deepcopy(reward)
    if segment is None:
        return out
    index = int(segment) - 1
    if index < 0:
        return out
    for opt in out.get("options") or []:
        for eff in (opt.get("gain") or []) + (opt.get("cost") or []):
            values = eff.get("stage_values")
            if isinstance(values, list) and values:
                value = values[min(index, len(values) - 1)]
                if "delta" in eff:
                    eff["delta"] = value
                elif "count" in eff:
                    eff["count"] = value
                del eff["stage_values"]
    out["segment"] = int(segment)
    return out


def get_reward(reward_id):
    """按 id 取奖励内容；``id@2`` / ``id@3`` 返回该段位解析后的数值副本。"""
    base, segment = parse_reward_ref(reward_id)
    for reward in load_rewards():
        if reward.get("id") != base:
            continue
        if segment is None:
            return copy.deepcopy(reward)
        if segment not in reward_segments(reward):
            return None
        return _resolve_stage_gains(reward, segment)
    return None


def _positive_plugin_capacity(effect):
    if not isinstance(effect, dict) or effect.get("type") != "plugin_capacity":
        return False
    delta = effect.get("delta")
    if isinstance(delta, (int, float)) and not isinstance(delta, bool) and delta > 0:
        return True
    values = effect.get("stage_values")
    return isinstance(values, list) and any(
        isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in values)


def content_has_plugin_expansion(kind, ref):
    """事件 / 奖励模板是否包含正面的插件容量扩容收益。"""
    if kind == "event":
        item = get_event(ref)
    elif kind == "reward":
        base, _ = parse_reward_ref(ref)
        item = get_reward(base)
    else:
        return False
    if not isinstance(item, dict):
        return False
    return any(_positive_plugin_capacity(eff)
               for opt in item.get("options") or []
               for eff in opt.get("gain") or [])


def _event_allowed(event, segment):
    segs = event_segments(event)
    return not segs or int(segment) in segs


def _expansion_assignment(assigned):
    if "event" in assigned:
        return content_has_plugin_expansion("event", assigned["event"])
    if "reward" in assigned:
        return content_has_plugin_expansion("reward", assigned["reward"])
    return False


def ensure_plugin_expansion_in_segment(slots, assigned, rng, segment=3):
    """保证指定段位的事件 / 奖励中至少出现一个含插件扩容的来源。

    先尊重正常随机抽取结果；只有该段完全没有来源时才做一次最小修补：
    - 后段有事件槽时：随机可落到事件或奖励（rng.choice 所有合法候选）；
    - 只剩奖励槽时：回退到该段可用的插件扩容奖励模板。
    只替换 / 交换槽位内容，不改变地图类型、事件与奖励数量，也不增加重复。
    """
    target_slots = [s for s in slots
                    if s.get("type") in CONTENT_TYPES
                    and int(s.get("segment") or 0) == int(segment)]
    if not target_slots:
        return False
    for slot in target_slots:
        if _expansion_assignment(assigned.get(slot["id"]) or {}):
            return True

    rewards = load_rewards()
    events = [e for e in load_events() if e.get("in_pool", True)]
    events_by_id = {e.get("id"): e for e in events}
    candidates = []

    # 奖励候选：该段位可用、含正面 plugin_capacity 的模板；直接替换一个后段奖励槽。
    reward_slots = [s for s in target_slots if s.get("type") == "reward"]
    used_rewards = set()
    for slot in reward_slots:
        got = assigned.get(slot["id"]) or {}
        base, _ = parse_reward_ref(got.get("reward"))
        if base:
            used_rewards.add(base)
    expansion_rewards = [r["id"] for r in rewards
                         if int(segment) in reward_segments(r)
                         and content_has_plugin_expansion("reward", r["id"])]
    for slot in reward_slots:
        for rid in expansion_rewards:
            if rid not in used_rewards:
                candidates.append(("reward_replace", slot["id"], rid))

    # 事件候选：该段位可用的事件；若扩容事件还没被抽到，则替换一个后段事件槽，
    # 若抽到了前 / 中段，则与后段事件槽交换，保持事件 ID 不重复。
    event_slots = [s for s in slots
                   if s.get("type") == "event" and s.get("id") in assigned]
    location = {}
    for slot in event_slots:
        eid = (assigned.get(slot["id"]) or {}).get("event")
        if eid:
            location[eid] = slot
    late_event_slots = [s for s in target_slots if s.get("type") == "event"]
    expansion_events = [e for e in events
                        if _event_allowed(e, segment)
                        and content_has_plugin_expansion("event", e.get("id"))]
    for slot in late_event_slots:
        current = (assigned.get(slot["id"]) or {}).get("event")
        for event in expansion_events:
            eid = event.get("id")
            if eid == current:
                continue
            if eid not in location:
                candidates.append(("event_replace", slot["id"], eid))
                continue
            other = location[eid]
            if other["id"] == slot["id"]:
                continue
            current_event = events_by_id.get(current)
            other_seg = int(other.get("segment") or 0)
            if current_event is not None and _event_allowed(current_event, other_seg):
                candidates.append(("event_swap", slot["id"], other["id"]))

    if not candidates:
        raise ContentError("第 %s 段无法生成包含插件扩容的事件或奖励" % segment)
    action, first, second = rng.choice(candidates)
    if action == "reward_replace":
        assigned[first] = {"reward": "%s@%d" % (second, int(segment))}
    elif action == "event_replace":
        assigned[first] = {"event": second}
    elif action == "event_swap":
        assigned[first], assigned[second] = assigned[second], assigned[first]
    return True


def get_exit_event():
    """出口前固定触发的无分支事件（当前为《歌词》）。"""
    data, events = _load_event_data()
    eid = data.get("exit_event")
    if not eid:
        return None
    for event in events:
        if event.get("id") == eid:
            return event
    return None


def content_ready():
    """事件池与奖励池是否都能读出。"""
    try:
        load_events()
        load_rewards()
    except ContentError:
        return False
    return True


# ---------------------------------------------------------------- 抽取
def draw_layer_slots(slots, rng, guarantee_plugin_segment=None):
    """给地图内容槽抽具体内容。

    ``slots``：``[{"id", "type", "segment"}]``，只关心 event / reward。
    - 事件：从 ``in_pool`` 的事件池整池打乱后按槽位顺序不放回发。
    - 奖励：**按槽位所在段从该段可出现的模板里不放回抽**，赋值为
      ``<template_id>@<segment>``；前五个数值成长模板在三段都可用并取各自
      段位数值，三个中段专属只进 segment 2、两个后段专属只进 segment 3。
    返回 ``{slot_id: {"event": id} | {"reward": "id@segment"}}``。
    """
    events = [event for event in load_events() if event.get("in_pool", True)]
    rewards = load_rewards()
    if not events:
        raise ContentError("事件池没有可抽取的事件")
    out = {}
    ordered = [slot for slot in slots if slot.get("type") in CONTENT_TYPES]

    ev_ids = [event["id"] for event in events]
    rng.shuffle(ev_ids)
    ev_slots = [slot for slot in ordered if slot.get("type") == "event"]
    for i, slot in enumerate(ev_slots):
        out[slot["id"]] = {"event": ev_ids[i % len(ev_ids)]}

    rw_slots = [slot for slot in ordered if slot.get("type") == "reward"]
    for seg in sorted(set(int(slot.get("segment") or 0) for slot in rw_slots)):
        ids = [reward["id"] for reward in rewards if seg in reward_segments(reward)]
        if not ids:
            raise ContentError("第 %s 段没有可用的奖励模板" % seg)
        rng.shuffle(ids)
        seg_slots = [slot for slot in rw_slots if int(slot.get("segment") or 0) == seg]
        if len(seg_slots) > len(ids):
            raise ContentError(
                "第 %s 段奖励槽 %d 个，可用模板只有 %d 个；请补充模板或减少槽位"
                % (seg, len(seg_slots), len(ids)))
        for i, slot in enumerate(seg_slots):
            out[slot["id"]] = {"reward": "%s@%d" % (ids[i], seg)}
    if guarantee_plugin_segment is not None:
        ensure_plugin_expansion_in_segment(slots, out, rng, guarantee_plugin_segment)
    return out


def draw_event_for_seed(seed):
    """只拿到 pool id 时的兼容抽取。"""
    rng = random.Random("%s:%d" % (EVENT_POOL_ID, int(seed)))
    ids = pool_event_ids()
    if not ids:
        raise ContentError("事件池没有可抽取的事件")
    return rng.choice(ids)


def resolve_node(commit, seed=0):
    """把地图节点解析成内容 dict；占位/未知返回 None。"""
    if not isinstance(commit, dict):
        return None
    ctype = commit.get("type")
    if ctype == "event":
        eid = commit.get("event")
        if eid == EVENT_POOL_ID:
            eid = draw_event_for_seed(seed)
        return get_event(eid)
    if ctype == "reward":
        rid = commit.get("reward")
        if rid == REWARD_POOL_ID:
            return None
        return get_reward(rid)
    return None


def clone_content(item):
    return copy.deepcopy(item)

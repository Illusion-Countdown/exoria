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
def draw_layer_slots(slots, rng):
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

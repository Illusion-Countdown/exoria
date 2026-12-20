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


def reward_ids(segment=None):
    return [reward["id"] for reward in load_rewards()
            if segment is None or int(reward.get("segment") or 0) == int(segment)]


def get_event(event_id):
    for event in load_events():
        if event.get("id") == event_id:
            return event
    return None


def get_reward(reward_id):
    for reward in load_rewards():
        if reward.get("id") == reward_id:
            return reward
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
    - 事件：从 ``in_pool`` 的事件池整池打乱后按槽位顺序不放回发；15 个事件抽 6 个。
    - 奖励：按槽位所在段匹配 ``segment``，同段打乱后分配（2 / 1 / 1）。
    返回 ``{slot_id: {"event": id} | {"reward": id}}``。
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

    by_seg = {}
    for reward in rewards:
        by_seg.setdefault(int(reward.get("segment") or 0), []).append(reward["id"])
    rw_slots = [slot for slot in ordered if slot.get("type") == "reward"]
    for seg in sorted(set(int(slot.get("segment") or 0) for slot in rw_slots)):
        ids = list(by_seg.get(seg) or [reward["id"] for reward in rewards])
        rng.shuffle(ids)
        seg_slots = [slot for slot in rw_slots if int(slot.get("segment") or 0) == seg]
        for i, slot in enumerate(seg_slots):
            out[slot["id"]] = {"reward": ids[i % len(ids)]}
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

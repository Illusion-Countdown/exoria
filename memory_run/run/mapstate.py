# -*- coding: utf-8 -*-
"""Git 地图运行时状态：HEAD、视野、merge、revert、回溯/跳跃、快照与存档。

1.20 第一层为 25 commit / 3 lane / 3–2–2 三段；地图数据由
``memory_run.content.map_schema`` 校验，本模块只读地图数据，不写回。

快照中的 RunState 部分由调用方通过 ``payload_provider`` 提供，
revert 时通过 ``payload_restorer`` 还原。这样地图层不需要 import
ui 或 battle，也不直接依赖 RunState 的具体字段。

回溯/跳跃是商店/事件发放的库存行动：开局为 0，购买后增加，持有上限分别为
3 / 2。回溯撤销刚完成的一个房间并恢复进房前的 RunState 快照；跳跃只能从
已结算的事件房跳到同 rank 另一条支线的未探索普通节点。次数不随快照返还。
"""
import copy

from memory_run.content.map_schema import normalize_map, validate_map
from memory_run.content.shop_names import name_shop_nodes

GOP_START = 3
GOP_MAX = 9
MERGE_COST = 1
REVERT_COST = 2
VISION_AHEAD = 3
REWIND_LIMIT = 4
JUMP_LIMIT = 2


class MapStateError(ValueError):
    """地图运行状态不合法。"""


class MapState:
    def __init__(self, data, gop=GOP_START, payload_provider=None,
                 payload_restorer=None):
        errors = validate_map(data)
        if errors:
            raise MapStateError("；".join(errors))
        self.data = normalize_map(data)
        # 旧存档/旧骨架的商店可能没有 name；按商店出现顺序补固定店名。
        name_shop_nodes(self.data.get("commits") or [], self.data.get("layer"))
        self.commits = {item["id"]: item for item in self.data["commits"]}
        self.lanes = list(self.data["lanes"])
        self.start = self.data["start"]
        self.guardian = self.data["guardian"]

        self.head = self.start
        self.visited = {self.start}
        self.cleared = {self.start}
        self.gop = _clamp_gop(gop)
        self.created_links = []
        self.snapshots = {}
        self.rewind_left = 0
        self.jump_left = 0
        self.shop_state = {}
        # 已结算房间的线性路径；arrive 尚未 complete 的节点不进入 history。
        self.history = [self.start]

        self._payload_provider = payload_provider
        self._payload_restorer = payload_restorer
        self.last_error = ""
        self.snapshots[self.start] = self._snapshot()

    # ------------------------------------------------------------ 数据
    def commit(self, cid):
        return self.commits.get(cid)

    def lane_of(self, cid):
        return self.commits[cid]["lane"]

    def rank_of(self, cid):
        return int(self.commits[cid]["rank"])

    def _lane_index(self, lane):
        try:
            return self.lanes.index(lane)
        except ValueError:
            return -1

    def _links(self):
        return list(self.data["links"]) + list(self.created_links)

    # ------------------------------------------------------------ 邻接
    def _path_children(self, cid):
        return [link["to"] for link in self._links()
                if link["kind"] == "path" and link["from"] == cid]

    def _rung_neighbors(self, cid):
        out = []
        for link in self._links():
            if link["kind"] != "rung":
                continue
            if link["from"] == cid:
                out.append(link["to"])
            elif link["to"] == cid:
                out.append(link["from"])
        return out

    def _merge_targets(self, cid):
        return [link["to"] for link in self.created_links
                if link["from"] == cid]

    def _linked(self, a, b):
        for link in self._links():
            if link["kind"] == "rung":
                if (link["from"] == a and link["to"] == b) or \
                        (link["from"] == b and link["to"] == a):
                    return True
            elif link["from"] == a and link["to"] == b:
                return True
        return False

    # ------------------------------------------------------------ 查询
    def reachable(self):
        """从 HEAD 一步可达、且尚未通关的 commit。"""
        candidates = set(self._path_children(self.head))
        candidates.update(self._rung_neighbors(self.head))
        candidates.update(self._merge_targets(self.head))
        return sorted(cid for cid in candidates if cid not in self.cleared)

    def visible(self):
        """已探索 + 分叉子节点 + 当前 lane 前方 N 个 + rung 邻接下一个。"""
        seen = set(self.visited) | set(self.cleared) | {self.head}
        current_lane = self.commits[self.head]["lane"]
        children = self._path_children(self.head)
        seen.update(children)
        frontier = list(children)
        for _depth in range(1, VISION_AHEAD):
            nxt = []
            for cid in frontier:
                if self.commits[cid]["lane"] != current_lane:
                    continue
                for child in self._path_children(cid):
                    if child not in seen:
                        seen.add(child)
                        nxt.append(child)
            frontier = nxt
            if not frontier:
                break
        for neighbor in self._rung_neighbors(self.head):
            seen.add(neighbor)
            for child in self._path_children(neighbor):
                seen.add(child)
                break
        return sorted(seen)

    # ------------------------------------------------------------ 移动
    def arrive(self, cid):
        """移动到相邻 commit，但不展开房间内容。"""
        if cid not in self.commits:
            return self._fail("未知 commit: %s" % cid)
        if cid in self.cleared:
            return self._fail("该 commit 已通关: %s" % cid)
        if cid not in self.reachable():
            return self._fail("不可到达: %s" % cid)
        self.head = cid
        self.visited.add(cid)
        self.last_error = ""
        return True

    def enter(self, cid=None):
        """进入当前（或指定）commit 的房间，返回 commit 数据。"""
        if cid is not None and cid != self.head:
            if not self.arrive(cid):
                return None
        commit = self.commits.get(self.head)
        if commit is None:
            return None
        self.last_error = ""
        return copy.deepcopy(commit)

    def complete(self, cid=None):
        """当前 commit 结算完成，写入提交快照。"""
        cid = self.head if cid is None else cid
        if cid != self.head:
            return self._fail("只能结算当前 HEAD: %s" % cid)
        if cid in self.cleared:
            return self._fail("该 commit 已通关: %s" % cid)
        self.cleared.add(cid)
        if not self.history:
            self.history = [self.start]
        if self.history[-1] != cid:
            # 正常前进或跳跃后只会在队尾追加一次。
            if cid in self.history:
                self.history = self.history[:self.history.index(cid) + 1]
            else:
                self.history.append(cid)
        self.snapshots[cid] = self._snapshot()
        self.last_error = ""
        return True

    # ------------------------------------------------------------ merge
    def can_merge(self, target):
        if self.gop < MERGE_COST:
            return False, "GOP 不足（需要 %d）" % MERGE_COST
        if target not in self.commits:
            return False, "未知 commit: %s" % target
        if target == self.head:
            return False, "不能 merge 到当前节点"
        if target not in self.visible():
            return False, "目标不在视野内"
        if target in self.cleared:
            return False, "目标已通关"
        spec = self.commits[target]
        if spec["type"] in ("start", "guardian", "boss"):
            return False, "不能直接连接 start / Boss / guardian"
        head_spec = self.commits[self.head]
        if head_spec["type"] in ("start", "guardian"):
            return False, "当前节点不能发起 merge"

        ia = self._lane_index(head_spec["lane"])
        ib = self._lane_index(spec["lane"])
        if ia < 0 or ib < 0 or abs(ia - ib) != 1:
            return False, "只能连接相邻 lane"

        delta = spec["rank"] - head_spec["rank"]
        if delta not in (0, 1):
            return False, "只能连接同 rank 或下一 rank"
        if _segment(head_spec["rank"]) != _segment(spec["rank"]):
            return False, "不能跨段 / 跨区 Boss 闸门"

        if self._linked(self.head, target):
            return False, "两个节点已有连接"
        return True, ""

    def merge(self, target):
        ok, reason = self.can_merge(target)
        if not ok:
            return self._fail(reason)
        self.gop -= MERGE_COST
        self.created_links.append({"from": self.head, "to": target,
                                   "kind": "merge"})
        self.last_error = ""
        return True

    # ------------------------------------------------------------ revert
    def can_revert(self, target):
        if target not in self.cleared:
            return False, "只能回滚到已通关 commit"
        snap = self.snapshots.get(target)
        if snap is None:
            return False, "缺少回滚快照"
        if snap["gop"] < REVERT_COST:
            return False, "目标快照的 GOP 不足（需要 %d）" % REVERT_COST
        return True, ""

    def revert(self, target):
        ok, reason = self.can_revert(target)
        if not ok:
            return self._fail(reason)

        snap = copy.deepcopy(self.snapshots[target])
        self.head = snap["head"]
        self.visited = set(snap["visited"])
        self.cleared = set(snap["cleared"])
        self.gop = int(snap["gop"]) - REVERT_COST
        self.created_links = copy.deepcopy(snap["created_links"])

        # 回滚点之后的快照全部作废；目标快照记录已支付的回滚费用。
        self.snapshots = {cid: value for cid, value in self.snapshots.items()
                          if cid in self.cleared}
        if target in self.snapshots:
            self.snapshots[target]["gop"] = self.gop

        if self._payload_restorer is not None and snap.get("payload") is not None:
            self._payload_restorer(copy.deepcopy(snap["payload"]))
        self.last_error = ""
        return True

    # ------------------------------------------------------------ 回溯 / 跳跃
    def grant_rewind(self, n=1):
        """发放回溯库存；返回实际增加数量（不超过持有上限）。"""
        before = int(self.rewind_left)
        self.rewind_left = max(0, min(REWIND_LIMIT, before + int(n)))
        return self.rewind_left - before

    def grant_jump(self, n=1):
        """发放跳跃库存；返回实际增加数量（不超过持有上限）。"""
        before = int(self.jump_left)
        self.jump_left = max(0, min(JUMP_LIMIT, before + int(n)))
        return self.jump_left - before

    def can_rewind(self):
        """当前是否可用一次回溯；返回 ``(ok, reason)``。"""
        if int(self.rewind_left) <= 0:
            return False, "没有可用的回溯库存（可在商店购买）"
        if self.head == self.start or len(self.history) < 2:
            return False, "没有可回溯的房间"
        if self.head not in self.cleared:
            return False, "当前房间尚未结算，不能回溯"
        if self.head != self.history[-1]:
            return False, "当前房间不在已结算路径上"
        spec = self.commits.get(self.head) or {}
        if spec.get("type") == "guardian":
            return False, "守卫 Boss 不可回溯"
        prev = self.history[-2]
        if prev not in self.commits or prev not in self.cleared:
            return False, "缺少上一个位置"
        if prev not in self.snapshots:
            return False, "缺少回溯快照"
        return True, ""

    def rewind(self):
        """消耗 1 次回溯：退回上一位置并恢复进房前的完整 RunState 快照。"""
        ok, reason = self.can_rewind()
        if not ok:
            return self._fail(reason)
        prev = self.history[-2]
        snap = copy.deepcopy(self.snapshots[prev])
        self.head = prev
        self.visited = set(snap["visited"])
        self.cleared = set(snap["cleared"])
        self.gop = int(snap["gop"])
        self.created_links = copy.deepcopy(snap["created_links"])
        self.history = list(self.history[:-1])
        self.snapshots = {cid: value for cid, value in self.snapshots.items()
                          if cid in self.cleared}
        self.rewind_left = max(0, int(self.rewind_left) - 1)
        if self._payload_restorer is not None and snap.get("payload") is not None:
            self._payload_restorer(copy.deepcopy(snap["payload"]))
        self.last_error = ""
        return True

    def can_jump(self, target):
        """当前事件房是否可以跳到另一条 lane 的同 rank 节点。"""
        if int(self.jump_left) <= 0:
            return False, "没有可用的跳跃库存（可在商店购买）"
        if target not in self.commits:
            return False, "未知节点: %s" % target
        head_spec = self.commits.get(self.head) or {}
        if self.head not in self.cleared or head_spec.get("type") != "event":
            return False, "只有完成结算的事件房可以起跳"
        if target == self.head:
            return False, "不能跳到当前节点"
        if target in self.cleared or target in self.visited:
            return False, "只能跳到未探索的节点"
        spec = self.commits[target]
        if spec.get("type") in ("start", "guardian", "boss"):
            return False, "不能跳到起点 / Boss / 守卫"
        if spec.get("type") == "battle":
            return False, "固定战斗位不能作为跳跃落点"
        if spec.get("status") == "placeholder":
            return False, "占位房间不能作为跳跃落点"
        if int(spec.get("rank", -1)) != int(head_spec.get("rank", -2)):
            return False, "只能跳到同一 rank 的支线节点"
        if spec.get("lane") == head_spec.get("lane"):
            return False, "跳跃目标必须在另一条支线"
        return True, ""

    def jump(self, target):
        """消耗 1 次跳跃，把 HEAD 移到另一条支线的未探索节点。"""
        ok, reason = self.can_jump(target)
        if not ok:
            return self._fail(reason)
        self.jump_left = max(0, int(self.jump_left) - 1)
        self.head = target
        self.visited.add(target)
        self.last_error = ""
        return True

    # ------------------------------------------------------------ 快照
    def _snapshot(self):
        payload = None
        if self._payload_provider is not None:
            payload = self._payload_provider()
        return {
            "head": self.head,
            "visited": sorted(self.visited),
            "cleared": sorted(self.cleared),
            "gop": int(self.gop),
            "created_links": copy.deepcopy(self.created_links),
            "payload": copy.deepcopy(payload),
        }

    # ------------------------------------------------------------ 存档
    def to_dict(self):
        return {
            "map": copy.deepcopy(self.data),
            "head": self.head,
            "visited": sorted(self.visited),
            "cleared": sorted(self.cleared),
            "gop": int(self.gop),
            "created_links": copy.deepcopy(self.created_links),
            "rewind_left": int(self.rewind_left),
            "jump_left": int(self.jump_left),
            "history": list(self.history),
            "shop_state": copy.deepcopy(self.shop_state),
            "snapshots": copy.deepcopy(self.snapshots),
        }

    @classmethod
    def from_dict(cls, data, payload_provider=None, payload_restorer=None):
        if not isinstance(data, dict) or not isinstance(data.get("map"), dict):
            raise MapStateError("地图存档缺少 map 数据")
        state = cls(data["map"],
                    gop=data.get("gop", GOP_START),
                    payload_provider=payload_provider,
                    payload_restorer=payload_restorer)
        state.head = data.get("head", state.start)
        state.visited = set(data.get("visited", [state.start]))
        state.cleared = set(data.get("cleared", [state.start]))
        state.gop = _clamp_gop(data.get("gop", GOP_START))
        state.created_links = copy.deepcopy(data.get("created_links", []))
        try:
            state.rewind_left = max(0, min(REWIND_LIMIT,
                                             int(data.get("rewind_left", 0))))
        except (TypeError, ValueError):
            state.rewind_left = 0
        try:
            state.jump_left = max(0, min(JUMP_LIMIT,
                                         int(data.get("jump_left", 0))))
        except (TypeError, ValueError):
            state.jump_left = 0
        history = data.get("history")
        if isinstance(history, list) and history:
            state.history = [str(cid) for cid in history if cid in state.commits]
            if not state.history or state.history[0] != state.start:
                state.history = [state.start]
        else:
            state.history = [state.start]
            if state.head in state.cleared and state.head != state.start:
                state.history.append(state.head)
        state.shop_state = copy.deepcopy(data.get("shop_state") or {})
        state.snapshots = copy.deepcopy(data.get("snapshots", {}))
        if state.start not in state.cleared:
            state.cleared.add(state.start)
        return state

    # ------------------------------------------------------------ 错误
    def _fail(self, reason):
        self.last_error = reason
        return False


def _clamp_gop(value):
    try:
        value = int(value)
    except (TypeError, ValueError):
        value = GOP_START
    return max(0, min(GOP_MAX, value))


def _segment(rank):
    """1.20 三段：rank 1–3、5–6、8–9；0/4/7/10 为跨段共享节点。"""
    if 1 <= rank <= 3:
        return 0
    if 5 <= rank <= 6:
        return 1
    if 8 <= rank <= 9:
        return 2
    return -1

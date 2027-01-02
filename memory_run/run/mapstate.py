# -*- coding: utf-8 -*-
"""Git 地图运行时状态：HEAD、视野、MERGE（分支合并）、REVERT（单步撤销）、快照与存档。

统一双指令规则：
- ``MERGE``（分支合并）：开局赠送 1 次，持有上限 3 次，商店/事件可补充。
  可在任意已结算常规节点向同区段、同列或下一列的未探索支线节点拉出一条金色合并线，
  同时随机掷出 1 条正面「合并效应」，并有 35% 概率伴生 1 条轻度「合并冲突」。
- ``REVERT``（提交回退）：开局 0 次，持有上限 3 次，商店/事件可补充。
  仅支持撤销刚刚结算的最后 1 个节点，退回上一个位置并还原进房前的完整 RunState
  快照（含血量、碎片、卡牌、插件与待生效合并效应）；次数不随快照返还，守卫不可撤销。
- 彻底废除旧版隐形 GOP 门槛与可无限回滚回起点的 SL 漏洞；保留旧字段/属性代理
  （``rewind_left`` / ``jump_left`` / ``gop``）以兼容旧存档与事件调用。
"""
import copy

from memory_run.content.map_schema import normalize_map, validate_map
from memory_run.content.shop_names import name_shop_nodes

# 保留旧常量名供兼容引用，不再作为资源门槛
GOP_START = 3
GOP_MAX = 9
MERGE_COST = 1
REVERT_COST = 1
VISION_AHEAD = 3

MERGE_START = 1
MERGE_LIMIT = 3
REVERT_START = 0
REVERT_LIMIT = 4

# 兼容别名（商店与旧测试可能引用）
REWIND_LIMIT = REVERT_LIMIT
JUMP_LIMIT = MERGE_LIMIT


class MapStateError(ValueError):
    """地图运行状态不合法。"""


class MapState:
    def __init__(self, data, gop=GOP_START, payload_provider=None,
                 payload_restorer=None, merge_left=MERGE_START,
                 revert_left=REVERT_START):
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
        self.merged_nodes = {}
        self.snapshots = {}
        self._merge_left = _clamp_stock(merge_left, MERGE_LIMIT)
        self._revert_left = _clamp_stock(revert_left, REVERT_LIMIT)
        self.shop_state = {}
        # 已结算房间的线性路径；arrive 尚未 complete 的节点不进入 history。
        self.history = [self.start]

        self._payload_provider = payload_provider
        self._payload_restorer = payload_restorer
        self.last_error = ""
        self.snapshots[self.start] = self._snapshot()

    # ------------------------------------------------------------ 统一指令库存属性
    @property
    def merge_left(self):
        return int(self._merge_left)

    @merge_left.setter
    def merge_left(self, value):
        self._merge_left = _clamp_stock(value, MERGE_LIMIT)

    @property
    def revert_left(self):
        return int(self._revert_left)

    @revert_left.setter
    def revert_left(self, value):
        self._revert_left = _clamp_stock(value, REVERT_LIMIT)

    # 兼容属性：旧事件/商店/HUD 读写 jump_left / rewind_left 时无缝同步到 MERGE / REVERT
    @property
    def jump_left(self):
        return self.merge_left

    @jump_left.setter
    def jump_left(self, value):
        self.merge_left = value

    @property
    def rewind_left(self):
        return self.revert_left

    @rewind_left.setter
    def rewind_left(self, value):
        self.revert_left = value

    # ------------------------------------------------------------ 数据
    def commit(self, cid):
        return self.commits.get(cid)

    def lane_of(self, cid):
        return self.commits[cid]["lane"]

    def rank_of(self, cid):
        return int(self.commits[cid]["rank"])

    def merge_outcome(self, cid):
        """查询某节点挂载的 MERGE 效应与冲突信息；未合并返回 None。"""
        return self.merged_nodes.get(cid)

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
        """已探索 + 分叉子节点 + 当前 lane 前方 N 个 + rung/merge 邻接。"""
        seen = set(self.visited) | set(self.cleared) | {self.head}
        current_lane = self.commits[self.head]["lane"]
        children = self._path_children(self.head)
        seen.update(children)
        seen.update(self._merge_targets(self.head))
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
            if cid in self.history:
                self.history = self.history[:self.history.index(cid) + 1]
            else:
                self.history.append(cid)
        self.snapshots[cid] = self._snapshot()
        self.last_error = ""
        return True

    # ------------------------------------------------------------ 库存发放
    def grant_merge(self, n=1):
        """发放 MERGE 分支合并库存；返回实际增加数量。"""
        before = int(self._merge_left)
        self._merge_left = _clamp_stock(before + int(n), MERGE_LIMIT)
        return self._merge_left - before

    def grant_revert(self, n=1):
        """发放 REVERT 提交回退库存；返回实际增加数量。"""
        before = int(self._revert_left)
        self._revert_left = _clamp_stock(before + int(n), REVERT_LIMIT)
        return self._revert_left - before

    def grant_jump(self, n=1):
        """兼容接口：原「跳跃」已统一收编为 MERGE 分支合并。"""
        return self.grant_merge(n)

    def grant_rewind(self, n=1):
        """兼容接口：原「回溯」已统一收编为 REVERT 提交回退。"""
        return self.grant_revert(n)

    # ------------------------------------------------------------ MERGE（分支合并）
    def can_merge(self, target):
        """是否可消耗 1 次 MERGE 从当前 HEAD 跨支线连接目标节点。"""
        if int(self._merge_left) <= 0:
            return False, "没有可用的 MERGE 指令（可在商店或事件获取）"
        if target not in self.commits:
            return False, "未知 commit: %s" % target
        if target == self.head:
            return False, "不能合并到当前节点"
        if self.head not in self.cleared:
            return False, "请先完成当前节点后再发起 MERGE"
        if target in self.cleared:
            return False, "目标节点已通关"
        spec = self.commits[target]
        if spec.get("type") in ("start", "guardian", "boss"):
            return False, "不能直接合并起点 / 区 Boss / 守卫"
        if spec.get("status") == "placeholder":
            return False, "占位节点不能作为合并目标"
        head_spec = self.commits[self.head]
        if head_spec.get("type") in ("start", "boss", "guardian"):
            return False, "起点 / 区 Boss / 守卫节点不能发起 MERGE"

        delta = int(spec["rank"]) - int(head_spec["rank"])
        if delta not in (0, 1):
            return False, "只能合并到同列或下一列的支线节点"
        seg_a = _segment_of(head_spec)
        seg_b = _segment_of(spec)
        if seg_a < 0 or seg_b < 0 or seg_a != seg_b:
            return False, "不能跨区段或跨区 Boss 闸门合并"
        if self._linked(self.head, target):
            return False, "两个节点之间已有连接"
        return True, ""

    def merge(self, target, outcome=None):
        """消耗 1 次 MERGE 建一条金色合并线，并记录本次合并效应/冲突。"""
        ok, reason = self.can_merge(target)
        if not ok:
            return self._fail(reason)
        self._merge_left = max(0, int(self._merge_left) - 1)
        self.created_links.append({
            "from": self.head,
            "to": target,
            "kind": "merge",
        })
        if isinstance(outcome, dict):
            self.merged_nodes[target] = copy.deepcopy(outcome)
        # 合并已生效并消耗 MERGE，同步刷新当前节点快照，避免后续节点 REVERT 退回时把已架好的合并金桥一并抹掉
        if self.head in self.snapshots:
            self.snapshots[self.head] = self._snapshot()
        self.last_error = ""
        return True

    # 兼容接口：旧 jump 调用统一路由到 MERGE
    def can_jump(self, target):
        return self.can_merge(target)

    def jump(self, target, outcome=None):
        return self.merge(target, outcome=outcome)

    # ------------------------------------------------------------ REVERT（单步撤销）
    def revert_target(self):
        """返回当前唯一合法的 REVERT 回退目标节点 ID；不可回退时返回 None。"""
        if len(self.history) < 2:
            return None
        return self.history[-2]

    def can_revert(self, target=None):
        """是否可消耗 1 次 REVERT 撤销刚结算的最后 1 个提交。"""
        if int(self._revert_left) <= 0:
            return False, "没有可用的 REVERT 指令（可在商店或事件获取）"
        if self.head == self.start or len(self.history) < 2:
            return False, "当前没有可撤销的上一步提交"
        if self.head not in self.cleared:
            return False, "当前房间尚未结算，不能撤销"
        if self.head != self.history[-1]:
            return False, "当前房间不在已结算路径末端"
        head_spec = self.commits.get(self.head) or {}
        if head_spec.get("type") == "guardian":
            return False, "层守卫通关后不可撤销"
        prev = self.history[-2]
        if target is not None and target not in (self.head, prev):
            return False, "REVERT 只能撤销上一步提交（退回 %s）" % prev
        if prev not in self.commits or prev not in self.cleared:
            return False, "缺少上一个位置"
        if prev not in self.snapshots:
            return False, "缺少回退快照"
        return True, ""

    def revert(self, target=None):
        """消耗 1 次 REVERT：撤销刚完成的房间并恢复进房前的完整 RunState 快照。"""
        ok, reason = self.can_revert(target)
        if not ok:
            return self._fail(reason)
        prev = self.history[-2]
        snap = copy.deepcopy(self.snapshots[prev])
        self.head = prev
        self.visited = set(snap["visited"])
        self.cleared = set(snap["cleared"])
        self.gop = int(snap.get("gop", self.gop))
        self.created_links = copy.deepcopy(snap.get("created_links", []))
        self.merged_nodes = copy.deepcopy(snap.get("merged_nodes", {}))
        self.history = list(self.history[:-1])
        self.snapshots = {cid: value for cid, value in self.snapshots.items()
                          if cid in self.cleared}
        # 消耗的 REVERT 次数不随快照返还
        self._revert_left = max(0, int(self._revert_left) - 1)
        if self._payload_restorer is not None and snap.get("payload") is not None:
            self._payload_restorer(copy.deepcopy(snap["payload"]))
        self.last_error = ""
        return True

    # 兼容接口：旧 rewind 调用统一路由到 REVERT
    def can_rewind(self):
        return self.can_revert(None)

    def rewind(self):
        return self.revert(None)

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
            "merged_nodes": copy.deepcopy(self.merged_nodes),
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
            "merged_nodes": copy.deepcopy(self.merged_nodes),
            "merge_left": int(self._merge_left),
            "revert_left": int(self._revert_left),
            # 兼容旧存档读取字段
            "rewind_left": int(self._revert_left),
            "jump_left": int(self._merge_left),
            "history": list(self.history),
            "shop_state": copy.deepcopy(self.shop_state),
            "snapshots": copy.deepcopy(self.snapshots),
        }

    @classmethod
    def from_dict(cls, data, payload_provider=None, payload_restorer=None):
        if not isinstance(data, dict) or not isinstance(data.get("map"), dict):
            raise MapStateError("地图存档缺少 map 数据")
        raw_merge = data.get("merge_left", data.get("jump_left", MERGE_START))
        raw_revert = data.get("revert_left", data.get("rewind_left", REVERT_START))
        state = cls(data["map"],
                    gop=data.get("gop", GOP_START),
                    payload_provider=payload_provider,
                    payload_restorer=payload_restorer,
                    merge_left=raw_merge,
                    revert_left=raw_revert)
        state.head = data.get("head", state.start)
        state.visited = set(data.get("visited", [state.start]))
        state.cleared = set(data.get("cleared", [state.start]))
        state.gop = _clamp_gop(data.get("gop", GOP_START))
        state.created_links = copy.deepcopy(data.get("created_links", []))
        raw_mn = data.get("merged_nodes")
        state.merged_nodes = copy.deepcopy(raw_mn) if isinstance(raw_mn, dict) else {}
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


def _clamp_stock(value, limit):
    try:
        value = int(value)
    except (TypeError, ValueError):
        value = 0
    return max(0, min(int(limit), value))


def _segment(rank):
    """兼容旧 25 节点三段：rank 1–3、5–6、8–9；0/4/7/10 为跨段共享节点。"""
    if 1 <= rank <= 3:
        return 1
    if 5 <= rank <= 6:
        return 2
    if 8 <= rank <= 9:
        return 3
    return -1


def _segment_of(commit):
    """优先读取 30 节点扩容图自带的 segment（1/2/3），缺失时回退旧 rank 规则。"""
    if not isinstance(commit, dict):
        return -1
    seg = commit.get("segment")
    if isinstance(seg, int) and not isinstance(seg, bool) and seg >= 1:
        return seg
    return _segment(int(commit.get("rank", -1)))

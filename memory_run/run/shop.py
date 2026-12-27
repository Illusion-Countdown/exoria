# -*- coding: utf-8 -*-
"""正式远征的 2×2 商店库存与经济（一局内可复现、刷新有硬上限）。

每轮 4 个商品格按当前段位（1 前端 / 2 中段 / 3 后端）取分类权重：
    段 1：card 55% / plugin 15% / rewind 15% / jump 15%
    段 2：card 45% / plugin 25% / rewind 15% / jump 15%
    段 3：card 35% / plugin 35% / rewind 15% / jump 15%
抽中卡牌后，稀有档（rarity == 2）的条件概率按段位为 40% / 55% / 70%；
稀有与非稀有组内继续保留“已拥有 55 / 未拥有 20”的权重。
同一轮里回退/跳跃各最多 1 个；卡牌不重复同 key、插件不重复同 id。
插件档位内继续沿用 plugins.json 的层权重（runtime 60/30/10 等）。
"""
import copy

from memory_run.core.cards import CARD_DEFS
from memory_run.run.mapstate import REWIND_LIMIT, JUMP_LIMIT


def _segment_number(value):
    """把段位规整为 1–3；非法值返回 None。"""
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if 1 <= number <= 3 else None


def infer_shop_segment(map_state):
    """从地图进度推导段位，供整备商店与旧存档回退使用。

    内容节点自带 ``segment`` 时直接采用；起点/Boss/守卫没有段位字段，
    此时取 HEAD 之后最近内容槽的段位（刚过第一个 Boss 即中段）。
    旧 25 节点地图没有 segment，统一回退第 1 段。
    """
    if map_state is None:
        return 1
    commits = getattr(map_state, "commits", None) or {}
    head = getattr(map_state, "head", None)
    commit = commits.get(head) if isinstance(commits, dict) else None
    if isinstance(commit, dict):
        current = _segment_number(commit.get("segment"))
        if current is not None:
            return current
        head_rank = commit.get("rank")
    else:
        head_rank = None
    if isinstance(head_rank, int) and not isinstance(head_rank, bool):
        later = []
        for other in commits.values():
            if not isinstance(other, dict):
                continue
            segment = _segment_number(other.get("segment"))
            rank = other.get("rank")
            if (segment is not None and isinstance(rank, int)
                    and not isinstance(rank, bool) and rank > head_rank):
                later.append((rank, segment))
        if later:
            return min(later)[1]
    segments = [_segment_number(other.get("segment"))
                for other in commits.values() if isinstance(other, dict)]
    segments = [segment for segment in segments if segment is not None]
    return max(segments) if segments else 1


def resolve_shop_segment(segment=None, map_state=None, fallback=None):
    """显式段位优先，其次调用方给的兜底，最后按地图进度推导。"""
    value = _segment_number(segment)
    if value is None:
        value = _segment_number(fallback)
    if value is None:
        value = infer_shop_segment(map_state)
    return value


class ShopSession:
    SLOT_COUNT = 4
    REFRESH_LIMIT = 4
    REFRESH_COST = 1
    REWIND_PRICE = 2
    JUMP_PRICE = 3
    TYPE_WEIGHTS_BY_SEGMENT = {
        1: (("card", 55), ("plugin", 15), ("rewind", 15), ("jump", 15)),
        2: (("card", 45), ("plugin", 25), ("rewind", 15), ("jump", 15)),
        3: (("card", 35), ("plugin", 35), ("rewind", 15), ("jump", 15)),
    }
    # 抽到卡牌后，这张卡属于稀有档（rarity == 2）的条件概率。
    RARE_CHANCE_BY_SEGMENT = {1: 0.40, 2: 0.55, 3: 0.70}
    # 兼容旧引用：段 2 的分类权重与调整前一致。
    TYPE_WEIGHTS = TYPE_WEIGHTS_BY_SEGMENT[2]

    def __init__(self, run, map_state=None, layer="runtime", name="黑市",
                 segment=None):
        self.run = run
        self.map_state = map_state
        self.layer = str(layer or "runtime")
        self.name = str(name or "黑市")
        self.segment = resolve_shop_segment(segment, map_state)
        self.refresh_used = 0
        self.items = self._roll_stock()

    @property
    def refresh_left(self):
        return max(0, self.REFRESH_LIMIT - int(self.refresh_used))

    def type_weights(self):
        """当前段位的分类权重（card / plugin / rewind / jump）。"""
        return self.TYPE_WEIGHTS_BY_SEGMENT[self.segment]

    def rare_chance(self):
        """当前段位下，抽到卡牌时为稀有档的条件概率。"""
        return float(self.RARE_CHANCE_BY_SEGMENT[self.segment])

    def _special_available(self, kind):
        if self.map_state is None:
            return False
        if kind == "rewind":
            return int(self.map_state.rewind_left) < REWIND_LIMIT
        if kind == "jump":
            return int(self.map_state.jump_left) < JUMP_LIMIT
        return False

    def _weighted_card_pairs(self, used_keys):
        """候选卡牌权重：稀有档总概率对齐段位目标，组内保留持有权重。"""
        pool, base_weights = self.run.card_pool()
        pairs = [(key, float(weight))
                 for key, weight in zip(pool, base_weights)
                 if key not in used_keys]
        if not pairs:
            return []
        rare = [(key, weight) for key, weight in pairs
                if CARD_DEFS[key].get("rarity", 0) == 2]
        other = [(key, weight) for key, weight in pairs
                 if CARD_DEFS[key].get("rarity", 0) != 2]
        if rare and other:
            rare_total = sum(weight for _key, weight in rare)
            other_total = sum(weight for _key, weight in other)
            if rare_total > 0 and other_total > 0:
                chance = max(0.0, min(0.999999, self.rare_chance()))
                factor = (chance / (1.0 - chance)) * (other_total / rare_total)
                pairs = [
                    (key, weight * factor
                     if CARD_DEFS[key].get("rarity", 0) == 2 else weight)
                    for key, weight in pairs
                ]
        return pairs

    def _choose_card(self, used_keys):
        pairs = self._weighted_card_pairs(used_keys)
        if not pairs:
            return None
        keys = [p[0] for p in pairs]
        ws = [p[1] for p in pairs]
        key = self.run.rng.choices(keys, weights=ws, k=1)[0]
        return {
            "kind": "card",
            "key": key,
            "price": self.run._shop_price(
                2 + CARD_DEFS[key]["rarity"] * 2),
        }

    def _choose_plugin(self, used_plugins):
        # 复用现有 make_shop_plugin_items：排除已装、按层稀有度权重、无放回。
        for _ in range(4):
            offers = self.run.make_shop_plugin_items(count=2, layer=self.layer)
            fresh = [item for item in offers
                     if item.get("id") not in used_plugins]
            if fresh:
                return fresh[0]
            if not offers:
                break
        return None

    def _rewind_item(self):
        return {
            "kind": "rewind", "id": "rewind", "name": "回溯",
            "price": self.REWIND_PRICE, "layer": self.layer,
            "desc": "撤销刚完成的房间，退回上一间并恢复结算前的状态。"
                    "不返还该行动本身；每轮最多出现一次。",
        }

    def _jump_item(self):
        return {
            "kind": "jump", "id": "jump", "name": "跳跃",
            "price": self.JUMP_PRICE, "layer": self.layer,
            "desc": "事件房结算后，跳到同 rank 的另一条支线未探索节点。"
                    "当前事件奖励保留；每轮最多出现一次。",
        }

    def _roll_items(self, count):
        out = []
        used_cards, used_plugins = set(), set()
        used_special = set()
        while len(out) < int(count):
            available = []
            for kind, weight in self.type_weights():
                if kind == "rewind":
                    if kind in used_special or not self._special_available(kind):
                        continue
                elif kind == "jump":
                    if kind in used_special or not self._special_available(kind):
                        continue
                available.append((kind, weight))
            if not available:
                break
            kinds = [k for k, _w in available]
            weights = [w for _k, w in available]
            kind = self.run.rng.choices(kinds, weights=weights, k=1)[0]
            item = None
            if kind == "card":
                item = self._choose_card(used_cards)
            elif kind == "plugin":
                item = self._choose_plugin(used_plugins)
            elif kind == "rewind":
                item = self._rewind_item()
            elif kind == "jump":
                item = self._jump_item()
            if item is None:
                # 该分类当前无可用候选（例如插件全已装）：从备选里换一个，
                # 避免空槽；下一轮骰子继续按其余权重走。
                available = [(k, w) for k, w in available if k != kind]
                if not available:
                    break
                kinds = [k for k, _w in available]
                weights = [w for _k, w in available]
                kind = self.run.rng.choices(kinds, weights=weights, k=1)[0]
                if kind == "card":
                    item = self._choose_card(used_cards)
                elif kind == "plugin":
                    item = self._choose_plugin(used_plugins)
                elif kind == "rewind":
                    item = self._rewind_item()
                elif kind == "jump":
                    item = self._jump_item()
            if item is None:
                break
            out.append(item)
            if kind == "card":
                used_cards.add(item["key"])
            elif kind == "plugin":
                used_plugins.add(item["id"])
            else:
                used_special.add(kind)
        return out

    def _roll_stock(self, existing=None):
        if existing is None:
            slots = [None] * self.SLOT_COUNT
            indices = list(range(self.SLOT_COUNT))
        else:
            slots = list(existing)
            indices = [i for i, it in enumerate(slots) if it is not None]
        fresh = self._roll_items(len(indices))
        for i, item in zip(indices, fresh):
            slots[i] = item
        return slots

    def can_refresh(self):
        if self.refresh_left <= 0:
            return False, "本店刷新次数已用完（最多 4 次）"
        if self.run.shards < self.REFRESH_COST:
            return False, "碎片不足：刷新需要 1 碎片"
        if not any(item is not None for item in self.items):
            return False, "本店商品已售罄，没有可刷新的商品"
        return True, ""

    def refresh(self):
        ok, reason = self.can_refresh()
        if not ok:
            return False, reason
        self.run.shards -= self.REFRESH_COST
        self.refresh_used += 1
        self.items = self._roll_stock(existing=self.items)
        return True, "商店已刷新（剩余 %d 次）" % self.refresh_left

    def item_at(self, index):
        if isinstance(index, int) and 0 <= index < len(self.items):
            return self.items[index]
        return None

    def buy(self, index, replace_id=None):
        item = self.item_at(index)
        if item is None:
            return False, "该商品已售罄"
        kind = item.get("kind")
        if kind in ("rewind", "jump"):
            if self.map_state is None:
                return False, "该行动只能在正式远征地图购买"
            price = int(item.get("price", 0))
            if self.run.shards < price:
                return False, "碎片不足"
            if kind == "rewind":
                added = self.map_state.grant_rewind(1)
                limit, held = REWIND_LIMIT, self.map_state.rewind_left
                label = "回溯"
            else:
                added = self.map_state.grant_jump(1)
                limit, held = JUMP_LIMIT, self.map_state.jump_left
                label = "跳跃"
            if added <= 0:
                return False, "%s持有已达上限（%d/%d）" % (label, held, limit)
            self.run.shards -= price
            self.items[index] = None
            return True, "已购入%s ×1（持有 %d/%d）" % (label, held, limit)
        ok, msg = self.run.buy_shop_item(item, replace_id=replace_id)
        if ok:
            self.items[index] = None
        return ok, msg

    @staticmethod
    def needs_plugin_replacement(item, run):
        return (isinstance(item, dict) and item.get("kind") == "plugin"
                and len(run.plugins) >= int(run.plugin_capacity))

    def to_dict(self):
        """商店库存/刷新额度随 MapState 存档持久化。"""
        return {
            "name": self.name,
            "layer": self.layer,
            "segment": int(self.segment),
            "refresh_used": int(self.refresh_used),
            "items": copy.deepcopy(self.items),
        }

    @classmethod
    def from_dict(cls, data, run, map_state=None, segment=None):
        data = data if isinstance(data, dict) else {}
        obj = cls.__new__(cls)
        obj.run = run
        obj.map_state = map_state
        obj.layer = str(data.get("layer") or "runtime")
        obj.name = str(data.get("name") or "黑市")
        obj.segment = resolve_shop_segment(
            data.get("segment"), map_state, fallback=segment)
        try:
            obj.refresh_used = max(0, min(cls.REFRESH_LIMIT,
                                          int(data.get("refresh_used", 0))))
        except (TypeError, ValueError):
            obj.refresh_used = 0
        items = data.get("items")
        if isinstance(items, list) and len(items) == cls.SLOT_COUNT:
            obj.items = copy.deepcopy(items)
        else:
            obj.items = obj._roll_stock()
        return obj

# -*- coding: utf-8 -*-
"""正式远征商店库存与经济（初始 4 槽可扩容至 8 槽、系统调优并入随机池、熟客扩柜）。

分类权重（按段位 1/2/3）：
    段 1：card 42% / plugin 14% / tuning 22% / rewind 11% / jump 11%
    段 2：card 35% / plugin 22% / tuning 21% / rewind 11% / jump 11%
    段 3：card 28% / plugin 29% / tuning 21% / rewind 11% / jump 11%

货架扩容机制：
- 初始每家商店刷新 4 格（``SHOP_SLOTS_START = 4``），最高可扩至 8 格（``SHOP_SLOTS_MAX = 8``）；
- 商店累计交易每满 3 次自动解锁 +1 货架槽（熟客机制），当前商店立刻补刷出新槽商品；
- 也可直接打点店主扩充货架，或在林海事件中偶遇商店老板永久解锁货架槽。
"""
import copy

from memory_run.core.cards import CARD_DEFS
from memory_run.run.mapstate import MERGE_LIMIT, REVERT_LIMIT, REWIND_LIMIT, JUMP_LIMIT
from memory_run.run.runstate import (
    REF_MAX, SHOP_LOYALTY_STEP, SHOP_SLOTS_MAX, SHOP_SLOTS_START,
)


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
    """从地图进度推导段位，供整备商店与旧存档回退使用。"""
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


SHOPKEEPERS = {
    "runtime": (
        {
            "name": "哈希",
            "concept": "哈希表 · 键值典藏师",
            "greet": "O(1) 瞬取，绝不排队。多照顾几单，我就把后面暗格也给你打开。",
            "buy": "爽快！键值对落袋为安，随时回整备台塞进内存格里。",
            "poor": "碎片不太够呀——点右下角进整备把用不上的旧牌回收换点钱？",
            "expand": "老熟客待遇！新货架已经腾出来摆上新货了，慢慢挑。",
        },
        {
            "name": "巴菲",
            "concept": "缓冲区 · 帧率缓冲馆",
            "greet": "歇口气再走吧，货架上的卡牌、芯片和调优件都是刚清点好的。",
            "buy": "收好啦，需要整理网格或者修坏页，直接点「打开整备」就行。",
            "poor": "手头有点紧？先去整备界面拆两张多余的牌回回血。",
            "expand": "给你加开一格贵宾展柜！以后每家分店都会按新容量补货。",
        },
    ),
    "application": (
        {
            "name": "MiniMax",
            "concept": "原生 AI 娘 · 冷静交易官",
            "greet": "别误会，咱俩只是等价交换。高阶插件和稀缺锚点都在池子里。",
            "buy": "交易成立。货款两清，别忘了去整备把新东西装配上线。",
            "poor": "碎片差了点。我不赊账，想凑钱去整备台回收冗余卡牌。",
            "expand": "成交量达标，按协议给你开放更多陈列位——下次刷新同样生效。",
        },
        {
            "name": "哈希",
            "concept": "哈希表 · 星城分柜主理",
            "greet": "应用层的货可比浅层烈得多，偶尔还能摸到限购的 REF 免死锚点。",
            "buy": "漂亮，这笔买卖稳赚。要调卡组直接点整备，出来货架还在。",
            "poor": "差几枚碎片呢，去整备卖掉不顺手的牌或者打一间再回来也行。",
            "expand": "新柜门开了！货架扩容全林海通用，越往后越划算。",
        },
    ),
}


class ShopSession:
    SLOT_COUNT = SHOP_SLOTS_START
    MAX_SLOT_COUNT = SHOP_SLOTS_MAX
    LOYALTY_STEP = SHOP_LOYALTY_STEP
    EXPAND_SLOT_BASE_PRICE = 6
    EXPAND_SLOT_STEP_PRICE = 2
    REFRESH_LIMIT = 4
    REFRESH_COST = 1
    REWIND_PRICE = 2
    JUMP_PRICE = 3
    MEM_EXPAND_LIMIT = 4
    MEM_EXPAND_BASE_PRICE = 5
    MEM_EXPAND_STEP_PRICE = 2
    TUNING_SPECS = (
        {"key": "memory", "name": "页框扩容", "en": "ALLOC PAGE",
         "base_price": 5, "step_price": 2, "limit": 4, "weight": 22,
         "desc": "永久扩充一行或一列内存格（上限 7×7），提高容牌与工作上限。"},
        {"key": "max_hp", "name": "生命上限 · 升级", "en": "MAX HP LV+1",
         "base_price": 4, "step_price": 2, "limit": 14, "weight": 15, "stat_key": "max_hp",
         "desc": "生命上限等级 +1（上限 Lv.15，每级固定 +16 上限并回血）。"},
        {"key": "work_cap", "name": "算力上限 · 升级", "en": "WORK CAP LV+1",
         "base_price": 5, "step_price": 2, "limit": 14, "weight": 13, "stat_key": "work_cap",
         "desc": "算力上限等级 +1（上限 Lv.15，每级固定 WORK 上限 +2）。"},
        {"key": "work_regen", "name": "内存回复 · 升级", "en": "REGEN LV+1",
         "base_price": 5, "step_price": 2, "limit": 14, "weight": 15, "stat_key": "work_regen",
         "desc": "内存回复等级 +1（上限 Lv.15，每级固定恢复速度 +12%）。"},
        {"key": "write_power", "name": "算力攻击 · 升级", "en": "ATK LV+1",
         "base_price": 5, "step_price": 2, "limit": 14, "weight": 16, "stat_key": "atk",
         "desc": "算力攻击等级 +1（上限 Lv.15，每级固定 ATK +4，放大普攻与全技能）。"},
        {"key": "crit_rate", "name": "暴击率 · 升级", "en": "CRIT LV+1",
         "base_price": 5, "step_price": 2, "limit": 14, "weight": 14, "stat_key": "crit_rate",
         "desc": "暴击率等级 +1（上限 Lv.15，每级固定暴击率 +5%，超 100% 转暴伤）。"},
        {"key": "crit_dmg", "name": "暴击伤害 · 升级", "en": "CDMG LV+1",
         "base_price": 5, "step_price": 2, "limit": 14, "weight": 13, "stat_key": "crit_dmg",
         "desc": "暴击伤害等级 +1（上限 Lv.15，每级固定暴击伤害 +15%）。"},
        {"key": "card_uses", "name": "洗回次数 · 升级", "en": "CYCLE LV+1",
         "base_price": 7, "step_price": 3, "limit": 14, "weight": 14, "stat_key": "card_uses",
         "desc": "洗回次数等级 +1（上限 Lv.15，每级固定所有卡牌单场可用次数 +1）。"},
        {"key": "speed", "name": "移动速度 · 升级", "en": "SPEED LV+1",
         "base_price": 4, "step_price": 2, "limit": 14, "weight": 11, "stat_key": "speed",
         "desc": "移动速度等级 +1（上限 Lv.15，每级固定基础移速 +12）。"},
    )
    # 商店随机货架分类权重：系统调优/扩容已并入主商品池
    TYPE_WEIGHTS_BY_SEGMENT = {
        1: (("card", 42), ("plugin", 14), ("tuning", 22), ("rewind", 11), ("jump", 11)),
        2: (("card", 35), ("plugin", 22), ("tuning", 21), ("rewind", 11), ("jump", 11)),
        3: (("card", 28), ("plugin", 29), ("tuning", 21), ("rewind", 11), ("jump", 11)),
    }
    # 抽到卡牌后，这张卡属于稀有档（rarity == 2）的条件概率。
    RARE_CHANCE_BY_SEGMENT = {1: 0.40, 2: 0.55, 3: 0.70}
    TYPE_WEIGHTS = TYPE_WEIGHTS_BY_SEGMENT[2]

    def __init__(self, run, map_state=None, layer="runtime", name="黑市",
                 segment=None):
        self.run = run
        self.map_state = map_state
        self.layer = str(layer or "runtime")
        self.name = str(name or "黑市")
        self.segment = resolve_shop_segment(segment, map_state)
        self.refresh_used = 0
        self.free_refresh_used = 0
        self.npc = self._pick_npc()
        self.npc_line = self.npc["greet"]
        self.items = self._roll_stock()

    def _pick_npc(self):
        pool = SHOPKEEPERS.get(self.layer) or SHOPKEEPERS["runtime"]
        idx = sum(ord(ch) for ch in self.name) % len(pool)
        return dict(pool[idx])

    @property
    def slot_count(self):
        cur = int(getattr(self.run, "shop_slot_count", self.SLOT_COUNT) or self.SLOT_COUNT)
        return max(self.SLOT_COUNT, min(self.MAX_SLOT_COUNT, cur))

    @property
    def refresh_left(self):
        return max(0, self.REFRESH_LIMIT - int(self.refresh_used))

    def type_weights(self):
        """当前段位的分类权重（card / plugin / tuning / rewind / jump）。"""
        return self.TYPE_WEIGHTS_BY_SEGMENT[self.segment]

    def rare_chance(self):
        """当前段位下，抽到卡牌时为稀有档的条件概率（叠加探索稀有度插件）。"""
        base = float(self.RARE_CHANCE_BY_SEGMENT[self.segment])
        bonus = self.run.event_rarity_bonus() if hasattr(self.run, "event_rarity_bonus") else 0
        if bonus > 0:
            return min(0.95, base + min(0.30, bonus * 0.10))
        return base

    def sync_slots(self):
        """若本局商店货架容量已扩容（来自交易熟客或事件），立刻为新槽补货。"""
        target = self.slot_count
        if len(self.items) >= target:
            return 0
        need = target - len(self.items)
        used_cards = {it["key"] for it in self.items if isinstance(it, dict) and it.get("kind") == "card"}
        used_plugins = {it["id"] for it in self.items if isinstance(it, dict) and it.get("kind") == "plugin"}
        used_tuning = {it["key"] for it in self.items if isinstance(it, dict) and it.get("kind") == "tuning"}
        used_special = {it["kind"] for it in self.items if isinstance(it, dict) and it.get("kind") in ("rewind", "jump")}
        added_items = self._roll_items(
            need,
            used_cards=used_cards,
            used_plugins=used_plugins,
            used_tuning=used_tuning,
            used_special=used_special,
        )
        while len(added_items) < need:
            added_items.append(None)
        self.items.extend(added_items[:need])
        return need

    def loyalty_status(self):
        """返回熟客自动扩容进度 (purchases_in_cycle, step, can_expand_more)。"""
        purchases = max(0, int(getattr(self.run, "shop_purchases", 0) or 0))
        can_more = self.slot_count < self.MAX_SLOT_COUNT
        return (purchases % self.LOYALTY_STEP, self.LOYALTY_STEP, can_more)

    def expand_shelf_price(self):
        used = max(0, int(getattr(self.run, "shop_direct_expands", 0) or 0))
        return self.run._shop_price(self.EXPAND_SLOT_BASE_PRICE + self.EXPAND_SLOT_STEP_PRICE * used)

    def can_expand_shelf(self):
        if self.slot_count >= self.MAX_SLOT_COUNT:
            return False, "商店货架已达上限（%d/%d 格）" % (self.slot_count, self.MAX_SLOT_COUNT)
        price = self.expand_shelf_price()
        if int(self.run.shards) < price:
            return False, "碎片不足：扩充货架需要 %d 碎片" % price
        return True, ""

    def expand_shelf(self):
        """主动向店主付费扩容 1 格货架（全林海商店永久生效，当前店立即可刷出新货）。"""
        ok, reason = self.can_expand_shelf()
        if not ok:
            self.npc_line = self.npc["poor"]
            return False, reason
        price = self.expand_shelf_price()
        self.run.shards -= price
        self.run.shop_direct_expands = int(getattr(self.run, "shop_direct_expands", 0) or 0) + 1
        added = self.run.expand_shop_slots(1)
        if added > 0:
            self.sync_slots()
        self.npc_line = self.npc["expand"]
        return True, "货架已永久扩容至 %d/%d 格，新槽位已上架商品！" % (
            self.slot_count, self.MAX_SLOT_COUNT)

    def _special_available(self, kind):
        if self.map_state is None:
            return False
        if kind == "rewind":
            return int(self.map_state.revert_left) < REVERT_LIMIT
        if kind == "jump":
            return int(self.map_state.merge_left) < MERGE_LIMIT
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
        d = CARD_DEFS[key]
        base = 2 + int(d["rarity"]) * 2 + (1 if d.get("category") == "special" else 0)
        return {
            "kind": "card",
            "key": key,
            "price": self.run._shop_price(base),
        }

    def _choose_plugin(self, used_plugins):
        for _ in range(4):
            offers = self.run.make_shop_plugin_items(count=2, layer=self.layer)
            fresh = [item for item in offers
                     if item.get("id") not in used_plugins]
            if fresh:
                return fresh[0]
            if not offers:
                break
        return None

    def _choose_tuning(self, used_tuning):
        """从系统调优池（+ 极稀缺 REF 免死锚点）随机抽 1 件商品放入货架。"""
        candidates = []
        weights = []
        spec_w = {s["key"]: int(s.get("weight", 15)) for s in self.TUNING_SPECS}
        for ent in self.tuning_entries():
            if ent["maxed"] or ent["key"] in used_tuning:
                continue
            candidates.append(ent)
            weights.append(spec_w.get(ent["key"], 15))
        ref_ent = self.ref_anchor_entry()
        if (not ref_ent["maxed"]) and ("ref_anchor" not in used_tuning):
            candidates.append({
                "key": "ref_anchor",
                "name": ref_ent["name"],
                "en": ref_ent["en"],
                "price": int(ref_ent["price"]),
                "desc": "稀缺保底：战中生命归零时原地免死并回复 50% HP（整局限购 1 次）。",
                "preview": "持有 %d/%d" % (ref_ent["held"], ref_ent["limit"]),
            })
            # 极稀缺权重：段 2/3 略高于段 1
            weights.append(7 if self.segment == 1 else 11)
        if not candidates:
            return None
        picked = self.run.rng.choices(candidates, weights=weights, k=1)[0]
        return {
            "kind": "tuning",
            "key": picked["key"],
            "name": picked["name"],
            "en": picked.get("en", "TUNING"),
            "price": int(picked["price"]),
            "desc": picked.get("desc", ""),
            "preview": picked.get("preview", ""),
            "layer": self.layer,
        }

    def _rewind_item(self):
        return {
            "kind": "rewind", "id": "rewind", "name": "REVERT · 提交回退",
            "price": self.REWIND_PRICE, "layer": self.layer,
            "desc": "撤销刚刚结算的最后 1 个节点，退回上一位置并还原进房前的状态。",
        }

    def _jump_item(self):
        return {
            "kind": "jump", "id": "jump", "name": "MERGE · 分支合并",
            "price": self.JUMP_PRICE, "layer": self.layer,
            "desc": "向同区段支线拉出金色合并线，必得 1 条随机效应（35% 概率伴生冲突）。",
        }

    def _roll_items(self, count, used_cards=None, used_plugins=None,
                    used_tuning=None, used_special=None):
        out = []
        used_cards = set(used_cards or ())
        used_plugins = set(used_plugins or ())
        used_tuning = set(used_tuning or ())
        used_special = set(used_special or ())
        max_tuning = max(2, (self.slot_count + 1) // 2)
        while len(out) < int(count):
            available = []
            for kind, weight in self.type_weights():
                if kind in ("rewind", "jump"):
                    if kind in used_special or not self._special_available(kind):
                        continue
                elif kind == "tuning":
                    if len(used_tuning) >= max_tuning:
                        continue
                available.append((kind, weight))
            if not available:
                break
            kinds = [k for k, _w in available]
            weights = [w for _k, w in available]
            kind = self.run.rng.choices(kinds, weights=weights, k=1)[0]
            item = self._make_item_of_kind(kind, used_cards, used_plugins, used_tuning)
            if item is None:
                for alt_kind, _w in available:
                    if alt_kind == kind:
                        continue
                    item = self._make_item_of_kind(alt_kind, used_cards, used_plugins, used_tuning)
                    if item is not None:
                        kind = alt_kind
                        break
            if item is None:
                break
            out.append(item)
            if kind == "card":
                used_cards.add(item["key"])
            elif kind == "plugin":
                used_plugins.add(item["id"])
            elif kind == "tuning":
                used_tuning.add(item["key"])
            else:
                used_special.add(kind)
        return out

    def _make_item_of_kind(self, kind, used_cards, used_plugins, used_tuning):
        if kind == "card":
            return self._choose_card(used_cards)
        if kind == "plugin":
            return self._choose_plugin(used_plugins)
        if kind == "tuning":
            return self._choose_tuning(used_tuning)
        if kind == "rewind":
            return self._rewind_item()
        if kind == "jump":
            return self._jump_item()
        return None

    def _roll_stock(self, existing=None):
        target = self.slot_count
        if existing is None:
            slots = [None] * target
            indices = list(range(target))
        else:
            slots = list(existing)
            if len(slots) < target:
                slots.extend([None] * (target - len(slots)))
            indices = [i for i, it in enumerate(slots) if it is not None]
        fresh = self._roll_items(len(indices))
        for i, item in zip(indices, fresh):
            slots[i] = item
        return slots

    def refresh_cost(self):
        free_cap = self.run.shop_free_refreshes() if hasattr(self.run, "shop_free_refreshes") else 0
        if int(getattr(self, "free_refresh_used", 0)) < free_cap:
            return 0
        return self.REFRESH_COST

    def can_refresh(self):
        if self.refresh_left <= 0:
            return False, "本店刷新次数已用完（最多 4 次）"
        cost = self.refresh_cost()
        if self.run.shards < cost:
            return False, "碎片不足：刷新需要 %d 碎片" % cost
        return True, ""

    def refresh(self):
        ok, reason = self.can_refresh()
        if not ok:
            self.npc_line = self.npc["poor"] if "碎片不足" in reason else reason
            return False, reason
        cost = self.refresh_cost()
        if cost <= 0:
            self.free_refresh_used = int(getattr(self, "free_refresh_used", 0)) + 1
        else:
            self.run.shards -= cost
        self.refresh_used += 1
        # 刷新全部货架槽位（含已售罄槽位一律补满新货）
        self.items = self._roll_stock(existing=None)
        self.npc_line = "黑市特权免费换货！新一批好货全摆上来了！" if cost <= 0 else "刚从后台又拎出一批新货，全部货架都补满了！"
        return True, ("免费刷新全部货架（剩余 %d 次）" if cost <= 0 else "商店已刷新全部货架（剩余 %d 次）") % self.refresh_left

    def prepare_tutorial_stock(self, phase="initial"):
        """教学商店固定货架：初版必带 1 张卡牌 + 1 枚插件；刷新后必带 1 项属性增益。"""
        count = max(4, int(self.slot_count))
        used_cards, used_plugins, used_tuning, used_special = set(), set(), set(), set()
        out = []
        if phase == "initial":
            want = ("card", "plugin")
        else:
            want = ("tuning",)
        for kind in want:
            it = self._make_item_of_kind(kind, used_cards, used_plugins, used_tuning)
            if it is not None:
                out.append(it)
                if kind == "card":
                    used_cards.add(it["key"])
                elif kind == "plugin":
                    used_plugins.add(it["id"])
                elif kind == "tuning":
                    used_tuning.add(it["key"])
        need = max(0, count - len(out))
        if need > 0:
            extra = self._roll_items(
                need,
                used_cards=used_cards,
                used_plugins=used_plugins,
                used_tuning=used_tuning,
                used_special=used_special,
            )
            out.extend(extra)
        while len(out) < count:
            out.append(None)
        self.items = out[:count]
        return self.items

    def item_at(self, index):
        if isinstance(index, int) and 0 <= index < len(self.items):
            return self.items[index]
        return None

    def _on_purchase_loyalty(self):
        """累计商店交易，每满 3 笔自动永久扩充 1 格货架并在本店立即可见。"""
        self.run.shop_purchases = int(getattr(self.run, "shop_purchases", 0) or 0) + 1
        if (self.run.shop_purchases % self.LOYALTY_STEP == 0
                and self.slot_count < self.MAX_SLOT_COUNT):
            added = self.run.expand_shop_slots(1)
            if added > 0:
                self.sync_slots()
                self.npc_line = self.npc["expand"]
                return " · 熟客晋升！商店货架永久 +1 格（%d/%d）" % (
                    self.slot_count, self.MAX_SLOT_COUNT)
        self.npc_line = self.npc["buy"]
        return ""

    def buy(self, index, replace_id=None):
        item = self.item_at(index)
        if item is None:
            return False, "该商品已售罄"
        kind = item.get("kind")
        if kind == "tuning":
            ok, msg = self.buy_tuning(item.get("key"))
            if ok:
                self.items[index] = None
                self.reprice_stock()
                msg += self._on_purchase_loyalty()
            else:
                if "碎片不足" in msg:
                    self.npc_line = self.npc["poor"]
            return ok, msg
        if kind in ("rewind", "jump"):
            if self.map_state is None:
                return False, "该行动只能在林海远征地图购买"
            price = int(item.get("price", 0))
            if self.run.shards < price:
                self.npc_line = self.npc["poor"]
                return False, "碎片不足"
            if kind == "rewind":
                added = self.map_state.grant_revert(1)
                limit, held = REVERT_LIMIT, self.map_state.revert_left
                label = "REVERT 回退"
            else:
                added = self.map_state.grant_merge(1)
                limit, held = MERGE_LIMIT, self.map_state.merge_left
                label = "MERGE 合并"
            if added <= 0:
                return False, "%s持有已达上限（%d/%d）" % (label, held, limit)
            self.run.shards -= price
            self.items[index] = None
            bonus = self._on_purchase_loyalty()
            return True, "已购入 %s ×1（持有 %d/%d）%s" % (label, held, limit, bonus)
        if kind == "card" and not self.run.deck.can_accept_card(item.get("key")):
            self.npc_line = "你的内存与仓库都装满了，先去整备室清理一下再来挑货吧。"
            return False, "网格与仓库均已满（%d/%d），请先去整备界面回收或合成卡牌" % (
                len(self.run.deck.vault), self.run.deck.vault_limit())
        ok, msg = self.run.buy_shop_item(item, replace_id=replace_id)
        if ok:
            self.items[index] = None
            if kind == "plugin":
                self.reprice_stock()
            try:
                from memory_run.run import plugin_runtime as pr
                pr.dispatch_hook(self.run, "SHOP_PURCHASED", {
                    "kind": kind, "price": int(item.get("price", 0)),
                    "layer": self.layer,
                })
            except Exception:
                pass
            msg += self._on_purchase_loyalty()
        elif "碎片不足" in msg:
            self.npc_line = self.npc["poor"]
        return ok, msg

    def reprice_stock(self):
        """购买折扣插件或调优项后，实时刷新货架上剩余商品的价格与预览。"""
        from memory_run.content import plugin_pool
        tuning_map = {e["key"]: e for e in self.tuning_entries()}
        ref_ent = self.ref_anchor_entry()
        for idx, item in enumerate(self.items):
            if not isinstance(item, dict):
                continue
            kind = item.get("kind")
            if kind == "card":
                d = CARD_DEFS.get(item.get("key"))
                if d:
                    base = 2 + int(d["rarity"]) * 2 + (1 if d.get("category") == "special" else 0)
                    item["price"] = self.run._shop_price(base)
            elif kind == "plugin":
                pdef = plugin_pool.get_plugin(item.get("id"))
                if pdef:
                    base = plugin_pool.plugin_price_base(pdef)
                    item["price"] = self.run._shop_price(base)
            elif kind == "tuning":
                tkey = item.get("key")
                if tkey == "ref_anchor":
                    item["price"] = int(ref_ent["price"])
                    item["preview"] = "持有 %d/%d" % (ref_ent["held"], ref_ent["limit"])
                elif tkey in tuning_map:
                    ent = tuning_map[tkey]
                    item["price"] = int(ent["price"])
                    item["preview"] = ent["preview"]

    def repair_price(self):
        return self.run._shop_price(2)

    def repair_dead(self):
        """兼容接口：付费修复 1 个坏死格（现已由整备界面直接承担）。"""
        if not self.run.deck.grid.dead:
            return False, "当前没有坏死格需要修复"
        price = self.repair_price()
        if self.run.shards < price:
            return False, "碎片不足：修复 1 个坏死格需要 %d 碎片" % price
        done = self.run.repair_dead(1, cost_per=price)
        if done <= 0:
            return False, "修复失败"
        return True, "已修复 1 个坏死格（剩余坏死格 %d）" % len(self.run.deck.grid.dead)

    def mem_expand_used(self):
        ups = getattr(self.run, "stat_upgrades", None)
        if isinstance(ups, dict) and "memory" in ups:
            return max(0, int(ups.get("memory", 0) or 0))
        return max(0, int(getattr(self.run, "shop_mem_expands", 0) or 0))

    def mem_expand_price(self):
        used = self.mem_expand_used()
        base = self.MEM_EXPAND_BASE_PRICE + self.MEM_EXPAND_STEP_PRICE * used
        return self.run._shop_price(base)

    def can_expand_memory(self):
        used = self.mem_expand_used()
        if used >= self.MEM_EXPAND_LIMIT:
            return False, "本局商店内存扩容额度已用完（%d/%d）" % (used, self.MEM_EXPAND_LIMIT)
        nw, nh, added = self.run.next_memory_step()
        if added <= 0:
            return False, "内存网格已达上限 7×7"
        price = self.mem_expand_price()
        if self.run.shards < price:
            return False, "碎片不足：页框扩容至 %d×%d 需要 %d 碎片" % (nw, nh, price)
        return True, ""

    def expand_memory(self):
        return self.buy_tuning("memory")

    def _tuning_counts(self):
        ups = getattr(self.run, "stat_upgrades", None)
        if not isinstance(ups, dict):
            ups = {}
            self.run.stat_upgrades = ups
        if "memory" not in ups and int(getattr(self.run, "shop_mem_expands", 0) or 0) > 0:
            ups["memory"] = int(self.run.shop_mem_expands)
        return ups

    def tuning_entries(self):
        """返回 6 项基础数值强化的实时状态列表（现随机出现在商店货架池中）。"""
        ups = self._tuning_counts()
        r = self.run
        out = []
        for spec in self.TUNING_SPECS:
            key = spec["key"]
            used = max(0, int(ups.get(key, 0) or 0))
            limit = int(spec["limit"])
            price = r._shop_price(spec["base_price"] + spec["step_price"] * used)
            maxed = used >= limit
            preview = ""
            if key == "memory":
                gw, gh = int(r.deck.grid.w), int(r.deck.grid.h)
                nw, nh, added = r.next_memory_step()
                if added <= 0:
                    maxed = True
                    preview = "%d×%d（已满）" % (gw, gh)
                else:
                    preview = "%d×%d → %d×%d" % (gw, gh, nw, nh)
            else:
                from memory_run.run.runstate import STAT_LEVEL_MAX, STAT_LEVEL_DEFS
                skey = spec.get("stat_key", key)
                cur_lv = r.stat_level(skey) if hasattr(r, "stat_level") else 1
                if cur_lv >= STAT_LEVEL_MAX:
                    maxed = True
                    preview = "Lv.%d/%d（已满级）" % (cur_lv, STAT_LEVEL_MAX)
                else:
                    per = STAT_LEVEL_DEFS.get(skey, {}).get("per_level", "")
                    preview = "Lv.%d → Lv.%d（%s）" % (cur_lv, cur_lv + 1, per)
            can = (not maxed) and (r.shards >= price)
            out.append({
                "key": key, "name": spec["name"], "en": spec["en"],
                "desc": spec["desc"], "used": used, "limit": limit,
                "price": price, "maxed": maxed, "can": can, "preview": preview,
            })
        return out

    def ref_anchor_entry(self):
        """稀缺免死道具：整局限购 1 次的 REF 锚点（上限 REF_MAX）。"""
        r = self.run
        bought = bool(getattr(r, "ref_shop_bought", False))
        held = int(getattr(r, "refs", 0) or 0)
        price = r._shop_price(10)
        full = held >= REF_MAX
        maxed = bought or full
        can = (not maxed) and (int(r.shards) >= price)
        if bought:
            status = "本局已购（限购 1 次）"
        elif full:
            status = "持有已满（%d/%d）" % (held, REF_MAX)
        else:
            status = "持有 %d/%d · 战中原地免死" % (held, REF_MAX)
        return {
            "key": "ref_anchor",
            "name": "REF 免死锚点",
            "en": "REF ANCHOR",
            "price": price,
            "held": held,
            "limit": REF_MAX,
            "bought": bought,
            "maxed": maxed,
            "can": can,
            "status": status,
        }

    def buy_tuning(self, key):
        """购买一项系统调优强化（或稀缺 REF 免死锚点）。"""
        if key == "ref_anchor":
            ent = self.ref_anchor_entry()
            if ent["bought"]:
                return False, "本局商店 REF 免死锚点已购完（限购 1 次）"
            if ent["held"] >= REF_MAX:
                return False, "REF 免死锚点已达持有上限（%d/%d）" % (ent["held"], REF_MAX)
            price = int(ent["price"])
            if self.run.shards < price:
                return False, "碎片不足：购买 REF 免死锚点需要 %d 碎片" % price
            self.run.shards -= price
            self.run.refs = min(REF_MAX, int(getattr(self.run, "refs", 0) or 0) + 1)
            self.run.ref_shop_bought = True
            return True, "已购入 REF 免死锚点 ×1（当前持有 %d/%d）" % (int(self.run.refs), REF_MAX)
        entry = next((e for e in self.tuning_entries() if e["key"] == key), None)
        if entry is None:
            return False, "未知的强化项目"
        if entry["maxed"]:
            return False, "「%s」已达强化上限" % entry["name"]
        price = int(entry["price"])
        if self.run.shards < price:
            return False, "碎片不足：「%s」需要 %d 碎片" % (entry["name"], price)
        r = self.run
        msg = ""
        if key == "memory":
            (ow, oh), (nw, nh), added = r.expand_memory_step()
            if added <= 0:
                return False, "内存网格已达上限 7×7"
            msg = "内存已扩容：%d×%d → %d×%d（+%d 格）" % (ow, oh, nw, nh, added)
        else:
            spec = next((s for s in self.TUNING_SPECS if s["key"] == key), None)
            skey = (spec or {}).get("stat_key", key)
            _old, _new, gained, msg = r.upgrade_stat_level(skey, 1, heal_hp=True)
            if gained <= 0:
                return False, msg
        r.shards -= price
        ups = self._tuning_counts()
        ups[key] = int(ups.get(key, 0) or 0) + 1
        if key == "memory":
            r.shop_mem_expands = ups["memory"]
        try:
            from memory_run.run import plugin_runtime as pr
            pr.dispatch_hook(r, "SHOP_PURCHASED", {
                "kind": "tuning_" + key, "price": price,
                "layer": self.layer,
            })
        except Exception:
            pass
        return True, msg

    def sell_card(self, card):
        """兼容接口：出售已有卡牌换取碎片（现主要通过整备界面拖拽出售）。"""
        if card is None or card not in self.run.deck.cards:
            return False, "该卡牌已不在牌组中"
        if len(self.run.deck.cards) <= 1:
            return False, "至少保留 1 张卡牌，无法继续出售"
        name = card.name
        got = self.run.sell_card(card)
        if got <= 0:
            return False, "出售失败"
        return True, "已回收「%s」，获得 %d 碎片" % (name, got)

    @staticmethod
    def needs_plugin_replacement(item, run):
        if getattr(run, "plugins_to_vault_first", False):
            return False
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
        obj.npc = obj._pick_npc()
        obj.npc_line = obj.npc["greet"]
        items = data.get("items")
        if isinstance(items, list) and cls.SLOT_COUNT <= len(items) <= cls.MAX_SLOT_COUNT:
            obj.items = copy.deepcopy(items)
            obj.sync_slots()
        else:
            obj.items = obj._roll_stock()
        return obj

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
from memory_run.run.mapstate import MERGE_LIMIT, REVERT_LIMIT, REWIND_LIMIT, JUMP_LIMIT
from memory_run.run.runstate import REF_MAX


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
    MEM_EXPAND_LIMIT = 4
    MEM_EXPAND_BASE_PRICE = 5
    MEM_EXPAND_STEP_PRICE = 2
    TUNING_SPECS = (
        {"key": "memory", "name": "页框扩容", "en": "ALLOC PAGE",
         "base_price": 5, "step_price": 2, "limit": 4,
         "desc": "永久扩充一行或一列内存格（上限 7×7），提高容牌与工作上限。"},
        {"key": "max_hp", "name": "进程生命扩容", "en": "HEAP GUARD",
         "base_price": 4, "step_price": 2, "limit": 5,
         "desc": "生命上限永久 +12，并立即回复 12 点生命。"},
        {"key": "work_cap", "name": "算力上限扩容", "en": "WORK CAP",
         "base_price": 5, "step_price": 2, "limit": 5,
         "desc": "战斗工作内存上限永久 +2，连续出牌更充裕。"},
        {"key": "work_regen", "name": "总线恢复提速", "en": "BUS CLOCK",
         "base_price": 5, "step_price": 2, "limit": 5,
         "desc": "工作内存恢复速度永久 +18%（下限 2.0 秒/点）。"},
        {"key": "write_power", "name": "写入总线超频", "en": "WRITE BUS",
         "base_price": 5, "step_price": 2, "limit": 5,
         "desc": "右键 WRITE 基础伤害永久 +2，补伤与破盾更高效。"},
        {"key": "speed", "name": "线程调度提速", "en": "SCHED SPEED",
         "base_price": 4, "step_price": 2, "limit": 4,
         "desc": "基础移动速度永久 +12，走位躲弹更顺手。"},
    )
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
        d = CARD_DEFS[key]
        base = 2 + int(d["rarity"]) * 2 + (1 if d.get("category") == "special" else 0)
        return {
            "kind": "card",
            "key": key,
            "price": self.run._shop_price(base),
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
            "kind": "rewind", "id": "rewind", "name": "REVERT · 提交回退",
            "price": self.REWIND_PRICE, "layer": self.layer,
            "desc": "撤销刚刚结算的最后 1 个节点，退回上一位置并还原进房前的状态。"
                    "次数不随快照返还，守卫不可撤销；每轮最多出现一次。",
        }

    def _jump_item(self):
        return {
            "kind": "jump", "id": "jump", "name": "MERGE · 分支合并",
            "price": self.JUMP_PRICE, "layer": self.layer,
            "desc": "从任意已结算节点向同区段同列/下一列支线拉出金色合并线，"
                    "随机掷出 1 条合并效应（35% 概率伴生轻度合并冲突）；每轮最多一次。",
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
            return True, "已购入 %s ×1（持有 %d/%d）" % (label, held, limit)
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
        return ok, msg

    def reprice_stock(self):
        """购买折扣插件（如商店会员）后，立即重算货架上剩余商品的价格。"""
        from memory_run.content import plugin_pool
        for item in self.items:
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

    def repair_price(self):
        return self.run._shop_price(2)

    def repair_dead(self):
        """商店内存维修服务：付费修复 1 个坏死格。"""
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
        """商店常驻页框扩容服务：永久扩充一行或一列内存网格。"""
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
        """返回商店「系统调优」6 项基础数值强化的实时状态列表。"""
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
                    preview = "当前 %d×%d（已达上限）" % (gw, gh)
                else:
                    preview = "%d×%d → %d×%d（+%d 格）" % (gw, gh, nw, nh, added)
            elif key == "max_hp":
                preview = "HP上限 %d → %d（并回血 +12）" % (int(r.max_hp), int(r.max_hp) + 12)
            elif key == "work_cap":
                cur_b = int(getattr(r, "max_work_bonus", 0) or 0)
                preview = "WORK 加成 +%d → +%d" % (cur_b, cur_b + 2)
            elif key == "work_regen":
                cur_reg = float(r.work_regen)
                nxt_reg = max(2.0, cur_reg / 1.18)
                if cur_reg <= 2.001:
                    maxed = True
                    preview = "%.2f 秒/点（已达最快下限）" % cur_reg
                else:
                    preview = "%.2f → %.2f 秒/点" % (cur_reg, nxt_reg)
            elif key == "write_power":
                cur_wp = 11.0 + float(getattr(r, "write_power_bonus", 0.0) or 0.0)
                preview = "WRITE 伤害 %.0f → %.0f" % (cur_wp, cur_wp + 2.0)
            elif key == "speed":
                preview = "移速 %.0f → %.0f" % (float(r.speed), float(r.speed) + 12.0)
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
            status = "持有 %d/%d · 战中原地免死并恢复 50%% HP" % (held, REF_MAX)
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
        """购买一项系统调优基础属性强化（或整局限购的 REF 免死锚点）。"""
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
        elif key == "max_hp":
            r.max_hp = int(r.max_hp) + 12
            r.hp = min(float(r.max_hp), float(r.hp) + 12.0)
            msg = "生命上限 +12（当前 %.0f/%d）" % (r.hp, int(r.max_hp))
        elif key == "work_cap":
            r.max_work_bonus = max(0, int(getattr(r, "max_work_bonus", 0) or 0) + 2)
            msg = "WORK 上限永久 +2（当前加成 +%d）" % int(r.max_work_bonus)
        elif key == "work_regen":
            r.work_regen = max(2.0, float(r.work_regen) / 1.18)
            msg = "WORK 恢复提速 +18%%（当前 %.2f 秒/点）" % float(r.work_regen)
        elif key == "write_power":
            r.write_power_bonus = float(getattr(r, "write_power_bonus", 0.0) or 0.0) + 2.0
            msg = "WRITE 基础伤害 +2（当前加成 +%.0f）" % float(r.write_power_bonus)
        elif key == "speed":
            r.speed = float(r.speed) + 12.0
            msg = "基础移速 +12（当前 %.0f）" % float(r.speed)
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
        """商店卡牌回收服务：卖掉已有卡牌换取碎片，至少保留 1 张牌。"""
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

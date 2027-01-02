# -*- coding: utf-8 -*-
"""一局自定义关卡的状态：牌组、生命、碎片与经济接口。"""
import math
import random

from memory_run.core.cards import Deck, CARD_DEFS, memory_grid_size
from memory_run.core.final_contract import FinalDebt
from memory_run.content import (
    ROOMS, CARD_POOL_ZONE, ZONE_NAMES,
    GIRLS, GIRL_BY_ID, GIRL_BASE_STATS, DEFAULT_GIRL_ID,
)
from memory_run.const import clamp

MAX_HP = 80
REF_START = 1
REF_MAX = 2
SHOP_SLOTS_START = 4
SHOP_SLOTS_MAX = 8
SHOP_LOYALTY_STEP = 3
EXPANSIONS = [(5, 4), (5, 5), (6, 5), (6, 6), (7, 6), (7, 7)]
DEFAULT_DECK = ("CUT", "STRIKE", "SHIELD")

# 统一基础属性等级体系（全部词条上限 Lv.15，每升 1 级提升固定数值，提升升级实感）
STAT_LEVEL_MAX = 15
STAT_LEVEL_DEFS = {
    "atk": {
        "cn": "算力攻击", "en": "ATK", "step": 4.0,
        "per_level": "ATK +4",
    },
    "crit_rate": {
        "cn": "暴击率", "en": "CRIT", "step": 0.05,
        "per_level": "暴击率 +5%",
    },
    "crit_dmg": {
        "cn": "暴击伤害", "en": "CDMG", "step": 0.15,
        "per_level": "暴击伤害 +15%",
    },
    "max_hp": {
        "cn": "生命上限", "en": "MAX HP", "step": 16,
        "per_level": "生命上限 +16",
    },
    "work_cap": {
        "cn": "算力上限", "en": "WORK CAP", "step": 2,
        "per_level": "算力上限 +2",
    },
    "work_regen": {
        "cn": "内存回复", "en": "REGEN", "step": 0.12,
        "per_level": "恢复速度 +12%",
    },
    "speed": {
        "cn": "移动速度", "en": "SPEED", "step": 12.0,
        "per_level": "移速 +12",
    },
    "card_uses": {
        "cn": "洗回次数", "en": "CYCLE", "step": 1,
        "per_level": "单场洗回 +1 次",
    },
}


class RunState:
    def __init__(self, tutorial=False, seed=None, girl_id=DEFAULT_GIRL_ID,
                 level=None, deck_keys=None):
        self.tutorial = False
        self.seed = seed if seed is not None else random.randrange(1, 10 ** 8)
        self.rng = random.Random(self.seed)
        self.girl = GIRL_BY_ID.get(girl_id, GIRLS[0])
        self.girl_id = self.girl["id"]
        self.level = level if level is not None else (ROOMS[0] if ROOMS else None)
        self.deck = Deck()
        keys = DEFAULT_DECK if deck_keys is None else deck_keys
        self.deck.start(keys)
        # memory_capacity 的缩放基线；插件缩格是派生状态，不覆盖这个基础尺寸。
        self.plugin_base_grid = (self.deck.grid.w, self.deck.grid.h)
        # 角色独立初始战斗面板（ATK / 暴击率 / 暴击伤害）+ 共享基础 HP / 移速 / 工作回充。
        gstats = dict(GIRL_BASE_STATS)
        if isinstance(self.girl.get("stats"), dict):
            gstats.update(self.girl["stats"])
        self.max_hp = int(gstats["hp"])
        self.hp = self.max_hp
        self.speed = float(gstats["speed"])
        self.work_regen = float(gstats["regen"])
        self.base_atk = float(gstats.get("atk", GIRL_BASE_STATS["atk"]))
        self.atk_bonus = 0.0             # 战后成长 / 商店调优 / 事件带来的永久攻击力加成
        self.base_crit_rate = float(gstats.get("crit_rate", GIRL_BASE_STATS["crit_rate"]))
        self.crit_rate_bonus = 0.0       # 永久暴击率加成（0.05 = +5%）
        self.base_crit_dmg = float(gstats.get("crit_dmg", GIRL_BASE_STATS["crit_dmg"]))
        self.crit_dmg_bonus = 0.0        # 永久暴击伤害加成（0.15 = +15%）
        self.card_uses_bonus = 0         # 永久卡牌洗回次数加成（+1 表示每张卡单场可多用 1 轮）
        self.stat_levels = {k: 1 for k in STAT_LEVEL_DEFS}  # 统一基础属性等级（Lv.1 ~ Lv.15）
        # 第一层奖励带来的永久成长（全部随存档/快照保存）。
        self.max_work_bonus = 0          # 「算力扩容」：work 上限加成
        self.write_power_bonus = 0.0     # 「指令强化」：WRITE 基础伤害加成
        self.write_damage_pct = 0.0      # 「写入增幅」：WRITE 伤害百分比加成
        self.backpack_capacity = 0       # 「背包扩容」：背包格数
        self.hand_limit_bonus = 0        # 「线程派生」等永久手牌上限加成（基础 3，总计最多 5）
        self.shop_mem_expands = 0        # 商店页框扩容已购买次数（兼容字段）
        self.stat_upgrades = {}          # 商店系统调优已购买次数 {key: count}
        self.shop_slot_count = SHOP_SLOTS_START  # 商店货架格数（初始 4，最高 8）
        self.shop_purchases = 0          # 商店累计交易次数（每 3 次自动扩 1 槽）
        self.shop_direct_expands = 0     # 在商店直接打点店主扩容的次数
        self.refs = REF_START
        self.ref_shop_bought = False     # 商店稀缺 REF 锚点整局限购标记
        self.pending_merge_buffs = []    # MERGE 触发的待生效战斗增益/冲突列表
        self.shards = 0
        self.score = 0
        self.step = 0
        self.modules = []
        self.rules = []
        # 插件系统（#260）：有序插件架、可变名额、持久计数与套装完成标记。
        # 战斗内临时状态放在 run.plugin_session，不进存档。
        self.plugins = []
        self.plugin_vault = []
        self.pending_loss_notices = []
        self.pending_gain_notices = []
        self.new_card_uids = set()
        self.new_plugin_ids = set()
        self.needs_prep_redirect = False
        self.plugin_capacity = 3
        self.plugin_state = {
            "uses": {}, "latches": {}, "layer_marks": {}, "completed_sets": [],
        }
        self.plugin_battle_active = False
        self.plugin_session = None
        self.plugin_layer_token = "default"
        self.bosses_cleared = 0
        self.rooms_cleared = 0
        self.perfects = 0
        self.grid_bonus = 0
        self.rd_choice = 0             # 0 高保真 / 1 平衡 / 2 低码率
        self.deck.rd_cap = (100, 75, 50)[self.rd_choice]
        self.stats = {
            "gc": 0, "cuts": 0, "links": 0, "dmg": 0, "kills": 0,
            "cards": 0, "perfects": 0, "time": 0.0, "rooms": 0,
            "necro": 0, "score": 0,
        }
        self.last_room = None
        self.final_debt = FinalDebt()
        self.log = []
        self.ended = False
        self.victory = False
        self.tutorial_done = False
        self._init_level_plugin_config()

    def _init_level_plugin_config(self):
        """应用自定义关卡的本关插件配置（#258）。

        ``plugin_config`` 是可选对象：``capacity`` 起始名额、``initial`` 初始
        已装插件（有序）。``pool`` / ``choices`` 由商店/选关 UI 读取，这里不
        提前安装。正式流程不经过该入口获得插件。
        """
        cfg = self.level.get("plugin_config") if isinstance(self.level, dict) else None
        if not isinstance(cfg, dict):
            return
        capacity = cfg.get("capacity")
        if (isinstance(capacity, int) and not isinstance(capacity, bool)
                and 1 <= capacity <= 6):
            self.plugin_capacity = capacity
        initial = cfg.get("initial")
        if not isinstance(initial, list):
            return
        from memory_run.run import plugin_runtime as pr
        for plugin_id in initial:
            result = pr.install_plugin(self, plugin_id)
            if not result.get("ok"):
                raise ValueError("关卡初始插件配置无效: %s (%s)"
                                 % (plugin_id, result.get("reason")))

    # ------------------------------------------------------------ 查询
    @property
    def room(self):
        return self.level

    @property
    def zone(self):
        r = self.room
        return r.get("zone", 3) if r else 3

    @property
    def zone_name(self):
        return ZONE_NAMES.get(self.zone, ("未知", "UNKNOWN"))[0]

    def has(self, _mid):
        return False

    def has_rule(self, _rid):
        return False

    def add_module(self, _mid):
        return False

    def add_rule(self, _rid):
        return False

    # ------------------------------------------------------------ 房间生命周期
    def begin_room(self):
        self.deck.rd_cap = (100, 75, 50)[self.rd_choice]
        self.room_dead_snapshot = set(self.deck.grid.dead)
        self.last_room = {
            "damage": 0.0, "min_quality": 100.0, "new_dead": 0,
            "start_dead": len(self.deck.grid.dead), "cleared": False,
            "perfect": False, "reward": None, "time": 0.0,
        }

    def note_damage(self):
        if self.last_room:
            self.last_room["damage"] += 1

    def note_quality(self, q):
        if self.last_room:
            self.last_room["min_quality"] = min(self.last_room["min_quality"], q)

    def restore_room_snapshot(self):
        """REF 回滚：把本房新增的坏死格退回进房时的状态。"""
        snap = getattr(self, "room_dead_snapshot", None)
        if snap is not None:
            self.deck.grid.dead = set(snap)
        self.deck.rd_cap = (100, 75, 50)[self.rd_choice]

    def complete_room(self, cleared, quality, damage, new_dead, time_used,
                      hp_spent=None):
        """返回结算字典；调用方据此决定奖励界面。"""
        r = self.last_room or {}
        self.rooms_cleared += int(cleared)
        self.stats["rooms"] += int(cleared)
        self.stats["time"] += time_used
        self.room_clear_score = 0
        if not cleared:
            return {"cleared": False, "perfect": False, "score": 0, "shards": 0}
        base = 120 + int(time_used) * 2
        if self.room.get("boss"):
            base += 400
        self.score += base
        self.stats["score"] = self.score
        # 战斗结算界面 / BattleRewards 统一发碎片；这里只保留旧 score 统计。
        got_shards = 0
        if hp_spent is None:
            perfect = (damage <= 0 and quality >= 75.0 and new_dead <= 0)
        else:
            # 新规则：完美通关只由本场 HP 是否实际减少决定。
            perfect = float(hp_spent) <= 1e-6
        if perfect:
            self.perfects += 1
            self.stats["perfects"] += 1
            self.score += 150
        r.update({"cleared": True, "perfect": perfect, "score": base,
                  "quality": quality, "damage": damage,
                  "new_dead": new_dead, "time": time_used,
                  "hp_spent": None if hp_spent is None else float(hp_spent),
                  "shards": got_shards})
        self.last_room = r
        return r

    def advance(self):
        """自定义关卡只有一关；不再生成下一关。"""
        self.level = None
        return False

    def _expand_after_boss(self):
        idx = min(len(EXPANSIONS) - 1, self.bosses_cleared)
        base_w, base_h = EXPANSIONS[idx]
        old_w, old_h = getattr(
            self, "plugin_base_grid",
            (self.deck.grid.w, self.deck.grid.h))
        w = max(old_w, min(7, base_w + self.grid_bonus))
        h = max(old_h, min(7, base_h + self.grid_bonus))
        self.plugin_base_grid = (w, h)
        # Boss 扩格后仍按 memory_capacity 的同一映射重算。
        try:
            from memory_run.run import plugin_runtime as pr
            session = (self.plugin_session
                       if getattr(self, "plugin_battle_active", False)
                       else None)
            factor = pr.stat_total(
                self, "memory_capacity", 1.0,
                catalog=(session.catalog if session is not None else None),
                session=session,
                context={})
        except Exception:
            factor = 1.0
        target = max(6, min(w * h, int(w * h * max(0.0, float(factor)))))
        self._expand_to(*memory_grid_size(w, h, target))

    def _expand(self, dw, dh):
        g = self.deck.grid
        self._expand_to(min(7, g.w + dw), min(7, g.h + dh))
        for card in list(self.deck.vault):
            if self.deck.grid.auto_place(card):
                self.deck.vault.remove(card)

    def _expand_to(self, w, h):
        g = self.deck.grid
        old = set(self.deck.grid.dead)
        g.resize(w, h)
        g.dead = {c for c in old if c[0] < h and c[1] < w}
        # 已放置的卡如果因为缩小越界，收回仓库
        for card in list(self.deck.cards):
            if card.anchor:
                r, c = card.anchor
                cw, ch = card.shape
                if r + ch > h or c + cw > w:
                    self.deck.grid.remove(card)
                    if card not in self.deck.vault:
                        self.deck.vault.append(card)
        for card in list(self.deck.vault):
            if self.deck.grid.auto_place(card):
                self.deck.vault.remove(card)

    def expand_shop_slots(self, delta=1):
        """永久扩展商店货架槽位（上限 SHOP_SLOTS_MAX=8），返回实际新增格数。"""
        before = max(SHOP_SLOTS_START, int(getattr(self, "shop_slot_count", SHOP_SLOTS_START) or SHOP_SLOTS_START))
        after = min(SHOP_SLOTS_MAX, before + max(0, int(delta or 0)))
        self.shop_slot_count = after
        return after - before

    def next_memory_step(self):
        """预览下一次 +1 行/列 内存扩容后的目标尺寸（优先扩展较短边，上限 7×7）。"""
        g = self.deck.grid
        w, h = int(g.w), int(g.h)
        if w >= 7 and h >= 7:
            return (w, h, 0)
        if w <= h and w < 7:
            nw, nh = w + 1, h
        elif h < 7:
            nw, nh = w, h + 1
        else:
            nw, nh = min(7, w + 1), h
        return (nw, nh, nw * nh - w * h)

    def expand_memory_step(self):
        """永久扩展一行或一列内存格（上限 7×7），同步更新插件基准网格。"""
        g = self.deck.grid
        ow, oh = int(g.w), int(g.h)
        nw, nh, added = self.next_memory_step()
        if added <= 0:
            return ((ow, oh), (ow, oh), 0)
        self._expand_to(nw, nh)
        self.plugin_base_grid = (nw, nh)
        return ((ow, oh), (nw, nh), added)

    # ------------------------------------------------------------ 画质
    def set_rd(self, idx):
        self.rd_choice = clamp(int(idx), 0, 2)
        self.deck.rd_cap = (100, 75, 50)[self.rd_choice]

    def quality(self, work_used=0.0, work_cap=None):
        extra = max(0, int(getattr(self, "backpack_capacity", 0) or 0))
        cap = work_cap
        if cap is None:
            cap = (max(8, self.deck.grid.free_count() + extra)
                   + int(getattr(self, "max_work_bonus", 0) or 0))
        q = self.deck.quality(work_used, extra_free=extra, work_cap=cap)
        if self.has("redundancy") and q < 25 and not self._redundancy_used_room():
            q = 50.0
        return q

    def _redundancy_used_room(self):
        return (self.last_room or {}).get("redundancy_used", False)

    def mark_redundancy(self):
        if self.last_room is not None:
            self.last_room["redundancy_used"] = True

    # ------------------------------------------------------------ 坏死格
    def add_dead_cells(self, n, near=None):
        """随机把 n 个空闲格变成坏死格；返回新增数量。"""
        free = self.deck.grid.free_cells()
        if not free:
            return 0
        self.rng.shuffle(free)
        if near:
            free.sort(key=lambda rc: abs(rc[0] - near[0]) + abs(rc[1] - near[1]))
        added = 0
        for cell in free[:n]:
            self.deck.grid.dead.add(cell)
            added += 1
        if added and self.last_room:
            self.last_room["new_dead"] += added
        self.stats["necro"] += added
        return added

    def repair_dead(self, n=1, cost_per=2):
        if not self.deck.grid.dead:
            return 0
        cost = n * cost_per
        if self.shards < cost:
            return 0
        removed = 0
        for cell in list(self.deck.grid.dead)[:n]:
            self.deck.grid.dead.discard(cell)
            removed += 1
        self.shards -= removed * cost_per
        return removed

    def repair_dead_cell(self, cell, cost_per=2):
        """精准修复指定坐标的坏死格（供整备面板点击指定位置修格）。"""
        rc = (int(cell[0]), int(cell[1]))
        if rc not in self.deck.grid.dead:
            return False
        cost = max(0, int(cost_per or 0))
        if self.shards < cost:
            return False
        self.deck.grid.dead.discard(rc)
        self.shards -= cost
        return True

    def record_loss(self, kind, name, reason, extra=""):
        """记录一次卡牌/插件/道具的移除或撕毁事件，供前端弹出醒目「撕毁提示窗」。"""
        if not hasattr(self, "pending_loss_notices") or self.pending_loss_notices is None:
            self.pending_loss_notices = []
        self.pending_loss_notices.append({
            "kind": str(kind or "item"),
            "name": str(name or "未知物品"),
            "reason": str(reason or ""),
            "extra": str(extra or ""),
        })

    def pop_loss_notice(self):
        q = getattr(self, "pending_loss_notices", None)
        if q:
            return q.pop(0)
        return None

    def record_gain(self, kind, key, name, source="", desc="", rarity=0, upgraded=False):
        """记录获得的新卡牌/插件/道具，供前端弹出「获得 XX」展示弹窗。"""
        if not hasattr(self, "pending_gain_notices") or self.pending_gain_notices is None:
            self.pending_gain_notices = []
        self.pending_gain_notices.append({
            "kind": str(kind or "card"),
            "key": str(key or ""),
            "name": str(name or key or "新物品"),
            "source": str(source or "冒险收获"),
            "desc": str(desc or ""),
            "rarity": int(rarity or 0),
            "upgraded": bool(upgraded),
        })

    def pop_gain_notice(self):
        q = getattr(self, "pending_gain_notices", None)
        if q:
            return q.pop(0)
        return None

    # ------------------------------------------------------------ 奖励
    def _installed_plugin_archetypes(self):
        out = set()
        if not getattr(self, "plugins", None):
            return out
        try:
            from memory_run.run import plugin_runtime as pr
            for entry in pr.resolved_plugins(self):
                arch = entry.get("archetype")
                if arch:
                    out.add(arch)
        except Exception:
            pass
        return out

    def card_pool(self):
        pool = list(CARD_POOL_ZONE.get(max(1, self.zone), CARD_POOL_ZONE[3]))
        # 智能掉落：已拥有卡牌 + 与已装插件同流派的卡牌权重更高，自然促成构筑联动
        plugin_archs = self._installed_plugin_archetypes()
        weights = []
        for key in pool:
            w = 55 if self.deck.cards_of(key) else 20
            arch = (CARD_DEFS.get(key) or {}).get("archetype")
            if arch and arch in plugin_archs:
                w += 18
            weights.append(w)
        return pool, weights

    def make_card_rewards(self, count=3, rare=False):
        pool, weights = self.card_pool()
        if rare:
            pairs = [(k, w) for k, w in zip(pool, weights)
                     if CARD_DEFS[k]["rarity"] >= 1]
            if pairs:
                pool = [k for k, _w in pairs]
                weights = [w for _k, w in pairs]
        out = []
        guard = 0
        while len(out) < count and guard < 80:
            guard += 1
            key = self.rng.choices(pool, weights=weights, k=1)[0]
            if key not in out:
                out.append(key)
        while len(out) < count:
            out.append(self.rng.choice(pool))
        return out

    def add_card(self, key, auto=False, source="冒险收获"):
        """战斗外获得的卡牌默认进入仓库，交由玩家在整备界面手动编入或合成 ++。"""
        card = self.deck.add(key, auto=auto)
        self.stats["cards"] += 1
        if getattr(self, "plugins_to_vault_first", False) and not auto:
            if hasattr(self, "new_card_uids") and isinstance(self.new_card_uids, set):
                self.new_card_uids.add(card.uid)
            self.needs_prep_redirect = True
            d = CARD_DEFS.get(key) or {}
            self.record_gain(
                "card", key,
                (d.get("cn") or key) + ("++" if getattr(card, "up", False) else ""),
                source=source, desc=d.get("desc", ""),
                rarity=int(d.get("rarity", 0) or 0),
                upgraded=bool(getattr(card, "up", False)),
            )
        return card

    # ------------------------------------------------------------ 商店（#258）
    def _shop_price(self, base_price):
        """插件商店折扣：应用 ``shop_price`` 常驻修正后向下取整，最低 0。"""
        base = max(0.0, float(base_price))
        if not getattr(self, "plugins", None):
            return max(0, int(math.floor(base + 1e-9)))
        try:
            from memory_run.run import plugin_runtime as pr
            value = pr.stat_total(self, "shop_price", base)
        except Exception:
            value = base
        return max(0, int(math.floor(value + 1e-9)))

    def make_shop_plugin_items(self, count=None, layer=None, pool=None):
        """生成本商店的插件商品（默认 1 位，可配置 0–2 位，默认商店配置）。

        - 候选由 ``plugin_runtime.available_plugin_ids`` 给出：排除已装、
          合成专用结果、已完成套装的组件/结果；
        - 按层稀有度权重用本局 ``run.rng`` 不放回抽取，同种子同结果；
        - 自定义关卡 ``plugin_config.pool`` 可限定本关商店池，
          ``plugin_config.shop_slots`` 可覆盖本关插件位数；
        - 返回商品：``{"kind":"plugin","id","price","rarity","name","desc","layer"}``。
        """
        from memory_run.content import plugin_pool
        from memory_run.run import plugin_runtime as pr
        shop = plugin_pool.load_shop_config()
        level_cfg = self.level.get("plugin_config") if isinstance(self.level, dict) else None
        if not isinstance(level_cfg, dict):
            level_cfg = {}
        max_slots = shop.get("max_slots", plugin_pool.PLUGIN_SHOP_SLOTS_MAX)
        if not isinstance(max_slots, int) or isinstance(max_slots, bool):
            max_slots = plugin_pool.PLUGIN_SHOP_SLOTS_MAX
        if count is None:
            override = level_cfg.get("shop_slots")
            if isinstance(override, int) and not isinstance(override, bool):
                count = override
            else:
                count = shop.get("default_slots", 1)
        try:
            count = int(count)
        except (TypeError, ValueError):
            count = 0
        count = max(0, min(int(max_slots), count))
        if count <= 0:
            return []
        if layer is None:
            layer = getattr(self, "shop_layer", None) or "runtime"
        if pool is None:
            if "pool" in level_cfg and level_cfg.get("pool") is not None:
                pool = level_cfg.get("pool")
            else:
                pool = shop.get("pool") or plugin_pool.PLUGIN_POOL_ID
        cat = pr.load_plugin_catalog()
        candidates = pr.available_plugin_ids(self, cat, pool=pool)
        picked = plugin_pool.draw_shop_ids(
            candidates, cat.plugins, layer, self.rng, count, shop=shop)
        items = []
        for pid in picked:
            pdef = cat.plugins[pid]
            items.append({
                "kind": "plugin",
                "id": pid,
                "price": self._shop_price(plugin_pool.plugin_price_base(pdef, shop)),
                "rarity": pdef.get("rarity", 0),
                "name": pdef.get("name") or pid,
                "desc": pdef.get("desc") or "",
                "origin": pdef.get("origin") or "",
                "archetype": pdef.get("archetype"),
                "layer": str(layer),
            })
        return items

    def buy_shop_plugin_item(self, item, replace_id=None):
        """购买插件商品：成功才扣碎片；容量满时必须带 ``replace_id``。

        取消购买/替换只需不调用本接口，或传错替目标时由原子事务回滚，均不扣碎片。
        """
        from memory_run.content import plugin_pool
        from memory_run.run import plugin_runtime as pr
        if not isinstance(item, dict) or item.get("kind") != "plugin":
            return False, "不是插件商品"
        plugin_id = item.get("id")
        price = item.get("price")
        if not isinstance(price, int) or isinstance(price, bool) or price < 0:
            return False, "插件价格不合法"
        if self.shards < price:
            return False, "碎片不足"
        result = pr.grant_plugin(self, plugin_id=plugin_id, replace_id=replace_id)
        if not result.get("ok"):
            reason = result.get("reason") or "插件购买失败"
            if "名额已满" in reason:
                reason += "；请选择要替换的插件或取消"
            return False, reason
        self.shards -= price
        if result.get("vaulted"):
            return True, "插件「%s」已放入插件背包（稍后跳转整备拖入槽位生效）" % plugin_pool.plugin_name(plugin_id)
        return True, "已安装插件「%s」" % plugin_pool.plugin_name(plugin_id)

    def make_shop_items(self):
        """手牌商品（3 位）；插件商品由 ``make_shop_plugin_items`` 独立给出。"""
        pool, _weights = self.card_pool()
        self.rng.shuffle(pool)
        items = []
        for key in pool[:3]:
            price = self._shop_price(2 + CARD_DEFS[key]["rarity"] * 2)
            items.append({"kind": "card", "key": key, "price": price})
        return items

    def buy_shop_item(self, item, replace_id=None):
        if not item or self.shards < item["price"]:
            return False, "碎片不足"
        if item["kind"] == "plugin":
            return self.buy_shop_plugin_item(item, replace_id=replace_id)
        if item["kind"] == "card":
            self.add_card(item["key"])
            self.shards -= item["price"]
            return True, f"{CARD_DEFS[item['key']]['cn']} 已入库"
        return False, "未知商品类型"

    def card_sell_price(self, card):
        """卡牌回收价：严格低于买入价（防会员折扣套利），++ 牌额外 +1 碎片。"""
        rarity = int(CARD_DEFS[card.key].get("rarity", 0))
        bonus = 1 if getattr(card, "up", False) else 0
        return max(1, 1 + rarity + bonus)

    def sell_card(self, card, allow_last=False):
        """商店或整备界面出售不要的卡换取碎片（默认保底留 1 张牌）。"""
        if card is None or card not in self.deck.cards:
            return 0
        if not allow_last and len(self.deck.cards) <= 1:
            return 0
        price = self.card_sell_price(card)
        self.deck.grid.remove(card)
        if card in self.deck.cards:
            self.deck.cards.remove(card)
        if card in self.deck.vault:
            self.deck.vault.remove(card)
        self.shards += price
        return price

    def make_module_rewards(self, _count=3):
        """模块奖励已删除；保留空接口，商店/整备代码还能被复用。"""
        return []

    def make_rule_rewards(self):
        """Boss 规则奖励已删除。"""
        return []

    def tutorial_line(self):
        r = self.room
        if not r:
            return ""
        if r.get("tut") == "cut":
            return "先剪 SCOPE→SENTINEL。别打血条，让它失去引用。"
        if r.get("tut") == "weak":
            return "强引用环剪不断。用 WEAK 换掉一条边，再剪另一条。"
        if r.get("tut") == "link":
            return "把 BRUTE 链到自己身上：它停火并分摊 15% 伤害（上限 45%）；玩家边不计 refcount。"
        if r.get("tut") == "cast":
            return "红色虚线是析构器。先 CAST 剥掉，再剪，别让它炸你。"
        return ""

    # ------------------------------------------------------------ 统一战斗面板
    def _plugin_stat_safe(self, stat, base, session=None):
        try:
            from memory_run.run import plugin_runtime as pr
            return float(pr.stat_total(
                self, stat, base,
                catalog=(session.catalog if session is not None else None),
                session=session, context={}))
        except Exception:
            return float(base)

    def effective_atk(self, session=None):
        """最终算力攻击力（角色基础 + 战后/商店/事件成长 + 历史 write_power_bonus + 插件修正）。"""
        base = float(getattr(self, "base_atk", GIRL_BASE_STATS["atk"]) or GIRL_BASE_STATS["atk"])
        bonus = (float(getattr(self, "atk_bonus", 0.0) or 0.0)
                 + float(getattr(self, "write_power_bonus", 0.0) or 0.0))
        return max(1.0, self._plugin_stat_safe("atk", base + bonus, session=session))

    def atk_scale(self, session=None):
        """相对角色初始攻击力的面板倍率（0 成长时严格为 1.00×）。"""
        base = max(1.0, float(getattr(self, "base_atk", GIRL_BASE_STATS["atk"]) or GIRL_BASE_STATS["atk"]))
        return max(0.5, self.effective_atk(session=session) / base)

    def effective_crit_rate_raw(self, session=None):
        """原始有效暴击率（可超过 1.0，溢出部分 1:1 转化为额外暴击伤害）。"""
        raw_base = getattr(self, "base_crit_rate", None)
        base = float(GIRL_BASE_STATS["crit_rate"] if raw_base is None else raw_base)
        raw_bonus = getattr(self, "crit_rate_bonus", None)
        bonus = float(0.0 if raw_bonus is None else raw_bonus)
        return self._plugin_stat_safe("crit_rate", base + bonus, session=session)

    def effective_crit_rate(self, session=None):
        return clamp(self.effective_crit_rate_raw(session=session), 0.0, 1.0)

    def effective_crit_dmg(self, session=None):
        """最终暴击伤害倍率（含暴击率超过 100% 后的 1:1 溢出转化）。"""
        base = float(getattr(self, "base_crit_dmg", GIRL_BASE_STATS["crit_dmg"]) or 1.65)
        bonus = float(getattr(self, "crit_dmg_bonus", 0.0) or 0.0)
        raw_cr = self.effective_crit_rate_raw(session=session)
        overflow = max(0.0, raw_cr - 1.0)
        val = self._plugin_stat_safe("crit_dmg", base + bonus, session=session) + overflow
        return max(1.10, val)

    def protocol_amp(self):
        """协议增幅（替代旧“肉鸽火力”）：由通关进度、Boss 突破与已编入 ++ 卡牌驱动；0 进度严格 1.00×。"""
        rooms = max(0, int(getattr(self, "rooms_cleared", 0) or 0))
        bosses = max(0, int(getattr(self, "bosses_cleared", 0) or 0))
        up_cards = sum(
            1 for c in getattr(self.deck, "cards", ())
            if getattr(c, "up", False) and getattr(c, "anchor", None)
        )
        wpct = max(0.0, float(getattr(self, "write_damage_pct", 0.0) or 0.0))
        if rooms == 0 and bosses == 0 and up_cards == 0 and wpct <= 0.0:
            return 1.0
        m = (
            (1.0 + 0.015 * rooms)
            * (1.0 + 0.08 * bosses)
            * (1.0 + 0.05 * up_cards)
            * (1.0 + 0.006 * wpct)
        )
        return min(2.6, m)

    # ------------------------------------------------------------ 统一基础属性等级（Lv.1~15）
    def _ensure_stat_levels(self):
        lv = getattr(self, "stat_levels", None)
        if not isinstance(lv, dict):
            lv = {}
            self.stat_levels = lv
        for k in STAT_LEVEL_DEFS:
            if k not in lv:
                lv[k] = 1
            else:
                lv[k] = max(1, min(STAT_LEVEL_MAX, int(lv[k] or 1)))
        return lv

    def stat_level(self, key):
        return int(self._ensure_stat_levels().get(key, 1))

    def upgrade_stat_level(self, key, delta=1, heal_hp=True):
        """按统一等级制提升一项基础属性（上限 Lv.15，每级固定数值），返回 (old_lv, new_lv, gained, msg)。"""
        if key not in STAT_LEVEL_DEFS:
            raise ValueError("未知基础属性等级键: %r" % (key,))
        lv_map = self._ensure_stat_levels()
        old_lv = int(lv_map[key])
        want = max(0, int(delta or 0))
        new_lv = min(STAT_LEVEL_MAX, old_lv + want)
        gained = new_lv - old_lv
        spec = STAT_LEVEL_DEFS[key]
        if gained <= 0:
            return old_lv, new_lv, 0, "「%s」已达满级（Lv.%d/%d）" % (spec["cn"], new_lv, STAT_LEVEL_MAX)
        lv_map[key] = new_lv
        step = spec["step"]
        if key == "atk":
            self.atk_bonus = float(getattr(self, "atk_bonus", 0.0) or 0.0) + float(step) * gained
        elif key == "crit_rate":
            self.crit_rate_bonus = float(getattr(self, "crit_rate_bonus", 0.0) or 0.0) + float(step) * gained
        elif key == "crit_dmg":
            self.crit_dmg_bonus = float(getattr(self, "crit_dmg_bonus", 0.0) or 0.0) + float(step) * gained
        elif key == "max_hp":
            add_hp = int(step) * gained
            self.max_hp = int(self.max_hp) + add_hp
            if heal_hp:
                self.hp = min(float(self.max_hp), float(self.hp) + float(add_hp))
        elif key == "work_cap":
            self.max_work_bonus = max(0, int(getattr(self, "max_work_bonus", 0) or 0) + int(step) * gained)
        elif key == "work_regen":
            # 每级固定 +12% 回复速率：按新旧等级比平滑缩短每点恢复秒数，不冲掉事件自带的额外提速
            old_rate = 1.0 + float(step) * max(0, old_lv - 1)
            new_rate = 1.0 + float(step) * max(0, new_lv - 1)
            self.work_regen = max(1.6, float(self.work_regen) * (old_rate / new_rate))
        elif key == "speed":
            self.speed = float(self.speed) + float(step) * gained
        elif key == "card_uses":
            self.card_uses_bonus = max(0, int(getattr(self, "card_uses_bonus", 0) or 0) + int(step) * gained)
        msg = "「%s」等级 +%d（Lv.%d → Lv.%d · 每级 %s）" % (
            spec["cn"], gained, old_lv, new_lv, spec["per_level"])
        return old_lv, new_lv, gained, msg

    def effective_work_regen(self, session=None):
        rate = max(0.25, self._plugin_stat_safe("work_regen_rate", 1.0, session=session))
        return max(1.2, float(self.work_regen) / rate)

    def effective_card_uses(self, base=2, session=None):
        bonus = max(0, int(getattr(self, "card_uses_bonus", 0) or 0))
        val = self._plugin_stat_safe("card_uses", float(base + bonus), session=session)
        return max(1, int(round(val)))

    def anomaly_crit_bonus(self, session=None):
        """插件提供的紫色高危异变逆转暴击概率加成（如 +0.35 = +35%）。"""
        return max(0.0, self._plugin_stat_safe("anomaly_crit_bonus", 0.0, session=session))

    def event_rarity_bonus(self, session=None):
        """插件提供的事件/奖励稀有度档位加成（如 +1/+2 档）。"""
        return max(0, int(round(self._plugin_stat_safe("event_rarity_bonus", 0.0, session=session))))

    def shop_free_refreshes(self, session=None):
        """插件提供的进店免费刷新次数。"""
        return max(0, int(round(self._plugin_stat_safe("shop_free_refresh", 0.0, session=session))))

    def combat_panel(self, session=None):
        """返回用于整备面板、结算与 HUD 的完整战斗属性快照（含 Lv.1~15 实际等级与数值）。"""
        atk = self.effective_atk(session=session)
        base_atk = float(getattr(self, "base_atk", GIRL_BASE_STATS["atk"]) or 18.0)
        cr_raw = self.effective_crit_rate_raw(session=session)
        cr = clamp(cr_raw, 0.0, 1.0)
        cd = self.effective_crit_dmg(session=session)
        amp = self.protocol_amp()
        hand_lim = min(5, 3 + min(2, int(getattr(self, "backpack_capacity", 0) or 0) // 2)
                       + int(getattr(self, "hand_limit_bonus", 0) or 0))
        work_cap = max(8, self.deck.grid.free_count()) + int(getattr(self, "max_work_bonus", 0) or 0)
        up_cards = sum(1 for c in getattr(self.deck, "cards", ()) if getattr(c, "up", False) and getattr(c, "anchor", None))
        levels = dict(self._ensure_stat_levels())
        return {
            "girl_name": self.girl.get("name", self.girl_id.upper()),
            "role": self.girl.get("role", "协议执行者"),
            "hp": float(self.hp),
            "max_hp": int(self.max_hp),
            "atk": atk,
            "base_atk": base_atk,
            "atk_bonus": max(0.0, atk - base_atk),
            "atk_scale": atk / max(1.0, base_atk),
            "crit_rate": cr,
            "crit_rate_overflow": max(0.0, cr_raw - 1.0),
            "crit_dmg": cd,
            "protocol_amp": amp,
            "total_power_mult": (atk / max(1.0, base_atk)) * amp,
            "speed": float(self.speed),
            "work_cap": work_cap,
            "work_regen": self.effective_work_regen(session=session),
            "card_uses": self.effective_card_uses(2, session=session),
            "hand_limit": hand_lim,
            "up_cards": up_cards,
            "levels": levels,
            "max_level": STAT_LEVEL_MAX,
            "anomaly_crit_bonus": self.anomaly_crit_bonus(session=session),
            "event_rarity_bonus": self.event_rarity_bonus(session=session),
        }

    def summary(self):
        return {
            "score": self.score, "rooms": self.rooms_cleared,
            "perfects": self.perfects, "modules": len(self.modules),
            "shards": self.shards, "gc": self.stats["gc"],
            "cuts": self.stats["cuts"], "time": self.stats["time"],
        }

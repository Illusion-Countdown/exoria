# -*- coding: utf-8 -*-
"""#259 战斗层插件接口：确定性钩子、常驻修正、即时效果宿主。

EventBus 仍然只负责表现/音频；这里直接调用 Lead 的 plugin_runtime。
"""
import math

from memory_run.battle.constants import wf
from memory_run.core.cards import Hand
from memory_run.run import plugin_runtime


class PluginBattleMixin:
    PLUGIN_DODGE_CAP = 0.8
    PLUGIN_SPEED_FLOOR = 40.0
    PLUGIN_MEMORY_FLOOR = 6

    # ------------------------------------------------------------ 生命周期
    def plugin_begin_battle(self):
        session = plugin_runtime.begin_battle(
            self.run, catalog=getattr(self.run, "plugin_catalog", None),
            host=self)
        self.plugin_session = session
        self._plugin_card_stack = []
        self._plugin_base_max_hp = float(self.run.max_hp)
        base_max_hp = float(self.max_hp)
        self.max_hp = max(1.0, float(self.plugin_stat(
            "max_hp", base_max_hp, {})))
        self.hp = min(float(self.hp), self.max_hp)
        # 本场战斗内让 Lead 的 heal / hp_pct 条件也看到插件 max_hp。
        self.run.max_hp = self.max_hp
        self.run.hp = min(float(self.run.hp), self.max_hp)
        base_speed = float(self.run.speed)
        self.speed = wf(max(self.PLUGIN_SPEED_FLOOR, float(self.plugin_stat(
            "speed", base_speed, {}))))
        # 存储扩容（backpack_capacity）每 +2 格提供 +1 战斗手牌上限，
        # 加上永久手牌上限加成（hand_limit_bonus），合计最多 +2 槽（即基础最多 5 槽）。
        extra_hand = min(
            2,
            max(0, int(getattr(self.run, "backpack_capacity", 0) or 0)) // 2
            + max(0, int(getattr(self.run, "hand_limit_bonus", 0) or 0)),
        )
        limit = int(round(self.plugin_stat(
            "hand_limit", float(Hand.LIMIT + extra_hand), {})))
        self.hand_limit = max(1, limit)
        # 记录进战前的内存网格与已部署卡牌坐标，防止压缩缓存芯等战中缩格导致战后卡牌永久丢失！
        g = self.deck.grid
        self._plugin_grid_snapshot = (
            int(g.w),
            int(g.h),
            [(c.uid, tuple(c.anchor), int(c.rot))
             for c in self.deck.cards if getattr(c, "anchor", None) is not None],
        )
        self.plugin_apply_memory_capacity()

    def plugin_end_battle(self):
        if hasattr(self, "_plugin_base_max_hp"):
            self.run.max_hp = self._plugin_base_max_hp
            self.run.hp = min(float(self.run.hp), float(self.run.max_hp))
        if self.run.plugin_session is getattr(self, "plugin_session", None):
            plugin_runtime.end_battle(self.run)
        self.plugin_session = None
        # 若战中因插件临时缩格挤出了卡牌，战后自动恢复原网格尺寸并把卡牌放回原位！
        snap = getattr(self, "_plugin_grid_snapshot", None)
        self._plugin_grid_snapshot = None
        if snap is not None:
            orig_w, orig_h, placements = snap
            g = self.deck.grid
            base = getattr(self.run, "plugin_base_grid", None) or (orig_w, orig_h)
            restore_w = max(int(g.w), int(orig_w), int(base[0]))
            restore_h = max(int(g.h), int(orig_h), int(base[1]))
            if (g.w, g.h) != (restore_w, restore_h):
                old_dead = set(g.dead)
                g.resize(restore_w, restore_h)
                g.dead = {c for c in old_dead if c[0] < restore_h and c[1] < restore_w}
                by_uid = {c.uid: c for c in self.deck.cards}
                for uid, anchor, rot in placements:
                    card = by_uid.get(uid)
                    if card is None or card.anchor is not None:
                        continue
                    card.rot = rot
                    if g.can_place(card, anchor[0], anchor[1], rot):
                        g.place(card, anchor[0], anchor[1], rot)
                        if card in self.deck.vault:
                            self.deck.vault.remove(card)
                    elif g.auto_place(card):
                        if card in self.deck.vault:
                            self.deck.vault.remove(card)

    def plugin_reset_frame(self):
        plugin_runtime.reset_frame(self.run)

    def plugin_tick(self, dt):
        session = getattr(self.run, "plugin_session", None)
        if session is None:
            return []
        self.run.hp = max(0.0, min(self.max_hp, float(self.hp)))
        out = session.tick_time(dt)
        if not session.processing:
            cond_ctx = {"quality": self.quality()} if hasattr(self, "quality") else {}
            out.extend(session.check_conditions(cond_ctx))
        self.hp = max(0.0, min(self.max_hp, float(self.run.hp)))
        return out

    # ------------------------------------------------------------ 数值查询
    def plugin_stat(self, stat, base, context=None):
        session = getattr(self.run, "plugin_session", None)
        if session is None:
            return base
        ctx = dict(context) if isinstance(context, dict) else {}
        if "quality" not in ctx and hasattr(self, "quality"):
            ctx["quality"] = self.quality()
        value = plugin_runtime.stat_total(
            self.run, stat, base, catalog=session.catalog, session=session,
            context=ctx)
        return value

    def plugin_dodge_chance(self):
        value = float(self.plugin_stat("dodge_chance", 0.0, {}))
        return max(0.0, min(self.PLUGIN_DODGE_CAP, value))

    def plugin_movement_spec(self):
        """返回生效中的移动接管效果（如 PLG_UNATTENDED 自动巡航芯），无则返回 None。"""
        session = getattr(self.run, "plugin_session", None)
        if session is None:
            return None
        try:
            effs = plugin_runtime.aggregate_modifiers(
                self.run, catalog=session.catalog, session=session,
                context={"quality": self.quality()} if hasattr(self, "quality") else {},
            )
            moves = effs.get("movement") or []
            return moves[-1] if moves else None
        except Exception:
            return None

    def plugin_card_max_uses(self, card):
        d = getattr(card, "d", None) or {}
        bonus = max(0, int(getattr(self.run, "card_uses_bonus", 0) or 0))
        value = self.plugin_stat(
            "card_uses", float(self.plugin_card_base_uses(card) + bonus),
            {"card_key": getattr(card, "key", None),
             "card_archetype": d.get("archetype")})
        return max(1, int(round(value)))

    @staticmethod
    def plugin_card_base_uses(card):
        from memory_run.core.cards import card_max_uses
        return card_max_uses(card)

    @staticmethod
    def plugin_memory_dims(base_w, base_h, target_area):
        """在基础网格内取能放 2×3 牌、面积不超目标的最大子矩形。"""
        target = max(1, min(int(base_w) * int(base_h), int(target_area)))
        best = None
        for w in range(1, int(base_w) + 1):
            for h in range(1, int(base_h) + 1):
                area = w * h
                if area > target or area < 6:
                    continue
                if not ((w >= 3 and h >= 2) or (w >= 2 and h >= 3)):
                    continue
                key = (area, 1 if w >= h else 0, w)
                if best is None or key > best[0]:
                    best = (key, (w, h))
        return best[1] if best is not None else (int(base_w), int(base_h))

    def plugin_apply_memory_capacity(self):
        grid = self.deck.grid
        base = getattr(self.run, "plugin_base_grid", None)
        if base is None:
            base = (int(grid.w), int(grid.h))
            self.run.plugin_base_grid = base
        factor = float(self.plugin_stat("memory_capacity", 1.0, {}))
        base_area = int(base[0]) * int(base[1])
        target = max(self.PLUGIN_MEMORY_FLOOR,
                     int(math.floor(base_area * max(0.0, factor))))
        target = min(base_area, target)
        dims = self.plugin_memory_dims(base[0], base[1], target)
        if (grid.w, grid.h) != dims:
            self.run._expand_to(dims[0], dims[1])

    # ------------------------------------------------------------ 钩子
    def plugin_hook(self, hook, payload=None):
        session = getattr(self.run, "plugin_session", None)
        if session is None:
            return []
        payload = dict(payload or {})
        payload.setdefault("hand_size", self.hand.total())
        if "quality" not in payload and hasattr(self, "quality"):
            payload["quality"] = self.quality()
        if getattr(session, "host", None) is not self:
            session.host = self
        self.run.hp = max(0.0, min(self.max_hp, float(self.hp)))
        out = session.dispatch(hook, payload)
        self.hp = max(0.0, min(self.max_hp, float(self.run.hp)))
        return out

    def plugin_begin_card_effect(self, card):
        stack = getattr(self, "_plugin_card_stack", None)
        if stack is None:
            stack = self._plugin_card_stack = []
        d = getattr(card, "d", None) or {}
        stack.append((getattr(card, "key", None), d.get("archetype")))

    def plugin_end_card_effect(self):
        stack = getattr(self, "_plugin_card_stack", None)
        if stack:
            stack.pop()

    def plugin_card_context(self):
        stack = getattr(self, "_plugin_card_stack", None)
        if stack:
            top = stack[-1]
            if isinstance(top, tuple):
                ctx = {"card_key": top[0]}
                if top[1]:
                    ctx["card_archetype"] = top[1]
                return ctx
            return {"card_key": top}
        return {}

    # ------------------------------------------------------------ 即时效果宿主
    def apply_effect(self, effect, context):
        """plugin_runtime 的 host.apply_effect 正式入口。"""
        etype = effect.get("type")
        if etype == "damage":
            self._plugin_apply_damage_effect(effect, context)
        elif etype == "grant_overclock":
            stacks = max(1, int(round(float(effect.get("stacks", 1) or 1))))
            dur = float(effect.get("dur", 7.0) or 7.0)
            if hasattr(self, "add_overclock"):
                self.add_overclock(stacks, dur=dur)
        elif etype == "grant_shield":
            amount = float(effect.get("amount", 0.0) or 0.0)
            dur = float(effect.get("dur", 5.0) or 5.0)
            if amount > 0.0:
                self.player_shield = float(getattr(self, "player_shield", 0.0) or 0.0) + amount
                self.player_shield_t = max(
                    float(getattr(self, "player_shield_t", 0.0) or 0.0), dur)
        elif etype == "refund_work":
            amount = float(effect.get("amount", 0.0) or 0.0)
            if amount > 0.0:
                self.work_used = max(0.0, float(getattr(self, "work_used", 0.0) or 0.0) - amount)
        elif etype == "apply_dangling":
            dur = float(effect.get("dur", 6.0) or 6.0)
            bonus = float(effect.get("bonus", 0.25) or 0.25)
            burst = float(effect.get("burst", 0.0) or 0.0)
            if hasattr(self, "apply_dangling"):
                for node in self._plugin_target_nodes(effect, context):
                    if node is not None and node.alive:
                        self.apply_dangling(node, dur=dur, bonus=bonus, burst=burst)
        elif etype == "upgrade_card":
            from memory_run.run import event_effects
            event_effects._upgrade_card(self.run, effect.get("key"))
        elif etype == "remove_card":
            from memory_run.run import event_effects
            event_effects._remove_card(
                self.run, effect.get("key"),
                int(effect.get("count", 1) or 1))
        elif etype == "grant_card":
            keys = self.run.make_card_rewards(1)
            if keys:
                self.run.add_card(keys[0])
        else:
            raise ValueError("unsupported plugin effect: %r" % (etype,))

    def _plugin_find_node(self, uid):
        if uid is None:
            return None
        for node in self.graph.nodes:
            if node.uid == uid:
                return node
        for node in getattr(self, "final_marks", {}).values():
            if node.uid == uid:
                return node
        return None

    def _plugin_target_nodes(self, effect, context):
        payload = context.get("payload") if isinstance(context, dict) else {}
        target = effect.get("target")
        hostiles = [n for n in self.graph.hostiles() if n.alive]
        if target == "all_hostiles":
            return hostiles
        if target == "nearest":
            if not hostiles:
                return []
            return [min(hostiles, key=lambda n: math.hypot(
                n.x - self.player_node.x, n.y - self.player_node.y))]
        if target == "random_hostile":
            return [self.run.rng.choice(hostiles)] if hostiles else []
        if target == "enemy_kind":
            kind = effect.get("kind") or payload.get("enemy_kind")
            return [n for n in hostiles if n.kind == kind]
        if target == "trigger_target":
            uid = payload.get("target_uid")
            node = self._plugin_find_node(uid)
            return [node] if node is not None else []
        return []

    def _plugin_apply_damage_effect(self, effect, context):
        amount = float(effect.get("amount", 0.0) or 0.0)
        if amount <= 0.0:
            return
        for node in self._plugin_target_nodes(effect, context):
            if node is not None and node.alive:
                self.apply_damage(node, amount, source="plugin")

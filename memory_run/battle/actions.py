# -*- coding: utf-8 -*-
import traceback

from .deps import *
from memory_run.content.card_defs import (
    card_effective_work,
    SWEEP_RADIUS, SWEEP_UP_RADIUS,
    LOSSY_RADIUS, LOSSY_UP_RADIUS,
    CORRODE_RADIUS,
    OVERDUE_RADIUS, OVERDUE_UP_RADIUS,
)

class ActionsMixin:
    def card_work(self, card):
        w = max(0, int(card_effective_work(card))
                - int(getattr(card, "work_discount", 0) or 0))
        if card.key == "WEAK" and self.run.has("weak_net"):
            w = 0
        if card.up and card.key == "STEAL":
            w = max(0, w - 1)
        if hasattr(self, "plugin_stat"):
            w = self.plugin_stat(
                "card_work_cost", float(w), {"card_key": card.key})
        return max(0, int(round(w)))

    def work_cap(self):
        """战斗内有效工作内存上限（保底 8 点 + 永久算力扩容 + 本场 MERGE 临时加成）。"""
        return (max(8, self.deck.grid.free_count())
                + int(getattr(self.run, "max_work_bonus", 0) or 0)
                + int(getattr(self, "merge_work_cap_bonus", 0) or 0))

    def spend_work(self, card):
        cost = self.card_work(card)
        if cost <= 0:
            return True
        free = self.work_cap()
        if self.work_used + cost > free + 0.001:
            self.nope("工作内存不足：修坏死格、删卡或等它恢复")
            return False
        self.work_used += cost
        return True

    def use_card(self, card, where, target=None):
        if self.state != "playing":
            return False
        if self.player_is_stunned():
            self.nope("眩晕中：无法出牌")
            return False
        if where and where[0] == "slot" and self.slot_blocked(where[1]):
            self.nope("这个手牌槽被弹窗遮挡")
            return False
        if card in self.deck.cards and card.anchor and \
                self.deck.grid.card_corroded(card) and card.key != "ECC":
            self.nope("这张卡被坏死格腐蚀了，先用 ECC 修格")
            return False
        if not self.spend_work(card):
            return False
        deepseek_action = (self.run.girl_id == "deepseek"
                           and card.key in self.DEEPSEEK_DAMAGE_KEYS)
        if deepseek_action:
            self.deepseek_begin_action()
        self.plugin_begin_card_effect(card)
        try:
            ok = self.apply_card(card, target)
        except Exception as exc:
            # 工具输入异常不能把整局游戏带崩；记录并安全退费
            traceback.print_exc()
            self.work_used = max(0.0, self.work_used - self.card_work(card))
            if deepseek_action:
                self.deepseek_cancel_action()
            self.nope("工具执行失败，已安全取消")
            return False
        finally:
            self.plugin_end_card_effect()
        if not ok:
            # 费用已经付出，但无效目标不该吃掉卡：把工作内存退回
            self.work_used = max(0.0, self.work_used - self.card_work(card))
            if deepseek_action:
                self.deepseek_cancel_action()
            return False
        if deepseek_action:
            self.deepseek_end_action()
        _kind, idx = where
        self.hand.take_slot(idx)
        # 先抽牌：牌堆已空时不补抽；随后再处理这张卡的单次回收
        self.draw_one()
        self.recycle_after_use(card)
        self.normalize_selection()
        self.aim_selected()
        self.edge_drag = None
        self.stats["cards"] += 1
        self.run.stats["cards"] += 1
        self.bus.emit(events.BATTLE_CARD_CAST, card=card,
                      work=self.card_work(card), player=self.player_node)
        self.plugin_hook("BATTLE_CARD_CAST", {
            "card_key": card.key,
            "target_uid": getattr(target, "uid", None),
        })
        return True

    def release_without_target(self, card, where):
        """单剪/横扫等非连接卡：没有有效目标时也允许释放并进入抽牌循环。"""
        if self.state != "playing":
            return False
        if self.player_is_stunned():
            self.nope("眩晕中：无法出牌")
            return False
        if not self.spend_work(card):
            return False
        _kind, idx = where
        self.hand.take_slot(idx)
        self.draw_one()
        self.recycle_after_use(card)
        self.normalize_selection()
        self.aim_selected()
        self.edge_drag = None
        self.stats["cards"] += 1
        self.run.stats["cards"] += 1
        self.bus.emit(events.BATTLE_CARD_RELEASED, card=card,
                      player=self.player_node)
        return True

    def apply_card(self, card, target):
        key = card.key
        up = card.up
        if key == "CUT":
            edges = target if isinstance(target, list) else [target]
            edges = [e for e in edges if e is not None]
            if not edges:
                return False
            # CUT++ 改为使用次数升级，不再双剪。
            n = 1
            cut = 0
            for e in edges[:n]:
                if self.cut_edge(e):
                    cut += 1
            if cut:
                self.bus.emit(events.BATTLE_CUT_RESULT,
                              player=self.player_node, count=cut)
            return cut > 0
        if key == "LINK":
            if not isinstance(target, (list, tuple)) or len(target) < 2:
                return False
            a, b = target[0], target[1]
            return self.do_link(a, b, up)
        if key == "WEAK":
            if not isinstance(target, (list, tuple)) or len(target) < 2:
                return False
            a, b = target[0], target[1]
            return self.do_weak(a, b, up)
        if key == "CLIP":
            return self.do_clip(target, up)
        if key == "SWEEP":
            return self.do_sweep(
                target,
                limit=4 if up else 3,
                radius=ws(SWEEP_UP_RADIUS if up else SWEEP_RADIUS),
            )
        if key == "SLICE":
            edges = target if isinstance(target, list) else [target]
            edges = [e for e in edges if e is not None]
            cap = 3 if up else 2
            cut = 0
            for e in edges[:cap]:
                if self.cut_edge(e):
                    cut += 1
            if up and cut >= 3:
                self.work_used = max(0.0, self.work_used - 2.0)
                self.toast("连剪++三断：返还 2 点工作内存", 1.2)
            elif cut >= 2:
                self.work_used = max(0.0, self.work_used - 1.0)
                self.toast("连剪双断：返还 1 点工作内存", 1.2)
            if cut:
                self.bus.emit(events.BATTLE_CUT_RESULT,
                              player=self.player_node, count=cut)
            return cut > 0
        if key == "WEAKEN":
            edges = target if isinstance(target, list) else [target]
            edges = [e for e in edges if e is not None]
            n = 2 if up else 1
            done = 0
            for e in edges[:n]:
                if self.do_weaken_edge(e):
                    done += 1
            return done > 0
        if key == "ALIAS":
            if not isinstance(target, (list, tuple)) or len(target) < 2:
                return False
            a, b = target[0], target[1]
            return self.do_alias(a, b, 8.0 if up else 6.0)
        if key == "VOID":
            if isinstance(target, (list, tuple)):
                target = target[0] if target else None
            return self.do_cast(target, void=True, up=up)
        if key == "TRUNC":
            if isinstance(target, (list, tuple)):
                target = target[0] if target else None
            return self.do_cast(target, void=False, up=up)
        if key == "DELAY":
            edges = target if isinstance(target, list) else [target]
            edges = [e for e in edges if e is not None]
            n = 2 if up else 1
            delay = 2.0 if up else 3.0
            for e in edges[:n]:
                self.pending_cuts.append({"edge": e, "t": delay})
            if edges:
                self.bus.emit(events.BATTLE_DELAY_SET,
                              player=self.player_node, delay=delay)
            return bool(edges)
        if key == "REFLECT":
            e = target[0] if isinstance(target, (list, tuple)) and target else target
            return self.do_reflect(e, 80 if up else 40)
        if key == "STEAL":
            e = target[0] if isinstance(target, (list, tuple)) and target else target
            return self.do_steal(e, up)
        if key == "COMPRESS":
            return self.do_compress(up=up)
        if key == "ECC":
            return self.do_ecc(2 if up else 1, up=up)
        if key == "LOSSY":
            rad = ws(LOSSY_UP_RADIUS if up else LOSSY_RADIUS)
            dmg = 185 if up else 130
            self.explode(target[0], target[1], rad,
                         dmg, GOLD, hit_player=False)
            added = self.run.add_dead_cells(1)
            if added:
                self.toast(f"有损爆发：永久毁掉 {added} 个空闲格")
            self.bus.emit(events.BATTLE_LOSSY,
                          player=self.player_node, added=added)
            return True
        if key == "HEAL":
            if self.hp >= self.max_hp - 0.001:
                self.nope("生命已满")
                return False
            amt = 42.0 if up else 28.0
            self.hp = min(self.max_hp, self.hp + amt)
            self.run.hp = max(0.0, self.hp)
            self.toast("回血%s：恢复 %.0f HP" % ("++" if up else "", amt))
            return True
        if key == "SHIELD":
            sh = 48.0 if up else 32.0
            dur = 7.0 if up else 5.0
            self.player_shield = sh
            self.player_shield_t = dur
            self.toast("护盾%s：%.0f 护盾，持续 %.0f 秒" % ("++" if up else "", sh, dur))
            return True
        if key == "REGEN":
            dur = 6.0 if up else 5.0
            rate = 11.0 if up else 9.0
            self.regen_t = dur
            self.regen_rate = rate
            self.regen_tick = 0.0
            self.toast("持续回血%s：%.0f 秒内共恢复 %.0f HP" % (
                "++" if up else "", dur, dur * rate))
            return True
        if key == "STRIKE":
            if isinstance(target, (list, tuple)):
                target = target[0] if target else None
            n = target
            if n is None or n is self.player_node or n.kind == "ROOT" \
                    or not n.alive or not n.hostile:
                return False
            self.apply_damage(n, 95.0 if up else 60.0, AMBER, source="strike")
            return True
        if key == "CORRODE":
            if not isinstance(target, (tuple, list)) or len(target) < 2:
                return False
            x, y = float(target[0]), float(target[1])
            dur = 5.0 if up else 4.0
            dmg = 18.0 if up else 14.0
            slow_mult = 0.55 if up else 0.65
            self.area_zones.append({
                "kind": "corrode", "x": x, "y": y, "radius": ws(CORRODE_RADIUS),
                "t": dur, "tick": 0.0, "dmg": dmg, "slow_mult": slow_mult,
                "color": PURPLE,
                "deepseek_pending": (self.run.girl_id == "deepseek"
                                     and self.deepseek_ready),
                "deepseek_seq": self.deepseek_charge_seq,
                "deepseek_used": False,
            })
            self.toast("腐蚀%s：%.0f 秒区域持续伤害并减速 %d%%" % (
                "++" if up else "", dur, 45 if up else 35))
            return True
        if key == "RECHARGE":
            dur = 8.0 if up else 6.0
            mult = 5.0 if up else 4.0
            self.recharge_t = dur
            self.recharge_mult = mult
            self.toast("回充%s：%.0f 秒内工作内存恢复 ×%.0f" % (
                "++" if up else "", dur, mult))
            return True
        if key == "BIND":
            return self.do_bind(target, up=up)
        if key == "OVERDUE":
            n = target
            if isinstance(n, (tuple, list)) and len(n) == 1:
                n = n[0]
            if n is None or not hasattr(n, "kind") or n is self.player_node \
                    or n.kind == "ROOT" or not n.alive or not n.hostile:
                return False
            x, y = n.x, n.y
            delay = 2.5 if up else 3.5
            dmg = 220.0 if up else 150.0
            radius = ws(OVERDUE_UP_RADIUS if up else OVERDUE_RADIUS)
            self.delayed_blasts.append({
                "kind": "overdue", "x": x, "y": y, "radius": radius,
                "t": delay, "damage": dmg,
                "target": n, "target_uid": n.uid,
                "deepseek_pending": (self.run.girl_id == "deepseek"
                                     and self.deepseek_ready),
                "deepseek_seq": self.deepseek_charge_seq,
            })
            # 只有被选中的目标狂暴；Boss 不进入狂暴，但仍会正常受到爆炸伤害。
            if not n.data.get("boss"):
                n.data["enrage_t"] = max(n.data.get("enrage_t", 0.0), delay)
            self.toast("定时爆破%s：%s %.1f 秒引爆（提前击杀立刻爆破）" % (
                "++" if up else "", n.name, delay))
            return True
        if key == "FULL_GC":
            ref_limit = 2 if up else 1
            killed = 0
            for n in list(self.graph.hostiles()):
                if not n.alive or n.data.get("boss") or n.immortal:
                    continue
                if self.graph.refcount(n) <= ref_limit:
                    self.kill_node(n, source="full_gc")
                    killed += 1
            if killed:
                self.toast("全量回收%s：%d 个低引用敌人被 GC" % (
                    "++" if up else "", killed))
            return killed > 0
        if key == "TIMESTOP":
            dur = 5.0 if up else 3.5
            boss_dur = 2.5 if up else 1.8
            self.timestop_t = dur
            self.timestop_boss_cutoff = dur - boss_dur
            self.toast("全场时停%s：%.1f 秒；Boss 停止 %.1f 秒" % (
                "++" if up else "", dur, boss_dur))
            return True
        if key == "DOWN":
            self.slow_t = max(self.slow_t, 7.0 if up else 5.0)
            self.quality_penalty = min(45.0, self.quality_penalty + (15 if up else 20))
            self.toast("降采样：敌人和子弹变慢，画质下降")
            self.bus.emit(events.BATTLE_DOWNSAMPLE, point=target)
            return True
        return False

    # ================================================================ 工具动作

    def cut_edge(self, e):
        if e is None or not e.alive:
            return False
        dst = e.dst
        # LOH 是 pinned 大对象：指向它的入边不可剪断；它连向其他目标的出边可正常剪断。
        if dst.kind == "LOH":
            self.nope("PINNED：大对象引用链不可剪断")
            return False
        if dst.data.get("cut_immune") and not dst.data.get("cast_stripped"):
            self.nope(f"{dst.name} 拒绝被 CUT：先用 CAST 赋予类型")
            return False
        if dst.data.get("barrier") and not dst.data.get("barrier_used"):
            dst.data["barrier_used"] = True
            self.toast("屏障吸收了这次剪断（每个对象一次）")
            self.bus.emit(events.BATTLE_EDGE_BARRIER, dst=dst)
            return False
        functional = bool(getattr(e, "functional", False))
        if self.run.has("steal") and not functional \
                and e.src is not self.player_node and \
                self.run.rng.random() < 0.30 and dst.alive:
            self.graph.remove_edge(e)
            if not self.graph.between(self.player_node, dst, STRONG):
                self.graph.add_edge(self.player_node, dst, STRONG)
            dst.data["held"] = True
            self.toast("引用窃取：这条边归你了")
        else:
            self.graph.remove_edge(e)
        # 广告弹窗组功能边：剪断只触发对应联动，不把目标当作 GC 击杀。
        if getattr(e, "ad_close", False) and e.src.kind == "POPUP" \
                and e.src.alive:
            self.kill_node(e.src, source="ad_close")
        elif getattr(e, "ad_feed", False):
            self.toast("已切断广告供能线：%s 停止刷新弹窗！" % (e.dst.name or "AD_LOADER"), 2.2)
        elif getattr(e, "verify", False) and e.src.kind == "CAPTCHA":
            self._complete_verification(e.src, source="verify")
        self.stats["cuts"] += 1
        self.run.stats["cuts"] += 1
        self.clock.add_hitstop(0.018)
        self.bus.emit(events.BATTLE_EDGE_CUT, edge=e, dst=dst)
        if getattr(self, "final_state", None) is not None and \
                self.final_state.active:
            self.final_on_edge_cut(e)
        if getattr(self, "twin_state", None) is not None \
                and self.twin_state.active:
            self.twin_on_edge_cut(e)
        if hasattr(self, "refstorm_on_edge_cut"):
            self.refstorm_on_edge_cut(e)
        self.gc_dirty = True
        if e.src is self.player_node:
            dst.data["held"] = False
        self.resolve_gc()
        return True

    def do_link(self, a, b, up=False):
        if a is None or b is None or a is b:
            return False
        if not a.alive or not b.alive:
            return False
        if self.graph.between(a, b, STRONG):
            self.nope("这两个对象之间已经有强引用了")
            return False
        e = self.graph.add_edge(a, b, STRONG)
        if not e:
            return False
        self.stats["links"] += 1
        self.run.stats["links"] += 1
        if a is self.player_node:
            b.data["held"] = True
            self.toast(f"持有 {b.name}：它停火，替你分摊 15% 伤害（每多 1 条 +15%，上限 45%）；不占 refcount")
        self.bus.emit(events.BATTLE_LINK, a=a, b=b,
                      angle=math.atan2(b.y - a.y, b.x - a.x))
        self.gc_dirty = True
        if up:
            self.work_used = max(0.0, self.work_used - 1)
        return True

    def do_weak(self, a, b, up=False):
        if a is None or b is None or a is b or not a.alive or not b.alive:
            return False
        if up:
            a.data["weak_forced"] = True
            b.data["weak_forced"] = True
        strong = self.graph.between(a, b, STRONG)
        weak = self.graph.between(a, b, WEAK)
        if weak:
            self.nope("这里已经有弱引用了")
            return False
        if strong:
            for e in strong:
                e.kind = WEAK
                e.alive = True
            b.data["weak_mark"] = True
            if a is self.player_node:
                b.data["held"] = False
            self.gc_dirty = True
            self.bus.emit(events.BATTLE_WEAK, a=a, b=b,
                          angle=math.atan2(b.y - a.y, b.x - a.x),
                          label="STRONG→WEAK")
            self.resolve_gc()
            return True
        self.graph.add_edge(a, b, WEAK)
        b.data["weak_mark"] = True
        self.bus.emit(events.BATTLE_WEAK, a=a, b=b,
                      angle=math.atan2(b.y - a.y, b.x - a.x),
                      label="ref+1")
        self.gc_dirty = True
        return True

    def do_clip(self, n, up=False):
        if n is None or not n.alive:
            return False
        ins = self.graph.incoming(n, STRONG)
        if not ins:
            self.nope("它没有强引用入边")
            return False
        # 连剪只剪至多 2 / 4 条 STRONG 入边，不再无条件全剪。
        limit = 4 if up else 2
        cut = 0
        for e in list(ins)[:limit]:
            if self.cut_edge(e):
                cut += 1
        if cut and up:
            self.work_used = max(0.0, self.work_used - 1)
        return cut > 0

    def do_sweep(self, point, limit=3, radius=None):
        rad = ws(SWEEP_RADIUS) if radius is None else float(radius)
        def edist(e):
            pts = e.points(12)
            return min(seg_point_dist(point[0], point[1], pts[i][0], pts[i][1],
                                      pts[i + 1][0], pts[i + 1][1])
                       for i in range(len(pts) - 1))
        edges = [e for e in self.graph.edges if e.alive and edist(e) < rad]
        edges.sort(key=edist)
        cut = 0
        for e in edges[:limit]:
            if self.cut_edge(e):
                cut += 1
        if cut:
            self.bus.emit(events.BATTLE_SWEEP, point=point, count=cut)
        return cut > 0

    def do_weaken_edge(self, e):
        if isinstance(e, (list, tuple)):
            e = e[0] if e else None
        if e is None or not e.alive or e.kind != STRONG:
            return False
        e.kind = WEAK
        e.dst.data["weak_mark"] = True
        if e.src is self.player_node:
            e.dst.data["held"] = False
        self.bus.emit(events.BATTLE_WEAKEN_EDGE, edge=e)
        self.gc_dirty = True
        self.resolve_gc()
        return True

    def do_alias(self, a, b, duration):
        if a is None or b is None or a is b or not a.alive or not b.alive:
            return False
        if a.alias or b.alias:
            self.nope("其中一个对象已经在别名组里了")
            return False
        pool = AliasPool([a, b], duration)
        self.aliases.append(pool)
        if a is self.player_node or b is self.player_node:
            self.alias_pool = pool
        mid = ((a.x + b.x) / 2, (a.y + b.y) / 2)
        self.clock.add_hitstop(0.06)
        self.bus.emit(events.BATTLE_ALIAS, a=a, b=b, mid=mid)
        return True

    def do_cast(self, n, void=True, up=False):
        if n is None or not n.alive or n.kind in ("ROOT", "PLAYER"):
            return False
        if n.data.get("boss"):
            self.nope("核心对象不可 CAST")
            return False
        stripped = bool(n.data.get("destructor")) or bool(n.data.get("cut_immune"))
        n.data["cast_stripped"] = True
        n.data["cut_immune"] = False
        n.data["destructor"] = False
        n.data["cast_disable"] = 3.0 if (void and up) else (2.0 if void else 1.0)
        n.stun = max(n.stun, 3.0 if (void and up) else (2.0 if void else 1.0))
        color = WHITE if void else AMBER
        self.clock.add_hitstop(0.02)
        self.bus.emit(events.BATTLE_CAST, node=n, void=void, color=color)
        if not void:
            self.explode(n.x, n.y, ws(120),
                         50 if up else 34, AMBER, hit_player=False)
        if stripped:
            self.toast("析构器/类型免疫已被剥离")
        return True

    def do_reflect(self, e, dmg):
        if isinstance(e, (list, tuple)):
            e = e[0] if e else None
        if e is None or not e.alive:
            return False
        pos = (e.dst.x, e.dst.y)
        if not self.cut_edge(e):
            return False
        targets = [n for n in self.graph.hostiles() if n.alive]
        targets.sort(key=lambda n: vdist(n.x, n.y, pos[0], pos[1]))
        if targets:
            self.apply_damage(targets[0], dmg, GOLD, source="reflect")
            self.bus.emit(events.BATTLE_REFLECT, start=pos,
                          end=(targets[0].x, targets[0].y))
        return True

    def do_steal(self, e, up=False):
        if isinstance(e, (list, tuple)):
            e = e[0] if e else None
        if e is None or not e.alive:
            return False
        dst = e.dst
        if dst.data.get("cut_immune") and not dst.data.get("cast_stripped"):
            return False
        if dst.data.get("barrier") and not dst.data.get("barrier_used"):
            dst.data["barrier_used"] = True
            self.nope("屏障吸收了这次窃取")
            return False
        self.graph.remove_edge(e)
        self.graph.add_edge(self.player_node, dst, STRONG)
        dst.data["held"] = True
        if up:
            self.work_used = max(0.0, self.work_used - 1)
        self.toast("引用窃取：它现在归你持有")
        self.bus.emit(events.BATTLE_STEAL, edge=e, dst=dst)
        self.gc_dirty = True
        return True

    def do_compress(self, up=False):
        self.compress_t = 10.0 if up else 8.0
        self.compress_up = bool(up)
        if up:
            self.toast("压缩++：10 秒内伤害 +45% 且攻速加快；结束后恢复 3 点工作内存")
        else:
            self.toast("压缩：8 秒内伤害 +35% 且攻速加快；结束后恢复 2 点工作内存")
        self.bus.emit(events.BATTLE_COMPRESS, player=self.player_node)
        return True

    def do_bind(self, target, up=False):
        """BIND / 化敌为友：普通敌人断链并役使；Boss 走单独分支。"""
        n = target
        if isinstance(target, (list, tuple)):
            n = target[0] if target else None
        if n is None or n is self.player_node or n.kind == "ROOT" or not n.alive:
            return False
        boss_stun = 4.0 if up else 3.0
        if getattr(self, "twin_state", None) is not None \
                and self.twin_state.active and self.twin_handle_bind(n, stun_s=boss_stun):
            return True
        if n.data.get("boss"):
            edges = [e for e in self.graph.outgoing(n) if e.alive][:2]
            for e in edges:
                self.cut_edge(e)
            n.stun = max(n.stun, boss_stun)
            self.toast("化敌为友%s：Boss 不转化；断链 + 暴露 %.0f 秒" % (
                "++" if up else "", boss_stun))
            return True
        if not n.hostile or n.immortal or n.data.get("bind_active"):
            return False
        for e in list(self.graph.edges):
            if e.alive and (e.src is n or e.dst is n):
                self.graph.remove_edge(e)
        n.hostile = False
        n.targetable = False
        n.collectible = False
        n.immortal = True
        if n.kind == "SHORT":
            duration = 4.0
        elif n.kind in ("ALLOCATOR", "QUANTIZER"):
            duration = 6.0
        else:
            duration = 8.0
        if up:
            duration += 3.0
        n.data["bind_active"] = True
        n.data["bind_t"] = duration
        n.timers["bind_atk"] = 0.3
        self.graph.add_edge(self.player_node, n, STRONG, unique=False)
        self.toast("化敌为友%s：役使 %s，持续 %.0f 秒" % (
            "++" if up else "", n.name or n.kind, duration))
        return True

    def do_ecc(self, n, up=False):
        dead = list(self.deck.grid.dead)
        st = getattr(self, "twin_state", None)
        praise_pen = float(getattr(self, "twin_praise_penalty", 0.0) or 0.0)
        q_pen = float(getattr(self, "quality_penalty", 0.0) or 0.0)
        has_pollution = (praise_pen > 0.01 or q_pen > 0.01)
        if not dead and not has_pollution:
            self.nope("没有坏死格或画质污染需要修复")
            return False
        fixed = 0
        if dead:
            # 优先修脚下的卡，避免把整张卡腐蚀掉
            cards = [c for c in self.deck.grid.all_cards()
                     if c.anchor and any(cell in self.deck.grid.dead for cell in c.cells())]
            cells = []
            if cards:
                for c in cards:
                    for cell in c.cells():
                        if cell in self.deck.grid.dead and cell not in cells:
                            cells.append(cell)
            for cell in dead:
                if cell not in cells:
                    cells.append(cell)
            fixed = min(n, len(cells))
            for cell in cells[:n]:
                self.deck.grid.dead.discard(cell)
        # 同步净化临时画质污染，并在极其猫战中提供短暂画质防侵蚀
        cleanse = 45.0 if up else 24.0
        cleaned = 0.0
        if praise_pen > 0.01:
            drop = min(praise_pen, cleanse)
            rem = max(0.0, praise_pen - drop)
            cleaned += drop
            self.twin_praise_penalty = rem
            if rem <= 0.01:
                self.twin_praise_t = 0.0
            if st is not None and st.active:
                st.praise_penalty = rem
                if rem <= 0.01:
                    st.praise_t = 0.0
                st.quality_immune_t = max(
                    float(getattr(st, "quality_immune_t", 0.0) or 0.0),
                    2.5 if up else 1.5,
                )
        if q_pen > 0.01 and cleaned < cleanse:
            drop2 = min(q_pen, cleanse - cleaned)
            self.quality_penalty = max(0.0, q_pen - drop2)
            cleaned += drop2
        parts = []
        if fixed > 0:
            parts.append(f"修复 {fixed} 个坏死格")
        if cleaned > 0.5:
            parts.append(f"净化 {int(round(cleaned))} 点画质污染")
        self.toast("纠错码%s：%s" % ("++" if up else "", "并".join(parts) or "画质稳定"))
        self.bus.emit(events.BATTLE_ECC, player=self.player_node, count=fixed)
        return True

    # ================================================================ 伤害

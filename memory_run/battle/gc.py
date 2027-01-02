# -*- coding: utf-8 -*-
from .deps import *
from .objective import TIMED_MODES, CORE_MODES
from memory_run.content.card_defs import SKILL_DAMAGE_SPECS

class GcMixin:
    def apply_damage(self, n, dmg, color=WHITE, source=None, nonlethal=False,
                     can_crit=None, crit_rate_bonus=0.0, crit_dmg_bonus=0.0):
        if n is None or not n.alive:
            return
        if n.kind == "ROOT":
            return
        if getattr(self, "final_state", None) is not None:
            final_dmg = self.final_damage_pre(n, dmg, source=source)
            if final_dmg is None:
                return
            dmg = final_dmg
        if getattr(self, "twin_state", None) is not None \
                and self.twin_state.active:
            twin_dmg = self.twin_damage_pre(n, dmg, source=source)
            if twin_dmg is None:
                return
            dmg = twin_dmg
        if n.data.get("boss") == "refstorm" and hasattr(self, "refstorm_damage_mult"):
            dmg *= self.refstorm_damage_mult(n)
        if hasattr(self, "captcha_damage_pre"):
            dmg = self.captcha_damage_pre(n, dmg, source=source)
        if hasattr(self, "grok_damage_pre"):
            dmg = self.grok_damage_pre(n, dmg, source=source)
        record = (getattr(self, "deepseek_action", None) is not None
                  and n is not self.player_node and n.kind != "ROOT")
        before = n.hp if record else 0.0
        # GATE：锁越多减伤越高；没有锁时正常受伤。
        if n.kind == "GATE":
            locks = self.gate_lock_count(n)
            dmg *= (1.0, 0.7, 0.2)[min(2, locks)]
        # 过载是“玩家造成的所有伤害”，统一放在伤害入口，不能只加 WRITE。
        if self.run.has("overload") and self.quality() < 50:
            dmg *= 1.15
        if n.data.get("weak_mark"):
            dmg *= 1.35
        if n.data.get("fracture", 0):
            dmg *= 1.0 + 0.08 * int(n.data["fracture"])
        if n.data.get("vuln_t", 0) > 0:
            dmg *= 1.25
        if float(n.data.get("dangling_t", 0.0) or 0.0) > 0.0:
            dmg *= 1.0 + float(n.data.get("dangling_bonus", 0.25) or 0.25)
        if float(n.data.get("corrode_vuln_t", 0.0) or 0.0) > 0.0:
            dmg *= 1.0 + float(n.data.get("corrode_vuln_bonus", 0.20) or 0.20)
        if float(getattr(self, "timestop_t", 0.0) or 0.0) > 0.0 \
                and float(getattr(self, "timestop_crit_bonus", 0.0) or 0.0) > 0.0:
            dmg *= 1.0 + float(self.timestop_crit_bonus)
        if n.data.get("shield_t", 0) > 0:
            dmg *= 0.55
            self.bus.emit(events.BATTLE_SHIELD_ABSORB, node=n)
        if n.data.get("boss") == "gc" and any(
                p.alive and p.kind == "PYLON" for p in self.graph.nodes):
            self.bus.emit(events.BATTLE_DAMAGE, node=n, dmg=dmg,
                          color=DIM, mode="immune", shielded=False)
            return
        shielded = False
        if n.data.get("boss") == "auditor" and self.quality() < 75.0:
            q = self.quality()
            dmg *= max(0.2, 1.0 - (75.0 - q) * 0.04)
            shielded = True
        _SOURCE_ARCH = {
            "mark_null": "gc", "cascade_arc": "gc", "full_gc": "gc", "slice": "gc",
            "strike": "write", "overdrive": "write",
            "lossy": "quality", "bitcrush": "quality", "defrag": "quality",
            "overdue": "quality", "boom": "quality",
            "corrode": "control", "aegis_bash": "control", "stasis": "control",
            "thorns": "control", "reflect": "control",
        }
        is_card_src = bool(self.plugin_card_context()) or source in _SOURCE_ARCH
        if is_card_src and hasattr(self, "rogue_card_mult"):
            dmg *= self.rogue_card_mult()
        if is_card_src and float(getattr(self, "bitcrush_t", 0.0) or 0.0) > 0.0:
            dmg *= 1.0 + float(getattr(self, "bitcrush_bonus", 0.25) or 0.25)
        rift_mult = float(getattr(self, "mutator_dmg_mult", 1.0) or 1.0)
        if rift_mult > 1.0:
            dmg *= rift_mult
        # 暴击判定：依据 SKILL_DAMAGE_SPECS 统一规则（直伤/爆发可暴击，DOT/反伤/环境/测试源不暴击）
        spec = SKILL_DAMAGE_SPECS.get(source) if source else None
        allow_crit = bool(spec.get("can_crit", False)) if can_crit is None and spec is not None else bool(can_crit)
        is_crit = False
        if allow_crit and dmg > 0.0 and n is not self.player_node:
            spec_cr = float(spec.get("bonus_crit_rate", 0.0)) if spec else 0.0
            spec_cd = float(spec.get("bonus_crit_dmg", 0.0)) if spec else 0.0
            raw_cr = (self.battle_crit_rate(bonus=spec_cr + float(crit_rate_bonus or 0.0))
                      if hasattr(self, "battle_crit_rate") else 0.0)
            cr = clamp(raw_cr, 0.0, 1.0)
            rng = getattr(self, "_crit_rng", None)
            roll = rng.random() if rng is not None else 1.0
            if cr >= 1.0 or roll < cr:
                is_crit = True
                cd = (self.battle_crit_dmg(bonus=spec_cd + float(crit_dmg_bonus or 0.0),
                                           raw_crit_rate=raw_cr)
                      if hasattr(self, "battle_crit_dmg") else 1.65)
                dmg *= cd
                self.battle_crit_count = int(getattr(self, "battle_crit_count", 0)) + 1
        if hasattr(self, "plugin_stat"):
            context = self.plugin_card_context()
            if "card_archetype" not in context and source in _SOURCE_ARCH:
                context["card_archetype"] = _SOURCE_ARCH[source]
            context["enemy_kind"] = n.kind
            context["crit"] = is_crit
            # 即时卡牌伤害有结算上下文；腐蚀/倒计时/析构等延迟卡牌伤害
            # 结算时上下文已结束，用来源标记继续吃 card_damage。
            if is_card_src:
                dmg = self.plugin_stat("card_damage", dmg, context)
            dmg = self.plugin_stat("all_damage", dmg, context)
            # 经济转战力插件（如金流核芯）：按当前持有碎片数放大全伤害（上限 +80%）
            shard_pct = float(self.plugin_stat("shard_damage_pct", 0.0, context) or 0.0)
            if shard_pct > 0.0:
                shards_n = max(0, int(getattr(self.run, "shards", 0) or 0))
                dmg *= 1.0 + min(0.80, shards_n * shard_pct)
        if is_crit and hasattr(self, "plugin_hook"):
            self.plugin_hook("BATTLE_CRIT_HIT", {
                "target_uid": n.uid, "enemy_kind": n.kind,
                "dmg": dmg, "source": source,
            })
        if dmg > float(getattr(self, "battle_max_hit", 0.0) or 0.0):
            self.battle_max_hit = float(dmg)
        # 应用层：数值护盾先吸收伤害；旧敌人没有 shield_hp，不受影响。
        shield_hp = float(n.data.get("shield_hp", 0.0) or 0.0)
        if shield_hp > 0.0 and dmg > 0.0:
            absorbed = min(shield_hp, dmg)
            n.data["shield_hp"] = max(0.0, shield_hp - absorbed)
            dmg -= absorbed
            n.hit_flash = 1.0
            self.bus.emit(events.BATTLE_SHIELD_ABSORB, node=n)
            if dmg <= 0.0:
                self.bus.emit(events.BATTLE_DAMAGE, node=n, dmg=absorbed,
                              color=color, mode="shielded", shielded=True,
                              crit=is_crit)
                return
        if nonlethal:
            # DeepSeek 跟班的自动冲撞不致命：最高只打到 1 HP，不走击杀/分裂。
            if n.alias is not None:
                return
            dmg = min(dmg, max(0.0, n.hp - 1.0))
            if dmg <= 0.0:
                return
        if n.alias:
            pool = n.alias
            if self.run.has("cow") and not pool.cow_used and dmg < n.hp:
                # 写时复制：第一次伤害只落在被击中的成员身上，不立刻同步血池。
                pool.cow_used = True
                n.hp -= dmg
                pool.hp = max(0.0, pool.hp - dmg)
                n.hit_flash = 1.0
                self.bus.emit(events.BATTLE_DAMAGE, node=n, dmg=dmg,
                              color=color, mode="alias", shielded=shielded,
                              crit=is_crit)
                return
            pool.hp -= dmg
            pool.sync()
            n.hit_flash = 1.0
            self.bus.emit(events.BATTLE_DAMAGE, node=n, dmg=dmg,
                          color=color, mode="alias", shielded=shielded,
                          crit=is_crit)
            if pool.hp <= 0:
                self.kill_pool(pool)
            return
        n.hp -= dmg
        n.hit_flash = 1.0
        self.stats["dmg"] += dmg
        self.run.stats["dmg"] += dmg
        if record and n.hp < before:
            self.deepseek_action.append((n, before, n.hp))
        self.bus.emit(events.BATTLE_DAMAGE, node=n, dmg=dmg, color=color,
                      mode="shielded" if shielded else "normal",
                      shielded=shielded, crit=is_crit)
        if getattr(self, "final_state", None) is not None:
            if self.final_damage_after(n, source=source):
                return
        if getattr(self, "twin_state", None) is not None \
                and self.twin_state.active:
            if self.twin_damage_after(n, source=source):
                return
        if n.hp <= 0:
            self.kill_node(n, source=source)

    def kill_pool(self, pool):
        members = list(pool.alive_members())
        pool.clear()
        self.aliases = [a for a in self.aliases if a is not pool]
        if pool is self.alias_pool:
            self.alias_pool = None
        # 同帧优先级：若玩家在别名池中，先判玩家死亡，避免先杀敌人触发清场胜利。
        self._defer_clear = getattr(self, "_defer_clear", 0) + 1
        try:
            if any(m is self.player_node for m in members):
                if not self.try_ref_revive("alias"):
                    self.die("alias")
            for m in members:
                if m is not self.player_node and m.alive:
                    self.kill_node(m, source="alias")
        finally:
            self._defer_clear = max(0, getattr(self, "_defer_clear", 1) - 1)
        self.bus.emit(events.BATTLE_ALIAS_POOL_KILLED)
        self.check_clear()

    def _queue_destructor(self, n, x, y, kind):
        """析构器统一入口：普通死亡和 GC 都必须走异常捕获判定。"""
        dtor = (n.data.get("destructor") and
                not n.data.get("cast_stripped")) or kind == "BOMB"
        if not dtor:
            return
        if self.run.has("exception") and not self.exception_used:
            self.exception_used = True
            self.pending_explosions.append((x, y, ws(150), 0, "exception"))
            self.toast("异常捕获：第一次析构伤害被吃掉")
        else:
            self.pending_explosions.append((x, y, ws(160), 26, "dtor"))

    def kill_node(self, n, source=None):
        if n is None or not n.alive or n.data.get("_death_handled"):
            return
        if n is self.player_node:
            self.die("self")
            return
        # 先标记已进入死亡结算并置 alive=False，彻底杜绝分裂爆裂触发反伤护盾/LINK 分摊
        # 导致同一节点重入 kill_node 无限叠加分裂子体！
        n.data["_death_handled"] = True
        n.alive = False
        self.note_marked_damage_kill(n, source=source)
        if getattr(self, "final_state", None) is not None:
            self.final_on_node_killed(n, source=source)
        if hasattr(self, "refstorm_on_node_killed"):
            self.refstorm_on_node_killed(n)
        if hasattr(self, "captcha_on_node_killed"):
            self.captcha_on_node_killed(n)
        if hasattr(self, "grok_on_node_killed"):
            self.grok_on_node_killed(n)
        if hasattr(self, "deepseek_note_kill"):
            self.deepseek_note_kill(n)
        x, y, kind = n.x, n.y, n.kind
        self.handle_enemy_death(n, source)
        self._queue_destructor(n, x, y, kind)
        self.graph.remove_node(n)
        if getattr(self, "twin_state", None) is not None:
            self.twin_on_node_killed(n, source=source)
        if hasattr(self, "cleanup_split_debris"):
            self.cleanup_split_debris()
        self.clock.add_hitstop(0.015)
        if n.data.get("boss"):
            self.clock.slow(0.28, 0.9)
        self.bus.emit(events.BATTLE_NODE_KILLED, node=n, source=source)
        self.plugin_hook("BATTLE_NODE_KILLED", {
            "target_uid": n.uid, "enemy_kind": kind, "source": source,
        })
        self.note_erase(n, source)
        # 非剪线（硬用 WRITE / LOSSY）击杀 Boss 或高血精英时，有概率发生内存泄漏（坏死格 +1）；
        # 单场最多触发 2 次，避免高血量环境前期坏死格失控；优先用 CUT 剪线触发 GC 击杀则完全不烧格。
        write_leaks = int(getattr(self, "_write_leak_count", 0) or 0)
        if source in ("write", "lossy") and not self.run.has("inline") and write_leaks < 2 and \
                (n.data.get("boss") or n.max_hp >= 180 or self.run.rng.random() < 0.08):
            if self.run.add_dead_cells(1):
                self._write_leak_count = write_leaks + 1
                self.bus.emit(events.BATTLE_LEAK, node=n)
        self.gc_dirty = True
        self.resolve_gc()

    def note_erase(self, n, source=None):
        self.erase_streak += 1
        self.streak_t = 3.0 if self.run.has_rule("window") else 2.0
        self.run.stats["gc"] += 1
        self.stats["gc"] += 1
        score = 60 * self.erase_streak
        self.run.score += score
        self.bus.emit(events.BATTLE_SCORE, node=n, score=score)
        if self.erase_streak >= 3 and 3 not in self.cascade_marks:
            self.cascade_marks.add(3)
            self.work_used = max(0.0, self.work_used - 1)
            self.bus.emit(events.BATTLE_CASCADE, tier=3, player=self.player_node)
        if self.erase_streak >= 5 and 5 not in self.cascade_marks:
            self.cascade_marks.add(5)
            self.work_used = max(0.0, self.work_used - 2)
            self.draw_one()
            self.bus.emit(events.BATTLE_CASCADE, tier=5, player=self.player_node)
        if self.erase_streak >= 8 and 8 not in self.cascade_marks:
            self.cascade_marks.add(8)
            self.gc_dirty = True
            self.extra_gc = True
            self.clock.slow(0.35, 0.55)
            self.bus.emit(events.BATTLE_CASCADE, tier=8, player=self.player_node)

    def explode(self, x, y, rad, dmg, color=GOLD, hit_player=True):
        hit = set()
        for n in list(self.graph.hostiles()):
            if not n.alive:
                continue
            if n.alias:
                if n.alias.gid in hit:
                    continue
                hit.add(n.alias.gid)
            d = vdist(n.x, n.y, x, y)
            if d <= rad + n.r * 0.5:
                self.apply_damage(n, dmg * (1 - 0.35 * d / rad), color,
                                  source="lossy" if dmg > 40 else "boom")
        if hit_player:
            d = vdist(self.player_node.x, self.player_node.y, x, y)
            if d <= rad and self.dash_t <= 0:
                self.damage_player(dmg * 0.25 * (1 - d / rad))
        self.bus.emit(events.BATTLE_EXPLODE, x=x, y=y, radius=rad,
                      color=color, dud=False)

    def flush_explosions(self):
        while self.pending_explosions:
            x, y, rad, dmg, kind = self.pending_explosions.pop(0)
            if dmg > 0:
                self.explode(x, y, rad, dmg, GOLD)
            else:
                self.bus.emit(events.BATTLE_EXPLODE, x=x, y=y, radius=rad,
                              color=GREEN, dud=True)

    def shock_radius(self, n, count, max_depth):
        """按当前子树大小和深度缩放；清掉子节点后半径会下降。"""
        base = n.r * 4.5
        radius = base * (1.0 + 0.85 * count + 1.0 * max_depth)
        return min(wf(780.0), radius)

    def shock_damage(self, count, max_depth, dist, radius):
        base = 4.0 + min(12.0, 0.9 * count + 2.0 * max_depth)
        falloff = max(0.35, 1.0 - 0.65 * dist / max(1.0, radius))
        return base * falloff

    def apply_shockwave(self, n, count, max_depth):
        radius = self.shock_radius(n, count, max_depth)
        dist = vdist(n.x, n.y, self.player_node.x, self.player_node.y)
        color = WHITE if radius > wf(500) else CYAN
        # GC 环本身就是冲击波：从节点半径扩到冲击半径
        self.bus.emit(events.BATTLE_GC_SHOCKWAVE, node=n, radius=radius,
                      color=color, big=radius > wf(360))
        if self.state != "playing" or dist > radius or self.dash_t > 0:
            self.plugin_hook("BATTLE_GC_SHOCKWAVE", {
                "target_uid": n.uid, "enemy_kind": n.kind,
                "radius": radius, "hit": False,
            })
            return
        dmg = self.shock_damage(count, max_depth, dist, radius)
        self.damage_player(dmg)
        added = bool(self.run.add_dead_cells(1)) if count >= 3 else False
        self.bus.emit(events.BATTLE_SHOCK_HIT, player=self.player_node,
                      dmg=dmg, color=color, corrupt=added)
        self.plugin_hook("BATTLE_GC_SHOCKWAVE", {
            "target_uid": n.uid, "enemy_kind": n.kind,
            "radius": radius, "hit": True, "dmg": dmg,
        })

    def resolve_gc(self):
        if not self.gc_dirty:
            return
        if self._resolving:
            return
        self._resolving = True
        self.gc_dirty = False
        self.gc_cascade_count = 0
        try:
            for _ in range(120):
                if self.run.has("tail_rec") and self.gc_cascade_count >= 3:
                    # 尾递归：本次级联只处理前 3 个对象，剩下的留到下次 GC。
                    self.gc_dirty = False
                    self.extra_gc = False
                    break
                victim = None
                for n in self.graph.nodes:
                    if not n.alive or n is self.player_node or n.kind == "ROOT":
                        continue
                    if not n.collectible or n.immortal:
                        continue
                    if self.graph.refcount(n) == 0:
                        victim = n
                        break
                if victim is None:
                    self.flush_explosions()
                    if self.gc_dirty:
                        self.gc_dirty = False
                        continue
                    break
                self.gc_erase(victim)
            if self.extra_gc:
                self.extra_gc = False
                self.gc_dirty = True
        finally:
            self._resolving = False
        if self.gc_dirty:
            self.resolve_gc()
        self.check_clear()

    def gc_erase(self, n):
        if n is None or n.data.get("_death_handled"):
            return
        n.data["_death_handled"] = True
        n.alive = False
        x, y, kind = n.x, n.y, n.kind
        count, max_depth = self.graph.subtree_stats(n)
        self.note_marked_damage_kill(n, source="gc")
        if hasattr(self, "deepseek_note_kill"):
            self.deepseek_note_kill(n)
        self.handle_enemy_death(n, "gc")
        self._queue_destructor(n, x, y, kind)
        self.graph.remove_node(n)
        if hasattr(self, "cleanup_split_debris"):
            self.cleanup_split_debris()
        self.gc_cascade_count += 1
        self.apply_shockwave(n, count, max_depth)
        self.clock.add_hitstop(0.012)
        self.bus.emit(events.BATTLE_GC_ERASED, node=n)
        if hasattr(self, "trigger_cascade_echo"):
            self.trigger_cascade_echo(origin=(x, y))
        self.note_erase(n, source="gc")
        self.plugin_hook("BATTLE_NODE_KILLED", {
            "target_uid": n.uid, "enemy_kind": kind, "source": "gc",
        })
        self.gc_dirty = True

    def check_clear(self):
        if getattr(self, "_defer_clear", 0) > 0:
            return
        if self.state not in ("playing", "intro"):
            return
        # 同帧最高优先级：玩家死亡判负 > 超时判负 > 核心击破/清场胜利。
        if self.hp <= 0 or (self.player_node is not None and not self.player_node.alive):
            if not self.try_ref_revive("hp"):
                self.die("hp")
                return
        if getattr(self, "final_state", None) is not None and \
                self.final_state.active:
            return
        if getattr(self, "twin_state", None) is not None \
                and self.twin_state.active:
            return
        trial = getattr(self, "special_trial", None)
        if trial is not None and trial.get("active"):
            if trial.get("completed"):
                trial["active"] = False
                self.projectiles.clear()
                self.objective_win()
            return
        objective = getattr(self, "objective", None) or {"mode": "ANNIHILATE"}
        mode = objective.get("mode", "ANNIHILATE")
        # 同帧第二优先级：限时模式下时间归零（含同帧核心刚死）一律判超时失败。
        if mode in TIMED_MODES:
            limit = objective.get("time_limit_s")
            if limit is not None and self.time >= float(limit) - 1e-9:
                self.objective_fail("timeout")
                return
        if mode in CORE_MODES:
            # 核心破坏不要求清完非核心；只检查所有指定核心是否已无存活/待刷目标。
            if not self.objective_core_alive():
                self.objective_win()
                return
            # 若本波核心已清完（或全场敌对已清空）而后续波次仍有核心，则触发下一波倒计时，避免软锁。
            if self.extra_waves and self.wave_wait <= 0:
                live_cores = self.objective_live_core_count()
                any_hostile = any(
                    n.alive and n.hostile and n.kind != "ROOT"
                    for n in self.graph.nodes
                )
                if live_cores == 0 or not any_hostile:
                    nxt = self.extra_waves[0]
                    self.wave_wait = max(0.2, float(nxt.get("wait", 1.5)))
            return
        for n in self.graph.nodes:
            if not n.alive or not n.hostile or n.kind == "ROOT":
                continue
            return
        if self.extra_waves:
            if self.wave_wait <= 0:
                nxt = self.extra_waves[0]
                self.wave_wait = max(0.2, float(nxt.get("wait", 1.5)))
            return
        self.objective_win()

    # ================================================================ 战斗更新

# -*- coding: utf-8 -*-
from .deps import *

class PlayerMixin:
    WRITE_POWER = 11.0
    WRITE_INTERVAL = 0.44

    def player_is_stunned(self):
        return getattr(self, "player_stun", 0.0) > 0.0

    def update_player(self, dt, inp):
        if self.iframe > 0:
            self.iframe -= dt
        if self.hurt_flash > 0:
            self.hurt_flash -= dt
        if self.spawn_flash > 0:
            self.spawn_flash -= dt
        if self.compress_t > 0:
            self.compress_t -= dt
            if self.compress_t <= 0:
                recover = 3.0 if self.compress_up else 2.0
                self.compress_t = 0.0
                self.compress_up = False
                self.work_used = max(0.0, self.work_used - recover)
        if self.slow_t > 0:
            self.slow_t -= dt
        if self.write_cd > 0:
            self.write_cd -= dt
        if self.dash_t > 0:
            self.dash_t -= dt
            self.iframe = max(self.iframe, 0.12)
        if self.dash_cd > 0:
            self.dash_cd -= dt
        mvx = inp.get("mvx", 0)
        mvy = inp.get("mvy", 0)
        dash_allowed = True
        sp = self.speed * (float(getattr(self, "regen_speed_mult", 1.0) or 1.0)
                           if self.regen_t > 0 else 1.0)
        # 自动巡航芯（PLG_UNATTENDED）：真正接管移动，上下巡航 + 智能微调避弹，并禁用手动移动与冲刺
        move_spec = self.plugin_movement_spec() if hasattr(self, "plugin_movement_spec") else None
        if isinstance(move_spec, dict) and move_spec.get("mode") == "auto_patrol":
            if move_spec.get("disable_dash", True):
                dash_allowed = False
            sp *= max(0.25, float(move_spec.get("speed_scale", 0.6) or 0.6))
            pdir = float(getattr(self, "_autopilot_dir", 1.0) or 1.0)
            margin_y = ws(64)
            if self.player_node.y <= PLAY.y + margin_y:
                pdir = 1.0
            elif self.player_node.y >= PLAY.bottom - margin_y:
                pdir = -1.0
            self._autopilot_dir = pdir
            # 水平维持在场地偏左/中央舒适安全带，遇附近敌弹自动微幅侧闪
            band = ws(float(move_spec.get("band_design_px", 60.0) or 60.0))
            home_x = getattr(self, "_autopilot_home_x", None)
            if home_x is None:
                home_x = clamp(self.player_node.x, PLAY.x + ws(140), PLAY.right - ws(140))
                self._autopilot_home_x = home_x
            ax, ay = 0.0, pdir
            dx_home = home_x - self.player_node.x
            if abs(dx_home) > band:
                ax += 0.65 if dx_home > 0 else -0.65
            # 简易避弹排斥力，避免巡航纯站桩吃弹
            dodge_r = ws(135)
            for p in getattr(self, "projectiles", ()):
                dxp = self.player_node.x - p.x
                dyp = self.player_node.y - p.y
                dp = math.hypot(dxp, dyp)
                if 1.0 < dp < dodge_r:
                    w = (dodge_r - dp) / dodge_r
                    ax += (dxp / dp) * w * 1.4
                    ay += (dyp / dp) * w * 1.4
            mvx, mvy = ax, ay
        if getattr(self, "player_stun", 0.0) > 0:
            self.player_stun = max(0.0, self.player_stun - dt)
            mvx = 0
            mvy = 0
        l = math.hypot(mvx, mvy)
        if l > 1e-6:
            mvx /= l
            mvy /= l
        self.player_node.vx = approach(getattr(self.player_node, "vx", 0.0),
                                       mvx * sp, wf(2600) * dt)
        self.player_node.vy = approach(getattr(self.player_node, "vy", 0.0),
                                       mvy * sp, wf(2600) * dt)
        self.player_node.x += self.player_node.vx * dt
        self.player_node.y += self.player_node.vy * dt
        if dash_allowed and inp.get("dash") and self.dash_cd <= 0 \
                and not self.player_is_stunned():
            self.dash_cd = 1.8
            self.dash_t = 0.16
            dx = self.mouse[0] - self.player_node.x
            dy = self.mouse[1] - self.player_node.y
            d = math.hypot(dx, dy) or 1
            self.player_node.x += dx / d * ws(150)
            self.player_node.y += dy / d * ws(150)
            self.bus.emit(events.BATTLE_DASH, player=self.player_node,
                          start=(self.player_node.x - dx / d * ws(140),
                                 self.player_node.y - dy / d * ws(140)),
                          end=(self.player_node.x, self.player_node.y))
        margin = ws(16)
        self.player_node.x = clamp(self.player_node.x, PLAY.x + margin,
                                   PLAY.right - margin)
        self.player_node.y = clamp(self.player_node.y, PLAY.y + margin,
                                   PLAY.bottom - margin)
        # 玩家不能穿过敌人
        for n in self.graph.hostiles():
            d = vdist(self.player_node.x, self.player_node.y, n.x, n.y)
            rr = PLAYER_R + n.r
            if 0.01 < d < rr:
                push = (rr - d)
                self.player_node.x += (self.player_node.x - n.x) / d * push
                self.player_node.y += (self.player_node.y - n.y) / d * push

    def update_work(self, dt):
        if self.work_used < 0.0:
            self.work_used = 0.0
        if self.work_used > 0:
            scale = getattr(self, "recharge_mult", 4.0) if self.recharge_t > 0 else 1.0
            if hasattr(self, "plugin_stat"):
                scale *= max(0.25, float(self.plugin_stat("work_regen_rate", 1.0, {})))
            self.work_used = max(0.0, self.work_used
                                 - dt * scale / max(0.01, self.work_regen))

    def update_status(self, dt):
        if self.banner_t > 0:
            self.banner_t -= dt
        if self.toast_t > 0:
            self.toast_t -= dt
        if getattr(self, "ref_revive_flash", 0.0) > 0:
            self.ref_revive_flash = max(0.0, float(self.ref_revive_flash) - dt)
        if self.run.girl_id == "deepseek" and not self.deepseek_ready:
            self.deepseek_t = max(0.0, self.deepseek_t - dt)
            if self.deepseek_t <= 0:
                self.deepseek_ready = True
                self.bus.emit(events.BATTLE_DEEPSEEK_READY,
                              player=self.player_node, t=self.time)
        if self.recharge_t > 0:
            self.recharge_t = max(0.0, self.recharge_t - dt)
            if self.recharge_t <= 0.0:
                self.recharge_mult = 4.0
        if self.timestop_t > 0:
            self.timestop_t = max(0.0, self.timestop_t - dt)
            if self.timestop_t <= 0.0:
                self.timestop_boss_cutoff = 1.5
                self.timestop_crit_bonus = 0.0
        if self.player_shield_t > 0:
            self.player_shield_t = max(0.0, self.player_shield_t - dt)
            if self.player_shield_t <= 0:
                self.player_shield = 0.0
                self.shield_thorns = 0.0
        if self.regen_t > 0:
            self.regen_tick += dt
            while self.regen_tick >= 1.0 and self.regen_t > 0:
                self.regen_tick -= 1.0
                self.hp = min(self.max_hp, self.hp + self.regen_rate)
                self.run.hp = max(0.0, self.hp)
            self.regen_t = max(0.0, self.regen_t - dt)
            if self.regen_t <= 0.0:
                self.regen_speed_mult = 1.0
        if getattr(self, "overclock_t", 0.0) > 0:
            self.overclock_t = max(0.0, self.overclock_t - dt)
            if self.overclock_t <= 0.0:
                self.overclock_stacks = 0
        if getattr(self, "multicast_t", 0.0) > 0:
            self.multicast_t = max(0.0, self.multicast_t - dt)
        if getattr(self, "cascade_echo_t", 0.0) > 0:
            self.cascade_echo_t = max(0.0, self.cascade_echo_t - dt)
        if getattr(self, "bitcrush_t", 0.0) > 0:
            self.bitcrush_t = max(0.0, self.bitcrush_t - dt)
            if self.bitcrush_t <= 0.0:
                self.bitcrush_q_pen = 0.0
        self.quality_drain = 0.0
        for n in self.graph.nodes:
            if n.alive and n.kind == "QUANTIZER":
                self.quality_drain += 10.0
            if n.alive:
                weak = any(e.alive and e.dst is n and e.kind == WEAK
                           for e in self.graph.edges)
                if weak and self.run.has("weak_net"):
                    n.data["weak_seen"] = True
                n.data["weak_mark"] = (
                    weak or
                    (self.run.has("weak_net") and n.data.get("weak_seen", False)) or
                    n.data.get("weak_forced", False))
                if n.data.get("shield_t", 0) > 0:
                    n.data["shield_t"] = max(0.0, n.data["shield_t"] - dt)
                    if n.data["shield_t"] <= 0:
                        self.bus.emit(events.BATTLE_SHIELD_BREAK, node=n)
            if n.stun > 0:
                n.stun -= dt
            if n.hit_flash > 0:
                n.hit_flash -= dt
            n.spin += dt
            if n.born_anim > 0:
                n.born_anim = max(0.0, n.born_anim - dt)
            if n.data.get("cast_disable", 0) > 0:
                n.data["cast_disable"] -= dt
            if n.data.get("enrage_t", 0) > 0:
                n.data["enrage_t"] = max(0.0, n.data["enrage_t"] - dt)
            if n.data.get("corrode_slow_t", 0) > 0:
                n.data["corrode_slow_t"] = max(0.0, n.data["corrode_slow_t"] - dt)
                if n.data["corrode_slow_t"] <= 0.0:
                    n.data["corrode_slow_mult"] = 1.0
            if n.data.get("corrode_vuln_t", 0) > 0:
                n.data["corrode_vuln_t"] = max(0.0, n.data["corrode_vuln_t"] - dt)
                if n.data["corrode_vuln_t"] <= 0.0:
                    n.data["corrode_vuln_bonus"] = 0.0
            if n.data.get("dangling_t", 0) > 0:
                n.data["dangling_t"] = max(0.0, n.data["dangling_t"] - dt)
                if n.data["dangling_t"] <= 0.0:
                    n.data["dangling_bonus"] = 0.0
                    n.data["dangling_burst"] = 0.0

    def update_zones(self, dt):
        for z in list(self.area_zones):
            z["t"] -= dt
            z["tick"] -= dt
            # 腐蚀区附带持续减速与区域易伤；断点陷阱对已减速目标触发冻结爆裂
            if z.get("kind") == "corrode":
                slow_mult = float(z.get("slow_mult", 0.65))
                vuln_bonus = float(z.get("vuln_bonus", 0.20))
                for n in self.graph.hostiles():
                    if n.alive and vdist(n.x, n.y, z["x"], z["y"]) <= z["radius"] + n.r * 0.5:
                        n.data["corrode_slow_t"] = max(
                            float(n.data.get("corrode_slow_t", 0.0)), 0.35)
                        prev = float(n.data.get("corrode_slow_mult", 1.0))
                        n.data["corrode_slow_mult"] = min(prev, slow_mult)
                        n.data["corrode_vuln_t"] = max(
                            float(n.data.get("corrode_vuln_t", 0.0)), 0.35)
                        n.data["corrode_vuln_bonus"] = max(
                            float(n.data.get("corrode_vuln_bonus", 0.0)), vuln_bonus)
            elif z.get("kind") == "stasis":
                slow_mult = float(z.get("slow_mult", 0.55))
                snapped = z.setdefault("snapped", set())
                for n in list(self.graph.hostiles()):
                    if not n.alive or vdist(n.x, n.y, z["x"], z["y"]) > z["radius"] + n.r * 0.5:
                        continue
                    already_slowed = float(n.data.get("corrode_slow_t", 0.0) or 0.0) > 0.26
                    if already_slowed and n.uid not in snapped:
                        snapped.add(n.uid)
                        frz = 1.0 if n.data.get("boss") else float(z.get("freeze_s", 1.8))
                        n.stun = max(float(n.stun), frz)
                        self.apply_damage(n, float(z.get("dmg", 45.0)), PURPLE, source="stasis")
                    n.data["corrode_slow_t"] = max(
                        float(n.data.get("corrode_slow_t", 0.0)), 0.25)
                    n.data["corrode_slow_mult"] = min(
                        float(n.data.get("corrode_slow_mult", 1.0)), slow_mult)
                    self.apply_dangling(n, dur=4.0, bonus=0.25)
                if z["t"] <= 0:
                    self.area_zones.remove(z)
                continue
            hits = []
            while z["tick"] < -1e-9 and z["t"] > -0.02:
                z["tick"] += 0.5
                for n in list(self.graph.hostiles()):
                    if n.alive and vdist(n.x, n.y, z["x"], z["y"]) <= z["radius"] + n.r * 0.5:
                        before = n.hp
                        self.apply_damage(n, z["dmg"], z["color"], source="corrode")
                        if n.hp < before:
                            hits.append((n, before, n.hp))
            self.deepseek_try_deferred(z, hits)
            if z["t"] <= 0:
                self.area_zones.remove(z)

    def update_delayed(self, dt):
        for b in list(self.delayed_blasts):
            target = b.get("target")
            early_boom = False
            if target is not None and not b.get("twin_fixed"):
                if target.alive:
                    # 倒计时挂在敌人身上：爆炸中心跟随目标当前位置。
                    b["x"] = target.x
                    b["y"] = target.y
                elif b.get("kind") == "overdue":
                    # 目标提前死亡：立刻原地引爆形成连携！
                    early_boom = True
            b["t"] -= dt
            if b["t"] <= 0 or early_boom:
                hits = []
                low_q = bool(b.get("low_q")) or self.quality() < 75.0
                for n in list(self.graph.hostiles()):
                    if not n.alive:
                        continue
                    d = vdist(n.x, n.y, b["x"], b["y"])
                    if d <= b["radius"] + n.r * 0.5:
                        before = n.hp
                        self.apply_damage(
                            n, b["damage"] * (1 - 0.35 * d / b["radius"]),
                            GOLD, source="overdue")
                        if low_q and n.alive:
                            self.apply_dangling(n, dur=5.0, bonus=0.25)
                        if n.hp < before:
                            hits.append((n, before, n.hp))
                if low_q:
                    self.work_used = max(0.0, self.work_used - (2.0 if b.get("up") else 1.0))
                self.deepseek_try_deferred(b, hits)
                self.bus.emit(events.BATTLE_EXPLODE,
                              x=b["x"], y=b["y"], radius=b["radius"],
                              color=GOLD, dud=False)
                self.delayed_blasts.remove(b)

    # ------------------------------------------------------------ DeepSeek 深度思考
    DEEPSEEK_DAMAGE_KEYS = ("LOSSY", "STRIKE")

    def init_deepseek_whale(self):
        """初始化跟班在战斗世界中的锚点。只有 DeepSeek 拥有跟班。"""
        if self.run.girl_id != "deepseek" or self.player_node is None:
            return
        side = 1
        if self.player_node.x + DEEPSEEK_WHALE_FOLLOW_DIST \
                + DEEPSEEK_WHALE_EDGE_MARGIN > PLAY.right:
            side = -1
        elif self.player_node.x - DEEPSEEK_WHALE_FOLLOW_DIST \
                - DEEPSEEK_WHALE_EDGE_MARGIN < PLAY.left:
            side = 1
        self.deepseek_whale_side = side
        self.deepseek_whale_x = self.player_node.x + side * DEEPSEEK_WHALE_FOLLOW_DIST
        self.deepseek_whale_y = self.player_node.y + DEEPSEEK_WHALE_FOLLOW_Y
        self.deepseek_whale_vx = 0.0
        self.deepseek_whale_vy = 0.0
        self.deepseek_whale_phase = 0.0
        self.deepseek_whale_charging = False
        self.deepseek_whale_target = None

    def deepseek_whale_is_chasing(self):
        """兼容旧 dict 时间戳与 #199 之后的 float 时间戳。"""
        last = getattr(self, "deepseek_last_strike", None)
        if isinstance(last, dict):
            last = last.get("t")
        if last is None or isinstance(last, bool):
            return False
        try:
            last_t = float(last)
        except (TypeError, ValueError):
            return False
        return last_t > 0.0 and 0.0 <= self.time - last_t <= 0.45

    def update_deepseek_whale(self, dt):
        """跟班移动：跟随/游动；深度思考充满后自动冲撞一名敌人。"""
        if self.run.girl_id != "deepseek":
            return
        if self.deepseek_whale_x is None or self.deepseek_whale_y is None:
            self.init_deepseek_whale()
        if self.deepseek_whale_x is None:
            return
        if self.deepseek_ready:
            target = self.deepseek_whale_target
            if target is None or not target.alive or not target.targetable \
                    or target.hp <= 1.0 or target.alias is not None:
                target = self._deepseek_whale_pick_target()
                self.deepseek_whale_target = target
            if target is not None:
                self._deepseek_whale_charge_step(target, dt)
                return
        self.deepseek_whale_charging = False
        self.deepseek_whale_target = None
        p = self.player_node
        side = self.deepseek_whale_side
        if p.x + DEEPSEEK_WHALE_FOLLOW_DIST \
                + DEEPSEEK_WHALE_EDGE_MARGIN > PLAY.right:
            side = -1
        elif p.x - DEEPSEEK_WHALE_FOLLOW_DIST \
                - DEEPSEEK_WHALE_EDGE_MARGIN < PLAY.left:
            side = 1
        self.deepseek_whale_side = side
        self.deepseek_whale_phase = (
            self.deepseek_whale_phase + dt * DEEPSEEK_WHALE_WANDER_SPEED)
        amp = 0.0 if self.deepseek_whale_is_chasing() \
            else DEEPSEEK_WHALE_WANDER_RADIUS
        target_x = (p.x + side * DEEPSEEK_WHALE_FOLLOW_DIST
                    + math.cos(self.deepseek_whale_phase) * amp)
        target_y = (p.y + DEEPSEEK_WHALE_FOLLOW_Y
                    + math.sin(self.deepseek_whale_phase * 0.8) * amp * 0.55)
        dx = target_x - self.deepseek_whale_x
        dy = target_y - self.deepseek_whale_y
        max_speed = DEEPSEEK_WHALE_MAX_SPEED
        desired_vx = clamp(dx * DEEPSEEK_WHALE_GAIN, -max_speed, max_speed)
        desired_vy = clamp(dy * DEEPSEEK_WHALE_GAIN, -max_speed, max_speed)
        self.deepseek_whale_vx = approach(
            self.deepseek_whale_vx, desired_vx, DEEPSEEK_WHALE_ACCEL * dt)
        self.deepseek_whale_vy = approach(
            self.deepseek_whale_vy, desired_vy, DEEPSEEK_WHALE_ACCEL * dt)
        self.deepseek_whale_x += self.deepseek_whale_vx * dt
        self.deepseek_whale_y += self.deepseek_whale_vy * dt
        margin = DEEPSEEK_WHALE_EDGE_MARGIN
        self.deepseek_whale_x = clamp(
            self.deepseek_whale_x, PLAY.x + margin, PLAY.right - margin)
        self.deepseek_whale_y = clamp(
            self.deepseek_whale_y, PLAY.y + margin, PLAY.bottom - margin)

    def _deepseek_whale_pick_target(self):
        """自动冲撞选最近的可选中敌人；GC_CORE 有塔架时不受伤害，跳过它。"""
        candidates = []
        for n in self.graph.hostiles():
            if not n.alive or not n.targetable:
                continue
            if n.hp <= 1.0 or n.alias is not None:
                continue
            if n.data.get("boss") == "gc" and any(
                    p.alive and p.kind == "PYLON"
                    for p in self.graph.nodes):
                continue
            candidates.append(n)
        if not candidates:
            return None
        return min(candidates, key=lambda n: vdist(
            n.x, n.y, self.deepseek_whale_x, self.deepseek_whale_y))

    def _deepseek_whale_charge_step(self, target, dt):
        """充能结束后向目标加速；接触时结算一次非致命伤害。"""
        dx = target.x - self.deepseek_whale_x
        dy = target.y - self.deepseek_whale_y
        d = math.hypot(dx, dy)
        hit_r = target.r + DEEPSEEK_WHALE_CHARGE_RADIUS
        if d <= hit_r:
            self._deepseek_whale_strike(target)
            return
        desired_vx = dx / d * DEEPSEEK_WHALE_CHARGE_SPEED
        desired_vy = dy / d * DEEPSEEK_WHALE_CHARGE_SPEED
        self.deepseek_whale_vx = approach(
            self.deepseek_whale_vx, desired_vx,
            DEEPSEEK_WHALE_CHARGE_ACCEL * dt)
        self.deepseek_whale_vy = approach(
            self.deepseek_whale_vy, desired_vy,
            DEEPSEEK_WHALE_CHARGE_ACCEL * dt)
        self.deepseek_whale_charging = True
        self.deepseek_whale_x += self.deepseek_whale_vx * dt
        self.deepseek_whale_y += self.deepseek_whale_vy * dt
        margin = DEEPSEEK_WHALE_EDGE_MARGIN
        self.deepseek_whale_x = clamp(
            self.deepseek_whale_x, PLAY.x + margin, PLAY.right - margin)
        self.deepseek_whale_y = clamp(
            self.deepseek_whale_y, PLAY.y + margin, PLAY.bottom - margin)
        if vdist(target.x, target.y,
                 self.deepseek_whale_x, self.deepseek_whale_y) <= hit_r:
            self._deepseek_whale_strike(target)

    def _deepseek_whale_strike(self, target):
        """命中：非致命伤害，消耗这次充能，并记录追击时间供表现层读取。"""
        if target is None or not target.alive:
            return None
        before = target.hp
        whale_dmg = DEEPSEEK_WHALE_ATTACK_DAMAGE * (
            self.rogue_write_mult() if hasattr(self, "rogue_write_mult") else 1.0
        )
        self.apply_damage(target, whale_dmg, CYAN,
                          source="deepseek", nonlethal=True)
        actual = max(0.0, before - target.hp)
        self.deepseek_ready = False
        self.deepseek_t = 5.0
        self.deepseek_charge_seq += 1
        self.deepseek_last_strike = self.time
        self.deepseek_last_strike_info = {
            "target": target, "x": target.x, "y": target.y,
            "damage": actual, "t": self.time,
        }
        self.deepseek_whale_charging = False
        self.deepseek_whale_target = None
        self.bus.emit(events.BATTLE_DEEPSEEK_STRIKE,
                      player=self.player_node, target=target,
                      x=target.x, y=target.y,
                      damage=actual, t=self.time)
        return target

    def deepseek_begin_action(self):
        # 旧版按出牌触发的追击钩子保留为空操作；现在是充能完成后自动冲撞。
        self.deepseek_action = None
        self.deepseek_action_ready = False

    def deepseek_cancel_action(self):
        self.deepseek_action = None

    def deepseek_note_kill(self, n):
        """击杀/GC 缩短准备时间；每名敌人只计一次，准备好后不累计。"""
        if self.run.girl_id != "deepseek" or self.deepseek_ready:
            return
        if n is None or n is self.player_node or n.kind == "ROOT":
            return
        if not n.hostile:
            return
        uid = n.uid
        if uid in self.deepseek_killed:
            return
        self.deepseek_killed.add(uid)
        self.deepseek_t = max(0.0, self.deepseek_t - 1.0)
        if self.deepseek_t <= 0:
            self.deepseek_ready = True
            self.bus.emit(events.BATTLE_DEEPSEEK_READY,
                          player=self.player_node, t=self.time)

    def deepseek_end_action(self):
        self.deepseek_action = None
        self.deepseek_action_ready = False
        return None

    def deepseek_try_deferred(self, source, hits):
        return None

    def deepseek_consume_for_hits(self, hits, was_ready):
        return None

    def update_cascade(self, dt):
        if self.streak_t > 0:
            self.streak_t -= dt
        else:
            self.erase_streak = 0

    def _apply_render_drain(self, amount):
        """画质归零持续失血：不授予受击无敌帧以免规避敌方弹幕，但正常记伤并可致死。"""
        if self.state in ("clear", "dead") or amount <= 0:
            return
        taken = float(amount)
        self._defer_clear = getattr(self, "_defer_clear", 0) + 1
        try:
            self.hp_spent = getattr(self, "hp_spent", 0.0) + max(
                0.0, min(float(self.hp), taken))
            self.hp -= taken
            self.run.hp = max(0.0, self.hp)
            self.run.note_damage()
            self.hurt_flash = max(self.hurt_flash, 0.45)
            self.bus.emit(events.BATTLE_PLAYER_HURT, player=self.player_node,
                          dmg=taken, linked=False, share=0.0, mode="render")
            self.plugin_hook("BATTLE_PLAYER_HURT", {
                "hit": True, "dmg": taken, "linked": False,
                "share": 0.0, "mode": "render",
            })
            if self.hp <= 0:
                if not self.try_ref_revive("render"):
                    self.die("render")
        finally:
            self._defer_clear = max(0, getattr(self, "_defer_clear", 1) - 1)
            if self.state == "playing":
                self.check_clear()

    def update_quality(self, dt):
        if self.redundancy_t > 0:
            self.redundancy_t -= dt
        q = self.quality()
        self.run.note_quality(q)
        if self.run.has("redundancy") and q < 25 and not self.run._redundancy_used_room():
            self.run.mark_redundancy()
            self.redundancy_t = 2.0
            self.work_used = max(0.0, self.work_used - 1)
            self.bus.emit(events.BATTLE_REDUNDANCY, player=self.player_node)
            self.toast("冗余校验：画质从崩溃边缘被拉回 50%")
            q = self.quality()
        # 移除坏死格 ≥50% 瞬间判死（necro）；坏死格仍通过占格/压低画质施压。
        # 画质归零（<=0.05）超过 0.8s 缓冲后改为温和持续掉血：每 0.5s 扣 2→4 HP（4→8 HP/s），
        # 离开归零态时快速衰减缓冲，避免偶发降质直接失血暴毙。
        if q <= 0.05:
            self.crash_t += dt
            if self.crash_t >= 0.8:
                if not getattr(self, "crash_warned", False):
                    self.crash_warned = True
                    self.toast("画质归零：渲染过载，持续掉血！", 1.8)
                self.crash_tick_t = getattr(self, "crash_tick_t", 0.0) + dt
                while self.crash_tick_t >= 0.5 and self.state == "playing":
                    self.crash_tick_t -= 0.5
                    over = max(0.0, self.crash_t - 0.8)
                    tick_dmg = min(4.0, 2.0 + over * 0.15)
                    self._apply_render_drain(tick_dmg)
        else:
            self.crash_t = max(0.0, self.crash_t - dt * 1.5)
            self.crash_tick_t = 0.0
            if self.crash_t < 0.2:
                self.crash_warned = False

    def update_pending(self, dt):
        for item in list(self.pending_cuts):
            item["t"] -= dt
            if item["t"] <= 0:
                self.pending_cuts.remove(item)
                if item["edge"].alive:
                    self.cut_edge(item["edge"])

    def update_aliases(self, dt):
        for pool in list(self.aliases):
            pool.t -= dt
            if pool.t <= 0:
                pool.clear()
                self.aliases.remove(pool)
                if pool is self.alias_pool:
                    self.alias_pool = None
                self.bus.emit(events.BATTLE_ALIAS_EXPIRED,
                              player=self.player_node)

    # ================================================================ 玩家受伤

    def damage_player(self, amount, force=False):
        if self.state in ("clear", "dead"):
            return
        if amount <= 0:
            return
        if (getattr(self, "room", None) or {}).get("boss") and hasattr(self, "boss_damage_scale"):
            amount = float(amount) * self.boss_damage_scale()
        # 冲刺无敌帧与受击保护：仅不可躲避的机制惩罚（如条款违约）使用 force=True。
        if not force and (self.dash_t > 0 or self.iframe > 0):
            return
        if hasattr(self, "plugin_dodge_chance"):
            dodge = self.plugin_dodge_chance()
            if dodge > 0.0 and self.run.rng.random() < dodge:
                return
        linked = [n for n in self.graph.hostiles()
                  if n.alive and self.graph.between(self.player_node, n, STRONG)]
        share = min(0.45, 0.15 * len(linked))
        taken = amount * (1.0 - share)
        if self.player_shield > 0 and taken > 0:
            absorbed = min(self.player_shield, taken)
            self.player_shield -= absorbed
            taken -= absorbed
            thorns = float(getattr(self, "shield_thorns", 0.0) or 0.0)
            if thorns > 0.0 and absorbed > 0.0:
                self._fire_gc_arc(thorns, BLUE, source="thorns")
            if self.player_shield <= 0.001:
                self.player_shield = 0.0
                self.player_shield_t = 0.0
                self.shield_thorns = 0.0
            if taken <= 0:
                self.iframe = max(self.iframe, 0.2)
                self.bus.emit(events.BATTLE_SHIELD_ABSORB, node=self.player_node)
                return
        # 同帧优先级：LINK 分摊可能顺手击杀核心，先延迟清场检查直到玩家受伤结算完成。
        self._defer_clear = getattr(self, "_defer_clear", 0) + 1
        try:
            if linked and share > 0:
                each = amount * share / len(linked)
                for n in linked:
                    self.apply_damage(n, each, CYAN)
            if self.alias_pool and any(m is self.player_node for m in self.alias_pool.members):
                self.hp_spent = getattr(self, "hp_spent", 0.0) + max(
                    0.0, min(float(self.alias_pool.hp), float(taken)))
                self.alias_pool.hp -= taken
                self.alias_pool.sync()
                self.hp = max(0.0, self.alias_pool.hp)
                self.bus.emit(events.BATTLE_PLAYER_HURT, player=self.player_node,
                              dmg=taken, linked=False, share=0.0, mode="alias")
                self.plugin_hook("BATTLE_PLAYER_HURT", {
                    "hit": True, "dmg": taken, "linked": False,
                    "share": 0.0, "mode": "alias",
                })
                if self.alias_pool.hp <= 0:
                    self.kill_pool(self.alias_pool)
                return
            self.hp_spent = getattr(self, "hp_spent", 0.0) + max(
                0.0, min(float(self.hp), float(taken)))
            self.hp -= taken
            self.run.hp = max(0.0, self.hp)
            self.run.note_damage()
            self.iframe = 0.40
            self.hurt_flash = 1.0
            self.bus.emit(events.BATTLE_PLAYER_HURT, player=self.player_node,
                          dmg=taken, linked=bool(linked), share=share, mode="normal")
            self.plugin_hook("BATTLE_PLAYER_HURT", {
                "hit": True, "dmg": taken, "linked": bool(linked),
                "share": share, "mode": "normal",
            })
            if self.hp <= 0:
                if not self.try_ref_revive("hp"):
                    self.die("hp")
        finally:
            self._defer_clear = max(0, getattr(self, "_defer_clear", 1) - 1)
            if self.state == "playing":
                self.check_clear()

    def try_ref_revive(self, reason="hp"):
        """战中原地免死：持有 REF 锚点且允许战中免死时，消耗 1 次原地抢救。"""
        if self.state in ("dead", "clear"):
            return False
        if not getattr(self, "allow_ref_revive", False):
            return False
        refs = int(getattr(self.run, "refs", 0) or 0)
        if refs <= 0:
            return False
        self.run.refs = refs - 1
        revive_hp = min(float(self.max_hp), max(20.0, float(self.max_hp) * 0.50))
        self.hp = revive_hp
        self.run.hp = revive_hp
        if self.player_node is not None:
            self.player_node.alive = True
        self.iframe = max(float(getattr(self, "iframe", 0.0)), 2.5)
        self.crash_t = 0.0
        self.crash_tick_t = 0.0
        self.crash_warned = False
        self.hurt_flash = 0.0
        self.ref_revive_flash = 1.2
        self.projectiles.clear()
        self.delayed_blasts.clear()
        self.area_zones.clear()
        self.final_hazards.clear()
        self.clock.add_hitstop(0.12)
        self.bus.emit(events.BATTLE_REDUNDANCY, player=self.player_node)
        self.toast(
            "REF 锚点生效！原地恢复 %d HP 并清空弹幕（剩余 REF %d）"
            % (int(round(revive_hp)), int(self.run.refs)),
            3.0,
        )
        return True

    def die(self, reason="hp"):
        if self.state in ("dead", "clear"):
            return
        self.state = "dead"
        self.ending = reason
        self.end_t = 1.6
        self.hp = 0
        self.run.hp = 0
        self.clock.add_hitstop(0.16)
        self.bus.emit(events.BATTLE_PLAYER_DIED, player=self.player_node,
                      reason=reason)

    # ================================================================ WRITE

    def write_target(self):
        """返回右键 WRITE 在攻击距离与瞄准锥内选到的目标；无目标返回 None。"""
        px, py = self.player_node.x, self.player_node.y
        mx, my = self.mouse
        ang = math.atan2(my - py, mx - px)
        reach = getattr(self, "write_range", WRITE_RANGE)
        best = None
        bestd = 1e9
        for n in self.graph.hostiles():
            if not n.alive:
                continue
            d = vdist(px, py, n.x, n.y)
            if d > reach or d < 1:
                continue
            a = math.atan2(n.y - py, n.x - px)
            diff = abs((a - ang + math.pi) % math.tau - math.pi)
            if diff < 0.55 and d < bestd:
                best = n
                bestd = d
        return best

    def write_attack(self):
        if self.player_is_stunned():
            self.nope("眩晕中：无法攻击")
            return False
        if self.write_cd > 0:
            return False
        best = self.write_target()
        if best is None:
            # 若瞄准中继炸弹桩（CACHE_RELAY 特殊玩法），允许右键普攻直接击破引爆
            if hasattr(self, "mutator_on_write"):
                mx, my = self.mouse
                px, py = self.player_node.x, self.player_node.y
                reach = getattr(self, "write_range", WRITE_RANGE)
                if vdist(px, py, mx, my) <= reach + ws(60):
                    base_dmg = getattr(self, "power", self.WRITE_POWER) * self.damage_mult()
                    if self.mutator_on_write(mx, my, base_dmg):
                        self.write_cd = getattr(self, "interval", self.WRITE_INTERVAL) * 0.75
                        self.bus.emit(events.BATTLE_REFLECT, start=(px, py), end=(mx, my))
                        return True
            # 射程/瞄准锥内没有目标：不显示攻击，不播音效，也不进入冷却。
            return False
        base_cd = getattr(self, "interval", self.WRITE_INTERVAL)
        cd = base_cd
        if self.compress_t > 0:
            cd *= 0.75 if self.compress_up else 0.80
        oc = int(getattr(self, "overclock_stacks", 0) or 0)
        if oc > 0:
            cd *= max(0.55, 1.0 - 0.10 * oc)
        self.write_cd = cd
        px, py = self.player_node.x, self.player_node.y
        tx, ty = best.x, best.y
        self.bus.emit(events.BATTLE_WRITE, player=self.player_node,
                      start=(px, py), end=(tx, ty), target=best)
        # 统一面板驱动：普攻吃角色 ATK 成长（含战后/商店/插件）与协议增幅，避免重复叠加 write_power_bonus
        base_power = float(getattr(self, "power", self.WRITE_POWER))
        merge_bonus = float(getattr(self, "merge_write_bonus", 0.0) or 0.0) * (base_cd / 0.50)
        atk_mult = self.atk_scale() if hasattr(self, "atk_scale") else 1.0
        amp = self.protocol_amp() if hasattr(self, "protocol_amp") else 1.0
        dmg = (base_power * atk_mult + merge_bonus) * self.damage_mult() * amp
        if oc > 0:
            dmg *= 1.0 + 0.12 * oc
        dmg *= 1.0 + float(getattr(self.run, "write_damage_pct", 0.0) or 0.0) / 100.0
        if self.run.has("inline"):
            dmg *= 1.5
        if self.run.has("lossless") and self.quality() >= 75:
            dmg *= 1.2
        if self.run.has("wreck"):
            dmg *= 1.0 + min(0.30, len(self.deck.grid.dead) * 0.03)
        if hasattr(self, "plugin_stat"):
            dmg = self.plugin_stat(
                "write_damage", dmg, {"enemy_kind": best.kind})
        self.deepseek_begin_action()
        self.apply_damage(best, dmg, CYAN,
                          source="inline" if self.run.has("inline") else "write")
        # 并行分叉（MULTICAST）：额外发射 2 道追踪散射光束
        if float(getattr(self, "multicast_t", 0.0) or 0.0) > 0.0:
            ratio = float(getattr(self, "multicast_ratio", 0.55) or 0.55)
            others = [n for n in self.graph.hostiles() if n.alive and n is not best]
            others.sort(key=lambda n: vdist(n.x, n.y, px, py))
            fork_targets = others[:2]
            if not fork_targets and best.alive:
                fork_targets = [best]
            for ft in fork_targets:
                if ft.alive:
                    self.apply_damage(ft, dmg * ratio, AMBER, source="write")
                    self.bus.emit(events.BATTLE_REFLECT, start=(px, py), end=(ft.x, ft.y))
        self.deepseek_end_action()
        self.clock.add_hitstop(0.012)
        self.fracture_hit(best)
        self.bus.emit(events.BATTLE_WRITE_HIT, player=self.player_node,
                      start=(px, py), end=(tx, ty), hit=True)
        self.plugin_hook("BATTLE_WRITE_HIT", {
            "hit": True, "target_uid": best.uid, "enemy_kind": best.kind,
        })
        return True

    # ================================================================ 敌人

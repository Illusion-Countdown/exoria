# -*- coding: utf-8 -*-
"""普通战斗关特殊玩法协议（战场异象）：把 Boss/特殊机制融入常规战斗房。

5 种可交互、高可读、确定性（按 seed+code 选择）的战场特殊玩法：
1. VERIFY_BEACON   「信号校验区」：周期刷绿圈，站入 1.5s 触发 45 群伤 + 返 3 算力 + 2 层超频
2. CACHE_RELAY     「中继炸弹桩」：场上生成可被普攻或剪线引爆的金晶中继，炸 65 群伤 + 悬垂 + 返算力
3. OVERCLOCK_PULSE 「算力超频潮」：周期开启 4.5s 全局超频脉冲，算力恢复 ×2.2 并叠超频
4. QUALITY_STORM   「画质稳定区」：周期出现薄荷安全区，圈外微降画质（不致命、助降质流）、圈内回血回算力
5. LASER_SWEEP     「缺口扫描光」：预告 1.3s 后低速扫过带大缺口的红光幕，穿过缺口奖超频与算力

设计约束：
- 绝不向 graph.nodes 注入敌对节点，绝不干扰 ANNIHILATE / TIMED_CLEAR / BREAK_CORE 胜负判定；
- 仅在正式普通战斗关（l1_/l2_ 且非 boss、非 tutorial、danger >= 3）按种子概率启用，入门关保持纯净；
- 所有状态放在 battle.mutator_state（只读供 UI mutator_ui 绘制）。
"""
import math
import random

from memory_run import events
from memory_run.battle.constants import PLAY, ws, wf
from memory_run.battle.entities import Projectile
from memory_run.const import CYAN, GREEN, GOLD, AMBER, RED, TEAL, MAGENTA, clamp, seg_intersect, vdist


MUTATOR_META = {
    "VERIFY_BEACON": {
        "cn": "信号校验区",
        "en": "VERIFY ZONE",
        "color": GREEN,
        "hint": "站入绿圈 1.5s：爆 45 群伤 + 返 3 算力 + 超频",
    },
    "CACHE_RELAY": {
        "cn": "中继炸弹桩",
        "en": "CACHE RELAY",
        "color": GOLD,
        "hint": "剪断金链或右键击破：爆 65 群伤 + 全场易伤",
    },
    "OVERCLOCK_PULSE": {
        "cn": "算力超频潮",
        "en": "OVERCLOCK TIDE",
        "color": AMBER,
        "hint": "周期开启 4.5s 超频潮：算力恢复 ×2.2 并获超频",
    },
    "QUALITY_STORM": {
        "cn": "画质稳定区",
        "en": "QUALITY OASIS",
        "color": TEAL,
        "hint": "圈内回血回算力 · 圈外微降画质（利于降质爆发）",
    },
    "LASER_SWEEP": {
        "cn": "缺口扫描光",
        "en": "SCANNER GATE",
        "color": RED,
        "hint": "沿绿色安全缺口穿行或冲刺，成功穿越奖超频与算力",
    },
    "OVERLOAD_RIFT": {
        "cn": "算力裂隙",
        "en": "DAMAGE RIFT",
        "color": MAGENTA,
        "hint": "站入紫金裂隙内：全伤害 ×1.65 且极速回算力！",
    },
}

MUTATOR_KEYS = tuple(MUTATOR_META.keys())


class RoomMutatorMixin:
    """挂入 Battle 的普通关特殊玩法（战场异象）子系统。"""

    def init_room_mutator(self):
        self.mutator_state = None
        self.special_trial = None
        self._mutator_q_pen = 0.0
        self.mutator_dmg_mult = 1.0
        room = self.room or {}
        code = str(room.get("code") or "")
        # 非战斗特殊玩法关卡（弹幕生存 / 协议信标解密）独立接管房间逻辑，不叠加常规异象（教学特殊关也支持）
        special_mode = str(room.get("special_mode") or "").strip().upper()
        if special_mode in ("BULLET_DODGE", "BEACON_PUZZLE"):
            self._init_special_trial(special_mode, room)
            return
        if room.get("boss") or room.get("tutorial"):
            return
        if not code.startswith(("l1_", "l2_")):
            return
        danger = int(room.get("danger", 1) or 1)
        if danger < 3:
            return
        forced = room.get("mutator")
        rng = random.Random("mut:%s:%s" % (getattr(self.run, "seed", 0), code))
        if forced in MUTATOR_META:
            kind = forced
        else:
            # danger 3-4 有 60% 概率触发，danger >= 5（第一层后段 & 第二层）有 78% 概率触发
            prob = 0.60 if danger <= 4 else 0.78
            if rng.random() > prob:
                return
            pool = list(MUTATOR_KEYS)
            if danger <= 3:
                # 中前期优先出易懂又爽快的正反馈玩法
                pool = ["VERIFY_BEACON", "CACHE_RELAY", "OVERCLOCK_PULSE", "QUALITY_STORM"]
            kind = rng.choice(pool)
        meta = MUTATOR_META[kind]
        self.mutator_state = {
            "kind": kind,
            "cn": meta["cn"],
            "en": meta["en"],
            "color": meta["color"],
            "hint": meta["hint"],
            "rng": rng,
            "timer": 2.2,
            "active": False,
            "phase": "idle",
            "t_left": 0.0,
            "t_max": 1.0,
            "progress": 0.0,
            "x": PLAY.centerx,
            "y": PLAY.centery,
            "r": ws(120),
            # CACHE_RELAY 专用
            "ax": PLAY.centerx - ws(120),
            "ay": PLAY.centery,
            "bx": PLAY.centerx + ws(120),
            "by": PLAY.centery,
            "hp": 45.0,
            "max_hp": 45.0,
            # LASER_SWEEP 专用
            "axis": "h",
            "pos": 0.0,
            "dir": 1.0,
            "gap_center": PLAY.centerx,
            "gap_half": ws(105),
            "hit_cd": 0.0,
            "rewarded": False,
            "triggers": 0,
        }

    def update_room_mutator(self, dt):
        trial = getattr(self, "special_trial", None)
        if trial and trial.get("active"):
            if self.state == "playing":
                self._tick_special_trial(trial, dt)
            return
        st = getattr(self, "mutator_state", None)
        if not st or self.state != "playing":
            self._mutator_q_pen = 0.0
            self.mutator_dmg_mult = 1.0
            return
        kind = st["kind"]
        if kind != "OVERLOAD_RIFT":
            self.mutator_dmg_mult = 1.0
        if kind == "VERIFY_BEACON":
            self._tick_verify_beacon(st, dt)
        elif kind == "CACHE_RELAY":
            self._tick_cache_relay(st, dt)
        elif kind == "OVERCLOCK_PULSE":
            self._tick_overclock_pulse(st, dt)
        elif kind == "QUALITY_STORM":
            self._tick_quality_storm(st, dt)
        elif kind == "LASER_SWEEP":
            self._tick_laser_sweep(st, dt)
        elif kind == "OVERLOAD_RIFT":
            self._tick_overload_rift(st, dt)

    def _pick_arena_point(self, rng, pad_x=220, pad_y=160):
        px = PLAY.x + ws(pad_x) + rng.random() * max(40.0, PLAY.w - ws(pad_x * 2))
        py = PLAY.y + ws(pad_y) + rng.random() * max(40.0, PLAY.h - ws(pad_y * 2))
        return px, py

    # ------------------------------------------------------------ 1. 信号校验区
    def _tick_verify_beacon(self, st, dt):
        if not st["active"]:
            st["timer"] -= dt
            if st["timer"] <= 0.0:
                x, y = self._pick_arena_point(st["rng"], 240, 170)
                st["x"], st["y"] = x, y
                st["r"] = ws(118)
                st["active"] = True
                st["phase"] = "active"
                st["t_max"] = 8.5
                st["t_left"] = 8.5
                st["progress"] = 0.0
            return
        st["t_left"] -= dt
        d = vdist(self.player_node.x, self.player_node.y, st["x"], st["y"])
        if d <= st["r"]:
            st["progress"] = min(1.0, st["progress"] + dt / 1.45)
        else:
            st["progress"] = max(0.0, st["progress"] - dt * 0.35)
        if st["progress"] >= 1.0:
            # 校验完成：45 群伤 + 返 3 算力 + 2 层超频
            st["active"] = False
            st["phase"] = "idle"
            st["timer"] = 8.5
            st["triggers"] += 1
            self.work_used = max(0.0, self.work_used - 3.0)
            if hasattr(self, "add_overclock"):
                self.add_overclock(2, dur=7.5)
            for n in list(self.graph.hostiles()):
                if n.alive:
                    self.apply_damage(n, 45.0, GREEN, source="mutator")
            self.bus.emit(events.BATTLE_EXPLODE, x=st["x"], y=st["y"],
                          radius=ws(260), color=GREEN, dud=False)
            self.toast("信号校验完成！全场 45 伤 · 算力 +3 · 超频 +2", 2.2)
            return
        if st["t_left"] <= 0.0:
            st["active"] = False
            st["phase"] = "idle"
            st["timer"] = 7.0

    # ------------------------------------------------------------ 2. 中继炸弹桩
    def _tick_cache_relay(self, st, dt):
        if not st["active"]:
            st["timer"] -= dt
            if st["timer"] <= 0.0:
                cx, cy = self._pick_arena_point(st["rng"], 280, 180)
                ang = st["rng"].uniform(-0.55, 0.55)
                span = ws(115)
                st["x"], st["y"] = cx, cy
                st["ax"] = cx - math.cos(ang) * span
                st["ay"] = cy - math.sin(ang) * span
                st["bx"] = cx + math.cos(ang) * span
                st["by"] = cy + math.sin(ang) * span
                st["r"] = ws(26)
                st["max_hp"] = 36.0
                st["hp"] = 36.0
                st["active"] = True
                st["phase"] = "active"
                st["t_max"] = 12.0
                st["t_left"] = 12.0
            return
        st["t_left"] -= dt
        if st["t_left"] <= 0.0:
            st["active"] = False
            st["phase"] = "idle"
            st["timer"] = 7.5

    def _detonate_cache_relay(self, st):
        if not st or not st.get("active"):
            return False
        cx, cy = st["x"], st["y"]
        st["active"] = False
        st["phase"] = "idle"
        st["timer"] = 9.0
        st["triggers"] += 1
        rad = ws(310)
        hit = 0
        for n in list(self.graph.hostiles()):
            if n.alive and vdist(n.x, n.y, cx, cy) <= rad + n.r:
                self.apply_damage(n, 68.0, GOLD, source="mutator")
                if hasattr(self, "apply_dangling"):
                    self.apply_dangling(n, dur=6.0, bonus=0.25, burst=40.0)
                hit += 1
        self.work_used = max(0.0, self.work_used - 2.0)
        self.bus.emit(events.BATTLE_EXPLODE, x=cx, y=cy, radius=rad, color=GOLD, dud=False)
        self.toast("中继炸弹引爆！命中 %d 目标 · 挂【悬垂】 · 算力 +2" % hit, 2.2)
        return True

    def mutator_on_slash(self, path):
        """划边（CUT/SLICE）划过中继炸弹金链时立刻引爆。"""
        st = getattr(self, "mutator_state", None)
        if not st or st.get("kind") != "CACHE_RELAY" or not st.get("active"):
            return False
        a = (st["ax"], st["ay"])
        b = (st["bx"], st["by"])
        for i in range(len(path) - 1):
            if seg_intersect(path[i], path[i + 1], a, b):
                return self._detonate_cache_relay(st)
        return False

    def mutator_on_area(self, cx, cy, radius):
        """范围剪线（SWEEP）覆盖中继核心时引爆。"""
        st = getattr(self, "mutator_state", None)
        if not st or st.get("kind") != "CACHE_RELAY" or not st.get("active"):
            return False
        if vdist(cx, cy, st["x"], st["y"]) <= radius + st["r"]:
            return self._detonate_cache_relay(st)
        return False

    def mutator_on_write(self, mx, my, dmg):
        """右键 WRITE 命中中继炸弹核心也可击破引爆。"""
        st = getattr(self, "mutator_state", None)
        if not st or st.get("kind") != "CACHE_RELAY" or not st.get("active"):
            return False
        if vdist(mx, my, st["x"], st["y"]) <= st["r"] + ws(28):
            st["hp"] = max(0.0, float(st["hp"]) - float(dmg))
            if st["hp"] <= 0.0:
                return self._detonate_cache_relay(st)
            return True
        return False

    # ------------------------------------------------------------ 3. 算力超频潮
    def _tick_overclock_pulse(self, st, dt):
        if not st["active"]:
            st["timer"] -= dt
            if st["timer"] <= 0.0:
                st["active"] = True
                st["phase"] = "active"
                st["t_max"] = 4.5
                st["t_left"] = 4.5
                st["triggers"] += 1
                if hasattr(self, "add_overclock"):
                    self.add_overclock(1, dur=6.0)
                self.toast("算力超频潮开启！4.5s 内算力极速恢复 + 超频 +1", 2.0)
            return
        st["t_left"] -= dt
        # 额外算力极速恢复（相当于总额 ×2.2）
        if self.work_used > 0.0:
            self.work_used = max(0.0, self.work_used - dt * 1.2 / max(0.01, self.work_regen))
        if st["t_left"] <= 0.0:
            st["active"] = False
            st["phase"] = "idle"
            st["timer"] = 8.0

    # ------------------------------------------------------------ 4. 画质稳定区
    def _tick_quality_storm(self, st, dt):
        if not st["active"]:
            self._mutator_q_pen = 0.0
            st["timer"] -= dt
            if st["timer"] <= 0.0:
                x, y = self._pick_arena_point(st["rng"], 240, 175)
                st["x"], st["y"] = x, y
                st["r"] = ws(148)
                st["active"] = True
                st["phase"] = "active"
                st["t_max"] = 6.0
                st["t_left"] = 6.0
                st["triggers"] += 1
            return
        st["t_left"] -= dt
        in_safe = vdist(self.player_node.x, self.player_node.y, st["x"], st["y"]) <= st["r"]
        st["progress"] = 1.0 if in_safe else 0.0
        if in_safe:
            self._mutator_q_pen = max(0.0, self._mutator_q_pen - dt * 32.0)
            self.hp = min(self.max_hp, self.hp + dt * 2.4)
            self.run.hp = max(0.0, self.hp)
            self.work_used = max(0.0, self.work_used - dt * 1.4)
        else:
            # 圈外温和压低至多 16 点临时画质（不会致命，同时方便降质爆发流触发增伤）
            self._mutator_q_pen = min(16.0, self._mutator_q_pen + dt * 18.0)
        if st["t_left"] <= 0.0:
            st["active"] = False
            st["phase"] = "idle"
            st["timer"] = 7.5
            self._mutator_q_pen = 0.0

    # ------------------------------------------------------------ 5. 缺口扫描光
    def _tick_laser_sweep(self, st, dt):
        st["hit_cd"] = max(0.0, float(st.get("hit_cd", 0.0)) - dt)
        if not st["active"]:
            st["timer"] -= dt
            if st["timer"] <= 0.0:
                rng = st["rng"]
                axis = "h" if rng.random() < 0.55 else "v"
                direction = 1.0 if rng.random() < 0.5 else -1.0
                st["axis"] = axis
                st["dir"] = direction
                if axis == "h":
                    st["pos"] = float(PLAY.y + 18) if direction > 0 else float(PLAY.bottom - 18)
                    st["gap_center"] = PLAY.x + ws(240) + rng.random() * max(60.0, PLAY.w - ws(480))
                else:
                    st["pos"] = float(PLAY.x + 18) if direction > 0 else float(PLAY.right - 18)
                    st["gap_center"] = PLAY.y + ws(180) + rng.random() * max(60.0, PLAY.h - ws(360))
                st["gap_half"] = ws(104)
                st["active"] = True
                st["phase"] = "warn"
                st["t_max"] = 1.25
                st["t_left"] = 1.25
                st["rewarded"] = False
                st["triggers"] += 1
            return
        if st["phase"] == "warn":
            st["t_left"] -= dt
            if st["t_left"] <= 0.0:
                st["phase"] = "sweep"
                st["t_max"] = 4.6
                st["t_left"] = 4.6
            return
        # 扫屏阶段
        speed = ws(210.0) if st["axis"] == "h" else ws(280.0)
        prev_pos = st["pos"]
        st["pos"] += st["dir"] * speed * dt
        px, py = self.player_node.x, self.player_node.y
        if st["axis"] == "h":
            dist = abs(py - st["pos"])
            in_gap = abs(px - st["gap_center"]) <= st["gap_half"]
            crossed = ((prev_pos - py) * (st["pos"] - py) <= 0.0)
            out_of_bounds = (st["pos"] > PLAY.bottom + 24 if st["dir"] > 0 else st["pos"] < PLAY.y - 24)
        else:
            dist = abs(px - st["pos"])
            in_gap = abs(py - st["gap_center"]) <= st["gap_half"]
            crossed = ((prev_pos - px) * (st["pos"] - px) <= 0.0)
            out_of_bounds = (st["pos"] > PLAY.right + 24 if st["dir"] > 0 else st["pos"] < PLAY.x - 24)

        if dist <= ws(16):
            if in_gap:
                if not st["rewarded"]:
                    st["rewarded"] = True
                    self.work_used = max(0.0, self.work_used - 1.5)
                    if hasattr(self, "add_overclock"):
                        self.add_overclock(1, dur=6.0)
                    self.toast("完美穿越缺口！算力 +1.5 · 超频 +1", 1.8)
            elif st["hit_cd"] <= 0.0 and getattr(self, "dash_t", 0.0) <= 0.0:
                st["hit_cd"] = 0.85
                self.damage_player(10.0)
        elif crossed and in_gap and not st["rewarded"]:
            st["rewarded"] = True
            self.work_used = max(0.0, self.work_used - 1.5)
            if hasattr(self, "add_overclock"):
                self.add_overclock(1, dur=6.0)
            self.toast("完美穿越缺口！算力 +1.5 · 超频 +1", 1.8)

        st["t_left"] -= dt
        if out_of_bounds or st["t_left"] <= 0.0:
            st["active"] = False
            st["phase"] = "idle"
            st["timer"] = 7.5

    # ------------------------------------------------------------ 6. 算力裂隙（伤害翻倍）
    def _tick_overload_rift(self, st, dt):
        if not st["active"]:
            self.mutator_dmg_mult = 1.0
            st["timer"] -= dt
            if st["timer"] <= 0.0:
                x, y = self._pick_arena_point(st["rng"], 240, 175)
                st["x"], st["y"] = x, y
                st["r"] = ws(132)
                st["active"] = True
                st["phase"] = "active"
                st["t_max"] = 7.0
                st["t_left"] = 7.0
                st["progress"] = 0.0
                st["triggers"] += 1
                self.toast("算力裂隙开启！站入紫金裂隙全伤害 ×1.65！", 2.0)
            return
        st["t_left"] -= dt
        in_rift = vdist(self.player_node.x, self.player_node.y, st["x"], st["y"]) <= st["r"]
        st["progress"] = 1.0 if in_rift else 0.0
        if in_rift:
            self.mutator_dmg_mult = 1.65
            self.work_used = max(0.0, self.work_used - dt * 1.2)
        else:
            self.mutator_dmg_mult = 1.0
        if st["t_left"] <= 0.0:
            st["active"] = False
            st["phase"] = "idle"
            st["timer"] = 6.5
            self.mutator_dmg_mult = 1.0

    # ============================================================ 非战斗特殊试炼关卡
    def _init_special_trial(self, mode, room):
        code = str(room.get("code") or mode)
        rng = random.Random("trial:%s:%s" % (getattr(self.run, "seed", 0), code))
        tier = max(1, int(room.get("special_tier", 1) or 1))
        emitters = [
            (n.x, n.y) for n in self.graph.nodes
            if n.alive and n.data.get("special_emitter")
        ]
        if not emitters:
            emitters = [(PLAY.centerx, PLAY.y + PLAY.h * 0.34)]

        if mode == "BULLET_DODGE":
            dur = float(room.get("special_duration", 20.0 if tier == 1 else 26.0))
            self.special_trial = {
                "mode": "BULLET_DODGE",
                "cn": room.get("cn") or "弹幕生存试炼",
                "active": True,
                "completed": False,
                "tier": tier,
                "rng": rng,
                "time_total": dur,
                "time_left": dur,
                "emitters": emitters,
                "wave_t": 0.9,
                "pattern_idx": 0,
                "pattern_t": 0.0,
                "angle": 0.0,
                "orb": None,
                "orb_cd": 2.4,
                "orbs_collected": 0,
                "laser": None,
                "laser_cd": 4.2 if tier == 1 else 3.2,
                "hit_cd": 0.0,
            }
            return

        # BEACON_PUZZLE: 顺序协议信标小解密
        count = max(3, int(room.get("special_beacons", 5 if tier == 1 else 6)))
        trap_n = max(0, int(room.get("special_traps", 0 if tier == 1 else 2)))
        px0 = PLAY.centerx
        py0 = PLAY.bottom - ws(120)
        placed = []

        def _pick_spaced(min_d):
            for _ in range(120):
                bx = PLAY.x + ws(200) + rng.random() * max(80.0, PLAY.w - ws(400))
                by = PLAY.y + ws(150) + rng.random() * max(80.0, PLAY.h - ws(320))
                if vdist(bx, by, px0, py0) < ws(150):
                    continue
                if all(vdist(bx, by, ox, oy) >= min_d for ox, oy in placed):
                    placed.append((bx, by))
                    return bx, by
            bx = PLAY.x + ws(240) + (len(placed) % 3) * ws(360)
            by = PLAY.y + ws(200) + (len(placed) // 3) * ws(240)
            placed.append((bx, by))
            return bx, by

        beacons = []
        for idx in range(count):
            bx, by = _pick_spaced(ws(210))
            beacons.append({
                "idx": idx, "num": idx + 1, "x": bx, "y": by,
                "r": ws(54), "lit": False,
            })
        traps = []
        for _ in range(trap_n):
            tx, ty = _pick_spaced(ws(175))
            traps.append({"x": tx, "y": ty, "r": ws(40), "cd": 0.0})

        self.special_trial = {
            "mode": "BEACON_PUZZLE",
            "cn": room.get("cn") or "协议信标解密",
            "active": True,
            "completed": False,
            "tier": tier,
            "rng": rng,
            "beacons": beacons,
            "traps": traps,
            "next_idx": 0,
            "preview_t": 1.3,
            "wrong_cd": 0.0,
            "laser": None,
            "laser_cd": 4.6 if tier == 1 else 3.4,
            "hit_cd": 0.0,
        }

    def _spawn_trial_laser(self, trial):
        rng = trial["rng"]
        axis = rng.choice(("h", "v"))
        direction = rng.choice((1.0, -1.0))
        if axis == "h":
            pos = PLAY.y + 12 if direction > 0 else PLAY.bottom - 12
            gap_c = PLAY.x + PLAY.w * rng.uniform(0.24, 0.76)
            gap_h = ws(118 if trial["tier"] == 1 else 102)
            spd = wf(215.0 if trial["tier"] == 1 else 265.0)
        else:
            pos = PLAY.x + 12 if direction > 0 else PLAY.right - 12
            gap_c = PLAY.y + PLAY.h * rng.uniform(0.26, 0.74)
            gap_h = ws(110 if trial["tier"] == 1 else 96)
            spd = wf(265.0 if trial["tier"] == 1 else 325.0)
        trial["laser"] = {
            "axis": axis, "dir": direction, "pos": pos,
            "gap_center": gap_c, "gap_half": gap_h, "speed": spd,
            "phase": "warn", "t_left": 1.15, "rewarded": False,
        }

    def _tick_trial_laser(self, trial, dt, trim_time=False):
        if trial["hit_cd"] > 0.0:
            trial["hit_cd"] = max(0.0, trial["hit_cd"] - dt)
        las = trial.get("laser")
        if las is None:
            trial["laser_cd"] -= dt
            if trial["laser_cd"] <= 0.0:
                self._spawn_trial_laser(trial)
            return
        if las["phase"] == "warn":
            las["t_left"] -= dt
            if las["t_left"] <= 0.0:
                las["phase"] = "sweep"
                las["t_left"] = 6.5
            return
        prev_pos = las["pos"]
        las["pos"] += las["dir"] * las["speed"] * dt
        px, py = self.player_node.x, self.player_node.y
        if las["axis"] == "h":
            dist = abs(py - las["pos"])
            in_gap = abs(px - las["gap_center"]) <= las["gap_half"]
            crossed = ((prev_pos - py) * (las["pos"] - py) <= 0.0)
            oob = (las["pos"] > PLAY.bottom + 24 if las["dir"] > 0 else las["pos"] < PLAY.y - 24)
        else:
            dist = abs(px - las["pos"])
            in_gap = abs(py - las["gap_center"]) <= las["gap_half"]
            crossed = ((prev_pos - px) * (las["pos"] - px) <= 0.0)
            oob = (las["pos"] > PLAY.right + 24 if las["dir"] > 0 else las["pos"] < PLAY.x - 24)
        if dist <= ws(15):
            if in_gap:
                if not las["rewarded"]:
                    las["rewarded"] = True
                    if trim_time:
                        trial["time_left"] = max(0.0, trial["time_left"] - 2.0)
                        self.toast("完美穿缝！剩余时间 -2.0s", 1.4)
                    else:
                        self.work_used = max(0.0, self.work_used - 1.5)
                        self.toast("穿越扫描幕！算力 +1.5", 1.2)
            elif trial["hit_cd"] <= 0.0 and getattr(self, "dash_t", 0.0) <= 0.0:
                trial["hit_cd"] = 0.85
                self.damage_player(7.0 if trial["tier"] == 1 else 9.0)
        elif crossed and in_gap and not las["rewarded"]:
            las["rewarded"] = True
            if trim_time:
                trial["time_left"] = max(0.0, trial["time_left"] - 2.0)
                self.toast("完美穿缝！剩余时间 -2.0s", 1.4)
        las["t_left"] -= dt
        if oob or las["t_left"] <= 0.0:
            trial["laser"] = None
            trial["laser_cd"] = 3.6 if trial["tier"] == 1 else 2.6

    def _tick_special_trial(self, trial, dt):
        mode = trial["mode"]
        if mode == "BULLET_DODGE":
            trial["time_left"] = max(0.0, float(trial["time_left"]) - dt)
            self._tick_trial_laser(trial, dt, trim_time=True)
            # 1) 发射可读节奏弹幕
            trial["pattern_t"] += dt
            if trial["pattern_t"] >= 6.0:
                trial["pattern_t"] = 0.0
                trial["pattern_idx"] = (trial["pattern_idx"] + 1) % (3 if trial["tier"] == 1 else 4)
            trial["wave_t"] -= dt
            if trial["wave_t"] <= 0.0 and trial["time_left"] > 0.3:
                pat = trial["pattern_idx"]
                dmg = 6.0 if trial["tier"] == 1 else 8.0
                spd = wf(225.0 if trial["tier"] == 1 else 270.0)
                if pat == 0:
                    # 慢速旋转螺旋臂
                    trial["angle"] = (trial["angle"] + 0.38) % math.tau
                    arms = 5 if trial["tier"] == 1 else 7
                    for ex, ey in trial["emitters"]:
                        for k in range(arms):
                            ang = trial["angle"] + k * (math.tau / arms)
                            self.projectiles.append(Projectile(
                                ex, ey, math.cos(ang) * spd, math.sin(ang) * spd,
                                ws(6), dmg, CYAN))
                    trial["wave_t"] = 0.72 if trial["tier"] == 1 else 0.58
                elif pat == 1:
                    # 双安全缺口大环
                    trial["angle"] = (trial["angle"] + 0.45) % math.tau
                    n_bul = 14 if trial["tier"] == 1 else 16
                    for ex, ey in trial["emitters"]:
                        for k in range(n_bul):
                            if k in (0, 1, n_bul // 2, n_bul // 2 + 1):
                                continue
                            ang = trial["angle"] + k * (math.tau / n_bul)
                            self.projectiles.append(Projectile(
                                ex, ey, math.cos(ang) * (spd * 0.92), math.sin(ang) * (spd * 0.92),
                                ws(7), dmg, MAGENTA))
                    trial["wave_t"] = 1.25 if trial["tier"] == 1 else 1.05
                elif pat == 2:
                    # 朝向玩家的宽松三向扇弹
                    for ex, ey in trial["emitters"]:
                        ang0 = math.atan2(self.player_node.y - ey, self.player_node.x - ex)
                        spread = (-1, 0, 1) if trial["tier"] == 1 else (-2, -1, 0, 1, 2)
                        for s in spread:
                            ang = ang0 + s * 0.24
                            self.projectiles.append(Projectile(
                                ex, ey, math.cos(ang) * (spd * 1.12), math.sin(ang) * (spd * 1.12),
                                ws(6), dmg, AMBER))
                    trial["wave_t"] = 0.95 if trial["tier"] == 1 else 0.80
                else:
                    # 二层专属：双发射塔交叉花瓣弹幕
                    trial["angle"] = (trial["angle"] + 0.30) % math.tau
                    for idx_e, (ex, ey) in enumerate(trial["emitters"]):
                        sign = 1.0 if idx_e % 2 == 0 else -1.0
                        for k in range(6):
                            ang = sign * trial["angle"] + k * (math.tau / 6.0)
                            self.projectiles.append(Projectile(
                                ex, ey, math.cos(ang) * spd, math.sin(ang) * spd,
                                ws(6), dmg, GOLD))
                    trial["wave_t"] = 0.62
            # 2) 绿色校验加速球（触碰减 2.5s 并小幅回血）
            orb = trial.get("orb")
            if orb is None:
                trial["orb_cd"] -= dt
                if trial["orb_cd"] <= 0.0 and trial["time_left"] > 1.5:
                    ox, oy = self._pick_arena_point(trial["rng"], 220, 160)
                    trial["orb"] = {"x": ox, "y": oy, "r": ws(42), "t_left": 6.5}
            else:
                orb["t_left"] -= dt
                if vdist(self.player_node.x, self.player_node.y, orb["x"], orb["y"]) <= orb["r"] + self.player_node.r:
                    trial["time_left"] = max(0.0, trial["time_left"] - 2.5)
                    trial["orbs_collected"] += 1
                    self.hp = min(float(self.max_hp), float(self.hp) + 5.0)
                    self.run.hp = max(0.0, self.hp)
                    self.bus.emit(events.BATTLE_EXPLODE, x=orb["x"], y=orb["y"],
                                  radius=ws(95), color=GREEN, dud=True)
                    self.toast("拾取加速信标！倒计时 -2.5s · 生命 +5", 1.5)
                    trial["orb"] = None
                    trial["orb_cd"] = 3.2
                elif orb["t_left"] <= 0.0:
                    trial["orb"] = None
                    trial["orb_cd"] = 2.0
            if trial["time_left"] <= 0.0 and not trial["completed"]:
                trial["completed"] = True
                self.projectiles.clear()
                self.toast("弹幕试炼通过！防火墙校验完成！", 2.0)
                self.check_clear()
            return

        if mode == "BEACON_PUZZLE":
            if trial["preview_t"] > 0.0:
                trial["preview_t"] = max(0.0, trial["preview_t"] - dt)
            if trial["wrong_cd"] > 0.0:
                trial["wrong_cd"] = max(0.0, trial["wrong_cd"] - dt)
            self._tick_trial_laser(trial, dt, trim_time=False)
            px, py = self.player_node.x, self.player_node.y
            pr = self.player_node.r
            # 干扰陷阱判定（仅二层解密房）
            for trap in trial["traps"]:
                if trap["cd"] > 0.0:
                    trap["cd"] = max(0.0, trap["cd"] - dt)
                elif vdist(px, py, trap["x"], trap["y"]) <= trap["r"] + pr * 0.65:
                    trap["cd"] = 1.2
                    if getattr(self, "dash_t", 0.0) <= 0.0:
                        self.damage_player(7.0)
                        self.toast("触碰干扰伪信标！注意避开红色 × 节点", 1.4)
            beacons = trial["beacons"]
            nxt = int(trial["next_idx"])
            if nxt < len(beacons):
                target_b = beacons[nxt]
                if vdist(px, py, target_b["x"], target_b["y"]) <= target_b["r"] + pr * 0.8:
                    target_b["lit"] = True
                    trial["next_idx"] = nxt + 1
                    self.work_used = max(0.0, self.work_used - 1.0)
                    self.bus.emit(events.BATTLE_EXPLODE, x=target_b["x"], y=target_b["y"],
                                  radius=ws(105), color=GREEN, dud=True)
                    if trial["next_idx"] >= len(beacons):
                        trial["completed"] = True
                        self.toast("全部协议信标校准完成！解密通关！", 2.0)
                        self.check_clear()
                    else:
                        self.toast("信标 %d/%d 已校准！前往下一节点 %d" % (
                            trial["next_idx"], len(beacons), trial["next_idx"] + 1), 1.5)
                elif trial["wrong_cd"] <= 0.0:
                    # 若误踩靠后的未亮信标，给予明确序号提示（不暴力清空进度）
                    for other in beacons[nxt + 1:]:
                        if not other["lit"] and vdist(px, py, other["x"], other["y"]) <= other["r"] * 0.85:
                            trial["wrong_cd"] = 1.1
                            self.toast("顺序错误！请先点亮序号 %d 号信标" % (nxt + 1), 1.4)
                            break

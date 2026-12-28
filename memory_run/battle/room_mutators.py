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
from memory_run.battle.constants import PLAY, ws
from memory_run.const import CYAN, GREEN, GOLD, AMBER, RED, TEAL, clamp, seg_intersect, vdist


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
}

MUTATOR_KEYS = tuple(MUTATOR_META.keys())


class RoomMutatorMixin:
    """挂入 Battle 的普通关特殊玩法（战场异象）子系统。"""

    def init_room_mutator(self):
        self.mutator_state = None
        self._mutator_q_pen = 0.0
        room = self.room or {}
        code = str(room.get("code") or "")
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
        st = getattr(self, "mutator_state", None)
        if not st or self.state != "playing":
            self._mutator_q_pen = 0.0
            return
        kind = st["kind"]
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

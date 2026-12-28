# -*- coding: utf-8 -*-
"""全局界面交互力量感与流畅动效引擎（UI Juice & Spring Motion）。

核心职责：
1. 点击动能波纹 + 方向火花（所有界面点击即时有清脆反馈）；
2. 高权重操作（买卡、边缘卖卡、免费 ++ 合成、确认事件、地图落点）的冲击波、斜斩光效、
   浮空动能飘字与阻尼微震（3–6px 物理力量感）；
3. 连续阻尼弹簧悬停（smooth hover / press）与一次性斜向流光高光扫过（specular sheen）；
4. 无头模式（dummy driver / instant）下零阻塞，不影响任何自动化回归。
"""
import math
import random

import pygame

from memory_run.const import W, H, WHITE, CYAN, GOLD, blit_text, dim, mix, glow


def ease_out_quart(p):
    p = max(0.0, min(1.0, float(p)))
    inv = 1.0 - p
    return 1.0 - inv * inv * inv * inv


def ease_out_back(p, overshoot=1.35):
    """带微妙回弹过冲的缓出曲线：让弹窗、按钮、卡牌显现更有弹性与力量感。"""
    p = max(0.0, min(1.0, float(p)))
    c3 = overshoot + 1.0
    inv = p - 1.0
    return 1.0 + c3 * (inv ** 3) + overshoot * (inv ** 2)


class UIFeelEngine:
    """单例风格的全局界面动效状态机（由 App.update / App.draw 统一驱动）。"""

    def __init__(self, instant=False):
        self.instant = bool(instant)
        self._ripples = []      # {x, y, col, t, dur, r0, r1, rings}
        self._sparks = []       # {x, y, vx, vy, col, t, dur, size}
        self._slashes = []      # {x, y, w, col, t, dur, angle}
        self._floats = []       # {x, y, txt, col, t, dur, size}
        self._kick_t = 0.0
        self._kick_dur = 0.18
        self._kick_amp = 0.0
        self._kick_dir = (0.0, 1.0)
        self._springs = {}      # key -> float [0..1]
        self._sheens = {}       # key -> {active, t, was_hov}
        self._rng = random.Random(20261228)
        self._dt = 1.0 / 60.0

    def set_instant(self, instant):
        self.instant = bool(instant)

    # ------------------------------------------------------------ 弹簧悬停与流光
    def spring(self, key, hovered, speed=16.0):
        """连续阻尼悬停值 [0.0, 1.0]，替代生硬的 0/1 瞬跳。"""
        target = 1.0 if hovered else 0.0
        if self.instant or self._dt <= 0.0:
            self._springs[key] = target
            return target
        cur = float(self._springs.get(key, 0.0))
        k = 1.0 - math.exp(-float(speed) * self._dt)
        cur = cur + (target - cur) * k
        if abs(cur - target) < 0.004:
            cur = target
        self._springs[key] = cur
        return cur

    def draw_sheen(self, screen, rect, key, hovered, color=WHITE, radius=16, dur=0.40):
        """鼠标首次滑入控件时，一道斜向玻璃流光从左向右干脆扫过表面。"""
        if self.instant:
            return
        st = self._sheens.get(key)
        if st is None:
            st = {"was": False, "t": 99.0}
            self._sheens[key] = st
        if hovered and not st["was"]:
            st["t"] = 0.0
        st["was"] = bool(hovered)
        if st["t"] >= dur:
            return
        p = max(0.0, min(1.0, st["t"] / max(0.01, dur)))
        e = ease_out_quart(p)
        r = pygame.Rect(rect)
        if r.w < 16 or r.h < 12:
            return
        s = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        band_w = max(28, int(r.w * 0.24))
        cx = int(-band_w + (r.w + band_w * 2) * e)
        skew = int(r.h * 0.34)
        alpha = int(78 * math.sin(math.pi * p))
        if alpha > 2:
            pts = [
                (cx - band_w // 2 + skew, 0),
                (cx + band_w // 2 + skew, 0),
                (cx + band_w // 2 - skew, r.h),
                (cx - band_w // 2 - skew, r.h),
            ]
            pygame.draw.polygon(s, tuple(color[:3]) + (alpha,), pts)
            # 轻度圆角遮罩裁切，保证流光不溢出卡片边缘
            mask = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=radius)
            s.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            screen.blit(s, r.topleft)

    # ------------------------------------------------------------ 触发粒子与冲击
    def click_ripple(self, pos, color=CYAN, strength=1.0):
        """任意界面左键点击时的清脆双环波纹 + 6 枚微火花。"""
        if self.instant or pos is None:
            return
        x, y = float(pos[0]), float(pos[1])
        col = tuple(color[:3])
        self._ripples.append({
            "x": x, "y": y, "col": col, "t": 0.0, "dur": 0.28,
            "r0": 6.0, "r1": 46.0 * strength, "rings": 2,
        })
        n = max(4, int(round(6 * strength)))
        base_a = self._rng.uniform(0.0, math.tau)
        for i in range(n):
            ang = base_a + (i / float(n)) * math.tau + self._rng.uniform(-0.22, 0.22)
            spd = self._rng.uniform(110.0, 240.0) * strength
            self._sparks.append({
                "x": x, "y": y,
                "vx": math.cos(ang) * spd, "vy": math.sin(ang) * spd,
                "col": mix(col, WHITE, 0.35),
                "t": 0.0, "dur": self._rng.uniform(0.18, 0.30),
                "size": self._rng.uniform(2.2, 4.0) * strength,
            })

    def impact(self, pos, color=GOLD, power=1.0, label=None, slash=False):
        """高权重交互动作的爆发反馈：强冲击波 + 粒子束 + 微震 + 浮空动能飘字。"""
        if self.instant:
            return
        x, y = (W * 0.5, H * 0.5) if pos is None else (float(pos[0]), float(pos[1]))
        col = tuple(color[:3])
        self._ripples.append({
            "x": x, "y": y, "col": col, "t": 0.0, "dur": 0.38,
            "r0": 10.0, "r1": 108.0 * power, "rings": 2,
        })
        n = max(8, int(round(14 * power)))
        for i in range(n):
            ang = (i / float(n)) * math.tau + self._rng.uniform(-0.25, 0.25)
            spd = self._rng.uniform(180.0, 460.0) * power
            self._sparks.append({
                "x": x, "y": y,
                "vx": math.cos(ang) * spd, "vy": math.sin(ang) * spd - 40.0,
                "col": mix(col, WHITE, 0.25 if i % 2 == 0 else 0.55),
                "t": 0.0, "dur": self._rng.uniform(0.24, 0.44),
                "size": self._rng.uniform(3.0, 5.5) * power,
            })
        if slash:
            self._slashes.append({
                "x": x, "y": y, "w": 360.0 * power, "col": col,
                "t": 0.0, "dur": 0.26, "angle": self._rng.uniform(-0.18, 0.18),
            })
        if label:
            self._floats.append({
                "x": x, "y": y - 24.0, "txt": str(label), "col": col,
                "t": 0.0, "dur": 0.88, "size": max(20, int(round(24 * power))),
            })
        self.kick(amp=min(7.0, 3.8 * power), dur=0.17)

    def kick(self, amp=4.0, dur=0.16, direction=(0.0, 1.0)):
        """轻微物理阻尼微震（让合成/买卖/确认瞬间有真实的回弹力量感）。"""
        if self.instant:
            return
        if amp >= self._kick_amp or self._kick_t >= self._kick_dur:
            self._kick_amp = float(amp)
            self._kick_dur = max(0.06, float(dur))
            self._kick_t = 0.0
            self._kick_dir = (float(direction[0]), float(direction[1]))

    def shake_offset(self):
        """返回当前微震像素偏移 (ox, oy)。"""
        if self.instant or self._kick_amp <= 0.1 or self._kick_t >= self._kick_dur:
            return (0, 0)
        p = self._kick_t / max(0.01, self._kick_dur)
        decay = (1.0 - p) ** 2.2
        osc = math.cos(self._kick_t * 54.0)
        mag = self._kick_amp * decay * osc
        dx, dy = self._kick_dir
        ox = int(round(dx * mag + math.sin(self._kick_t * 41.0) * mag * 0.35))
        oy = int(round(dy * mag))
        return (ox, oy)

    # ------------------------------------------------------------ 更新与绘制
    def update(self, dt):
        dt = max(0.0, min(0.05, float(dt or 0.0)))
        self._dt = dt
        if self.instant:
            return
        if self._kick_t < self._kick_dur:
            self._kick_t += dt
            if self._kick_t >= self._kick_dur:
                self._kick_amp = 0.0
        for st in self._sheens.values():
            if st["t"] < 2.0:
                st["t"] += dt
        self._ripples = [r for r in self._ripples if self._step_item(r, dt)]
        self._slashes = [s for s in self._slashes if self._step_item(s, dt)]
        self._floats = [f for f in self._floats if self._step_item(f, dt)]
        alive_sparks = []
        drag = math.exp(-7.5 * dt)
        for sp in self._sparks:
            sp["t"] += dt
            if sp["t"] < sp["dur"]:
                sp["x"] += sp["vx"] * dt
                sp["y"] += sp["vy"] * dt
                sp["vx"] *= drag
                sp["vy"] = sp["vy"] * drag + 160.0 * dt
                alive_sparks.append(sp)
        self._sparks = alive_sparks

    @staticmethod
    def _step_item(it, dt):
        it["t"] += dt
        return it["t"] < it["dur"]

    def draw(self, screen):
        """在当前画面最顶层叠加波纹、斩光、火花与动能飘字。"""
        if self.instant:
            return
        # 1. 冲击波双环
        for r in self._ripples:
            p = r["t"] / max(0.01, r["dur"])
            e = ease_out_quart(p)
            fade = (1.0 - p) ** 1.5
            rad = int(r["r0"] + (r["r1"] - r["r0"]) * e)
            if rad > 2 and fade > 0.03:
                sz = rad * 2 + 10
                surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
                c = sz // 2
                col = r["col"]
                w_ring = max(1, int(round(3.5 * fade)))
                pygame.draw.circle(surf, col + (int(220 * fade),), (c, c), rad, w_ring)
                if r.get("rings", 1) >= 2 and rad > 10:
                    r2 = int(rad * 0.66)
                    pygame.draw.circle(surf, mix(col, WHITE, 0.5) + (int(135 * fade),), (c, c), r2, 1)
                screen.blit(surf, (int(r["x"] - c), int(r["y"] - c)))

        # 2. 横向能量斩光（合成 ++ / 异变暴击）
        for sl in self._slashes:
            p = sl["t"] / max(0.01, sl["dur"])
            e = ease_out_quart(p)
            fade = (1.0 - p) ** 1.3
            half = sl["w"] * (0.25 + 0.75 * e) * 0.5
            ca, sa = math.cos(sl["angle"]), math.sin(sl["angle"])
            p0 = (sl["x"] - ca * half, sl["y"] - sa * half)
            p1 = (sl["x"] + ca * half, sl["y"] + sa * half)
            thickness = max(2, int(round(10 * fade)))
            pygame.draw.line(screen, mix(sl["col"], WHITE, 0.5), p0, p1, thickness)
            pygame.draw.line(screen, WHITE, p0, p1, max(1, thickness // 3))

        # 3. 方向火花粒子（带速度拖尾线段，更有锋利力量感）
        for sp in self._sparks:
            p = sp["t"] / max(0.01, sp["dur"])
            fade = max(0.0, 1.0 - p)
            x, y = sp["x"], sp["y"]
            tx = x - sp["vx"] * 0.024
            ty = y - sp["vy"] * 0.024
            rad = max(1, int(round(sp["size"] * fade)))
            col = dim(sp["col"], 0.45 + 0.55 * fade)
            pygame.draw.line(screen, col, (int(tx), int(ty)), (int(x), int(y)), max(1, rad))
            pygame.draw.circle(screen, mix(col, WHITE, 0.4), (int(x), int(y)), rad)

        # 4. 动能飘字（弹性弹出 + 匀速上浮渐隐）
        for fl in self._floats:
            p = fl["t"] / max(0.01, fl["dur"])
            pop = ease_out_back(min(1.0, p / 0.22), overshoot=1.5)
            rise = ease_out_quart(p) * 58.0
            fade = 1.0 if p < 0.62 else max(0.0, (1.0 - p) / 0.38)
            if fade <= 0.03:
                continue
            sz = max(14, int(round(fl["size"] * (0.78 + 0.22 * pop))))
            col = dim(mix(fl["col"], WHITE, 0.25), fade)
            blit_text(screen, fl["txt"], (int(fl["x"]), int(fl["y"] - rise)),
                      sz, col, bold=True, anchor="center", shadow=2)


# 全局共享实例（各 UI 模块可直接调用 ui_feel.FX.spring / draw_sheen / impact）
FX = UIFeelEngine(instant=False)

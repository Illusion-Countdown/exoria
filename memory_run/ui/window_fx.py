# -*- coding: utf-8 -*-
"""Windows / Antigravity 风格双向窗口缩放打开 / 关闭动效工具。

提供轻量、零耦合的缓动与离屏缩放合成：
- 打开时（如点击左下角整备按钮、打开暂停/商店/图鉴）从锚点平滑放大至全屏并淡入；
- 关闭时（如关闭整备返回地图、退出暂停/图鉴）将旧窗口截图平滑缩回锚点并淡出，底层目标画面同步可见；
- headless / 单帧测试时自动跳过中间帧，直接输出终态，不破坏点击与截图回归。
"""
import pygame


def ease_out_cubic(p):
    p = 0.0 if p < 0.0 else (1.0 if p > 1.0 else float(p))
    inv = 1.0 - p
    return 1.0 - inv * inv * inv


def ease_in_cubic(p):
    p = 0.0 if p < 0.0 else (1.0 if p > 1.0 else float(p))
    return p * p * p


def ease_in_out_cubic(p):
    p = 0.0 if p < 0.0 else (1.0 if p > 1.0 else float(p))
    if p < 0.5:
        return 4.0 * p * p * p
    inv = -2.0 * p + 2.0
    return 1.0 - (inv * inv * inv) / 2.0


def step_progress(current, opened, dt, open_dur=0.20, close_dur=0.16, instant=False):
    """推进一个开关面板的归一化进度 [0.0, 1.0]。"""
    target = 1.0 if opened else 0.0
    if instant or dt is None or dt <= 0.0:
        return target
    dur = open_dur if opened else close_dur
    step = float(dt) / max(0.01, float(dur))
    if opened:
        return min(1.0, float(current) + step)
    return max(0.0, float(current) - step)


def blit_window_zoom(dst, surf, rect, progress, pivot="center", min_scale=0.88):
    """把离屏窗口 Surface 按 Windows 缩放风格贴到 dst 的目标 rect。"""
    p = max(0.0, min(1.0, float(progress)))
    if p <= 0.005:
        return
    r = pygame.Rect(rect)
    if p >= 0.995:
        dst.blit(surf, r.topleft)
        return
    eased = ease_out_cubic(p)
    scale = float(min_scale) + (1.0 - float(min_scale)) * eased
    nw = max(2, int(round(r.w * scale)))
    nh = max(2, int(round(r.h * scale)))
    scaled = pygame.transform.smoothscale(surf, (nw, nh))
    scaled.set_alpha(int(round(255 * min(1.0, 0.20 + 0.80 * eased))))
    if pivot == "midleft":
        pos = (r.left + int(round((1.0 - eased) * -18)), r.centery - nh // 2)
    elif pivot == "midright":
        pos = (r.right - nw + int(round((1.0 - eased) * 18)), r.centery - nh // 2)
    elif pivot == "midtop":
        pos = (r.centerx - nw // 2, r.top)
    else:
        pos = (r.centerx - nw // 2, r.centery - nh // 2)
    dst.blit(scaled, pos)


def ease_out_quart(p):
    """丝滑无过冲的四次缓出：起手快、落点稳，零回弹抖动。"""
    p = 0.0 if p < 0.0 else (1.0 if p > 1.0 else float(p))
    inv = 1.0 - p
    return 1.0 - inv * inv * inv * inv


def blit_anchored_window(dst, surf, full_rect, anchor_rect, eased):
    """在 anchor_rect（按钮/中心小框）与 full_rect 之间丝滑缩放并合成（无过冲抖动）。"""
    e = max(0.0, min(1.0, float(eased)))
    fr = pygame.Rect(full_rect)
    if e <= 0.005:
        return
    if e >= 0.995:
        dst.blit(surf, fr.topleft)
        return
    if anchor_rect is None:
        ar = pygame.Rect(
            fr.centerx - int(fr.w * 0.46),
            fr.centery - int(fr.h * 0.46),
            int(fr.w * 0.92),
            int(fr.h * 0.92),
        )
    else:
        ar = pygame.Rect(anchor_rect)
    cx = ar.centerx + (fr.centerx - ar.centerx) * e
    cy = ar.centery + (fr.centery - ar.centery) * e
    min_w = max(ar.w, int(fr.w * 0.22))
    min_h = max(ar.h, int(fr.h * 0.22))
    nw = max(4, int(round(min_w + (fr.w - min_w) * e)))
    nh = max(4, int(round(min_h + (fr.h - min_h) * e)))
    scaled = pygame.transform.smoothscale(surf, (nw, nh))
    alpha = int(round(255 * (e ** 0.68)))
    scaled.set_alpha(alpha)
    px = int(round(cx - nw / 2.0))
    py = int(round(cy - nh / 2.0))
    dst.blit(scaled, (px, py))


class WindowZoomer:
    """管理 App 级界面打开 / 关闭的双向 Antigravity 风格窗口缩放过渡。"""

    ZOOM_STATES = frozenset({
        "pause", "shop", "deck", "codex", "manual", "runtime_room",
        "settlement", "entry", "help",
    })

    def __init__(self, instant=False, duration=0.20, close_duration=0.17):
        self.instant = bool(instant)
        self.duration = float(duration)
        self.close_duration = float(close_duration)
        self._last_key = None
        self._stack = []          # 界面导航栈：弹出新界面播 open，弹回下层界面播 close
        self._mode = "idle"       # "idle" | "open" | "close"
        self._progress = 1.0
        self._buf = None
        self._bg = None
        self._closing_surf = None
        self._anchor = None

    def notify(self, key, prev_surface=None, anchor_rect=None):
        """在界面 key 变化时按导航栈触发弹出（open）或弹掉（close）缩放动画。"""
        if key == self._last_key:
            return
        prev_key = self._last_key
        self._last_key = key
        if self.instant or prev_key is None:
            self._stack = [key]
            self._mode = "idle"
            self._progress = 1.0
            self._bg = None
            self._closing_surf = None
            self._anchor = None
            return
        if key == "end":
            self._stack = [key]
            self._mode = "report"
            self._progress = 0.0
            self._bg = self._closing_surf = self._anchor = None
            return
        # 栈回退判定：目标界面已在栈中（例如 商店 -> 整备 -> 返回商店，或 地图 -> 商店 -> 返回地图）
        if key in self._stack:
            idx = self._stack.index(key)
            self._stack = self._stack[:idx + 1]
            if prev_key in self.ZOOM_STATES and prev_surface is not None:
                self._mode = "close"
                self._progress = 0.0
                self._anchor = pygame.Rect(anchor_rect) if anchor_rect is not None else None
                self._bg = None
                try:
                    self._closing_surf = prev_surface.copy()
                except Exception:
                    self._closing_surf = None
            else:
                self._mode = "idle"
                self._progress = 1.0
                self._bg = None
                self._closing_surf = None
                self._anchor = None
            return
        if key in self.ZOOM_STATES:
            # 入栈弹出新窗口：新画面从锚点平滑放大浮现
            self._stack.append(key)
            self._mode = "open"
            self._progress = 0.0
            self._anchor = pygame.Rect(anchor_rect) if anchor_rect is not None else None
            self._closing_surf = None
            try:
                self._bg = prev_surface.copy() if prev_surface is not None else None
            except Exception:
                self._bg = None
        elif prev_key in self.ZOOM_STATES and prev_surface is not None:
            # 退出至非模态基础页：清空栈并播关闭缩回
            self._stack = [key]
            self._mode = "close"
            self._progress = 0.0
            self._anchor = pygame.Rect(anchor_rect) if anchor_rect is not None else None
            self._bg = None
            try:
                self._closing_surf = prev_surface.copy()
            except Exception:
                self._closing_surf = None
        else:
            self._stack = [key]
            self._mode = "idle"
            self._progress = 1.0
            self._bg = None
            self._closing_surf = None
            self._anchor = None

    def update(self, dt):
        if self.instant or self._mode == "idle":
            self._progress = 1.0
            self._mode = "idle"
            return
        dur = .32 if self._mode == "report" else self.duration if self._mode == "open" else self.close_duration
        self._progress = min(1.0, self._progress + max(0.0, float(dt)) / max(0.02, dur))
        if self._progress >= 1.0:
            self._mode = "idle"
            self._bg = None
            self._closing_surf = None

    @property
    def active(self):
        return (not self.instant) and (self._mode != "idle") and (self._progress < 0.995)

    def compose(self, canvas):
        """将当前 canvas 与打开/关闭缩放动画合成。"""
        if not self.active:
            return
        if self._mode == "report":
            # A short staggered reveal, without moving controls or retaining the last battle frame.
            w,h=canvas.get_size()
            for i in range(12):
                right=w*(i+1)//12
                top=int(h*ease_out_cubic(max(0,(self._progress-.014*i)/(1-.014*i))))
                if top<h:
                    canvas.fill((6,15,28),(w*i//12,top,right-w*i//12,h-top))
                    pygame.draw.line(canvas,(46,114,138),(w*i//12,top),(right-1,top),2)
            return
        w, h = canvas.get_size()
        full = pygame.Rect(0, 0, w, h)
        if self._mode == "open":
            if self._buf is None or self._buf.get_size() != (w, h):
                self._buf = pygame.Surface((w, h))
            self._buf.blit(canvas, (0, 0))
            if self._bg is not None and self._bg.get_size() == (w, h):
                canvas.blit(self._bg, (0, 0))
                dim_s = pygame.Surface((w, h), pygame.SRCALPHA)
                dim_s.fill((4, 7, 13, int(135 * ease_out_cubic(self._progress))))
                canvas.blit(dim_s, (0, 0))
            else:
                canvas.fill((7, 10, 16))
            blit_anchored_window(canvas, self._buf, full, self._anchor,
                                 ease_out_quart(self._progress))
        elif self._mode == "close" and self._closing_surf is not None:
            e = 1.0 - ease_in_cubic(self._progress)
            if e > 0.01:
                dim_s = pygame.Surface((w, h), pygame.SRCALPHA)
                dim_s.fill((4, 7, 13, int(110 * e)))
                canvas.blit(dim_s, (0, 0))
                blit_anchored_window(canvas, self._closing_surf, full, self._anchor, e)

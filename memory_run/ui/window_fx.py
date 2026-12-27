# -*- coding: utf-8 -*-
"""Windows 风格窗口缩放打开 / 关闭动效工具。

提供轻量、零耦合的缓动与离屏缩放合成：
- 打开时从 min_scale(0.88) 经 ease-out-cubic 约 0.18s 平滑放大至 1.00 并淡入；
- 关闭时快速平滑缩回并淡出；
- headless / 单帧测试时自动跳过中间帧，直接输出 1.00 满尺寸，不破坏点击与截图回归。
"""
import pygame


def ease_out_cubic(p):
    p = 0.0 if p < 0.0 else (1.0 if p > 1.0 else float(p))
    inv = 1.0 - p
    return 1.0 - inv * inv * inv


def ease_in_cubic(p):
    p = 0.0 if p < 0.0 else (1.0 if p > 1.0 else float(p))
    return p * p * p


def step_progress(current, opened, dt, open_dur=0.18, close_dur=0.14, instant=False):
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
    scaled.set_alpha(int(round(255 * min(1.0, 0.25 + 0.75 * eased))))
    if pivot == "midleft":
        pos = (r.left + int(round((1.0 - eased) * -18)), r.centery - nh // 2)
    elif pivot == "midright":
        pos = (r.right - nw + int(round((1.0 - eased) * 18)), r.centery - nh // 2)
    elif pivot == "midtop":
        pos = (r.centerx - nw // 2, r.top)
    else:
        pos = (r.centerx - nw // 2, r.centery - nh // 2)
    dst.blit(scaled, pos)


class WindowZoomer:
    """管理 App 级界面切换 / 弹窗的 Windows 缩放过渡效果。"""

    ZOOM_STATES = frozenset({
        "pause", "shop", "deck", "codex", "manual", "runtime_room",
        "settlement", "entry", "help",
    })

    def __init__(self, instant=False, duration=0.17):
        self.instant = bool(instant)
        self.duration = float(duration)
        self._last_key = None
        self._progress = 1.0
        self._buf = None
        self._bg = None

    def notify(self, key, bg_surface=None):
        """在界面 key 变化时触发一次窗口弹开动画。"""
        if key == self._last_key:
            return
        self._last_key = key
        if self.instant or key not in self.ZOOM_STATES:
            self._progress = 1.0
            self._bg = None
            return
        self._progress = 0.0
        if bg_surface is not None:
            try:
                self._bg = bg_surface.copy()
            except Exception:
                self._bg = None

    def update(self, dt):
        if self.instant or self._progress >= 1.0:
            self._progress = 1.0
            return
        self._progress = min(1.0, self._progress + max(0.0, float(dt)) / max(0.02, self.duration))

    @property
    def active(self):
        return (not self.instant) and (0.0 <= self._progress < 0.995)

    def compose(self, canvas):
        """若正在弹开动画中，将当前 canvas 作为缩放窗口叠加在背景之上。"""
        if not self.active:
            return
        w, h = canvas.get_size()
        if self._buf is None or self._buf.get_size() != (w, h):
            self._buf = pygame.Surface((w, h))
        self._buf.blit(canvas, (0, 0))
        if self._bg is not None and self._bg.get_size() == (w, h):
            canvas.blit(self._bg, (0, 0))
            dim_s = pygame.Surface((w, h), pygame.SRCALPHA)
            dim_s.fill((4, 7, 12, int(140 * ease_out_cubic(self._progress))))
            canvas.blit(dim_s, (0, 0))
        else:
            canvas.fill((7, 10, 16))
        blit_window_zoom(canvas, self._buf, (0, 0, w, h), self._progress,
                         pivot="center", min_scale=0.92)

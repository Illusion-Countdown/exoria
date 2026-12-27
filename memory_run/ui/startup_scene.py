# -*- coding: utf-8 -*-
"""冷启动词标（#286 设计稿 / #307 接入）。

只在默认场景标题启动时显示一次：暗底、EXORIA 词标、青色星芒、电路线和
「内 存 远 征」。时间轴严格为 180ms 淡入 + 1400ms 停留 + 220ms 淡出，
总长 1.8 秒；由 App.update 推进，不阻塞事件循环。

无头、终端标题、场景素材或词标缺失时走原路径，不进入这里。此模块只做
表现：不读存档、不写图鉴、不改流程。
"""
import math
import os
from pathlib import Path

import pygame

from memory_run.const import W, H, blit_text

BOOT_TOTAL = 1.8
FADE_IN = 0.18
HOLD = 1.40
FADE_OUT = 0.22
RUNTIME_CAPTION = "R U N T I M E　 /　 0 1"
SUBTITLE = "内 存 远 征"
SKIP_LABEL = "Enter　跳过 ›"

HOME_DIR = Path(__file__).resolve().parents[2] / "assets" / "menu" / "home"
LOGO_PATH = HOME_DIR / "logo_wordmark.png"

_BOOT_SURFACE = None
_LOGO_SURFACE = None

# 取自 #286 design286/index.html 的 boot 布局/配色（2560×1440 设计坐标）。
_FULL_LINES = (
    [(0, 530), (380, 530), (530, 680), (750, 680)],
    [(0, 550), (370, 550), (520, 700), (650, 700)],
    [(2560, 830), (2180, 830), (2030, 680), (1810, 680)],
    [(2560, 810), (2190, 810), (2040, 660), (1910, 660)],
)
_LINE_COLOR = (67, 140, 167)
_STAR_COLOR = (129, 237, 255)
_CAPTION_COLOR = (124, 231, 250)
_SUBTITLE_COLOR = (182, 206, 222)
_SKIP_COLOR = (237, 246, 255)


def _mix(a, b, k):
    k = max(0.0, min(1.0, k))
    return tuple(int(round(a[i] + (b[i] - a[i]) * k)) for i in range(3))


def reset_cache():
    """测试/热重载用：丢弃已构造的静态画面和缩放词标。"""
    global _BOOT_SURFACE, _LOGO_SURFACE
    _BOOT_SURFACE = None
    _LOGO_SURFACE = None


def _build_background():
    """用低分辨率椭圆渐变再放大，避免每帧逐像素算 2K 渐变。"""
    small = pygame.Surface((320, 180))
    center = (16, 53, 77)      # #10354d
    mid = (8, 25, 44)          # #08192c
    edge = (4, 12, 23)         # #040c17
    for y in range(180):
        fy = (y + 0.5) / 180.0
        dy = (fy - 0.49) / 0.51
        for x in range(320):
            fx = (x + 0.5) / 320.0
            dx = (fx - 0.5) / 0.5
            r = math.sqrt(dx * dx + dy * dy)
            if r <= 0.32:
                c = _mix(center, mid, r / 0.32)
            elif r < 0.69:
                c = _mix(mid, edge, (r - 0.32) / 0.37)
            else:
                c = edge
            small.set_at((x, y), c)
    bg = pygame.transform.smoothscale(small, (W, H))
    # 80px 极淡网格；掩膜只保留中心衰减氛围，用低透明度叠层即可。
    grid = pygame.Surface((W, H), pygame.SRCALPHA)
    for x in range(0, W, 80):
        pygame.draw.line(grid, (105, 200, 239, 10), (x, 0), (x, H), 1)
    for y in range(0, H, 80):
        pygame.draw.line(grid, (105, 200, 239, 10), (0, y), (W, y), 1)
    bg.blit(grid, (0, 0))
    return bg


def _load_logo_surface():
    global _LOGO_SURFACE
    if _LOGO_SURFACE is None:
        logo = pygame.image.load(str(LOGO_PATH))
        if pygame.display.get_surface() is not None:
            logo = logo.convert_alpha()
        _LOGO_SURFACE = pygame.transform.smoothscale(logo, (875, 165))
    return _LOGO_SURFACE


def assets_ready():
    """仅默认场景模式且词标/新标题素材完整时可播启动画面。"""
    if os.environ.get("REAI_TITLE_STYLE", "scene").lower() == "terminal":
        return False
    try:
        from memory_run.ui import title_scene
        if not title_scene.new_assets_ready():
            return False
        return LOGO_PATH.is_file()
    except Exception:
        return False


def prepare():
    """构造可复用的静态启动画面；资源缺失或损坏返回 False。"""
    global _BOOT_SURFACE
    if _BOOT_SURFACE is not None:
        return True
    try:
        bg = _build_background()
        for pts in _FULL_LINES:
            pygame.draw.lines(bg, _LINE_COLOR, False, pts, 2)
        for cx, cy in ((750, 680), (1810, 680)):
            pygame.draw.circle(bg, _LINE_COLOR, (cx, cy), 11, 2)
        logo = _load_logo_surface()
        bg.blit(logo, (842, 550))
        # 词标中轴星芒，对应 #286 HTML boot 的 1258,550,44×165 clip-path。
        star = [(0.50, 0.00), (0.58, 0.41), (1.00, 0.47),
                (0.58, 0.53), (0.50, 1.00), (0.42, 0.53),
                (0.00, 0.47), (0.42, 0.41)]
        pts = [(1258 + int(round(x * 44)), 550 + int(round(y * 165)))
               for x, y in star]
        pygame.draw.polygon(bg, _STAR_COLOR, pts)
        blit_text(bg, RUNTIME_CAPTION, (W // 2, 445), 22, _CAPTION_COLOR,
                  mono=True, anchor="midtop")
        blit_text(bg, SUBTITLE, (W // 2, 788), 26, _SUBTITLE_COLOR,
                  anchor="midtop")
        blit_text(bg, SKIP_LABEL, (W - 64, 1338), 24, _SKIP_COLOR,
                  anchor="midright")
        _BOOT_SURFACE = bg
        return True
    except Exception:
        _BOOT_SURFACE = None
        return False


def alpha_at(t):
    """输入 0..1.8 秒；返回 0..1 的整屏淡入/停留/淡出权重。"""
    t = max(0.0, float(t or 0.0))
    if t < FADE_IN:
        return t / FADE_IN
    if t < FADE_IN + HOLD:
        return 1.0
    if t < BOOT_TOTAL:
        return max(0.0, (BOOT_TOTAL - t) / FADE_OUT)
    return 0.0


def draw(screen, t):
    """画一帧启动词标（全画布暗底，整体按时间轴淡入淡出）。"""
    screen.fill((0, 0, 0))
    if not prepare():
        return False
    a = alpha_at(t)
    if a <= 0.0:
        return True
    surf = _BOOT_SURFACE
    alpha = int(round(255 * a))
    if alpha < 255:
        surf.set_alpha(alpha)
        screen.blit(surf, (0, 0))
        surf.set_alpha(255)
    else:
        screen.blit(surf, (0, 0))
    return True

# -*- coding: utf-8 -*-
"""2.5D 场景化标题菜单（原型）。

背景/前景是 `tools/title_scene_art.py` 生成的分层 2K 图；
运行时用视差、DeepSeek 立绘、小蓝鲸、灯光与浮尘做 2.5D 拼合。

标题页不再常驻菜单按钮：鼠标移到人物、电脑、书柜或画框上时，
才出现对应的场景标签（切换角色 / 开始游戏 / 操作与规则 / 自定义关卡）。
所有判定仍返回原来的 App 按钮 key。
"""
from __future__ import annotations

import math
import random
from pathlib import Path

import pygame

from memory_run.const import W, H, clamp, glow, blit_text, text_w
from memory_run.content.avatars import GIRLS, GIRL_BY_ID, DEFAULT_GIRL_ID
from memory_run.ui import deepseek_art
from memory_run.ui.render_common import draw_girl

ROOT = Path(__file__).resolve().parents[2]
ASSET_DIR = ROOT / "assets" / "menu"
PADX, PADY = 96, 64

_WHITE = (255, 238, 212)
_WHITE_DIM = (224, 202, 173)
_AMBER = (255, 190, 110)
_AMBER_L = (218, 148, 76)
_AMBER_D = (96, 58, 32)
_INK = (19, 12, 9)
_CYAN = (117, 225, 232)

_ASSETS = None
_PANEL_CACHE = {}
_PARTICLES = None


def assets_ready():
    return ((ASSET_DIR / "title_room_back.png").is_file()
            and (ASSET_DIR / "title_room_front.png").is_file())


def _convert(img, alpha=False):
    try:
        if pygame.display.get_surface() is not None:
            return img.convert_alpha() if alpha else img.convert()
    except Exception:
        pass
    return img


def _load_assets():
    global _ASSETS
    if _ASSETS is not None:
        return _ASSETS
    if not assets_ready():
        _ASSETS = (None, None)
        return _ASSETS
    try:
        back = _convert(pygame.image.load(str(ASSET_DIR / "title_room_back.png")))
        front = _convert(pygame.image.load(str(ASSET_DIR / "title_room_front.png")),
                         alpha=True)
        _ASSETS = (back, front)
    except Exception:
        _ASSETS = (None, None)
    return _ASSETS


def _panel(dst, rect, fill, border=None, radius=16, bw=2):
    """带 alpha 的圆角玻璃板；同尺寸/颜色组合会缓存。"""
    key = (rect.w, rect.h, fill, border, radius, bw)
    surf = _PANEL_CACHE.get(key)
    if surf is None:
        surf = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
        pygame.draw.rect(surf, fill, (0, 0, rect.w, rect.h),
                         border_radius=radius)
        if border:
            pygame.draw.rect(surf, border, (0, 0, rect.w, rect.h),
                             bw, border_radius=radius)
        _PANEL_CACHE[key] = surf
    dst.blit(surf, rect.topleft)


def _particle_data():
    global _PARTICLES
    if _PARTICLES is None:
        rnd = random.Random(20261217)
        _PARTICLES = [
            (rnd.uniform(80, 2480), rnd.uniform(140, 1320),
             rnd.uniform(0, math.tau), rnd.uniform(6, 22),
             rnd.uniform(0.7, 1.8), rnd.uniform(3.5, 8.0))
            for _ in range(26)
        ]
    return _PARTICLES


def _draw_dust(screen, t, dx, dy):
    """暖色浮尘：小半径用加色光晕，落在中景和桌面之间。"""
    for i, (x, y, ph, speed, size, rad) in enumerate(_particle_data()):
        px = x + math.sin(t * 0.22 + ph) * 34 + math.sin(t * speed + ph) * 12
        py = (y - (t * speed * 13 + ph * 24) % 1500) + math.cos(t * 0.17 + ph) * 18
        if i % 4 == 0:
            continue
        glow(screen, px + dx * (0.8 + (i % 3) * 0.12),
             py + dy * 0.6, size + 4, (255, 198, 135), 0.10)
        pygame.draw.circle(screen, (206, 171, 127),
                           (int(px + dx * 0.85), int(py + dy * 0.6)),
                           max(1, int(size * 0.23)))


def _steam(screen, t, dx, dy):
    """杯口蒸汽：小尺寸透明层，帧间只做缓慢上升/散开。"""
    surf = pygame.Surface((180, 150), pygame.SRCALPHA)
    for i in range(5):
        ph = (t * 0.35 + i * 0.21) % 1.0
        alpha = int(46 * (1.0 - ph))
        if alpha <= 1:
            continue
        x = 92 + math.sin(ph * 4.5 + i * 1.7) * 18 * ph
        y = 128 - ph * 100
        r = 10 + int(ph * 18)
        pygame.draw.circle(surf, (235, 209, 175, alpha),
                           (int(x), int(y)), r)
    screen.blit(surf, (int(1450 + dx), int(1010 + dy)))


def _draw_character(screen, t, girl, dx, dy):
    """标题里的自机立绘。DeepSeek 用新立绘直接定位，Claude 保持旧图。"""
    if girl["id"] == "deepseek":
        # 直接定位：角色坐在桌后，桌面在腰线附近，遮住下半身。
        bob = math.sin(t * 0.9) * 2.2
        deepseek_art.draw_portrait(screen, int(1848 + dx * 1.15),
                                   int(1500 + dy * 0.8 + bob), 900)
        return
    s = 620 / 84.0
    cy = 1260 - 26 * s
    draw_girl(screen, int(1848 + dx * 1.15), int(cy + dy * 0.8), s,
              girl["color"], girl["hair"], 0, t,
              portrait=True, gid=girl["id"])


def _draw_whale(screen, t, dx, dy):
    wx = 1418 + dx * 1.25 + math.sin(t * 0.42) * 16
    wy = 1042 + dy * 0.8 + math.sin(t * 1.15) * 8
    deepseek_art.draw_whale(screen, (int(wx), int(wy)), state="think",
                            height=128)


def _hotspots(girl_id):
    """当前可交互物件；标签只在悬停时画，按钮 key 仍然交给 App。"""
    other = "claude" if girl_id == "deepseek" else "deepseek"
    return [
        {
            "key": "girl_" + other,
            "rect": pygame.Rect(1584, 510, 556, 650),
            "label": "切换角色",
            "sub": "SWITCH  ·  " + other.upper(),
            "label_pos": (1848, 555 if girl_id == "deepseek" else 600),
        },
        {
            "key": "formal",
            "rect": pygame.Rect(1005, 822, 415, 356),
            "label": "开始游戏",
            "sub": "START RUN",
            "label_pos": (1225, 868),
        },
        {
            "key": "help",
            "rect": pygame.Rect(30, 166, 476, 842),
            "label": "操作与规则",
            "sub": "MANUAL",
            "label_pos": (268, 650),
        },
        {
            "key": "custom",
            "rect": pygame.Rect(746, 172, 462, 440),
            "label": "自定义关卡",
            "sub": "CUSTOM LEVELS",
            "label_pos": (977, 212),
        },
    ]


def _hover_label(screen, text, sub, pos, t):
    """只在对应物件被悬停时出现的小标签，像场景里的可交互提示。"""
    lw = max(text_w(text, 24, bold=True), text_w(sub, 11, mono=True)) + 82
    rect = pygame.Rect(0, 0, int(lw), 64)
    rect.center = (int(pos[0]), int(pos[1]))
    _panel(screen, rect, (17, 11, 8, 226), (255, 198, 122, 176),
           radius=11, bw=2)
    pulse = 0.5 + 0.5 * math.sin(t * 4.0)
    col = (255, 211, 145) if pulse > 0.35 else _AMBER
    cx, cy = rect.x + 30, rect.centery
    pygame.draw.polygon(screen, col,
                        [(cx, cy - 9), (cx + 9, cy),
                         (cx, cy + 9), (cx - 9, cy)])
    blit_text(screen, text, (rect.x + 52, rect.y + 9), 24, _WHITE,
              bold=True, shadow=2)
    blit_text(screen, sub, (rect.x + 53, rect.y + 38), 11, _AMBER,
              mono=True)
    return rect


def draw_title_scene(screen, t, girl_id=DEFAULT_GIRL_ID, mouse=None):
    if girl_id not in GIRL_BY_ID:
        girl_id = DEFAULT_GIRL_ID
    girl = GIRL_BY_ID.get(girl_id, GIRLS[0])
    back, front = _load_assets()
    if back is None or front is None:
        return {}

    mx, my = (0.5, 0.5)
    if mouse is not None:
        mx = clamp(mouse[0] / float(W), 0.0, 1.0)
        my = clamp(mouse[1] / float(H), 0.0, 1.0)
    # 视差：背景慢、人物中、桌面和植物最近。
    bx = (mx - 0.5) * 26.0 + math.sin(t * 0.27) * 6.0
    by = (my - 0.5) * 12.0 + math.cos(t * 0.21) * 3.5
    dx, dy = int(round(bx)), int(round(by))

    screen.fill((12, 8, 6))
    screen.blit(back, (-PADX + dx, -PADY + dy))
    # 吊灯/窗光的细微呼吸，让静态背景有生命。
    glow(screen, 1382 + dx, 286 + dy, 250, (255, 184, 97),
         0.035 + 0.01 * math.sin(t * 1.7))
    glow(screen, 1960 + dx, 560 + dy, 360, (255, 170, 95),
         0.018 + 0.006 * math.sin(t * 0.8 + 1.2))

    # 人物坐在桌后：只画桌面以上的部分，剩余部分由前景桌面遮住。
    screen.set_clip(pygame.Rect(0, 0, W, 1140))
    _draw_character(screen, t, girl, dx, dy)
    if girl["id"] == "deepseek":
        _draw_whale(screen, t, dx, dy)
    screen.set_clip(None)
    # 桌面、杯子和前景植物在人物之上；桌子跟随最近一层视差。
    fdx = int(round(bx * 1.7))
    fdy = int(round(by * 1.7))
    screen.blit(front, (-PADX + fdx, -PADY + fdy))
    _steam(screen, t, fdx, fdy)
    _draw_dust(screen, t, dx, dy)

    # ------------------------------------------------------------ 左侧文字
    blit_text(screen, "DANGLING // RUN", (118, 92), 16, _CYAN, mono=True,
              shadow=2)
    blit_text(screen, "内存远征", (112, 112), 92, _WHITE, bold=True,
              shadow=4)
    blit_text(screen, "M E M O R Y   R U N", (125, 230), 16, _AMBER,
              mono=True, shadow=2)
    blit_text(screen, "把卡组塞进 5×5 的内存，留白就是你的工作内存。",
              (122, 270), 20, _WHITE_DIM, shadow=2)
    blit_text(screen, "剪断引用，让整片对象归零；画质是你的血，也是你的伤害。",
              (122, 302), 15, (202, 174, 143), shadow=2)
    pygame.draw.line(screen, (202, 142, 78), (126, 342), (500, 342), 2)
    pygame.draw.polygon(screen, _AMBER,
                        [(500, 342), (490, 335), (490, 349)])

    # 常驻菜单已移除：鼠标移到场景物件上才显示标签与可点击区域。
    spots = _hotspots(girl_id)
    buttons = {s["key"]: s["rect"] for s in spots}
    hovered = None
    if mouse is not None:
        for s in spots:
            if s["rect"].collidepoint(mouse):
                hovered = s
                break

    if hovered is not None:
        _hover_label(screen, hovered["label"], hovered["sub"],
                     hovered["label_pos"], t)
    return buttons

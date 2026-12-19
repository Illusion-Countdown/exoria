# -*- coding: utf-8 -*-
"""2.5D 场景化标题菜单（双角色同屏选角占位）。

背景/前景是 `tools/title_scene_art.py` 生成的分层 2K 图；
运行时用视差、DeepSeek / Claude 立绘、小蓝鲸、灯光与浮尘做 2.5D 拼合。

#219 的双人占位接口（设计坐标 2560×1440，未计视差）：
- Claude 站在书柜旁，DeepSeek 在窗边桌后；
- 两人始终同屏，悬停只显示标签/微光，点击各自区域才选中；
- 电脑、墙上引用图、书柜分别沿用 formal / custom / help；
- 小蓝鲸固定在 DeepSeek 身边，不随切换消失。

以下坐标是给 D 精绘替换时对齐用的接口常量，见 CHARACTERS / _HOTSPOT_SPECS。
点击区和标签会按各自图层做同样的视差偏移。
"""
from __future__ import annotations

import math
import random
from pathlib import Path

import pygame

from memory_run.const import W, H, clamp, glow, blit_text, text_w
from memory_run.content.avatars import GIRLS, GIRL_BY_ID, DEFAULT_GIRL_ID
from memory_run.ui import deepseek_art
try:
    from memory_run.ui import claude_art
except Exception:  # 独立合并 #219 时允许先没有 #243 的新立绘
    claude_art = None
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

# ---------------------------------------------------------------- 标题场景接口
# #219 / D 精绘留白基准：以下均为 2560×1440 设计坐标，不含视差。
CHARACTERS = {
    "claude": {
        "x": 728,                 # 脚底中心 x
        "bottom": 1354,           # 立绘底部（脚底）
        "top": 546,               # 立绘顶部（由 height 反推）
        "height": 808,            # 目标显示高度（包含透明边距）
        "hit": (521, 546, 414, 808),
        "label_pos": (728, 470),  # 悬停标签中心
        "marker_pos": (728, 524), # 选中标记
        "glow_pos": (728, 930),
        "depth": (1.15, 0.80),
        "color": _AMBER,
        "clip_bottom": None,
        "shadow": (260, 34),      # 脚底接触阴影 (宽, 高)
    },
    "deepseek": {
        "x": 1848,
        "bottom": 1500,
        "top": 544,
        "height": 956,
        "hit": (1610, 544, 487, 514),
        "label_pos": (1848, 470),
        "marker_pos": (1848, 522),
        "glow_pos": (1848, 820),
        "depth": (1.15, 0.80),
        "color": _CYAN,
        "clip_bottom": 1140,      # 桌面以下交给前景图遮挡；此处仅作安全裁切
        "shadow": None,
    },
}

# 由前到后排列：优先保证前景物件不被人物点击区误伤。
_HOTSPOT_SPECS = (
    {"key": "formal", "rect": (1005, 870, 415, 325), "depth": (1.70, 1.70),
     "label": "开始游戏", "sub": "START RUN", "label_pos": (1225, 830)},
    {"key": "girl_claude", "rect": (521, 546, 414, 808),
     "gid": "claude", "depth": CHARACTERS["claude"]["depth"]},
    {"key": "girl_deepseek", "rect": (1610, 544, 487, 514),
     "gid": "deepseek", "depth": CHARACTERS["deepseek"]["depth"]},
    {"key": "custom", "rect": (762, 250, 439, 286), "depth": (1.0, 1.0),
     "label": "自定义关卡", "sub": "CUSTOM LEVELS", "label_pos": (981, 212)},
    {"key": "help", "rect": (42, 347, 464, 650), "depth": (1.0, 1.0),
     "label": "操作与规则", "sub": "MANUAL", "label_pos": (268, 650)},
)

# 电脑屏幕四角（设计坐标）。B 现在在屏幕内叠加当前自机名字。
COMPUTER_SCREEN_QUAD = ((1102, 922), (1338, 902),
                        (1365, 1065), (1129, 1086))
SCREEN_NAME_POS = (1134, 936)
SCREEN_NAME_SIZE = 18

# 可调场景锚点（换图时 D 只需在 PR 里给新坐标，B 同步这里）。
CUP_RIM = (1494, 1040)          # 杯口中心；蒸汽从这里升起
STEAM_ORIGIN = (92, 128)        # _steam 内部粒子原点
LAMP_GLOW = (1382, 286)         # 吊灯灯芯
WINDOW_GLOW = (1960, 560)       # 窗光落点
WHALE_ANCHOR = (1552, 1028)     # DeepSeek 身边小蓝鲸
DESK_OCCLUSION_Y = 1081         # 当前前景桌沿在 DeepSeek x=1848 处的遮挡线
DEEPSEEK_SAFE_CLIP_Y = 1140     # 立绘安全裁切，真正遮挡由前景图完成
TITLE_SAFE_RECT = (104, 88, 600, 300)  # 程序排版的标题/副标题最大安全区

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
    """杯口蒸汽：小尺寸透明层，原点由 CUP_RIM 可调。"""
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
    # 让内部 (STEAM_ORIGIN) 落在 CUP_RIM 上，而不是写死 blit 位置。
    sx = CUP_RIM[0] - STEAM_ORIGIN[0] + dx
    sy = CUP_RIM[1] - STEAM_ORIGIN[1] + dy
    screen.blit(surf, (int(sx), int(sy)))


def _contact_shadow(screen, cx, y, size):
    w, h = size
    surf = pygame.Surface((int(w), int(h)), pygame.SRCALPHA)
    pygame.draw.ellipse(surf, (20, 12, 9, 92), (0, 0, int(w), int(h)))
    screen.blit(surf, (int(round(cx - w / 2.0)), int(round(y - h / 2.0))))


def _draw_character(screen, t, gid, dx, dy):
    """绘制一个标题角色；两人始终都画，不再只画当前自机。"""
    spec = CHARACTERS[gid]
    girl = GIRL_BY_ID.get(gid, GIRLS[0])
    x = int(round(spec["x"] + dx * spec["depth"][0]))
    bottom = int(round(spec["bottom"] + dy * spec["depth"][1]))
    bob = math.sin(t * 0.9 + (0.7 if gid == "claude" else 0.0)) * 2.2
    bottom_anim = int(round(bottom + bob))
    if gid == "deepseek":
        if deepseek_art.draw_portrait(screen, x, bottom_anim, spec["height"]):
            return
    if gid == "claude" and claude_art is not None and claude_art.available():
        if claude_art.draw_portrait(screen, x, bottom_anim, spec["height"]):
            return
    # 缺新立绘时回落到旧 pet 立绘；保持同一脚底锚点。
    s = spec["height"] / 84.0
    cy = bottom_anim - 26 * s
    draw_girl(screen, x, int(round(cy)), s, girl["color"], girl["hair"], 0,
              t, portrait=True, gid=gid)


def _draw_glow(screen, gid, selected, hovered, dx, dy, t):
    spec = CHARACTERS[gid]
    strength = 0.0
    if selected:
        strength += 0.075
    if hovered:
        strength += 0.055
    if strength <= 0:
        return
    gx = spec["glow_pos"][0] + dx * spec["depth"][0]
    gy = spec["glow_pos"][1] + dy * spec["depth"][1]
    glow(screen, gx, gy, 360, spec["color"],
         strength * (0.90 + 0.10 * math.sin(t * 2.0)))


def _draw_whale(screen, t, dx, dy, active=False):
    """小蓝鲸始终在 DeepSeek 身边；悬停/选中时轻轻回应。"""
    speed = 1.35 if active else 0.42
    wx = WHALE_ANCHOR[0] + dx * 1.25 + math.sin(t * speed) * 16
    wy = WHALE_ANCHOR[1] + dy * 0.8 + math.sin(t * 1.15) * 8
    if active:
        glow(screen, wx, wy - 36, 88, _CYAN, 0.08 + 0.025 * math.sin(t * 3.0))
    deepseek_art.draw_whale(screen, (int(wx), int(wy)), state="think",
                            height=128)


def _hotspots(girl_id, bx, by):
    """五个入口；返回键名、屏幕矩形和跟随图层的标签位置。"""
    out = []
    for raw in _HOTSPOT_SPECS:
        key = raw["key"]
        if key.startswith("girl_"):
            gid = raw["gid"]
            spec = CHARACTERS[gid]
            g = GIRL_BY_ID.get(gid, GIRLS[0])
            selected = gid == girl_id
            label = "当前自机" if selected else "选择 " + g["name"]
            sub = g["en"] + (" · SELECTED" if selected else " · CLICK TO SELECT")
            label_pos = spec["label_pos"]
        else:
            label, sub = raw["label"], raw["sub"]
            label_pos = raw["label_pos"]
        rx, ry, rw, rh = raw["rect"]
        depth = raw["depth"]
        ox = int(round(bx * depth[0]))
        oy = int(round(by * depth[1]))
        rect = pygame.Rect(rx + ox, ry + oy, rw, rh)
        lpos = (label_pos[0] + ox, label_pos[1] + oy)
        out.append({"key": key, "rect": rect, "label": label, "sub": sub,
                    "label_pos": lpos})
    return out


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


def _draw_selected_marker(screen, gid, bx, by, t):
    """小而明确的当前自机标记；名字同时显示在电脑屏幕上。"""
    spec = CHARACTERS[gid]
    x = int(round(spec["marker_pos"][0] + bx * spec["depth"][0]))
    y = int(round(spec["marker_pos"][1] + by * spec["depth"][1]))
    color = spec["color"]
    pulse = 0.5 + 0.5 * math.sin(t * 3.2)
    glow(screen, x, y, 24, color, 0.14 + 0.05 * pulse)
    pts = [(x, y - 9), (x + 9, y), (x, y + 9), (x - 9, y)]
    pygame.draw.polygon(screen, color, pts)
    pygame.draw.polygon(screen, _WHITE, pts, 1)
    pygame.draw.line(screen, color, (x, y + 10), (x, y + 22), 2)


def _screen_quad(fdx, fdy):
    return [(x + fdx, y + fdy) for x, y in COMPUTER_SCREEN_QUAD]


def _draw_computer_name(screen, girl, fdx, fdy, hovered):
    """在电脑屏幕内显示当前出战的角色名；悬停电脑时提亮屏幕。"""
    color = girl["color"] if girl["id"] == "deepseek" else _AMBER
    orig = _screen_quad(fdx, fdy)
    if hovered:
        glow(screen, (orig[0][0] + orig[2][0]) / 2.0,
             (orig[0][1] + orig[2][1]) / 2.0, 190, color, 0.12)
        pygame.draw.lines(screen, (183, 241, 244), True, orig, 2)
    # 用一条半透明深色条保证名字在旧占位屏幕的引用图上也清楚。
    bar = pygame.Surface((220, 34), pygame.SRCALPHA)
    bar.fill((5, 14, 18, 170))
    bx = SCREEN_NAME_POS[0] - 12 + fdx
    by = SCREEN_NAME_POS[1] - 6 + fdy
    bar.set_clip(pygame.Rect(0, 0, 220, 34))
    screen.blit(bar, (int(bx), int(by)))
    blit_text(screen, "> " + girl["en"], (SCREEN_NAME_POS[0] + fdx,
                                          SCREEN_NAME_POS[1] + fdy),
              SCREEN_NAME_SIZE, (226, 250, 251) if hovered else color,
              mono=True, shadow=2)


def draw_title_scene(screen, t, girl_id=DEFAULT_GIRL_ID, mouse=None):
    if girl_id not in CHARACTERS:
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
    fdx = int(round(bx * 1.7))
    fdy = int(round(by * 1.7))

    spots = _hotspots(girl_id, bx, by)
    buttons = {s["key"]: s["rect"] for s in spots}
    hovered = None
    if mouse is not None:
        for s in spots:
            if s["rect"].collidepoint(mouse):
                hovered = s
                break
    hovered_key = hovered["key"] if hovered else None

    screen.fill((12, 8, 6))
    screen.blit(back, (-PADX + dx, -PADY + dy))
    # 吊灯/窗光的细微呼吸，让静态背景有生命。
    glow(screen, LAMP_GLOW[0] + dx, LAMP_GLOW[1] + dy, 250,
         (255, 184, 97), 0.035 + 0.01 * math.sin(t * 1.7))
    glow(screen, WINDOW_GLOW[0] + dx, WINDOW_GLOW[1] + dy, 360,
         (255, 170, 95), 0.018 + 0.006 * math.sin(t * 0.8 + 1.2))

    # 两位自机都画出；当前自机与悬停对象只影响光晕和标记。
    for gid, spec in CHARACTERS.items():
        _draw_glow(screen, gid, gid == girl_id,
                   hovered_key == "girl_" + gid, bx, by, t)
        if spec.get("shadow"):
            _contact_shadow(
                screen,
                spec["x"] + bx * spec["depth"][0],
                spec["bottom"] + by * spec["depth"][1] - 4,
                spec["shadow"])

    # DeepSeek 在桌后：只画到桌沿安全线，其余交给前景遮挡。
    for gid in ("deepseek", "claude"):
        spec = CHARACTERS[gid]
        if spec.get("clip_bottom") is not None:
            screen.set_clip(pygame.Rect(0, 0, W, int(spec["clip_bottom"])))
        else:
            screen.set_clip(None)
        _draw_character(screen, t, gid, bx, by)
    screen.set_clip(None)

    _draw_whale(screen, t, bx, by,
                active=(girl_id == "deepseek"
                        or hovered_key == "girl_deepseek"))

    # 桌面、杯子和前景植物在人物之上；桌子跟随最近一层视差。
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

    # 电脑上的名字、选中标记与悬停标签都属于运行时叠加层。
    _draw_computer_name(screen, girl, fdx, fdy,
                        hovered_key == "formal")
    _draw_selected_marker(screen, girl_id, bx, by, t)

    if hovered is not None:
        _hover_label(screen, hovered["label"], hovered["sub"],
                     hovered["label_pos"], t)
    return buttons

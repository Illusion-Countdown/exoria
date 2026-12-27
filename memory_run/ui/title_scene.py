# -*- coding: utf-8 -*-
"""2.5D 场景化标题菜单（EXORIA · 归处 / #219）。

素材与坐标由 D 在 ``assets/menu/home/`` 交付：
- 三张独立图层：back / sofa_pair / front；
- ``hotspots.json`` 是画布、图层视差、素材矩形、锚点与点击区的单一数据源；
- 标签、图标、灯光、纸船、小蓝鲸与四角视差由本模块运行时叠加。

新素材不可用时整套回落到旧的占位标题布局（``title_scene_legacy``）；
旧的 2K 占位图和坐标仍保留在仓库里，方便排查与回退。
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pygame

from memory_run.const import W, H, clamp, glow, blit_text, text_w
from memory_run.content.avatars import GIRLS, GIRL_BY_ID, DEFAULT_GIRL_ID
from memory_run.ui import title_scene_legacy

ROOT = Path(__file__).resolve().parents[2]
MENU_DIR = ROOT / "assets" / "menu"
HOME_DIR = MENU_DIR / "home"
WHALE_PATH = ROOT / "assets" / "deepseek" / "whale.png"

_WHITE = (250, 246, 236)
_WHITE_SOFT = (225, 231, 240)
_AMBER = (255, 191, 112)
_AMBER_DIM = (198, 155, 102)
_CYAN = (131, 229, 255)
_INK = (11, 22, 38)
_TEXT_DIM = (154, 174, 194)
_TEXT_MID = (198, 212, 228)
_CLAUDE_COLOR = (255, 201, 141)
_DEEPSEEK_COLOR = (134, 226, 255)
_ACCENT = {"claude": (255, 191, 118), "deepseek": (131, 230, 255)}
_WIRE_COLOR = {"claude": (255, 192, 125), "deepseek": (136, 237, 255)}
_MARK_BG = (6, 16, 30)
_MARK_LINE = (237, 188, 129)

_SMALL_KEYS = ("lamp", "book", "boat", "whale")

# D 的 HTML 预览里，顶栏按钮是固定 UI；坐标为 2560×1440 设计坐标。
_HINTS_RECT = pygame.Rect(2050, 28, 238, 62)
_QUIT_RECT = pygame.Rect(2300, 28, 202, 62)
_ARROW_HINT_POS = (2000, 59)

_BOAT_TIME = 0.49
_WHALE_TIME = 1.79
_BOOK_TIME = 1.08
_BASE_PARALLAX = (11.0, 8.0)
_FOCUS_LIGHTS = {"claude": (416, 784), "deepseek": (990, 784)}

_ASSETS = None
_INTERFACE = None
_INTERFACE_LOADED = False
_SERIF_CACHE = {}
_PANEL_CACHE = {}
_SHADOW_CACHE = {}
_STEAM_CACHE = {}


# ---------------------------------------------------------------- 数据与素材
def _load_interface():
    global _INTERFACE, _INTERFACE_LOADED
    if _INTERFACE_LOADED:
        return _INTERFACE
    _INTERFACE_LOADED = True
    try:
        path = HOME_DIR / "hotspots.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("hotspots.json 必须是对象")
        for key in ("plate", "parallax", "sprites", "anchors",
                    "hotspots", "labelCenters"):
            if key not in data:
                raise ValueError("hotspots.json 缺少 %s" % key)
        _INTERFACE = data
    except Exception:
        _INTERFACE = None
    return _INTERFACE


def _new_assets_ready():
    data = _load_interface()
    if data is None:
        return False
    return all((HOME_DIR / name).is_file() for name in
               ("title_room_back.png", "title_room_front.png",
                "sofa_pair.png"))


def new_assets_ready():
    """新的 2.5D 场景标题素材是否齐全（供启动词标等调用方判断）。"""
    return _new_assets_ready()


def assets_ready():
    """新素材齐全时走新标题；新素材缺失时还可回落到旧的占位布局。"""
    return new_assets_ready() or title_scene_legacy.assets_ready()


def _convert(img, alpha=False):
    try:
        if pygame.display.get_surface() is not None:
            return img.convert_alpha() if alpha else img.convert()
    except Exception:
        pass
    return img


def _load_whale_frames(data):
    """复用 deepseek/whale.png 的中间一帧，按 D 的交付尺寸横放。"""
    try:
        raw = _convert(pygame.image.load(str(WHALE_PATH)), alpha=True)
        frame_rect = (724, 0, 724, 724)
        frames_path = WHALE_PATH.with_name("frames.json")
        if frames_path.is_file():
            meta = json.loads(frames_path.read_text(encoding="utf-8"))
            spec = meta.get("whale") or {}
            frames = spec.get("frames") or []
            if len(frames) > 1:
                rect = frames[1].get("rect")
                if rect and len(rect) == 4:
                    frame_rect = tuple(int(v) for v in rect)
        frame = raw.subsurface(pygame.Rect(*frame_rect)).copy()
        hs = data["hotspots"].get("whale", {}).get("rect", (1216, 381, 163, 150))
        size = (max(1, int(hs[2])), max(1, int(hs[3])))
        frame = pygame.transform.smoothscale(frame, size)
        return {
            "normal": frame,
            "flipped": pygame.transform.flip(frame, True, False),
        }
    except Exception:
        return None


def _load_assets():
    global _ASSETS
    if _ASSETS is not None:
        return _ASSETS
    data = _load_interface()
    if data is None or not _new_assets_ready():
        _ASSETS = None
        return _ASSETS
    try:
        back = _convert(pygame.image.load(
            str(HOME_DIR / "title_room_back.png")))
        front = _convert(pygame.image.load(
            str(HOME_DIR / "title_room_front.png")), alpha=True)
        sofa_raw = _convert(pygame.image.load(
            str(HOME_DIR / "sofa_pair.png")), alpha=True)
        sx, sy, sw, sh = data["sprites"]["sofa_pair"]
        sofa = pygame.transform.smoothscale(
            sofa_raw, (max(1, int(sw)), max(1, int(sh))))
        logo = None
        logo_path = HOME_DIR / "logo_wordmark.png"
        if logo_path.is_file():
            # 由 D 的 preview.html 内联 EXORIA SVG 词标转成透明底位图；
            # 中间的星芒仍由程序按当前角色色绘制。
            logo = pygame.transform.smoothscale(
                _convert(pygame.image.load(str(logo_path)), alpha=True),
                (451, 85))
        _ASSETS = {
            "back": back,
            "front": front,
            "sofa": sofa,
            "sofa_rect": (int(sx), int(sy), int(sw), int(sh)),
            "whale": _load_whale_frames(data),
            "logo": logo,
        }
    except Exception:
        _ASSETS = None
    return _ASSETS


def _serif(size, bold=False):
    key = (int(size), bool(bold))
    font = _SERIF_CACHE.get(key)
    if font is not None:
        return font
    font = None
    for name in ("georgia", "timesnewroman", "dejavuserif"):
        try:
            candidate = pygame.font.SysFont(name, int(size), bold=bold)
            if candidate is not None:
                font = candidate
                break
        except Exception:
            continue
    if font is None:
        try:
            font = pygame.font.Font(None, int(size))
        except Exception:
            font = pygame.font.SysFont(None, int(size))
    _SERIF_CACHE[key] = font
    return font


def _girl_color(gid):
    return _CLAUDE_COLOR if gid == "claude" else _DEEPSEEK_COLOR


def _accent_color(gid):
    return _ACCENT["claude"] if gid == "claude" else _ACCENT["deepseek"]


def _panel(dst, rect, fill, border=None, radius=14, border_w=2):
    key = (rect.w, rect.h, fill, border, radius, border_w)
    surf = _PANEL_CACHE.get(key)
    if surf is None:
        surf = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
        pygame.draw.rect(surf, fill, (0, 0, rect.w, rect.h),
                         border_radius=radius)
        if border:
            pygame.draw.rect(surf, border, (0, 0, rect.w, rect.h),
                             border_w, border_radius=radius)
        _PANEL_CACHE[key] = surf
    dst.blit(surf, rect.topleft)


def _spaced_text(font, text, color, spacing=0):
    glyphs = [font.render(ch, True, color) for ch in text]
    if not glyphs:
        return pygame.Surface((1, 1), pygame.SRCALPHA)
    width = sum(g.get_width() for g in glyphs) + spacing * (len(glyphs) - 1)
    height = max(g.get_height() for g in glyphs)
    out = pygame.Surface((max(1, width), max(1, height)), pygame.SRCALPHA)
    x = 0
    for glyph in glyphs:
        out.blit(glyph, (x, 0))
        x += glyph.get_width() + spacing
    return out


# ---------------------------------------------------------------- 互动状态
class _TitleState:
    def __init__(self):
        self.reset()

    def reset(self):
        self.lamp_dark = False
        self.hints = False
        self.ui_hidden = False
        self.book_t0 = None
        self.whale_t0 = None
        self.boat_west = False
        self.boat_ready = False
        self.boat_t0 = None
        self.boat_from = 0.0
        self.boat_to = 0.0
        self.last_girl = None
        self.par_x = 0.0
        self.par_y = 0.0
        self.par_t = None

    def smooth_parallax(self, tx, ty, t):
        """鼠标视差按约 140 ms 缓动；暂停/切入新场景时直接对齐。"""
        dt = 0.0 if self.par_t is None else (t - self.par_t)
        if dt <= 0.0 or dt > 0.5:
            self.par_x, self.par_y = tx, ty
        else:
            factor = 1.0 - math.exp(-dt / 0.14)
            self.par_x += (tx - self.par_x) * factor
            self.par_y += (ty - self.par_y) * factor
        self.par_t = t
        return self.par_x, self.par_y

    def _boat_target(self, west, data):
        key = "boatClaude" if west else "boatDeepSeek"
        return float(data["anchors"][key][0])

    def sync_girl(self, girl_id, t, data):
        if not self.boat_ready:
            self.boat_west = girl_id == "claude"
            self.boat_from = self.boat_to = self._boat_target(
                self.boat_west, data)
            self.boat_ready = True
            self.boat_t0 = None
            self.last_girl = girl_id
            return
        if girl_id != self.last_girl:
            self.last_girl = girl_id
            self.send_boat(girl_id == "claude", t, data)

    def send_boat(self, west, t, data):
        if not self.boat_ready:
            self.boat_west = west
            self.boat_from = self.boat_to = self._boat_target(west, data)
            self.boat_ready = True
            self.boat_t0 = None
            return
        if west == self.boat_west and self.boat_t0 is None:
            return
        self.boat_from = self.boat_x(t, data)
        self.boat_to = self._boat_target(west, data)
        self.boat_t0 = t
        self.boat_west = west

    def boat_x(self, t, data):
        if self.boat_t0 is None:
            return self.boat_to if self.boat_ready else self.boat_from
        p = clamp((t - self.boat_t0) / _BOAT_TIME, 0.0, 1.0)
        u = p * p * (3.0 - 2.0 * p)
        return self.boat_from + (self.boat_to - self.boat_from) * u

    def boat_pose(self, t, data):
        if not self.boat_ready:
            self.sync_girl(DEFAULT_GIRL_ID, t, data)
        target = self.boat_to if self.boat_ready else self.boat_from
        base_y = float(data["anchors"]["boatDeepSeek"][1])
        if self.boat_t0 is None:
            return target, base_y, 0.0, 0.0
        p = clamp((t - self.boat_t0) / _BOAT_TIME, 0.0, 1.0)
        x = self.boat_x(t, data)
        y = base_y - 42.0 * math.sin(math.pi * p)
        tilt = (1.0 if not self.boat_west else -1.0) * 8.0 * math.sin(
            2.0 * math.pi * p)
        if p >= 1.0:
            self.boat_t0 = None
            self.boat_to = target
            return target, base_y, 1.0, 0.0
        return x, y, p, tilt

    def whale_pose(self, t, data):
        if self.whale_t0 is None:
            return 0.0, 0.0, 0.0, True
        p = clamp((t - self.whale_t0) / _WHALE_TIME, 0.0, 1.0)
        if p >= 1.0:
            self.whale_t0 = None
            return 0.0, 0.0, 1.0, True
        v = math.tau * p
        dx = 275.2 * math.cos(v) - 275.2
        dy = 104.0 * (1.0 - math.cos(v)) - 209.6 * math.sin(v)
        flip = not (0.5 <= p < 0.97)
        return dx, dy, p, flip

    def book_progress(self, t):
        if self.book_t0 is None:
            return 0.0
        p = clamp((t - self.book_t0) / _BOOK_TIME, 0.0, 1.0)
        if p >= 1.0:
            self.book_t0 = None
            return 0.0
        return p

    def activate(self, key, t, data):
        if key == "lamp":
            self.lamp_dark = not self.lamp_dark
        elif key == "book":
            self.book_t0 = t
        elif key == "whale":
            if self.whale_t0 is None:
                self.whale_t0 = t
        elif key == "boat":
            if not self.boat_ready:
                self.boat_west = False
                self.boat_from = self.boat_to = self._boat_target(
                    False, data)
                self.boat_ready = True
            self.send_boat(not self.boat_west, t, data)
        elif key == "hints":
            self.hints = not self.hints
        elif key == "hide_ui":
            self.ui_hidden = True
        elif key == "show_ui":
            self.ui_hidden = False


_STATE = _TitleState()


def reset_title_state():
    _STATE.reset()


def activate(key, t):
    """App 的鼠标/键盘互动入口；只影响表现，不改选角或流程。"""
    if not _new_assets_ready():
        return
    data = _load_interface()
    if data is not None:
        _STATE.activate(key, t, data)


def is_ui_hidden():
    """P 隐藏界面模式；只有新标题接入后有效。"""
    return _new_assets_ready() and _STATE.ui_hidden


# ---------------------------------------------------------------- 标签与叠加层
def _draw_logo(screen, gid):
    assets = _load_assets()
    logo = assets.get("logo") if assets else None
    if logo is not None:
        screen.blit(logo, (80, 29))
        # D 的 SVG 星芒在 viewBox (510×96) 里，缩放后叠在词标中轴。
        kx, ky = 451.0 / 510.0, 85.0 / 96.0
        star = [(255, 0), (257, 39), (268, 45), (257, 50), (255, 96),
                (253, 50), (242, 45), (253, 39)]
        pts = [(int(round(80 + x * kx)), int(round(29 + y * ky)))
               for x, y in star]
        pygame.draw.polygon(screen, _accent_color(gid), pts)
        return
    # 如果只有旧素材或词标 PNG 缺失，仍保留一个可辨识的文字标题。
    font = _serif(92)
    surf = _spaced_text(font, "EXORIA", _WHITE, spacing=3)
    shadow = _spaced_text(font, "EXORIA", (4, 8, 14), spacing=3)
    screen.blit(shadow, (83, 30))
    screen.blit(surf, (80, 27))


def _draw_top_controls(screen, state, hovered, gid):
    hint_hover = hovered == "hints"
    quit_hover = hovered == "quit"
    accent = _accent_color(gid)
    blit_text(screen, "← → 选人　 P 隐藏", _ARROW_HINT_POS, 21, _TEXT_DIM,
              anchor="midright")
    hint_col = accent if (hint_hover or state.hints) else _TEXT_MID
    if hint_hover:
        glow(screen, _HINTS_RECT.centerx, _HINTS_RECT.centery, 110,
             accent, 0.06)
    blit_text(screen, "H 互动提示",
              (_HINTS_RECT.right - 14, _HINTS_RECT.centery), 22,
              hint_col, anchor="midright")
    if quit_hover:
        glow(screen, _QUIT_RECT.centerx, _QUIT_RECT.centery, 100,
             accent, 0.05)
    blit_text(screen, "Esc 退出", (_QUIT_RECT.right - 14, _QUIT_RECT.centery),
              22, accent if quit_hover else _TEXT_DIM, anchor="midright")


def _draw_name(screen, gid, girl, selected, hovered, center):
    cx, cy = center
    color = _girl_color(gid) if (selected or hovered) else _TEXT_MID
    font = _serif(50)
    surf = font.render(str(girl["name"]), True, color)
    name_rect = surf.get_rect(center=(int(cx), int(cy - 7)))
    shadow = font.render(str(girl["name"]), True, (3, 8, 15))
    screen.blit(shadow, (name_rect.x + 2, name_rect.y + 3))
    screen.blit(surf, name_rect)
    if selected:
        sx, sy = name_rect.left - 25, name_rect.centery
        pts = [(sx, sy - 12), (sx + 4, sy - 4), (sx + 12, sy),
               (sx + 4, sy + 4), (sx, sy + 12), (sx - 4, sy + 4),
               (sx - 12, sy), (sx - 4, sy - 4)]
        pygame.draw.polygon(screen, color, pts)
    sub = "已选中" if selected else "点击选择"
    blit_text(screen, sub, (cx, cy + 37), 21,
              color if selected else _TEXT_DIM, anchor="center", shadow=1)


def _draw_formal_label(screen, data, gid, girl, ox, oy, hovered):
    lx, ly = data["labelCenters"]["formal"]
    cx, cy = int(round(lx + ox)), int(round(ly + oy))
    hover = hovered in ("formal", "gate")
    if hover:
        glow(screen, cx, cy, 240, _accent_color(gid), 0.09)
    blit_text(screen, "开始远征", (cx, cy - 4), 38, _WHITE,
              bold=True, anchor="center", shadow=2)
    blit_text(screen, str(girl["en"]), (cx, cy + 39), 19,
              _accent_color(gid), mono=True, anchor="center", shadow=1)


def _draw_object_label(screen, data, key, gid, offsets, hovered):
    lx, ly = data["labelCenters"][key]
    depth = data["hotspots"][key]["layer"]
    ox, oy = offsets[depth]
    cx, cy = int(round(lx + ox)), int(round(ly + oy))
    hover = hovered == key
    if hover:
        glow(screen, cx, cy, 170, _accent_color(gid), 0.05)
    blit_text(screen, data["hotspots"][key]["label"], (cx, cy), 30,
              _WHITE if hover else _WHITE_SOFT, bold=True,
              anchor="center", shadow=2)


def _draw_mark(screen, text, rect):
    width = max(74, int(text_w(text, 19, bold=True)) + 28)
    box = pygame.Rect(0, 0, width, 38)
    box.midbottom = (rect.centerx, rect.y - 7)
    _panel(screen, box, (6, 16, 30, 236), None, radius=4)
    pygame.draw.line(screen, _MARK_LINE, (box.x, box.bottom - 1),
                     (box.right, box.bottom - 1), 2)
    blit_text(screen, text, box.center, 19, _AMBER,
              bold=True, anchor="center", shadow=1)


def _draw_focus_lights(screen, gid, hovered_gid, t, offset):
    ox, oy = offset
    for who in _FOCUS_LIGHTS:
        strong = who == gid
        if who == hovered_gid and not strong:
            strong = True
        if not strong:
            continue
        fx, fy = _FOCUS_LIGHTS[who]
        color = _accent_color(who)
        pulse = 1.0 + 0.12 * math.sin(t * 1.7)
        glow(screen, fx + ox, fy + oy, 330, color, 0.055 * pulse)


def _draw_ground_shadow(screen, data, offset):
    sp = data["sprites"]["sofa_pair"]
    ox, oy = offset
    cx = sp[0] + sp[2] / 2.0 + ox
    cy = sp[1] + sp[3] - 8 + oy
    # 用两层半透明椭圆叠出软的接地影。
    for w, h, alpha in ((sp[2] * 1.06, 94, 70),
                        (sp[2] * 0.86, 52, 90)):
        key = (int(w), int(h), alpha)
        surf = _SHADOW_CACHE.get(key)
        if surf is None:
            surf = pygame.Surface((int(w), int(h)), pygame.SRCALPHA)
            pygame.draw.ellipse(surf, (2, 6, 14, alpha),
                                (0, 0, int(w), int(h)))
            _SHADOW_CACHE[key] = surf
        screen.blit(surf, (int(cx - w / 2.0), int(cy - h / 2.0)))


def _draw_steam(screen, data, t, offset):
    anchor = data["anchors"].get("steam") or []
    if not anchor:
        return
    ox, oy = offset
    min_x = int(min(cx for cx, _cy in anchor) - 70)
    max_x = int(max(cx for cx, _cy in anchor) + 70)
    min_y = int(min(cy for _cx, cy in anchor) - 130)
    max_y = int(max(cy for _cx, cy in anchor) + 20)
    key = (min_x, max_x, min_y, max_y)
    surf = _STEAM_CACHE.get(key)
    if surf is None:
        surf = pygame.Surface((max_x - min_x, max_y - min_y),
                              pygame.SRCALPHA)
        _STEAM_CACHE[key] = surf
    surf.fill((0, 0, 0, 0))
    for cx, cy in anchor:
        cpu = float(cx) * 0.01
        for j in range(2):
            u = (t / 2.6 + j * 0.5 + cpu) % 1.0
            xx = cx + math.sin(t * 0.002 + u * 4.0) * 4.0 - min_x
            yy = cy - 8.0 - u * 59.0 - min_y
            alpha = int(255 * 0.17 * (1.0 - u))
            if alpha <= 0:
                continue
            pts = [(xx, yy), (xx - 10, yy - 14),
                   (xx + 9, yy - 17), (xx, yy - 32)]
            pygame.draw.lines(surf, (231, 230, 222, alpha), False, pts, 2)
    screen.blit(surf, (min_x + int(ox), min_y + int(oy)))


def _draw_boat(screen, x, y, color, tilt, scale_glow=0.0):
    width, height = 101, 61
    surf = pygame.Surface((width + 16, height + 16), pygame.SRCALPHA)
    ox, oy = 8, 8
    k = width / 80.0
    def p(px, py):
        return (int(round(ox + px * k)), int(round(oy + py * k)))
    body = [p(2, 18), p(40, 28), p(78, 18), p(59, 41), p(20, 41)]
    sail_left = [p(11, 19), p(40, 2), p(69, 19), p(40, 28)]
    sail_right = [p(40, 2), p(40, 28), p(69, 19)]
    surf.fill((0, 0, 0, 0))
    pygame.draw.polygon(surf, (255, 249, 220), sail_left)
    pygame.draw.polygon(surf, color, sail_right)
    pygame.draw.polygon(surf, color, body)
    pygame.draw.lines(surf, (255, 254, 233), False,
                      [p(2, 18), p(40, 28), p(78, 18)], 2)
    pygame.draw.lines(surf, (255, 254, 233), False,
                      [p(20, 41), p(40, 28), p(59, 41)], 2)
    if abs(tilt) > 0.01:
        surf = pygame.transform.rotate(surf, tilt)
    rect = surf.get_rect(center=(int(x + width / 2.0),
                                 int(y + height / 2.0)))
    if scale_glow > 0:
        glow(screen, rect.centerx, rect.centery, 120, color, scale_glow)
    screen.blit(surf, rect)


def _draw_book_flip(screen, data, t, p, offset):
    if p <= 0.0 or p >= 1.0:
        return
    ox, oy = offset
    spine = data["anchors"].get("bookSpine", (483, 835))
    x0, y0 = spine[0] + ox, spine[1] + oy
    if p < 0.66:
        k = p / 0.66
        b = 99.2 * math.cos(k * math.pi)
        h = 76.8 * math.sin(k * math.pi)
        page = [
            (x0, y0),
            (x0 + b * 0.55, y0 - 38.4 - h * 0.6),
            (x0 + b, y0 - 27.2 - h * 0.6),
            (x0 + b - 9.6, y0 + 1.6 - h * 0.6),
            (x0 + b * 0.55, y0 + 6.4 - h * 0.8),
            (x0 - 6.4, y0 + 25.6),
        ]
        pygame.draw.polygon(screen, (255, 229, 182), page)
        pygame.draw.polygon(screen, (206, 144, 88), page, 1)
    glyphs = ("{ }", "+", "</>", "✧")
    for i, glyph in enumerate(glyphs):
        v = clamp((p - i * 0.09) / 0.72, 0.0, 1.0)
        if v <= 0.0 or v >= 1.0:
            continue
        alpha = max(0, min(255, int(255 * math.sin(math.pi * v))))
        gx = x0 - 88.0 + i * 44.8
        gy = y0 - 9.0 - 99.0 * v
        blit_text(screen, glyph, (gx, gy), 20, _AMBER, mono=True,
                  anchor="center", alpha=alpha, shadow=1)


def _draw_whale(screen, assets, data, offset, dx, dy, flip, hovered,
                swim_p=0.0):
    whale = assets.get("whale")
    if whale is None:
        return
    hx, hy, hw, hh = data["hotspots"]["whale"]["rect"]
    ox, oy = offset
    x = int(round(hx + ox + dx))
    y = int(round(hy + oy + dy))
    if hovered or swim_p > 0.0:
        glow(screen, x + hw // 2, y + hh // 2, 120,
             _accent_color("deepseek"),
             0.06 if hovered else 0.035 * math.sin(math.pi * swim_p))
    frame = whale["flipped"] if flip else whale["normal"]
    screen.blit(frame, (x, y))


_WIRE_LAYER = None


def _draw_wire(screen, ox, oy, gid, t, lit):
    """地牌/远门的常亮导线与粒子，参考 D 的 preview.html。"""
    global _WIRE_LAYER
    x0, y0, ww, hh = 1620, 430, 620, 600
    if _WIRE_LAYER is None:
        _WIRE_LAYER = pygame.Surface((ww, hh), pygame.SRCALPHA)
    surf = _WIRE_LAYER
    surf.fill((0, 0, 0, 0))
    color = _WIRE_COLOR.get(gid, _WIRE_COLOR["deepseek"])
    alpha = int(255 * (0.98 if lit else 0.53))
    points = [(1675 - x0, 981 - y0), (1795 - x0, 859 - y0),
              (2070 - x0, 859 - y0), (2176 - x0, 981 - y0)]
    pygame.draw.lines(surf, (*color, alpha), True, points, 2)
    pygame.draw.circle(surf, (*color, alpha), (2107 - x0, 568 - y0),
                       27 if lit else 19, 2)

    # 沿斜线的八颗流光和远门前的三段小折线。
    for i in range(8):
        u = (i / 8.0 + t / 6.4) % 1.0
        a = int(255 * 0.85 * math.sin(math.pi * u))
        if a > 0:
            px = int(1696 + u * 385.6) - x0
            py = int(467.2 + u * 99.2) - y0
            pygame.draw.rect(surf, (*color, a), (px, py, 6, 4))
    for i in range(3):
        u = (i / 3.0 + t / 1.8) % 1.0
        a = int(255 * 0.62 * (1.0 - u))
        if a <= 0:
            continue
        bx = 1904 + u * 193.6
        by = 820.8 - u * 108.8
        pts = [(bx, by), (bx + 9.6, by - 4.8), (bx + 16, by)]
        pygame.draw.lines(surf, (*color, a), False,
                          [(int(x - x0), int(y - y0)) for x, y in pts], 2)

    if lit:
        glow(screen, 2107 + ox, 568 + oy, 110, color, 0.065)
    screen.blit(surf, (x0 + int(ox), y0 + int(oy)))


# ---------------------------------------------------------------- 主绘制
def _draw_new(screen, t, girl_id, mouse):
    data = _load_interface()
    assets = _load_assets()
    if data is None or assets is None:
        return None
    if girl_id not in GIRL_BY_ID:
        girl_id = DEFAULT_GIRL_ID
    girl = GIRL_BY_ID.get(girl_id, GIRLS[0])
    _STATE.sync_girl(girl_id, t, data)

    mx, my = (0.5, 0.5)
    if mouse is not None:
        mx = clamp(mouse[0] / float(W), 0.0, 1.0)
        my = clamp(mouse[1] / float(H), 0.0, 1.0)
    target_bx = (0.5 - mx) * _BASE_PARALLAX[0] * 2.0
    target_by = (0.5 - my) * _BASE_PARALLAX[1] * 2.0
    bx, by = _STATE.smooth_parallax(target_bx, target_by, t)
    parallax = data["parallax"]
    offsets = {
        key: (bx * float(parallax[key]), by * float(parallax[key]))
        for key in ("back", "people", "front")
    }
    ox_back, oy_back = offsets["back"]
    ox_people, oy_people = offsets["people"]
    ox_front, oy_front = offsets["front"]

    boat_x, boat_y, _boat_p, boat_tilt = _STATE.boat_pose(t, data)
    whale_dx, whale_dy, _whale_p, whale_flip = _STATE.whale_pose(t, data)
    book_p = _STATE.book_progress(t)

    # 动态热区与标签位置。先前景和小互动，再人物。
    order = ("help", "custom", "formal", "gate", "lamp", "book", "boat",
             "whale", "girl_claude", "girl_deepseek", "girl_claude_name",
             "girl_deepseek_name", "hints", "quit")
    rects = {}
    for key in order:
        if key in ("girl_claude_name", "girl_deepseek_name"):
            gid = "claude" if "claude" in key else "deepseek"
            center = data["labelCenters"]["girl_" + gid]
            rects[key] = pygame.Rect(
                int(center[0] - 220), int(center[1] - 56), 440, 112)
            continue
        if key == "hints":
            rects[key] = _HINTS_RECT.copy()
            continue
        if key == "quit":
            rects[key] = _QUIT_RECT.copy()
            continue
        raw = data["hotspots"].get(key)
        if raw is None:
            continue
        rx, ry, rw, rh = raw["rect"]
        layer = raw.get("layer", "back")
        ox, oy = offsets.get(layer, (0.0, 0.0))
        if key == "boat":
            rects[key] = pygame.Rect(
                int(round(boat_x + ox_people)), int(round(boat_y + oy_people)),
                rw, rh)
        elif key == "whale":
            rects[key] = pygame.Rect(
                int(round(rx + ox + whale_dx)),
                int(round(ry + oy + whale_dy)), rw, rh)
        else:
            rects[key] = pygame.Rect(
                int(round(rx + ox)), int(round(ry + oy)), rw, rh)

    hovered_key = None
    if mouse is not None and not _STATE.ui_hidden:
        for key in order:
            r = rects.get(key)
            if r is not None and r.collidepoint(mouse):
                hovered_key = key
                break
    hovered_girl = None
    if hovered_key in ("girl_claude", "girl_claude_name"):
        hovered_girl = "claude"
    elif hovered_key in ("girl_deepseek", "girl_deepseek_name"):
        hovered_girl = "deepseek"

    # ---- 场景 ----
    screen.fill((8, 6, 6))
    plate = data["plate"]
    px, py = plate[0], plate[1]
    screen.blit(assets["back"], (int(round(px + ox_back)),
                                 int(round(py + oy_back))))

    # 背影 / 前景的暖光与交互提亮。
    if not _STATE.lamp_dark:
        lamp = data["anchors"].get("lamp", (669, 592))
        glow(screen, lamp[0] + ox_back * 0.85, lamp[1] + oy_back * 0.85,
             300, (255, 185, 103), 0.035 + 0.008 * math.sin(t * 1.4))
    _draw_wire(screen, ox_back, oy_back, girl_id, t,
               hovered_key in ("formal", "gate"))

    # D 的页面在鲸鱼绕到左侧时把它短暂压到人物层后面。
    whale_behind = 0.08 < _whale_p < 0.46
    if whale_behind:
        _draw_whale(screen, assets, data, offsets["people"], whale_dx,
                    whale_dy, whale_flip, hovered_key == "whale", _whale_p)

    # 人物的接地软影与沙发/双人层。
    _draw_ground_shadow(screen, data, offsets["people"])
    sx, sy, sw, sh = assets["sofa_rect"]
    screen.blit(assets["sofa"],
                (int(round(sx + ox_people)), int(round(sy + oy_people))))
    _draw_focus_lights(screen, girl_id, hovered_girl, t, offsets["people"])

    # 小互动：翻页、纸船、小蓝鲸。它们都在人物层之上、前景层之下。
    _draw_book_flip(screen, data, t, book_p, offsets["people"])
    _draw_boat(screen, boat_x + ox_people, boat_y + oy_people,
               _accent_color("claude") if _STATE.boat_west
               else _accent_color("deepseek"), boat_tilt,
               0.04 if hovered_key == "boat" else 0.0)
    if not whale_behind:
        _draw_whale(screen, assets, data, offsets["people"], whale_dx,
                    whale_dy, whale_flip, hovered_key == "whale", _whale_p)

    # 前景桌面/杯子/卡牌/连线盘。
    screen.blit(assets["front"], (int(round(px + ox_front)),
                                  int(round(py + oy_front))))
    _draw_steam(screen, data, t, offsets["front"])

    # 关灯后的夜景；UI 和标签保持明亮。
    if _STATE.lamp_dark:
        shade = _SHADOW_CACHE.get("dark")
        if shade is None:
            shade = pygame.Surface((W, H), pygame.SRCALPHA)
            shade.fill((2, 8, 22, 96))
            _SHADOW_CACHE["dark"] = shade
        screen.blit(shade, (0, 0))

    if _STATE.ui_hidden:
        # P 隐藏界面：保留沙发、船和鲸鱼，点击任意处或 P/Esc 恢复。
        return {"show_ui": pygame.Rect(0, 0, W, H)}

    # ---- 固定 UI ----
    _draw_logo(screen, girl_id)
    _draw_top_controls(screen, _STATE, hovered_key, girl_id)
    for gid in ("claude", "deepseek"):
        gdata = GIRL_BY_ID.get(gid) or GIRLS[0]
        center = data["labelCenters"]["girl_" + gid]
        _draw_name(
            screen, gid, gdata, gid == girl_id, gid == hovered_girl, center)
    _draw_formal_label(screen, data, girl_id, girl, ox_back, oy_back,
                       hovered_key)
    _draw_object_label(screen, data, "help", girl_id, offsets, hovered_key)
    _draw_object_label(screen, data, "custom", girl_id, offsets, hovered_key)

    # 小互动标签：悬停显示；H 提示一次性展开四个。
    for key in _SMALL_KEYS:
        if _STATE.hints or hovered_key == key:
            _draw_mark(screen, data["hotspots"][key]["label"], rects[key])

    return {key: rects[key] for key in order if key in rects}


def draw_title_scene(screen, t, girl_id=DEFAULT_GIRL_ID, mouse=None):
    """画新版标题；新素材加载失败时整套回落到旧占位布局。"""
    if _new_assets_ready():
        result = _draw_new(screen, t, girl_id, mouse)
        if result is not None:
            return result
    if title_scene_legacy.assets_ready():
        return title_scene_legacy.draw_title_scene(
            screen, t, girl_id, mouse=mouse)
    return {}

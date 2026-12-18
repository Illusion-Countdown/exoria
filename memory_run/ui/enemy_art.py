# -*- coding: utf-8 -*-
"""小怪形象：严格按 D 的金色像素稿（fragment/null/deadlock/virus/wild）。

五种形状 + 独眼；睁眼是红虹膜，眨眼/眯眼时只留白色眼缝。
配色、描边、阴影都取自形象稿。
"""
import math
import json
import pathlib
from types import SimpleNamespace

import pygame

# 形象稿调色板
LIGHT = (227, 190, 120)
MID = (199, 152, 88)
DARK = (154, 104, 52)
DEEPER = (105, 67, 30)
OUT = (43, 28, 14)
EYE_WHITE = (250, 244, 230)
IRIS = (226, 88, 94)
PUPIL = (52, 18, 18)

# 小怪 kind → 形状（5 种像素体，不新增造型）
KIND_ART = {
    "MINION": "fragment",
    "SHORT": "fragment",
    "QUANTIZER": "fragment",
    "PYLON": "null",
    "MARKSMAN": "null",
    "WARD": "deadlock",
    "CYCLER": "deadlock",
    "ALLOCATOR": "virus",
    "BRUTE": "virus",
    "RUNNER": "wild",
}

# 旧敌人先用 v06 新图集占位（按旧金色形象的近似分组）：
# 碎片 → SHORT、空指针 → MARKSMAN、死锁 → GATE、病毒 → BRUTE、Boss → LOH。
# 旧 WARD/CYCLER 没有锁机制，只借用 GATE 的双锁外观，不显示 LOCK 标签。
# 新普通 4 种暂时继续使用上面的旧金色形象，等 D 重新设计后再换；
# 新精英 3 种没有专属旧金色图，直接使用 D 的 v06 精英图，不再用黑色旧几何占位。
LEGACY_V06_ART = {
    "MINION": ("common", 3),
    "QUANTIZER": ("common", 3),
    "PYLON": ("common", 2),
    "ALLOCATOR": ("common", 1),
    "WARD": ("elite", 3),
    "CYCLER": ("elite", 3),
    "GC_CORE": ("elite", 6),
}
LEGACY_V06_KINDS = tuple(LEGACY_V06_ART)

_ASSET_DIR = (pathlib.Path(__file__).resolve().parent.parent
              / "assets" / "enemies" / "small")
_CACHE = {}
_BODY_CACHE = {}

_BLINK_PERIOD = (2.4, 4.2)   # 每个怪在区间内随机周期
_BLINK_TIME = 0.12           # 闭眼时长


def _blink_phase(seed, t):
    span = _BLINK_PERIOD[1] - _BLINK_PERIOD[0]
    period = _BLINK_PERIOD[0] + (seed % 17) * (span / 17.0)
    off = (seed % 13) * 0.37
    return (t + off) % period


def is_blinking(seed, t):
    return _blink_phase(seed, t) < _BLINK_TIME


def _shade(color, flash):
    if flash <= 0:
        return color
    k = min(1.0, flash) * 0.65
    return (int(color[0] + (255 - color[0]) * k),
            int(color[1] + (255 - color[1]) * k),
            int(color[2] + (255 - color[2]) * k))


def _outline_width(r):
    return max(3, int(round(r / 6.0)))


def _shadow(surf, x, y, r):
    w = max(10, int(round(r * 2.2)))
    h = max(6, int(round(r * 0.46)))
    small = pygame.Surface((20, 8), pygame.SRCALPHA)
    pygame.draw.ellipse(small, (0, 0, 0, 120), (1, 2, 18, 4))
    scaled = pygame.transform.scale(small, (w, h))
    surf.blit(scaled, (int(x - w / 2.0), int(y + r * 0.66)))


def _eye(surf, x, y, r, seed, t, flash, narrow=False):
    """独眼：白眼球 + 红虹膜 + 深瞳孔；眨眼时变白色眼缝。"""
    ew = max(5, int(round(r * 0.50)))
    closed = narrow or is_blinking(seed, t)
    if closed:
        # 眯眼/眨眼：白色眼缝（对应形象稿第二排）
        pygame.draw.ellipse(surf, OUT,
                            (int(x - ew * 1.05), int(y - ew * 0.42),
                             int(ew * 2.1), int(ew * 0.84)))
        pygame.draw.ellipse(surf, _shade(EYE_WHITE, flash),
                            (int(x - ew * 0.92), int(y - ew * 0.30),
                             int(ew * 1.84), int(ew * 0.58)))
        return
    pygame.draw.circle(surf, OUT, (int(x), int(y)), ew + 3)
    pygame.draw.circle(surf, _shade(EYE_WHITE, flash), (int(x), int(y)), ew)
    ix, iy = int(x), int(y)
    pygame.draw.circle(surf, IRIS, (ix, iy), max(2, int(ew * 0.66)))
    pygame.draw.circle(surf, PUPIL, (ix, iy), max(1, int(ew * 0.30)))
    pygame.draw.circle(surf, (255, 255, 255),
                       (int(ix - ew * 0.20), int(iy - ew * 0.22)),
                       max(1, int(ew * 0.16)))


def _rounded(surf, color, rect, radius):
    pygame.draw.rect(surf, color, rect, border_radius=radius)


def _fragment(surf, x, y, r, flash, seed, t):
    """内存碎片：歪斜的碎块，右侧有缺口。"""
    w = _outline_width(r)
    pts = [(x - r * 1.00, y - r * 0.86),
           (x + r * 0.34, y - r * 0.96),
           (x + r * 0.34, y - r * 0.52),
           (x + r * 0.66, y - r * 0.46),
           (x + r * 0.66, y + r * 0.02),
           (x + r * 0.92, y + r * 0.10),
           (x + r * 0.80, y + r * 0.70),
           (x - r * 0.98, y + r * 0.80)]
    pygame.draw.polygon(surf, _shade(MID, flash), pts)
    # 下半部暗面
    pygame.draw.polygon(surf, _shade(DARK, flash), [
        (x - r * 1.00, y + r * 0.10), (x + r * 0.66, y + r * 0.02),
        (x + r * 0.92, y + r * 0.10), (x + r * 0.80, y + r * 0.70),
        (x - r * 0.98, y + r * 0.80)])
    # 左上亮面
    pygame.draw.polygon(surf, _shade(LIGHT, flash), [
        (x - r * 0.95, y - r * 0.80), (x + r * 0.20, y - r * 0.90),
        (x + r * 0.10, y - r * 0.32), (x - r * 0.80, y - r * 0.22)])
    pygame.draw.polygon(surf, OUT, pts, w)
    # 裂纹
    pygame.draw.line(surf, OUT, (x - r * 0.60, y - r * 0.55),
                     (x - r * 0.20, y - r * 0.10), max(2, w - 1))
    pygame.draw.line(surf, OUT, (x - r * 0.20, y - r * 0.10),
                     (x - r * 0.34, y + r * 0.18), max(2, w - 1))
    _eye(surf, x - r * 0.18, y + r * 0.10, r, seed, t, flash)


def _null(surf, x, y, r, flash, seed, t):
    """空指针：圆润的团块，顶部亮、底部暗，左上有小凸起。"""
    w = _outline_width(r)
    body = pygame.Rect(int(x - r * 1.12), int(y - r * 0.90),
                       int(r * 2.24), int(r * 1.80))
    rad = int(r * 0.46)
    _rounded(surf, OUT, body.inflate(w * 2, w * 2), rad + w)
    _rounded(surf, _shade(MID, flash), body, rad)
    # 顶部亮盖
    cap = pygame.Rect(body.x, body.y, body.w, int(body.h * 0.52))
    _rounded(surf, _shade(LIGHT, flash), cap, rad)
    pygame.draw.rect(surf, _shade(LIGHT, flash),
                     (cap.x, cap.centery, cap.w, rad))
    # 底部暗面
    bot = pygame.Rect(body.x, int(body.y + body.h * 0.62), body.w,
                      int(body.h * 0.38))
    _rounded(surf, _shade(DARK, flash), bot, rad)
    # 小凸起
    pygame.draw.circle(surf, OUT, (int(x - r * 0.72), int(y - r * 0.98)),
                       max(3, int(r * 0.20)))
    pygame.draw.circle(surf, _shade(MID, flash),
                       (int(x - r * 0.72), int(y - r * 0.98)),
                       max(2, int(r * 0.14)))
    _eye(surf, x, y + r * 0.02, r, seed, t, flash)


def _deadlock(surf, x, y, r, flash, seed, t):
    """死锁：两个互锁的圆环。"""
    w = _outline_width(r)
    outer = max(5, int(r * 0.86))
    inner = max(3, int(r * 0.40))
    for side, color in ((-1, _shade(DEEPER, flash)),
                        (1, _shade(MID, flash))):
        cx = x + side * r * 0.42
        cy = y + (-side) * r * 0.05
        pygame.draw.circle(surf, OUT, (int(cx), int(cy)), outer + w)
        pygame.draw.circle(surf, color, (int(cx), int(cy)), outer)
        pygame.draw.circle(surf, OUT, (int(cx), int(cy)), inner + w)
        pygame.draw.circle(surf, (20, 14, 8), (int(cx), int(cy)), inner)
    # 前环顶部高光
    pygame.draw.arc(surf, _shade(LIGHT, flash),
                    (int(x + r * 0.42 - outer), int(y - r * 0.05 - outer),
                     outer * 2, outer * 2), math.pi * 0.95, math.pi * 1.55,
                    max(3, w))
    _eye(surf, x + r * 0.42, y - r * 0.02, r * 0.98, seed, t, flash,
         narrow=False)


def _virus(surf, x, y, r, flash, seed, t):
    """病毒：十字方块。"""
    w = _outline_width(r)
    bw, bh = int(r * 0.66), int(r * 0.78)
    rad = max(2, int(r * 0.10))
    blocks = [
        (x - bw // 2, y - r * 1.16, bw, bh, LIGHT),
        (x - bw // 2, y + r * 0.38, bw, bh, DARK),
        (x - r * 1.14, y - bh // 2, bh, bw, MID),
        (x + r * 0.48, y - bh // 2, bh, bw, MID),
    ]
    for bx, by, bwidth, bheight, color in blocks:
        rect = pygame.Rect(int(bx), int(by), bwidth, bheight)
        _rounded(surf, OUT, rect.inflate(w * 2, w * 2), rad + w)
        _rounded(surf, _shade(color, flash), rect, rad)
    # 中心
    core = pygame.Rect(int(x - r * 0.34), int(y - r * 0.34),
                       int(r * 0.68), int(r * 0.68))
    _rounded(surf, OUT, core.inflate(w * 2, w * 2), rad + w)
    _rounded(surf, _shade(MID, flash), core, rad)
    _eye(surf, x, y, r * 0.86, seed, t, flash)


def _wild(surf, x, y, r, flash, seed, t):
    """野指针：三角形。"""
    w = _outline_width(r)
    pts = [(x, y - r * 1.06), (x + r * 1.02, y + r * 0.80),
           (x - r * 1.02, y + r * 0.80)]
    pygame.draw.polygon(surf, _shade(MID, flash), pts)
    pygame.draw.polygon(surf, _shade(DARK, flash), [
        (x - r * 1.02, y + r * 0.80), (x + r * 1.02, y + r * 0.80),
        (x, y + r * 0.12)])
    pygame.draw.polygon(surf, _shade(LIGHT, flash), [
        (x, y - r * 1.06), (x + r * 0.48, y - r * 0.24),
        (x - r * 0.48, y - r * 0.24)])
    pygame.draw.polygon(surf, OUT, pts, w)
    _eye(surf, x, y + r * 0.24, r * 0.90, seed, t, flash)


_DRAW = {
    "fragment": _fragment,
    "null": _null,
    "deadlock": _deadlock,
    "virus": _virus,
    "wild": _wild,
}


def _sprite(art, closed):
    key = (art, bool(closed))
    if key in _CACHE:
        return _CACHE[key]
    name = "%s_%s.png" % (art, "closed" if closed else "open")
    path = _ASSET_DIR / name
    img = None
    if path.is_file():
        try:
            img = pygame.image.load(str(path))
            if pygame.display.get_surface() is not None:
                img = img.convert_alpha()
        except Exception:
            img = None
    _CACHE[key] = img
    return img


def _body_rect(art, closed, img):
    """主体（最大连通块）在源图里的矩形；周围的小碎点不算主体。"""
    key = (art, bool(closed))
    rect = _BODY_CACHE.get(key)
    if rect is None:
        try:
            rects = pygame.mask.from_surface(img).get_bounding_rects()
        except Exception:
            rects = []
        if rects:
            rect = max(rects, key=lambda q: q.w * q.h).copy()
        else:
            rect = img.get_rect()
        _BODY_CACHE[key] = rect
    return rect


def draw_small_enemy(surf, n, x, y, t):
    """用形象稿裁出的精灵绘制小怪；缺资源时回落到低分辨率像素画。"""
    art = KIND_ART.get(n.kind)
    if art is None:
        return False
    r = n.r
    flash = min(1.0, max(0.0, getattr(n, "hit_flash", 0.0)))
    seed = int(getattr(n, "uid", abs(hash(n.kind)) % 1000)) % 1000
    closed = is_blinking(seed, t)

    # 闭眼帧和睁眼帧的主体像素大小相同，只是画布裁切与周围碎点不同
    # （例如 fragment 162→140、virus 161→133）。之前按每帧自己的画布高度
    # 缩放到同一目标高度，较矮的闭眼帧主体就被放大，眨眼瞬间整只怪变大。
    # 现在统一用睁眼帧的像素倍率，两帧同倍率；再按主体矩形对齐底边与中心，
    # 避免画布留白不同带来的上下跳动。
    open_img = _sprite(art, False)
    closed_img = _sprite(art, True) if closed else None
    ref_img = open_img or closed_img
    img = closed_img or open_img
    if img is not None and ref_img is not None:
        ref_body = _body_rect(art, open_img is None, ref_img)
        h = max(16, int(round(r * 3.0)))
        scale = h / float(ref_img.get_height())
        w = max(14, int(round(ref_img.get_width() * scale)))
        if img is ref_img:
            scaled = pygame.transform.smoothscale(img, (w, h))
            dest = (int(x - w / 2), int(y + r * 0.80) - h)
        else:
            img_body = _body_rect(art, True, img)
            sw = max(1, int(round(img.get_width() * scale)))
            sh = max(1, int(round(img.get_height() * scale)))
            scaled = pygame.transform.smoothscale(img, (sw, sh))
            anchor_x = x - w / 2 + ref_body.centerx * scale
            anchor_y = y + r * 0.80 - h + ref_body.bottom * scale
            dest = (int(round(anchor_x - img_body.centerx * scale)),
                    int(round(anchor_y - img_body.bottom * scale)))
        if flash > 0:
            tint = scaled.copy()
            v = int(150 * flash)
            tint.fill((v, v, v), special_flags=pygame.BLEND_RGB_ADD)
            surf.blit(tint, dest)
        else:
            surf.blit(scaled, dest)
        return True

    # 兜底：低分辨率像素画
    _shadow(surf, x, y, r)
    L = 40
    layer = pygame.Surface((L, L), pygame.SRCALPHA)
    rs = L * 0.34
    _DRAW[art](layer, L / 2.0, L / 2.0, rs, flash, seed, t)
    size = max(20, int(round(r * 2.9)))
    scaled = pygame.transform.scale(layer, (size, size))
    surf.blit(scaled, (int(x - size / 2.0), int(y - size / 2.0)))
    return True


# ------------------------------------------------------------ v06 图集
# D 提供的 v06 图集（#183）。按用户要求先给旧敌人换新形象；
# 新精英用精英图；新普通 4 种暂时仍用旧金色形象，等 D 重新设计后再切回这里。
# 这里只负责按 rects.json 取帧、缩放、锚点与闪白，不改变战斗状态。

V06_KINDS = (
    "RUNNER", "BRUTE", "MARKSMAN", "SHORT",
    "SPLITTER", "GATE", "LOH",
)
V06_ELITE_KINDS = ("SPLITTER", "GATE", "LOH")
V06_ELITE_BASE = {"SPLITTER": 0, "GATE": 3, "LOH": 6}

_V06_DIR = (pathlib.Path(__file__).resolve().parents[2]
            / "assets" / "enemies" / "v06")

_V06_SHEETS = {}
_V06_FRAMES = {}
_V06_RECTS = None


def _v06_rects():
    """读取并校验 v06 rects.json；损坏时返回空表，触发旧图回退。"""
    global _V06_RECTS
    if _V06_RECTS is None:
        try:
            data = json.loads(
                (_V06_DIR / "rects.json").read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
            _V06_RECTS = data
        except Exception:
            _V06_RECTS = {}
    return _V06_RECTS


def _v06_sheet(name):
    """加载 common/elite 图集；缺图或坏图返回 None。"""
    if name in _V06_SHEETS:
        return _V06_SHEETS[name]
    img = None
    path = _V06_DIR / ("%s.png" % name)
    if path.is_file():
        try:
            img = pygame.image.load(str(path))
            if pygame.display.get_surface() is not None:
                img = img.convert_alpha()
        except Exception:
            img = None
    _V06_SHEETS[name] = img
    return img


def v06_missing_assets():
    """给测试/日志用：返回当前 v06 缺少或损坏的资源。"""
    missing = []
    rects = _v06_rects()
    for name in ("common", "elite"):
        if _v06_sheet(name) is None:
            missing.append("%s.png" % name)
        if not isinstance(rects.get(name), list):
            missing.append("rects.json:%s" % name)
    return missing


def v06_gate_locks(n, battle=None):
    """GATE 的 2/1/0 锁数，供取帧和 HUD 文案共用。"""
    locks = 2
    if battle is not None and hasattr(battle, "gate_lock_count"):
        try:
            locks = int(battle.gate_lock_count(n))
        except Exception:
            locks = 2
    return max(0, min(2, locks))


def _legacy_v06_warning(n):
    """旧敌人没有专门的前摇字段，沿用通用 atk 计时器显示预警帧。"""
    try:
        atk = float(n.timers.get("atk", 99.0) or 99.0)
    except Exception:
        return False
    return 0.0 < atk < 0.45


def legacy_v06_clip(n):
    """旧敌人 → v06 (图集名, 帧索引)；新敌人返回 None。"""
    spec = LEGACY_V06_ART.get(n.kind)
    if spec is None:
        return None
    sheet_name, index = spec
    if sheet_name == "common" and _legacy_v06_warning(n):
        index += 4
    return (sheet_name, index)


def v06_elite_clip(n, battle=None):
    """新精英 → v06 精英图；按分裂代数、GATE 锁数和 LOH 槽位取帧。"""
    if n.kind == "SPLITTER":
        gen = int(n.data.get("split_gen", 0) or 0)
        return ("elite", V06_ELITE_BASE["SPLITTER"] + max(0, min(2, gen)))
    if n.kind == "GATE":
        return ("elite",
                V06_ELITE_BASE["GATE"] + 2 - v06_gate_locks(n, battle))
    if n.kind == "LOH":
        mode = n.data.get("loh_mode")
        if mode == "heavy":
            index = V06_ELITE_BASE["LOH"] + 1
        elif mode == "burst":
            index = V06_ELITE_BASE["LOH"] + 2
        else:
            index = V06_ELITE_BASE["LOH"]
        return ("elite", index)
    return None


def _v06_frame(sheet_name, index, size):
    key = (sheet_name, int(index), int(size))
    if key in _V06_FRAMES:
        return _V06_FRAMES[key]
    img = _v06_sheet(sheet_name)
    rects = _v06_rects().get(sheet_name)
    if img is None or not isinstance(rects, list):
        _V06_FRAMES[key] = None
        return None
    if index < 0 or index >= len(rects) or size <= 0:
        _V06_FRAMES[key] = None
        return None
    try:
        x, y, w, h = [int(v) for v in rects[index]]
        if x < 0 or y < 0 or w <= 0 or h <= 0:
            raise ValueError("bad rect")
        sw, sh = img.get_size()
        if x + w > sw or y + h > sh:
            raise ValueError("rect out of bounds")
        frame = img.subsurface((x, y, w, h)).copy()
        scale = float(size) / float(max(w, h))
        frame = pygame.transform.smoothscale(
            frame, (max(1, int(round(w * scale))),
                    max(1, int(round(h * scale)))))
    except Exception:
        frame = None
    _V06_FRAMES[key] = frame
    return frame


def _v06_blit(surf, frame, x, y, flash=0.0, angle=None):
    img = frame
    if angle is not None:
        img = pygame.transform.rotozoom(img, -math.degrees(angle), 1.0)
    if flash > 0:
        img = img.copy()
        v = int(155 * min(1.0, max(0.0, flash)))
        img.fill((v, v, v), special_flags=pygame.BLEND_RGB_ADD)
    surf.blit(img, img.get_rect(center=(int(round(x)), int(round(y)))))


def draw_v06_legacy(surf, n, x, y):
    """给旧敌人换上 v06 新图；缺素材/不是旧敌人时返回 False。"""
    clip = legacy_v06_clip(n)
    if clip is None:
        return False
    sheet_name, index = clip
    size = max(16, int(round(float(n.r) * 2.0)))
    frame = _v06_frame(sheet_name, index, size)
    if frame is None:
        return False
    flash = float(getattr(n, "hit_flash", 0.0) or 0.0)
    _v06_blit(surf, frame, x, y, flash)
    return True


def draw_v06_new_elite(surf, n, x, y, battle=None):
    """给新精英使用 v06 精英图；缺素材时返回 False，让旧几何占位兜底。"""
    clip = v06_elite_clip(n, battle)
    if clip is None:
        return False
    sheet_name, index = clip
    size = max(16, int(round(float(n.r) * 2.0)))
    frame = _v06_frame(sheet_name, index, size)
    if frame is None:
        return False
    _v06_blit(surf, frame, x, y,
              float(getattr(n, "hit_flash", 0.0) or 0.0))
    return True


def draw_preview(surf, kind, x, y, size, facing=None):
    """选关页 / 编辑器用：按当前实机映射画一种敌人的静态形象。"""
    node = SimpleNamespace(
        kind=kind, r=max(1.0, float(size) / 2.0), data={}, timers={},
        hit_flash=0.0,
    )
    if kind in LEGACY_V06_KINDS and draw_v06_legacy(surf, node, x, y):
        return True
    if kind in V06_ELITE_KINDS and draw_v06_new_elite(surf, node, x, y):
        return True
    if draw_small_enemy(surf, node, x, y, 0.0):
        return True
    return False

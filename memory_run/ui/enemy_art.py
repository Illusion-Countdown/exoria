# -*- coding: utf-8 -*-
"""敌人立绘：D 的 v06 通用图集与 v09 三精英正式图集。

- 新普通 4 种（RUNNER / BRUTE / MARKSMAN / SHORT）用 common[0..3]，
  预警用 common[4..7]。
- 新精英 3 种（SPLITTER / GATE / LOH）优先用 ``v09/elites/elite.png``
  的 elite[0..8]；缺图、坏帧或索引不可用时回退 v06 的 elite[0..8]，
  再不行才交给几何占位。
- 旧敌人缺图时走 ``LEGACY_V06_ART`` 的临时占位；
  旧金色 small 图集（fragment/null/deadlock/virus/wild）已退出战斗与预览。

本模块只负责按矩形取帧、缩放、锚点与受击闪白，不推进战斗状态。
"""
import json
import math
import pathlib
from types import SimpleNamespace

import pygame
from . import combat_pose, new_boss_art

# 旧敌人先用 v06 新图集占位（按旧金色形象的近似分组）：
# 碎片 → SHORT、空指针 → MARKSMAN、死锁 → GATE、病毒 → BRUTE、Boss → LOH。
# 旧 WARD/CYCLER 没有锁机制，只借用 GATE 的双锁外观，不显示 LOCK 标签。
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

# D 提供的 v06 图集（#183 / #205 / #267）。
V06_COMMON_KINDS = ("RUNNER", "BRUTE", "MARKSMAN", "SHORT")
V06_COMMON_BASE = {"RUNNER": 0, "BRUTE": 1, "MARKSMAN": 2, "SHORT": 3}
V06_ELITE_KINDS = ("SPLITTER", "GATE", "LOH")
V06_ELITE_BASE = {"SPLITTER": 0, "GATE": 3, "LOH": 6}
V06_KINDS = V06_COMMON_KINDS + V06_ELITE_KINDS

_V06_DIR = (pathlib.Path(__file__).resolve().parents[2]
            / "assets" / "enemies" / "v06")

_V06_SHEETS = {}
_V06_FRAMES = {}
_V06_RECTS = None

_V09_ELITE_DIR = (pathlib.Path(__file__).resolve().parents[2]
                  / "assets" / "enemies" / "v09" / "elites")
_V09_ELITE_UNSET = object()
_V09_ELITE_SHEET = _V09_ELITE_UNSET
_V09_ELITE_RECTS = None
_V09_ELITE_FRAMES = {}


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


def _v06_common_warning(n):
    """新普通怪的专属前摇：有预警帧时用 common[4..7]。

    触发条件与 assets/enemies/v06/fx/README.md、_draw_v06_overlay 保持一致。
    """
    data = getattr(n, "data", {}) or {}
    if n.kind == "RUNNER":
        return float(data.get("dash_windup", 0.0) or 0.0) > 0.0
    if n.kind == "BRUTE":
        return float(data.get("charge_windup", 0.0) or 0.0) > 0.0
    if n.kind == "MARKSMAN":
        return float(data.get("aim_t", 0.0) or 0.0) > 0.0
    if n.kind == "SHORT":
        return data.get("fuse") is not None
    return False


def v06_common_clip(n):
    """新普通怪 → common (正常 0..3，预警 4..7)；其它 kind 返回 None。"""
    index = V06_COMMON_BASE.get(n.kind)
    if index is None:
        return None
    if _v06_common_warning(n):
        index += 4
    return ("common", index)


def v06_elite_clip(n, battle=None):
    """新精英 → v06 精英图（回退用）；索引与 v09 正式图集完全一致。"""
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


def v09_elite_clip(n, battle=None):
    """新精英 → v09 正式九帧；沿用 v06_elite_clip 的 0..8 状态索引。"""
    old = v06_elite_clip(n, battle)
    if old is None:
        return None
    return ("v09_elite", old[1])


def reset_v09_elite_cache():
    """测试/资源热修复：清空 v09 精英图与帧缓存，不动 v06。"""
    global _V09_ELITE_SHEET, _V09_ELITE_RECTS
    _V09_ELITE_SHEET = _V09_ELITE_UNSET
    _V09_ELITE_RECTS = None
    _V09_ELITE_FRAMES.clear()


def _v09_elite_rects():
    """读取 v09 三精英的 rects；损坏或形状不对时按空表走回退。"""
    global _V09_ELITE_RECTS
    if _V09_ELITE_RECTS is None:
        try:
            data = json.loads(
                (_V09_ELITE_DIR / "rects.json").read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
            _V09_ELITE_RECTS = data
        except Exception:
            _V09_ELITE_RECTS = {}
    return _V09_ELITE_RECTS


def _v09_elite_sheet():
    """加载 v09 三精英图集；缺图/坏图缓存为 None。"""
    global _V09_ELITE_SHEET
    if _V09_ELITE_SHEET is not _V09_ELITE_UNSET:
        return _V09_ELITE_SHEET
    img = None
    path = _V09_ELITE_DIR / "elite.png"
    if path.is_file():
        try:
            img = pygame.image.load(str(path))
            if pygame.display.get_surface() is not None:
                img = img.convert_alpha()
        except Exception:
            img = None
    _V09_ELITE_SHEET = img
    return img


def v09_elite_missing_assets():
    """给测试/日志用：返回 v09 三精英图集或九帧表缺失/损坏项。"""
    missing = []
    if _v09_elite_sheet() is None:
        missing.append("v09/elites/elite.png")
    rects = _v09_elite_rects().get("elite")
    if not isinstance(rects, list) or len(rects) != 9:
        missing.append("v09/elites/rects.json:elite")
    return missing


def _v09_elite_frame(index, size):
    """按 v09 rects 取帧、按长边缩放到 2r，并保持整格中心锚点。"""
    key = (int(index), int(size))
    if key in _V09_ELITE_FRAMES:
        return _V09_ELITE_FRAMES[key]
    img = _v09_elite_sheet()
    rects = _v09_elite_rects().get("elite")
    if img is None or not isinstance(rects, list):
        _V09_ELITE_FRAMES[key] = None
        return None
    if index < 0 or index >= len(rects) or size <= 0:
        _V09_ELITE_FRAMES[key] = None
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
    _V09_ELITE_FRAMES[key] = frame
    return frame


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
        deg = -math.degrees(angle)
        if abs(deg) > 0.01:
            img = pygame.transform.rotozoom(img, deg, 1.0)
    if flash > 0:
        img = img.copy()
        v = int(155 * min(1.0, max(0.0, flash)))
        img.fill((v, v, v), special_flags=pygame.BLEND_RGB_ADD)
    surf.blit(img, img.get_rect(center=(int(round(x)), int(round(y)))))


def draw_v06_legacy(surf, n, x, y):
    """给旧敌人换上 v06 新图；缺素材/不是旧敌人时返回 False。"""
    if n.kind == 'GC_CORE':
        size = new_boss_art.elite_size(n) or max(1, round(n.r * 2))
        closed = n.data.get('pylons_up', n.data.get('invuln', True))
        img = new_boss_art.gc_frame(bool(closed), size)
        if img is not None:
            _v06_blit(surf, img, x, y, float(getattr(n, 'hit_flash', 0) or 0))
            return True
    clip = legacy_v06_clip(n)
    if clip is None:
        return False
    sheet_name, index = clip
    size = new_boss_art.elite_size(n) or max(16, int(round(float(n.r) * 2.0)))
    frame = None
    if n.kind in _LEGACY_SIGNALS:
        cell = _LEGACY_SIGNALS.index(n.kind)
        frame = _signal_frame(cell + 6 * _legacy_v06_warning(n), size, legacy=True)
    if frame is None:
        frame = _v06_frame(sheet_name, index, size)
    if frame is None:
        return False
    flash = float(getattr(n, "hit_flash", 0.0) or 0.0)
    _v06_blit(surf, frame, x, y, flash)
    return True


_LEGACY_SIGNALS = ("MINION", "PYLON", "WARD", "CYCLER", "ALLOCATOR", "QUANTIZER")
_LEGACY_BOXES = (
    ((75, 81, 384, 380), (273, 273)),
    ((620, 32, 296, 460), (768, 242)),
    ((1069, 72, 392, 395), (1265, 247)),
    ((40, 640, 446, 259), (265, 771)),
    ((540, 579, 428, 353), (725, 704)),
    ((1026, 574, 474, 387), (1265, 769)),
)


def _signal_frame(index, size, legacy=False):
    """The signal creatures share their silhouettes across warning states."""
    name = "legacy_signal" if legacy else "signal"
    key = (name, index, size)
    if key in _V06_FRAMES:
        return _V06_FRAMES[key]
    sheet = _v06_sheet(name)
    if sheet is None or sheet.get_size() != ((1536, 1024) if legacy else (2172, 724)):
        return None
    # Crop boxes and data-core positions in atlas pixels.
    boxes = _LEGACY_BOXES if legacy else (
        ((48, 165, 456, 410), (336, 375)),
        ((587, 138, 455, 431), (819, 389)),
        ((1128, 118, 459, 478), (1357, 359)),
        ((1699, 148, 409, 406), (1903, 356)),
    )
    box, core = boxes[index % len(boxes)]
    target = pygame.Rect(box).fit((0, 0, size, size))
    frame = pygame.transform.smoothscale(sheet.subsurface(box), target.size)
    if index >= len(boxes):
        # Expand the red bit into a white target before the existing hit flash.
        x = round((core[0] - box[0]) * target.w / box[2])
        y = round((core[1] - box[1]) * target.h / box[3])
        r = max(2, round(size * .068))
        step = max(1, round(size * .018))
        for radius, color in ((r+2*step, (39, 16, 51)), (r+step, (255, 158, 54)),
                              (r, (255, 255, 239))):
            pygame.draw.rect(frame, color, (x-radius, y-radius, radius*2, radius*2),
                             border_radius=step)
    _V06_FRAMES[key] = frame
    return frame


def draw_v06_common(surf, n, x, y, angle=None):
    """新普通 4 种：common 正常/预警帧；缺素材时返回 False 交给几何兜底。

    ``angle`` 为屏幕坐标下的朝向（弧度），仅 RUNNER 等单向主体使用；
    None 时保持图集原朝向。缩放仍只按图集矩形长边 2r，不重算透明边。
    """
    clip = v06_common_clip(n)
    if clip is None:
        return False
    sheet_name, index = clip
    size = max(16, int(round(float(n.r) * 2.0)))
    frame = _signal_frame(index, size) or _v06_frame(sheet_name, index, size)
    if frame is None:
        return False
    flash = float(getattr(n, "hit_flash", 0.0) or 0.0)
    _v06_blit(surf, frame, x, y, flash, angle=angle)
    return True


def draw_v06_new_elite(surf, n, x, y, battle=None):
    """新精英优先用 v09 正式图集；缺图、坏帧或索引不可用时退回 v06。

    最后 v06 也不可用才返回 False，让 A 的旧几何占位兜底。只切换外观，
    不改变节点半径、坐标、预警、可切边、血条或受击闪白逻辑。
    """
    clip = v09_elite_clip(n, battle)
    if clip is None:
        return False
    size = max(16, int(round(float(n.r) * 2.0)))
    if getattr(battle, "graph", None) is not None:
        size = new_boss_art.elite_size(n) or size
    _sheet_name, index = clip
    frame = _v09_elite_frame(index, size)
    if frame is not None and battle is not None:
        group = {0: 3, 3: 4, 6: 5, 7: 5, 8: 5}.get(index)
        mode = n.data.get("loh_mode") if group == 5 else None
        remaining = (n.data.get("heavy_windup", 0) if group == 5
                     else getattr(n, "timers", {}).get("atk", 0))
        pose = combat_pose.cast(n, getattr(battle, "time", 0), group,
                                remaining or 0, size, mode)
        if pose:
            img, px, py = pose
            _v06_blit(surf, img, x + size / 2 - px, y + size / 2 - py,
                      float(getattr(n, "hit_flash", 0.0) or 0.0))
            return True
    if frame is not None:
        _v06_blit(surf, frame, x, y,
                  float(getattr(n, "hit_flash", 0.0) or 0.0))
        return True
    # 回退：旧 v06 的 elite[0..8] 仍是同索引，不能把 v09 帧混进 v06 缓存。
    old_clip = v06_elite_clip(n, battle)
    if old_clip is None:
        return False
    sheet_name, old_index = old_clip
    frame = _v06_frame(sheet_name, old_index, size)
    if frame is None:
        return False
    _v06_blit(surf, frame, x, y,
              float(getattr(n, "hit_flash", 0.0) or 0.0))
    return True


def draw_preview(surf, kind, x, y, size, facing=None, gate_locks=2):
    """选关页 / 编辑器用：按当前实机映射画一种敌人的静态形象。

    ``gate_locks`` 仅 GATE 使用：编辑器可传入该场地节点的初始锁数，
    让预览与战斗首帧一致；选关缩略图等未知初始状态时沿用双锁。
    """
    node = SimpleNamespace(
        kind=kind, preview_only=True, r=max(1.0, float(size) / 2.0), data={}, timers={},
        hit_flash=0.0,
    )
    if kind in LEGACY_V06_KINDS and draw_v06_legacy(surf, node, x, y):
        return True
    if kind in V06_COMMON_KINDS and draw_v06_common(surf, node, x, y):
        return True
    if kind in V06_ELITE_KINDS:
        battle = None
        if kind == "GATE":
            try:
                locks = max(0, min(2, int(gate_locks)))
            except (TypeError, ValueError):
                locks = 2
            battle = SimpleNamespace(
                gate_lock_count=lambda _node, _locks=locks: _locks)
        if draw_v06_new_elite(surf, node, x, y, battle=battle):
            return True
    return False

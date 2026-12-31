# -*- coding: utf-8 -*-
"""DeepSeek 战斗特效（D #206）。

素材与帧表位于 ``assets/deepseek/fx``，只在自机为 DeepSeek 时启用。
所有亮光都只是表现，不改攻击范围、判定或伤害；表现时钟跟随 ``FX.time``，
与现有战斗特效/角色动作处于同一帧。
"""
import json
import math
import pathlib

import pygame

from memory_run import events
from memory_run.ui import deepseek_art


_FX_DIR = deepseek_art.ASSET_DIR / "fx"
_META = None
_IMAGES = {}
_FRAMES = {}
_SCALED = {}
_UNDER_CLIPS = ("whale_ready", "whale_wake")


def _meta():
    global _META
    if _META is None:
        try:
            data = json.loads((_FX_DIR / "fx.json").read_text(encoding="utf-8"))
        except Exception:
            data = {}
        if not isinstance(data, dict):
            data = {}
        _META = data
    return _META


def _clips():
    clips = _meta().get("clips")
    return clips if isinstance(clips, dict) else {}


def _clip(clip_id):
    c = _clips().get(clip_id)
    return c if isinstance(c, dict) else None


def _clips_ready():
    clips = _clips()
    if not clips:
        return False
    return all((_FX_DIR / str(c.get("file", ""))).is_file()
               for c in clips.values() if isinstance(c, dict))


def _image(file):
    if file in _IMAGES:
        return _IMAGES[file]
    img = None
    path = _FX_DIR / str(file)
    if path.is_file():
        try:
            img = pygame.image.load(str(path))
            if pygame.display.get_surface() is not None:
                img = img.convert_alpha()
        except Exception:
            img = None
    _IMAGES[file] = img
    return img


def _raw_frame(clip_id, index):
    key = (clip_id, int(index))
    if key in _FRAMES:
        return _FRAMES[key]
    got = None
    meta = _clip(clip_id)
    if meta is not None:
        frames = meta.get("frames") or []
        if 0 <= index < len(frames):
            try:
                x, y, w, h = [int(v) for v in frames[index]["rect"]]
                pivot = [float(v) for v in frames[index]["pivot"]]
                img = _image(meta.get("file", ""))
                if img is not None and w > 0 and h > 0:
                    got = (img.subsurface((x, y, w, h)).copy(), pivot)
            except Exception:
                got = None
    _FRAMES[key] = got
    return got


def _scaled_frame(clip_id, index, sx, sy):
    key = (clip_id, int(index), round(float(sx), 4), round(float(sy), 4))
    if key in _SCALED:
        return _SCALED[key]
    raw = _raw_frame(clip_id, index)
    if raw is None:
        _SCALED[key] = None
        return None
    frame, pivot = raw
    got = None
    try:
        nw = max(1, int(round(frame.get_width() * float(sx))))
        nh = max(1, int(round(frame.get_height() * float(sy))))
        scaled = pygame.transform.smoothscale(frame, (nw, nh))
        got = (scaled, (pivot[0] * float(sx), pivot[1] * float(sy)))
    except Exception:
        got = None
    _SCALED[key] = got
    return got


def _draw_frame(surf, clip_id, index, anchor, sx, sy, angle=0.0):
    """把一帧缩放到 anchor 处的 pivot；angle 为屏幕坐标顺时针弧度。"""
    got = _scaled_frame(clip_id, index, sx, sy)
    if got is None:
        return False
    frame, pivot = got
    if abs(angle) > 1e-7:
        frame = pygame.transform.rotate(frame, -math.degrees(angle))
        # 旋转绕图像中心；把缩放后的 pivot 按同一角度转过去。
        center_x = got[0].get_width() / 2.0
        center_y = got[0].get_height() / 2.0
        dx, dy = pivot[0] - center_x, pivot[1] - center_y
        c, s = math.cos(angle), math.sin(angle)
        pivot = (frame.get_width() / 2.0 + dx * c - dy * s,
                 frame.get_height() / 2.0 + dx * s + dy * c)
    surf.blit(frame, (int(round(anchor[0] - pivot[0])),
                      int(round(anchor[1] - pivot[1]))))
    return True


class DeepSeekFx:
    """DeepSeek 专用特效的运行状态；不向前改战斗规则。"""

    def __init__(self, bus, fx, run):
        self.fx = fx
        self.run = run
        self.effects = []
        self.available = False
        if getattr(run, "girl_id", None) != "deepseek":
            return
        if not _clips_ready():
            return
        self.available = True
        # 渲染层通过 fx 读取；也为 BattleFx 屏蔽 DeepSeek 的旧通用电光。
        fx.deepseek_fx = self
        for name, handler in (
                (events.BATTLE_WRITE, self._on_write),
                (events.BATTLE_WRITE_HIT, self._on_write_hit),
                (events.BATTLE_CARD_CAST, self._on_card),
                (events.BATTLE_CARD_RELEASED, self._on_card),
                (events.BATTLE_DEEPSEEK_READY, self._on_ready),
                (events.BATTLE_DEEPSEEK_STRIKE, self._on_strike),
                (events.BATTLE_PLAYER_HURT, self._on_player_broken),
                (events.BATTLE_PLAYER_DIED, self._on_player_broken)):
            bus.subscribe(name, handler)

    # ------------------------------------------------------------ 时钟与事件
    def _now(self):
        return float(getattr(self.fx, "time", 0.0))

    def _queue(self, clip_id, **data):
        meta = _clip(clip_id)
        if meta is None:
            return
        delay = float(meta.get("delayMs", 0) or 0.0) / 1000.0
        data.update(clip=clip_id, start=self._now() + delay)
        self.effects.append(data)

    def _on_write(self, p):
        if not self.available:
            return
        start = p.get("start")
        end = p.get("end")
        if start is None or end is None:
            return
        self._queue("write_trace", cast_start=tuple(start),
                    cast_end=tuple(end))
        self._queue("write_muzzle", cast_start=tuple(start),
                    cast_end=tuple(end))

    def _on_write_hit(self, p):
        if not self.available or not p.get("hit"):
            return
        end = p.get("end")
        if end is not None:
            self._queue("write_hit", pos=(float(end[0]), float(end[1])))

    def _on_card(self, p):
        if not self.available:
            return
        self._queue("card_pulse")

    def _on_ready(self, p):
        if not self.available:
            return
        self._queue("whale_ready")

    def _on_strike(self, p):
        if not self.available:
            return
        x, y = p.get("x"), p.get("y")
        if x is not None and y is not None:
            self._queue("whale_hit", pos=(float(x), float(y)))
        self._queue("whale_wake")

    def _on_player_broken(self, p):
        """受击/死亡时取消尚未开始的出牌光；已经开始的让它自然播完。"""
        if not self.available:
            return
        now = self._now()
        self.effects = [
            e for e in self.effects
            if not (e.get("clip") == "card_pulse" and e["start"] > now)
        ]

    # ------------------------------------------------------------ 通用状态
    def _duration_ms(self, clip_id):
        meta = _clip(clip_id)
        if meta is None:
            return 0.0
        try:
            return max(0.0, float(meta.get("durationMs", 0.0)))
        except (TypeError, ValueError):
            return 0.0

    def _prune(self, now):
        self.effects = [
            e for e in self.effects
            if now < e["start"] + self._duration_ms(e["clip"]) / 1000.0
        ]

    def _age_ms(self, e, now):
        age = (now - e["start"]) * 1000.0
        dur = self._duration_ms(e["clip"])
        if age < 0.0 or dur <= 0.0 or age >= dur:
            return None
        return age

    def _frame_index(self, clip_id, age_ms):
        meta = _clip(clip_id)
        if meta is None:
            return None
        frames = meta.get("frames") or []
        if not frames:
            return None
        idx = int(age_ms * len(frames) / max(1e-9, self._duration_ms(clip_id)))
        return max(0, min(len(frames) - 1, idx))

    def _scale_for(self, clip_id):
        meta = _clip(clip_id)
        if meta is None:
            return 1.0, 1.0
        try:
            sx, sy = meta.get("drawScale", [1.0, 1.0])
            return (float(sx) if sx is not None else 1.0,
                    float(sy) if sy is not None else 1.0)
        except (TypeError, ValueError):
            return 1.0, 1.0

    # ------------------------------------------------------------ sockets
    def _socket(self, pose, index, flip, height, foot):
        socks = _meta().get("sockets")
        if not isinstance(socks, dict):
            return None
        arr = socks.get(pose)
        if not isinstance(arr, list) or not (0 <= index < len(arr)):
            return None
        sock = arr[index]
        if not sock:
            return None
        fp = deepseek_art.frame_pivot(pose, index)
        if fp is None:
            return None
        pivot, ref = fp
        try:
            scale = float(height) / float(ref)
            dx = (float(sock[0]) - pivot[0]) * scale
            dy = (float(sock[1]) - pivot[1]) * scale
        except (TypeError, ValueError, ZeroDivisionError):
            return None
        if flip:
            dx = -dx
        return (foot[0] + dx, foot[1] + dy)

    def _muzzle_anchor(self, view, end):
        """按当前实际帧取枪口；背身/受击/枪口背向目标时返回 None。"""
        if not view or view.get("hurt") or view.get("dead"):
            return None
        pose = view.get("pose")
        if pose not in ("idle", "side", "front"):
            return None
        index = int(view.get("index", 0) or 0)
        anchor = self._socket(pose, index, bool(view.get("flip")), 
                              float(view.get("height", 0.0)),
                              view.get("foot", (0.0, 0.0)))
        if anchor is None:
            return None
        if pose == "front":
            return anchor
        if pose == "idle":
            ux, uy = -1.0, 0.0
        else:
            ux, uy = (1.0, 0.0) if view.get("flip") else (-1.0, 0.0)
        dx, dy = end[0] - anchor[0], end[1] - anchor[1]
        if ux * dx + uy * dy < -0.05 * max(1.0, math.hypot(dx, dy)):
            return None
        return anchor

    # ------------------------------------------------------------ 绘制
    def draw_under(self, surf, b, anchor, height):
        """在鲸鱼之前画就绪环与冲刺水痕。"""
        if not self.available:
            return
        now = self._now()
        self._prune(now)
        for e in self.effects:
            clip = e.get("clip")
            if clip not in _UNDER_CLIPS:
                continue
            age = self._age_ms(e, now)
            if age is None:
                continue
            idx = self._frame_index(clip, age)
            if idx is None:
                continue
            sx, sy = self._scale_for(clip)
            if clip == "whale_ready":
                self._draw_whale_ready(surf, idx, anchor, height, sx, sy)
            elif clip == "whale_wake":
                self._draw_whale_wake(surf, idx, anchor, height,
                                      e["start"], now, sx, sy)

    def _draw_whale_ready(self, surf, idx, anchor, height, sx, sy):
        # D 的约定：亮环中心在鲸鱼底部锚点向上 0.31 倍鲸鱼图高。
        center = (anchor[0], anchor[1] - 0.31 * float(height))
        _draw_frame(surf, "whale_ready", idx, center, sx, sy, 0.0)

    def _draw_whale_wake(self, surf, idx, anchor, height, start, now,
                         sx, sy):
        # 当前 B 侧还没有 A #210/#212 的位移状态时，按 D 的预览做退化的尾迹；
        # 以后有鲸鱼位置/速度字段可以直接换成实际位移缩放和朝向。
        meta = _clip("whale_wake") or {}
        dur = max(1e-6, float(meta.get("durationMs", 200.0)))
        age_ms = max(0.0, (now - start) * 1000.0)
        k = max(0.0, min(1.0, age_ms / dur))
        a = 1.0 - (1.0 - k) ** 2
        max_sx, max_sy = sx, sy
        use_sx = min(max_sx, 0.07 + 0.35 * a)
        # D 预览里的尾鳍锚点偏移（相对 110px 鲸鱼高度）。
        h = float(height)
        tail = (anchor[0] - (26.0 / 110.0) * h,
                anchor[1] - (27.0 / 110.0) * h)
        angle = (k - 0.5) * 0.32
        _draw_frame(surf, "whale_wake", idx, tail, use_sx, max_sy, angle)

    def draw_over(self, surf, b, ox, oy, view):
        """在角色之后画枪口/弹道/命中/出牌指尖/鲸尾命中。"""
        if not self.available:
            return
        now = self._now()
        self._prune(now)
        # 同一帧有多个特效时，按 D 的图层阅读顺序：
        # 弹道 → 枪口 → 指尖 → 普攻命中 → 鲸尾命中。
        priority = {"write_trace": 0, "write_muzzle": 1, "card_pulse": 2,
                    "write_hit": 3, "whale_hit": 4}
        ordered = sorted(enumerate(self.effects),
                         key=lambda p: (priority.get(p[1].get("clip"), 99), p[0]))
        for _, e in ordered:
            clip = e.get("clip")
            if clip in _UNDER_CLIPS:
                continue
            age = self._age_ms(e, now)
            if age is None:
                continue
            idx = self._frame_index(clip, age)
            if idx is None:
                continue
            sx, sy = self._scale_for(clip)
            if clip == "write_muzzle":
                self._draw_write_muzzle(surf, e, idx, ox, oy, view, sx, sy)
            elif clip == "write_trace":
                self._draw_write_trace(surf, e, idx, ox, oy, view, sy)
            elif clip == "write_hit":
                x, y = e.get("pos", (0.0, 0.0))
                _draw_frame(surf, clip, idx, (x + ox, y + oy), sx, sy, 0.0)
            elif clip == "card_pulse":
                self._draw_card_pulse(surf, idx, view, sx, sy)
            elif clip == "whale_hit":
                x, y = e.get("pos", (0.0, 0.0))
                _draw_frame(surf, clip, idx, (x + ox, y + oy), sx, sy, 0.0)

    def _draw_write_muzzle(self, surf, e, idx, ox, oy, view, sx, sy):
        end = e.get("cast_end")
        if end is None:
            return
        target = (end[0] + ox, end[1] + oy)
        anchor = self._muzzle_anchor(view, target)
        if anchor is None:
            return
        angle = math.atan2(target[1] - anchor[1], target[0] - anchor[0])
        _draw_frame(surf, "write_muzzle", idx, anchor, sx, sy, angle)

    def _draw_write_trace(self, surf, e, idx, ox, oy, view, sy):
        start = e.get("cast_start")
        end = e.get("cast_end")
        if start is None or end is None:
            return
        target = (end[0] + ox, end[1] + oy)
        anchor = self._muzzle_anchor(view, target)
        if anchor is None:
            anchor = (start[0] + ox, start[1] + oy)
        dx, dy = target[0] - anchor[0], target[1] - anchor[1]
        dist = math.hypot(dx, dy)
        if dist < 28.0:
            return
        meta = _clip("write_trace") or {}
        frames = meta.get("frames") or []
        pivot_x = float(frames[0]["pivot"][0]) if frames else 24.0
        end_pivot = meta.get("endPivot") or [488.0, 48.0]
        span = float(end_pivot[0]) - pivot_x
        if span <= 0.0:
            span = 464.0
        sx = max(0.01, dist / span)
        angle = math.atan2(dy, dx)
        _draw_frame(surf, "write_trace", idx, anchor, sx, sy, angle)

    def _draw_card_pulse(self, surf, idx, view, sx, sy):
        if not view or view.get("hurt") or view.get("dead"):
            return
        height = float(view.get("height", 0.0))
        foot = view.get("foot")
        if not foot or height <= 0.0:
            return
        # 根据当前帧追踪枪口，避免后坐力和斜向镜像时偏移。
        pose = view.get("pose", "shoot")
        anchor = self._socket(pose, view.get("index", 2),
                              view.get("flip", view.get("facing") == "right"),
                              height, foot)
        if anchor is None:
            return
        _draw_frame(surf, "card_pulse", idx, anchor, sx, sy, 0.0)

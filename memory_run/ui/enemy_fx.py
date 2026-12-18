# -*- coding: utf-8 -*-
"""运行时层敌人技能特效（D #205）。

素材与帧表位于 ``assets/enemies/v06/fx``。这里只消费 D 提供的
``fx.json`` 和现有战斗状态/事件，不改战斗规则。预警线、范围、锁数等
随战斗变化的提示仍由 render_world / 原有 UI 绘制。
"""
import json
import math
import pathlib

import pygame

from memory_run import events
from memory_run.battle.constants import ws
from memory_run.content.level_schema import KEEP_ENEMIES


_FX_DIR = (pathlib.Path(__file__).resolve().parents[2]
           / "assets" / "enemies" / "v06" / "fx")
_META = None
_IMAGES = {}
_RAW_FRAMES = {}
_SCALED_FRAMES = {}

_D_SCOPE = set(KEEP_ENEMIES) | {"SENTINEL"}
_GC_SOURCES = frozenset(("full_gc", "gc", "bind", "alias"))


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
    clip = _clips().get(clip_id)
    return clip if isinstance(clip, dict) else None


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
    if key in _RAW_FRAMES:
        return _RAW_FRAMES[key]
    got = None
    clip = _clip(clip_id)
    if clip is not None:
        frames = clip.get("frames") or []
        if 0 <= index < len(frames):
            try:
                x, y, w, h = [int(v) for v in frames[index]["rect"]]
                pivot = [float(v) for v in frames[index]["pivot"]]
                img = _image(clip.get("file", ""))
                if img is not None and w > 0 and h > 0:
                    got = (img.subsurface((x, y, w, h)).copy(), pivot)
            except Exception:
                got = None
    _RAW_FRAMES[key] = got
    return got


def _scaled_frame(clip_id, index, sx, sy):
    key = (clip_id, int(index), round(float(sx), 4), round(float(sy), 4))
    if key in _SCALED_FRAMES:
        return _SCALED_FRAMES[key]
    raw = _raw_frame(clip_id, index)
    if raw is None:
        _SCALED_FRAMES[key] = None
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
    _SCALED_FRAMES[key] = got
    return got


def _draw_clip(surf, clip_id, age_ms, anchor, width=None, sx=None, sy=None,
               angle=0.0):
    """按 ``age_ms`` 取帧；width 为 2K 下的成品宽度，覆盖 sx/sy。"""
    clip = _clip(clip_id)
    if clip is None:
        return False
    frames = clip.get("frames") or []
    if not frames:
        return False
    try:
        duration = float(clip.get("durationMs", 0.0) or 0.0)
    except (TypeError, ValueError):
        duration = 0.0
    if duration <= 0.0:
        return False
    if clip.get("loop"):
        age_ms = max(0.0, float(age_ms)) % duration
    elif age_ms < 0.0 or age_ms >= duration:
        return False
    idx = int(age_ms * len(frames) / duration)
    idx = max(0, min(len(frames) - 1, idx))

    raw = _raw_frame(clip_id, idx)
    if raw is None:
        return False
    frame, _pivot = raw
    fw, fh = frame.get_size()
    if fw <= 0 or fh <= 0:
        return False
    if width is not None:
        scale = float(width) / float(fw)
        sx = sy = scale
    else:
        if sx is None:
            try:
                target = float(clip.get("width2k") or 0.0)
            except (TypeError, ValueError):
                target = 0.0
            if target <= 0.0:
                return False
            sx = target / float(fw)
        if sy is None:
            sy = sx
    if sx <= 0.0 or sy <= 0.0:
        return False

    got = _scaled_frame(clip_id, idx, sx, sy)
    if got is None:
        return False
    img, pivot = got
    if abs(angle) > 1e-7:
        img = pygame.transform.rotate(img, -math.degrees(angle))
        cx = got[0].get_width() / 2.0
        cy = got[0].get_height() / 2.0
        dx, dy = pivot[0] - cx, pivot[1] - cy
        c, s = math.cos(angle), math.sin(angle)
        pivot = (img.get_width() / 2.0 + dx * c - dy * s,
                 img.get_height() / 2.0 + dx * s + dy * c)
    surf.blit(img, (int(round(anchor[0] - pivot[0])),
                    int(round(anchor[1] - pivot[1]))))
    return True


class EnemyFx:
    """事件 + 状态驱动的敌人技能特效；只读战斗状态。"""

    def __init__(self, bus, fx, battle=None):
        self.fx = fx
        self.battle = battle
        self.effects = []
        self.available = False
        self._starts = {}
        self._gate_locks = {}
        self._loh_mode = {}
        if not _clips_ready():
            return
        self.available = True
        fx.enemy_fx = self
        for name, handler in (
                (events.BATTLE_ENEMY_SHOT, self._on_enemy_shot),
                (events.BATTLE_NODE_KILLED, self._on_node_killed),
                (events.BATTLE_CYCLER_LINK, self._on_cycler_link),
                (events.BATTLE_WARD, self._on_ward),
                (events.BATTLE_MINION_SPAWN, self._on_spawn),
                (events.BATTLE_REINFORCEMENT, self._on_spawn),
                (events.BATTLE_NOTICE, self._on_notice)):
            bus.subscribe(name, handler)

    def bind(self, battle):
        self.battle = battle

    # ------------------------------------------------------------ 工具
    def _now(self, battle=None):
        b = battle if battle is not None else self.battle
        if b is not None:
            try:
                return float(b.time)
            except (AttributeError, TypeError, ValueError):
                pass
        return float(getattr(self.fx, "time", 0.0))

    def _queue(self, clip_id, start=None, **data):
        if not self.available or _clip(clip_id) is None:
            return
        item = {
            "clip": clip_id,
            "start": self._now() if start is None else float(start),
        }
        item.update(data)
        self.effects.append(item)

    def _duration(self, clip_id):
        clip = _clip(clip_id)
        if clip is None:
            return 0.0
        try:
            return max(0.0, float(clip.get("durationMs", 0.0) or 0.0))
        except (TypeError, ValueError):
            return 0.0

    def _prune(self, now):
        self.effects = [
            e for e in self.effects
            if now < e["start"] + self._duration(e["clip"]) / 1000.0
        ]

    def _state_start(self, key, active, now):
        if not active:
            self._starts.pop(key, None)
            return None
        if key not in self._starts:
            self._starts[key] = now
        return self._starts[key]

    def _clear_node_state(self, n):
        uid = getattr(n, "uid", id(n)) if n is not None else None
        for prefix in ("dash", "charge", "stun"):
            self._starts.pop((prefix, uid), None)
        self._gate_locks.pop(uid, None)
        self._loh_mode.pop(uid, None)

    def _in_scope(self, n):
        return n is not None and getattr(n, "kind", None) in _D_SCOPE

    def _aim_angle(self, n, battle, fallback=0.0):
        p = getattr(battle, "player_node", None)
        if p is None:
            return fallback
        return math.atan2(p.y - n.y, p.x - n.x)

    def handles_kill(self, n, source=None):
        """BattleFx 用：D 的死亡特效是否接管这个击杀。"""
        if not self.available or not self._in_scope(n):
            return False
        if getattr(n, "data", {}).get("boss"):
            return False
        if source in _GC_SOURCES:
            return False
        if source == "suicide":
            return n.kind == "SHORT"
        return True

    # ------------------------------------------------------------ 事件
    def _on_enemy_shot(self, p):
        if not self.available:
            return
        n = p.get("node")
        if not self._in_scope(n):
            return
        now = self._now()
        if n.kind == "MARKSMAN":
            ax = float(n.data.get("aim_x", n.x))
            ay = float(n.data.get("aim_y", n.y))
            dx, dy = ax - n.x, ay - n.y
            dist = math.hypot(dx, dy)
            if dist <= 0.001:
                return
            self._queue("marksman_beam", now, p0=(n.x, n.y),
                        p1=(ax, ay), dist=dist,
                        angle=math.atan2(dy, dx))
            if dist <= ws(900):
                self._queue("marksman_end", now, anchor=(ax, ay))
            return
        if n.kind == "LOH":
            uid = getattr(n, "uid", id(n))
            mode = n.data.get("loh_mode") or self._loh_mode.get(uid)
            if mode == "heavy":
                self._queue("loh_heavy", now, anchor=(n.x, n.y),
                            angle=self._aim_angle(n, self.battle, 0.0))
            elif mode == "burst":
                self._queue("loh_burst", now, anchor=(n.x, n.y),
                            angle=now * 0.15)
            return
        # 一次齐射只有一个事件；这里每个事件闪一次。
        self._queue("enemy_shot", now, anchor=(n.x, n.y))

    def _on_node_killed(self, p):
        if not self.available:
            return
        n = p.get("node")
        source = p.get("source")
        self._clear_node_state(n)
        if not self.handles_kill(n, source):
            return
        now = self._now()
        pos = (n.x, n.y)
        if n.kind == "SHORT" and source == "suicide":
            self._queue("short_blast", now, anchor=pos)
            return
        if n.kind == "SPLITTER" and int(n.data.get("split_gen", 0) or 0) < 2:
            self._queue("splitter_break", now, anchor=pos)
            return
        width = max(112.0, 1.6 * float(n.r) * 2.0)
        self._queue("enemy_break", now, anchor=pos, width=width)

    def _on_cycler_link(self, p):
        if not self.available:
            return
        now = self._now()
        for node in (p.get("node"), p.get("other")):
            if node is None:
                continue
            self._queue("cycler_link", now, node=node, anchor=(node.x, node.y))

    def _on_ward(self, p):
        if not self.available:
            return
        target = p.get("target")
        if target is None:
            return
        width = max(128.0, float(target.r) * 2.0)
        self._queue("ward_shield", self._now(), node=target,
                    anchor=(target.x, target.y), width=width)

    def _on_spawn(self, p):
        if not self.available:
            return
        x, y = p.get("x"), p.get("y")
        if x is None or y is None:
            return
        self._queue("spawn_in", self._now(), anchor=(float(x), float(y)))

    def _on_notice(self, p):
        """PINNED 被拒时只在能确认目标的情况下闪铆钉；否则按 D 说明略过。"""
        if not self.available:
            return
        msg = str(p.get("msg", ""))
        if "PINNED" not in msg:
            return
        b = self.battle
        if b is None:
            return
        target = None
        edge = getattr(b, "hover_edge", None)
        if edge is not None:
            for node in (getattr(edge, "dst", None),
                         getattr(edge, "src", None)):
                if node is not None and node.kind == "LOH":
                    target = node
                    break
        if target is None:
            node = getattr(b, "hover_node", None)
            if node is not None and node.kind == "LOH":
                target = node
        if target is None:
            return
        self._queue("loh_pin", self._now(), node=target,
                    anchor=(target.x, target.y))

    # ------------------------------------------------------------ 节点层状态
    def draw_under_node(self, surf, b, n, x, y):
        if not self.available:
            return
        now = self._now(b)
        uid = getattr(n, "uid", id(n))
        if n.kind == "RUNNER":
            active = float(n.data.get("dash_t", 0.0) or 0.0) > 0.0
            started = self._state_start(("dash", uid), active, now)
            if active and started is not None:
                vx = float(n.data.get("dash_vx", 0.0) or 0.0)
                vy = float(n.data.get("dash_vy", 0.0) or 0.0)
                angle = (math.atan2(vy, vx) if abs(vx) + abs(vy) > 1e-6
                         else self._aim_angle(n, b, 0.0))
                _draw_clip(surf, "runner_dash", (now - started) * 1000.0,
                           (x, y), angle=angle)
        elif n.kind == "BRUTE":
            active = float(n.data.get("charge_t", 0.0) or 0.0) > 0.0
            started = self._state_start(("charge", uid), active, now)
            if active and started is not None:
                vx = float(n.data.get("charge_vx", 0.0) or 0.0)
                vy = float(n.data.get("charge_vy", 0.0) or 0.0)
                angle = (math.atan2(vy, vx) if abs(vx) + abs(vy) > 1e-6
                         else self._aim_angle(n, b, 0.0))
                c, s = math.cos(angle), math.sin(angle)
                off = 0.31 * float(n.r)
                anchor = (x + c * off, y + s * off)
                _draw_clip(surf, "brute_charge", (now - started) * 1000.0,
                           anchor, angle=angle)
        elif n.kind == "GATE":
            locks = 2
            if hasattr(b, "gate_lock_count"):
                try:
                    locks = int(b.gate_lock_count(n))
                except Exception:
                    locks = 2
            locks = max(0, min(2, locks))
            if uid in self._gate_locks:
                old = self._gate_locks[uid]
                if locks < old:
                    r = float(n.r)
                    if old >= 2 and locks < 2:
                        self._queue("gate_unlock", now,
                                    anchor=(n.x + 0.32 * r,
                                            n.y + 0.26 * r))
                    if old >= 1 and locks < 1:
                        self._queue("gate_unlock", now,
                                    anchor=(n.x - 0.32 * r,
                                            n.y + 0.26 * r))
            self._gate_locks[uid] = locks

    def draw_over_node(self, surf, b, n, x, y):
        if not self.available:
            return
        now = self._now(b)
        uid = getattr(n, "uid", id(n))
        if n.kind == "BRUTE":
            active = float(n.data.get("charge_stun", 0.0) or 0.0) > 0.0
            started = self._state_start(("stun", uid), active, now)
            if active and started is not None:
                _draw_clip(surf, "brute_stun", (now - started) * 1000.0,
                           (x, y - 1.05 * float(n.r)))
        elif n.kind == "LOH":
            mode = n.data.get("loh_mode")
            if mode:
                self._loh_mode[uid] = mode

    # ------------------------------------------------------------ 全局瞬时特效
    def draw_world(self, surf, b, ox, oy):
        if not self.available:
            return
        now = self._now(b)
        self._prune(now)
        for e in self.effects:
            clip_id = e.get("clip")
            age = (now - e["start"]) * 1000.0
            if "p0" in e:
                p0, p1 = e["p0"], e["p1"]
                _draw_clip(surf, clip_id, age,
                           (p0[0] + ox, p0[1] + oy),
                           sx=e["dist"] / 352.0, sy=0.5,
                           angle=e.get("angle", 0.0))
                continue
            anchor = e.get("anchor", (0.0, 0.0))
            node = e.get("node")
            if node is not None:
                if getattr(node, "alive", True) and node.x is not None:
                    anchor = (node.x, node.y)
                    if clip_id == "loh_pin":
                        r = float(node.r)
                        anchor = (anchor[0] - 1.533 * r,
                                  anchor[1] - 1.253 * r)
            _draw_clip(surf, clip_id, age,
                       (anchor[0] + ox, anchor[1] + oy),
                       width=e.get("width"), angle=e.get("angle", 0.0))

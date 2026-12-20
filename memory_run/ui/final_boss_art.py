# -*- coding: utf-8 -*-
"""梁文峰三阶段图集渲染（D 的 #150/#153/#157 素材）。

素材位于仓库根目录 assets/liang，帧数据来自 frames.json。
这里只负责画面：阶段/动作选择、锚点与特效编号均按素材交付说明。
"""
import json
import math
import pathlib

import pygame

from memory_run.core.final_contract import (
    FINAL_BOSS_KIND, FINAL_CURSOR_KIND, FINAL_MARK_KIND,
    FINAL_MARK_LAYOUT, FINAL_MARK_UNIT_HP, FINAL_MARK_UNITS,
    FINAL_PHASE_MARK, FINAL_PHASE_SWEEP, FINAL_PHASE_COMPACT,
    FINAL_P1_IDLE, FINAL_P1_PROJECTION, FINAL_P1_SUMMON_MARKS,
    FINAL_P1_CLEAR_ECHOES, FINAL_P1_CLEARED,
)

_ART_DIR = (pathlib.Path(__file__).resolve().parents[2]
            / "assets" / "liang")
_META = None
_IMAGES = {}
_SCALED = {}

_REF_HEIGHT = 270.0
_MARK_SIZE = 92
_CURSOR_SIZE = 78
_FRAME_MS = 90
_HOVER_MS = 85
_ACCENT_MS = {33: 17, 34: 37, 35: 37, 36: 21}
_ACCENT_SIZES = {
    33: (96, 96),
    34: (205, 134),
    35: (292, 292),
    36: (48, 48),
}
_ROLE_COLORS = {
    "REFILL": (155, 234, 104),
    "WRITE_PROTECT": (106, 223, 255),
    "SHORT_SPAWN": (207, 137, 255),
    "OVERCLOCK": (255, 182, 88),
}


def _meta():
    global _META
    if _META is None:
        try:
            _META = json.loads(
                (_ART_DIR / "frames.json").read_text(encoding="utf-8"))
        except Exception:
            _META = {}
    return _META


def _image(name):
    if name in _IMAGES:
        return _IMAGES[name]
    path = _ART_DIR / ("%s.png" % name)
    img = None
    if path.is_file():
        try:
            img = pygame.image.load(str(path))
            if pygame.display.get_surface() is not None:
                img = img.convert_alpha()
        except Exception:
            img = None
    _IMAGES[name] = img
    return img


def _fit(img, width, height=None):
    if height is None:
        height = width
    if img is None:
        return None
    w, h = img.get_size()
    if w <= 0 or h <= 0:
        return None
    k = min(float(width) / w, float(height) / h)
    return pygame.transform.smoothscale(
        img, (max(1, int(round(w * k))), max(1, int(round(h * k)))))


def _scaled(name, rect, width, height, flip=False):
    key = (name, tuple(rect), int(width), int(height), bool(flip))
    if key in _SCALED:
        return _SCALED[key]
    img = _image(name)
    if img is None:
        return None
    x, y, w, h = rect
    sw, sh = img.get_size()
    if x < 0 or y < 0 or x + w > sw or y + h > sh:
        return None
    try:
        piece = img.subsurface((x, y, w, h)).copy()
        piece = _fit(piece, width, height)
        if piece is not None and flip:
            piece = pygame.transform.flip(piece, True, False)
    except Exception:
        return None
    _SCALED[key] = piece
    return piece


def _blit(surf, img, x, y, alpha=255, flip=False):
    if img is None:
        return
    if flip:
        img = pygame.transform.flip(img, True, False)
    if alpha < 255:
        img = img.copy()
        img.set_alpha(alpha)
    surf.blit(img, img.get_rect(center=(int(round(x)), int(round(y)))))


def _blit_tl(surf, img, x, y, alpha=255):
    """按左上角贴图（人物帧使用衣摆锚点计算出的目标左上角）。"""
    if img is None:
        return
    if alpha < 255:
        img = img.copy()
        img.set_alpha(alpha)
    surf.blit(img, (int(round(x)), int(round(y))))


def _frame_index(clip, t_ms, loop=None):
    durations = clip["durationMs"]
    total = sum(durations)
    if loop is None:
        loop = bool(clip.get("loop"))
    if total <= 0:
        return 0, 0.0
    if loop:
        t = t_ms % total
    else:
        t = min(max(0.0, t_ms), float(total))
    acc = 0.0
    for i, dur in enumerate(durations):
        if t < acc + dur:
            return i, t - acc
        acc += dur
    return len(durations) - 1, durations[-1]


def _clip_entry(name):
    """按中文键或英文 ID（v25 起）找 clip。"""
    clips = _meta().get("clips") or {}
    if name in clips:
        return name, clips[name]
    for key, clip in clips.items():
        if clip.get("id") == name:
            return key, clip
    return None, None


def _effect_frame(effect_id, frame, width, height=None):
    effects = _meta().get("effects") or []
    if effect_id < 0 or effect_id >= len(effects):
        return None
    e = effects[effect_id]
    sheet = e["file"].split(".")[0]
    cell = int(e.get("cell", 128))
    count = int(e.get("count", 6))
    if frame < 0:
        frame = 0
    frame = int(frame) % max(1, count)
    key = ("fx", sheet, int(e["row"]), frame, int(width),
           int(height if height is not None else width))
    if key in _SCALED:
        return _SCALED[key]
    img = _image(sheet)
    if img is None:
        return None
    row = int(e["row"])
    try:
        piece = img.subsurface((frame * cell, row * cell, cell, cell)).copy()
        piece = _fit(piece, width, height)
    except Exception:
        return None
    _SCALED[key] = piece
    return piece


def draw_effect(surf, effect_id, x, y, t_ms=None, width=None, height=None,
                alpha=255):
    e = (_meta().get("effects") or [])
    if effect_id < 0 or effect_id >= len(e):
        return False
    cell = int(e[effect_id].get("cell", 128))
    if width is None:
        width = cell
    if height is None:
        height = width
    frame = 0 if t_ms is None else int(t_ms / _FRAME_MS)
    img = _effect_frame(effect_id, frame, width, height)
    if img is None:
        return False
    _blit(surf, img, x, y, alpha)
    return True


def _hover(surf, x, y, scale, t_ms, alpha=255, flip=False):
    frame = int(t_ms / _HOVER_MS) % 6
    img = _effect_frame(32, frame, 120 * scale, 120 * scale)
    if img is None:
        return
    _blit(surf, img, x, y + 4 * scale, alpha, flip)


def _accent(surf, effect_id, cx, cy, scale, age_ms, flip=False):
    if effect_id not in _ACCENT_SIZES:
        return
    dur = _ACCENT_MS[effect_id]
    q = int(age_ms // dur)
    if q < 0 or q > 5:
        return
    w, h = _ACCENT_SIZES[effect_id]
    img = _effect_frame(effect_id, q, w * scale, h * scale)
    if img is None:
        return
    a = int(255 * min(1.0, (6 - q) / 3.0))
    _blit(surf, img, cx, cy, a, flip)


def _draw_accents(surf, clip_id, clip, x, y, scale, t_ms, after_body,
                  flip=False):
    cues = clip.get("cues") or []
    if not cues:
        return
    durations = clip["durationMs"]
    total = sum(durations)
    loop = bool(clip.get("loop"))
    if loop:
        t = t_ms % total
    else:
        t = min(max(0.0, t_ms), float(total))
    for seq, effect_id in cues:
        if effect_id not in _ACCENT_SIZES:
            continue
        front = effect_id in (33, 36)
        if front != after_body:
            continue
        cue_start = sum(durations[:seq])
        age = t - cue_start
        if age < 0:
            continue
        if effect_id == 33:
            dx, dy = 137, -148
        elif effect_id == 34:
            dx, dy = -86, -145
        elif effect_id == 35:
            dx, dy = 0, -122
        else:
            dx = 23 if clip_id in ("mark_scan", "扫描") else 16
            dy = -202
        if flip:
            dx = -dx
        _accent(surf, effect_id, x + dx * scale, y + dy * scale,
                scale, age, flip)


def _draw_clip(surf, clip_name, x, y, t_ms, height=_REF_HEIGHT,
               loop=None, alpha=255, flip=False, hover=True,
               draw_accents=True):
    meta = _meta()
    clip_key, clip = _clip_entry(clip_name)
    if not clip:
        return False
    clip_id = clip.get("id") or clip_key or clip_name
    atlas = clip.get("atlas")
    frames = clip.get("frames") or []
    if atlas not in (meta.get("atlases") or {}) or not frames:
        return False
    scale = float(height) / _REF_HEIGHT
    idx, _local = _frame_index(clip, t_ms, loop)
    frame_no = int(frames[min(idx, len(frames) - 1)])
    rect = meta["atlases"][atlas][frame_no]["rect"]
    pivot = meta["atlases"][atlas][frame_no]["pivot"]
    offx = meta["atlases"][atlas][frame_no].get("offsetX", 0)
    # 身体按衣摆锚点对齐；offsetX 与人物一起镜像
    if flip:
        dx = (-offx - (rect[2] - pivot[0])) * scale
    else:
        dx = (offx - pivot[0]) * scale
    dy = -pivot[1] * scale
    body = _scaled(atlas, rect, rect[2] * scale, rect[3] * scale, flip)
    if body is None:
        return False
    if hover:
        _hover(surf, x, y, scale, t_ms, alpha, flip)
    if draw_accents:
        _draw_accents(surf, clip_id, clip, x, y, scale, t_ms, False, flip)
    _blit_tl(surf, body, x + dx, y + dy, alpha)
    if draw_accents:
        _draw_accents(surf, clip_id, clip, x, y, scale, t_ms, True, flip)
    return True


def _draw_static_frame(surf, atlas, frame_no, x, y, height=_REF_HEIGHT,
                       alpha=255, flip=False, hover=True, t_ms=0):
    meta = _meta()
    frames = (meta.get("atlases") or {}).get(atlas)
    if not frames or frame_no < 0 or frame_no >= len(frames):
        return False
    rect = frames[frame_no]["rect"]
    pivot = frames[frame_no]["pivot"]
    offx = frames[frame_no].get("offsetX", 0)
    scale = float(height) / _REF_HEIGHT
    if flip:
        dx = (-offx - (rect[2] - pivot[0])) * scale
    else:
        dx = (offx - pivot[0]) * scale
    dy = -pivot[1] * scale
    body = _scaled(atlas, rect, rect[2] * scale, rect[3] * scale, flip)
    if body is None:
        return False
    if hover:
        _hover(surf, x, y, scale, t_ms, alpha, flip)
    _blit_tl(surf, body, x + dx, y + dy, alpha)
    return True


def _draw_mark_icon(surf, role, x, y, size=_MARK_SIZE, alpha=255,
                    grey=False):
    meta = _meta()
    icons = (meta.get("icons") or {}).get("marks")
    if not icons:
        return False
    order = {
        "REFILL": 0, "WRITE_PROTECT": 1,
        "SHORT_SPAWN": 2, "OVERCLOCK": 3,
    }
    idx = order.get(role)
    if idx is None or idx >= len(icons):
        return False
    x0, y0, w, h = icons[idx]
    img = _scaled("marks", (x0, y0, w, h), size, size)
    if img is None:
        return False
    if grey:
        try:
            img = pygame.transform.grayscale(img)
        except Exception:
            pass
    _blit(surf, img, x, y, alpha)
    return True


def draw_echo(surf, b, n, x, y, size=80):
    """债务回声节点：用 echo.png 的普通 A/B、精英图形替换原节点外形。"""
    if not (n.data.get("final_echo_source")
            or n.data.get("final_echo_elite")):
        return False
    meta = _meta()
    icons = (meta.get("icons") or {}).get("echo")
    if not icons or len(icons) < 4:
        return False
    elite = bool(n.data.get("final_echo_elite"))
    if elite:
        idx = 3
        size = max(size, 86)
    else:
        # P1 普通回声最多两只：第一只 A，第二只 B。
        try:
            normal = [
                m for m in b.graph.nodes
                if m.alive and m.data.get("final_echo_source")
                and not m.data.get("final_echo_elite")
            ]
            pos = next(i for i, m in enumerate(normal) if m is n)
        except (AttributeError, StopIteration):
            pos = 0
        idx = 1 if pos == 0 else 2
    x0, y0, w, h = icons[idx]
    img = _scaled("echo", (x0, y0, w, h), size, size)
    if img is None:
        return False
    _blit(surf, img, x, y, 255)
    return True


def _draw_pips(surf, role, x, y, hp, max_hp, size=_MARK_SIZE):
    units = FINAL_MARK_UNITS.get(role, 1)
    col = _ROLE_COLORS.get(role, (210, 220, 235))
    filled = 0
    if max_hp and max_hp > 0:
        filled = int(math.ceil(max(0.0, min(hp, max_hp))
                               / FINAL_MARK_UNIT_HP))
    filled = max(0, min(units, filled))
    gap = 3
    w = 9
    h = 5
    total = units * w + (units - 1) * gap
    left = x - total / 2.0
    top = y + size * 0.5 + 10
    for i in range(units):
        r = pygame.Rect(int(left + i * (w + gap)), int(top), w, h)
        if i < filled:
            pygame.draw.rect(surf, col, r, border_radius=1)
        else:
            pygame.draw.rect(surf, (46, 58, 76), r, border_radius=1)
            pygame.draw.rect(surf, (100, 122, 150), r, 1, border_radius=1)


def _mark_role(n):
    role = n.data.get("final_role")
    if role in FINAL_MARK_UNITS:
        return role
    slot = n.data.get("final_slot")
    return (FINAL_MARK_LAYOUT.get(slot) or {}).get("role")


def _phase(b, n, key):
    state = getattr(b, "final_state", None)
    if state is not None and getattr(state, "active", False):
        value = getattr(state, key, None)
        if value:
            return value
    default = FINAL_PHASE_MARK if key == "phase" else FINAL_P1_IDLE
    return n.data.get("final_" + key, default)


def _state_elapsed(b, phase, p1_state, t_now):
    """记录阶段状态切换的时刻，让一次性动作从切换点开始播。"""
    memo = getattr(b, "_final_boss_art_memo", None)
    if memo is None:
        memo = {}
        setattr(b, "_final_boss_art_memo", memo)
    key = (phase, p1_state)
    if memo.get("key") != key:
        memo["key"] = key
        memo["started"] = t_now
    return max(0.0, (t_now - memo.get("started", t_now)) * 1000.0)


def _phase_elapsed(b, phase, t_now):
    """记录阶段本身进入的时刻；用于 P3 开场的 compact 单次动作。"""
    memo = getattr(b, "_final_boss_art_phase_memo", None)
    if memo is None:
        memo = {}
        setattr(b, "_final_boss_art_phase_memo", memo)
    if memo.get("phase") != phase:
        memo["phase"] = phase
        memo["started"] = t_now
    return max(0.0, (t_now - memo.get("started", t_now)) * 1000.0)


_P2_ACTION_CLIPS = {
    "contact_combo": "melee_combo",
    "stack_quake": "stack_slam",
    "jmp_dash": "jump_dash",
    "row_scan": "row_scan",
    "address_rush": "address_assault",
    "mark_attach": "mount_mark",
}


def _clip_total_ms(clip):
    try:
        return float(sum(clip.get("durationMs") or ()))
    except (TypeError, ValueError):
        return 0.0


def _clip_for_boss(b, n, t_now):
    phase = _phase(b, n, "phase")
    # 可选的单次动作覆盖，供阶段动作和预览使用
    override = n.data.get("final_art_clip")
    if override:
        clip_key, clip = _clip_entry(override)
        if clip:
            started = n.data.get("final_art_start")
            if started is None:
                t_ms = t_now * 1000.0
            else:
                t_ms = max(0.0, (t_now - float(started)) * 1000.0)
            loop = n.data.get("final_art_loop")
            return clip.get("id") or clip_key or override, t_ms, loop
    if phase == FINAL_PHASE_MARK:
        p1_state = _phase(b, n, "p1_state")
        clips = {
            FINAL_P1_IDLE: "mark_idle",
            FINAL_P1_PROJECTION: "mark_scan",
            FINAL_P1_SUMMON_MARKS: "mark_summon",
            FINAL_P1_CLEAR_ECHOES: "mark_idle",
            FINAL_P1_CLEARED: "mark_fade",
        }
        return (clips.get(p1_state, "mark_idle"),
                _state_elapsed(b, phase, p1_state, t_now), None)
    if phase == FINAL_PHASE_SWEEP:
        if getattr(n, "stun", 0.0) > 0:
            return ("stunned",
                    _state_elapsed(b, phase, "stunned", t_now), None)
        action = n.data.get("final_action")
        if action:
            if action == "address_rush" \
                    and n.data.get("final_stage") == "chase":
                return "chase", t_now * 1000.0, True
            clip_key = _P2_ACTION_CLIPS.get(action, "adjust_glasses")
            return (clip_key,
                    _state_elapsed(b, phase, ("action", action), t_now),
                    None)
        return "adjust_glasses", t_now * 1000.0, None
    if phase == FINAL_PHASE_COMPACT:
        # P3 的 final_action 很短（0.35s）；动作 clip 由 final_skill_t
        # 决定播放起点，完整播完后回到 cast 第 0 格，避免一闪而过。
        skill = n.data.get("final_skill")
        if skill:
            clip_key, clip = _clip_entry(skill)
            if clip:
                started = n.data.get("final_skill_t")
                if started is None:
                    t_ms = _state_elapsed(
                        b, phase, ("skill", skill), t_now)
                else:
                    t_ms = max(0.0, (t_now - float(started)) * 1000.0)
                if t_ms <= _clip_total_ms(clip) + 60.0:
                    return clip.get("id") or clip_key or skill, t_ms, None
        action = n.data.get("final_action")
        if action:
            clip_key, clip = _clip_entry(action)
            if clip:
                return (clip.get("id") or clip_key or action,
                        _state_elapsed(b, phase, ("action", action), t_now),
                        None)
        if n.data.get("final_weak") \
                and n.data.get("final_weak_t", 0.0) > 0:
            return ("weakened",
                    max(0.0, 3.0 - float(n.data["final_weak_t"])) * 1000.0,
                    None)
        # P3 入场先播一次「压缩」，随后回到 cast 第 0 格站桩。
        clip_key, clip = _clip_entry("compact")
        if clip:
            entry_ms = _phase_elapsed(b, phase, t_now)
            if entry_ms <= _clip_total_ms(clip) + 60.0:
                return clip.get("id") or clip_key or "compact", entry_ms, None
    return None, 0.0, None


def p1_hidden(b, n):
    """P1 建场时节点已存在但不该提前出现；可见性以 p1_state 为准。"""
    state = getattr(b, "final_state", None)
    if state is None or not getattr(state, "active", False):
        return False
    if state.phase != FINAL_PHASE_MARK:
        return False
    p1 = state.p1_state
    if n.kind == FINAL_MARK_KIND:
        return p1 in (FINAL_P1_IDLE, FINAL_P1_PROJECTION)
    if (n.kind == FINAL_CURSOR_KIND
            or n.data.get("final_echo_source") is not None):
        return p1 in (FINAL_P1_IDLE, FINAL_P1_PROJECTION,
                      FINAL_P1_SUMMON_MARKS)
    return False


def draw_node(surf, b, n, x, y, hover=False, t_now=0.0):
    """绘制最终 Boss 相关节点；返回 True 表示已接管该节点。"""
    if p1_hidden(b, n):
        return True
    if n.kind == FINAL_BOSS_KIND:
        phase = _phase(b, n, "phase")
        clip, t_ms, loop = _clip_for_boss(b, n, t_now)
        flip = getattr(getattr(b, "player_node", None), "x", x) < x
        # 最终 Boss 节点位置是画面中心；素材 pivot 是衣摆中心，向下
        # 补半个身位，让身体中心对齐节点。
        pivot_y = y + _REF_HEIGHT * 0.5
        if phase == FINAL_PHASE_MARK:
            p1_state = _phase(b, n, "p1_state")
            alpha = {
                FINAL_P1_CLEAR_ECHOES: 145,
                FINAL_P1_CLEARED: 95,
            }.get(p1_state, 235)
        else:
            alpha = 255
        if phase == FINAL_PHASE_COMPACT:
            # 压缩期：四角金框在身体后方
            draw_effect(surf, 25, x, y,
                        t_now * 1000.0 if t_now else None,
                        width=330, height=330, alpha=205)
            if clip:
                # P3 技能动作由 final_skill / final_skill_t 驱动；
                # 没有动作时按交付说明保持 cast 第 0 格。
                _draw_clip(surf, clip, x, pivot_y, t_ms, _REF_HEIGHT,
                           loop=loop, alpha=255, flip=flip)
            else:
                _draw_static_frame(surf, "cast", 0, x, pivot_y, _REF_HEIGHT,
                                   alpha=255, flip=flip, t_ms=t_now * 1000.0)
            return True
        if clip:
            _draw_clip(surf, clip, x, pivot_y, t_ms, _REF_HEIGHT,
                       loop=loop, alpha=alpha, flip=flip)
        return True
    if n.kind == FINAL_MARK_KIND:
        phase = _phase(b, n, "phase")
        role = _mark_role(n)
        if phase == FINAL_PHASE_MARK:
            _draw_mark_icon(surf, role, x, y, _MARK_SIZE, 140, grey=True)
        else:
            state = getattr(b, "final_state", None)
            slot = n.data.get("final_slot")
            mark_state = (getattr(state, "marks", {}).get(slot)
                          if state is not None else None)
            linked = (bool(mark_state.linked) if mark_state is not None
                      else bool(n.data.get("final_linked")))
            _draw_mark_icon(surf, role, x, y, _MARK_SIZE,
                            255 if linked else 105, grey=not linked)
        return True
    if n.kind == FINAL_CURSOR_KIND:
        meta = _meta()
        icons = (meta.get("icons") or {}).get("echo")
        if icons:
            x0, y0, w, h = icons[0]
            img = _scaled("echo", (x0, y0, w, h),
                          _CURSOR_SIZE, _CURSOR_SIZE)
            if img is not None:
                _blit(surf, img, x, y, 255)
        return True
    return False

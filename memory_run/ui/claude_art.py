# -*- coding: utf-8 -*-
"""Claude「未完待续」战斗美术与特效（#243）。

素材位于 ``assets/claude/``：

- ``frames.json`` 提供每个动作的 ``durationsMs``、``rect``、``pivot``、
  ``origin`` 与 ``referenceHeight``；
- ``portrait.png`` 用于选角 / 标题立绘；
- 角色动作与 ``copy`` / ``spark`` / ``pages`` 特效全部按 D 的交付说明取帧。

本模块只负责读取、缩放、镜像、按毫秒取帧和绘制；战斗结算仍由
``memory_run.battle.claude.ClaudeBattle``（A #242 试玩实现）负责。
缺素材时相关函数返回 False / None，由调用方回落到旧表现。
"""
import json
from pathlib import Path

import pygame

from memory_run.const import GOLD, WHITE
from .pilot_rim import draw_rim

ROOT = Path(__file__).resolve().parents[2]
ASSET_DIR = ROOT / "assets" / "claude"
META_PATH = ASSET_DIR / "frames.json"
PORTRAIT_PATH = ASSET_DIR / "portrait.png"

IDLE = "idle"
MOVE_ACTIONS = ("side", "front", "back")
ONCE_ACTIONS = ("write", "shoot", "hurt", "die", "reprise")
EFFECT_ACTIONS = ("copy", "spark", "pages")
MOVE_CYCLE_MS = 520.0
EFFECT_HEIGHT = {"spark": 0.35, "pages_shoot": 0.43,
                 "pages_reprise": 0.72, "copy": 0.28}

_MISSING = object()
_meta = _MISSING
_atlases = {}
_clips = {}
_portrait_src = _MISSING
_portraits = {}


def reset_cache():
    """测试 / 热重载时清空元数据、图集与缩放缓存。"""
    global _meta, _portrait_src
    _meta = _MISSING
    _portrait_src = _MISSING
    _atlases.clear()
    _clips.clear()
    _portraits.clear()


def meta():
    global _meta
    if _meta is _MISSING:
        data = {}
        try:
            with open(META_PATH, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                data = raw
        except Exception:
            data = {}
        _meta = data
    return _meta


def available():
    return bool(meta())


def _load_image(path):
    try:
        img = pygame.image.load(str(path))
    except Exception:
        return None
    if pygame.display.get_surface() is not None:
        try:
            img = img.convert_alpha()
        except Exception:
            pass
    return img


def _atlas(rel_path):
    if rel_path in _atlases:
        return _atlases[rel_path]
    path = ASSET_DIR / rel_path
    img = _load_image(path) if path.is_file() else None
    _atlases[rel_path] = img
    return img


def _spec(action):
    spec = meta().get(action)
    if not isinstance(spec, dict):
        return None
    if not spec.get("file") or not isinstance(spec.get("frames"), list):
        return None
    if not spec["frames"]:
        return None
    try:
        ref = float(spec.get("referenceHeight", 0))
    except (TypeError, ValueError):
        return None
    if ref <= 0:
        return None
    return spec


def _frame_data(spec, index):
    try:
        frame = spec["frames"][index]
        rect = [int(v) for v in frame["rect"]]
        pivot = [float(v) for v in frame["pivot"]]
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    if len(rect) != 4 or len(pivot) != 2:
        return None
    x, y, w, h = rect
    if w <= 0 or h <= 0 or x < 0 or y < 0:
        return None
    return rect, pivot


def action_names():
    return tuple(meta().keys())


def frame_count(action):
    spec = _spec(action)
    return len(spec["frames"]) if spec is not None else 0


def reference_height(action):
    spec = _spec(action)
    return float(spec["referenceHeight"]) if spec is not None else 0.0


def durations_ms(action):
    spec = _spec(action)
    if spec is None:
        return []
    out = []
    for value in spec.get("durationsMs", []):
        try:
            out.append(max(0.0, float(value)))
        except (TypeError, ValueError):
            out.append(0.0)
    return out


def action_ms(action):
    return sum(durations_ms(action))


def action_seconds(action):
    return action_ms(action) / 1000.0


def is_loop(action):
    spec = _spec(action)
    return bool(spec.get("loop")) if spec is not None else False


def frame_data(action, index):
    spec = _spec(action)
    if spec is None:
        return None
    return _frame_data(spec, index)


def frame_index(action, t, loop=None):
    """按 ``durationsMs`` 取帧。``t`` 为秒，支持任意正负时间。"""
    spec = _spec(action)
    if spec is None:
        return 0
    durs = durations_ms(action)
    total = sum(durs)
    if total <= 0:
        return 0
    if loop is None:
        loop = bool(spec.get("loop"))
    ms = max(0.0, float(t) * 1000.0)
    if loop:
        ms %= total
    for i, dur in enumerate(durs):
        if dur > 0 and ms < dur:
            return i
        ms -= dur
    # 单次动作播完后停在最后一张有时长的帧（倒地等）。
    for i in range(len(durs) - 1, -1, -1):
        if durs[i] > 0:
            return i
    return 0


def frame_for(action, t, target_height, flip=False, loop=None):
    if _spec(action) is None:
        return None
    idx = frame_index(action, t, loop=loop)
    return _clip(action, idx, target_height, flip=flip)


def _clip(action, index, target_height, flip=False):
    spec = _spec(action)
    if spec is None:
        return None
    height = max(1, int(round(float(target_height))))
    key = (action, int(index), height, bool(flip))
    hit = _clips.get(key)
    if hit is not None:
        return hit
    data = _frame_data(spec, int(index) % len(spec["frames"]))
    if data is None:
        return None
    rect, pivot = data
    atlas = _atlas(spec["file"])
    if atlas is None:
        return None
    aw, ah = atlas.get_size()
    x, y, w, h = rect
    if x + w > aw or y + h > ah:
        return None
    src = atlas.subsurface(pygame.Rect(x, y, w, h))
    scale = height / float(spec["referenceHeight"])
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    try:
        surf = pygame.transform.smoothscale(src, (nw, nh))
    except Exception:
        surf = pygame.transform.scale(src, (nw, nh))
    px, py = pivot[0] * scale, pivot[1] * scale
    if flip:
        surf = pygame.transform.flip(surf, True, False)
        px = nw - px
    got = (surf, (px, py))
    _clips[key] = got
    return got


def frame_surface(action, index, target_height, flip=False):
    return _clip(action, index, target_height, flip=flip)


def _blit(screen, surf, pos, alpha=255):
    if alpha is None or int(alpha) >= 255:
        screen.blit(surf, pos)
    else:
        tmp = surf.copy()
        tmp.set_alpha(max(0, min(255, int(alpha))))
        screen.blit(tmp, pos)


def draw_frame(screen, action, index, anchor, target_height, flip=False,
               alpha=255, rim=False):
    got = frame_surface(action, index, target_height, flip=flip)
    if got is None:
        return None
    surf, pivot = got
    pos = (int(round(anchor[0] - pivot[0])),
           int(round(anchor[1] - pivot[1])))
    if rim and alpha >= 255:
        draw_rim(screen, surf, pos)
    _blit(screen, surf, pos, alpha)
    return pygame.Rect(pos, surf.get_size())


def draw_action(screen, action, anchor, t, target_height, flip=False,
                loop=None, alpha=255, rim=False):
    if _spec(action) is None:
        return None
    idx = frame_index(action, t, loop=loop)
    return draw_frame(screen, action, idx, anchor, target_height,
                      flip=flip, alpha=alpha, rim=rim)


# ---------------------------------------------------------------- 战斗表现

def _battle_time(b, fallback):
    try:
        return float(getattr(b, "time", fallback))
    except (TypeError, ValueError):
        return float(fallback)


def _update_gait(b, moving):
    """按位移推进/重置 520ms 共用的跑动时钟（与 D 的试玩版一致）。"""
    node = getattr(b, "player_node", None)
    if node is None:
        return 0.0
    now_pos = (float(node.x), float(node.y))
    prev = getattr(b, "claude_last_pos", None)
    gait = float(getattr(b, "claude_gait", 0.0) or 0.0)
    if not moving or prev is None:
        gait = 0.0
    else:
        travel = ((now_pos[0] - prev[0]) ** 2
                  + (now_pos[1] - prev[1]) ** 2) ** 0.5
        speed = max(1.0, float(getattr(b, "speed", 1.0) or 1.0))
        gait = (gait + min(0.05, travel / speed)) % (MOVE_CYCLE_MS / 1000.0)
    b.claude_gait = gait
    b.claude_last_pos = now_pos if moving else None
    return gait


def _update_idle_flip(b):
    node = getattr(b, "player_node", None)
    mouse = getattr(b, "mouse", None)
    if node is None or not mouse:
        return bool(getattr(b, "claude_idle_flip", False))
    dx = float(mouse[0]) - float(node.x)
    if abs(dx) > 0.001:
        b.claude_idle_flip = dx > 0
    return bool(getattr(b, "claude_idle_flip", False))


def _action_is_active(b, action):
    if _spec(action) is None:
        return False
    start = getattr(b, "anim_start", None)
    if start is None:
        return False
    age = _battle_time(b, 0.0) - float(start)
    return 0.0 <= age < action_seconds(action)


def draw_actor(screen, b, x, y, scale, t=0.0, facing="down", moving=False,
               alpha=255, pose=None, pose_t=0.0, rim=False):
    """绘制 Claude 战斗本体；返回可用于点击的副本卡屏幕矩形（或 None）。

    ``pose`` / ``pose_t`` 沿用现有渲染层的倒地与受击约定；其余动作由
    A 写入的 ``anim_start / anim_kind / anim_flip`` 驱动。
    """
    if not available():
        return None
    h = max(12, int(round(168 * float(scale))))
    foot = (x, y + int(round(26 * float(scale))))
    now = _battle_time(b, t)
    gait = _update_gait(b, moving)
    idle_flip = _update_idle_flip(b)
    action = getattr(b, "anim_kind", IDLE) or IDLE
    start = float(getattr(b, "anim_start", -9999.0) or -9999.0)
    age = now - start
    hurt_total = action_seconds("hurt") or 0.30

    hurt_pose = (pose == "hurt" and 0.0 <= float(pose_t) < hurt_total)
    die_pose = pose == "die"
    # 受击 / 倒地打断动作特效；新动作会改 anim_start，从而自然恢复。
    if die_pose or hurt_pose:
        b.claude_fx_cancel = start

    flip = False
    if die_pose:
        k, at = "die", max(0.0, float(pose_t))
    elif hurt_pose:
        k, at = "hurt", max(0.0, float(pose_t))
    elif _action_is_active(b, action):
        k, at = action, max(0.0, age)
        flip = bool(getattr(b, "anim_flip", False))
    elif moving:
        if facing == "up":
            k = "back"
        elif facing == "down":
            k = "front"
        else:
            k = "side"
        flip = "right" in str(facing)
        at = gait
    else:
        k, at = IDLE, now
        flip = idle_flip

    draw_action(screen, k, foot, at, h, flip=flip, alpha=alpha, rim=rim)

    # 金笔尖 / 攻击线 / spark：只跟随当前 write 帧的 origin。
    cancelled = getattr(b, "claude_fx_cancel", -9999.0) == start
    if k == "write" and not cancelled:
        spec = _spec("write")
        idx = frame_index("write", at)
        data = _frame_data(spec, idx) if spec is not None else None
        if data is not None:
            _rect, pivot = data
            frame = spec["frames"][idx]
            origin = frame.get("origin", pivot)
            z = h / float(spec["referenceHeight"])
            sign = -1.0 if flip else 1.0
            nib = (foot[0] + sign * (origin[0] - pivot[0]) * z,
                   foot[1] + (origin[1] - pivot[1]) * z)
            if 0.045 <= at < 0.235:
                if at < 0.160:
                    aim = getattr(getattr(b, "fx", None), "pen_aim", None)
                    if not aim:
                        aim = getattr(b, "mouse", None)
                    if aim:
                        pygame.draw.line(screen, GOLD, nib, aim, 3)
                        pygame.draw.aaline(screen, WHITE, nib, aim)
                if at >= 0.045:
                    draw_action(screen, "spark", nib, at - 0.045,
                                max(1, int(round(h * EFFECT_HEIGHT["spark"]))),
                                flip=flip)

    # shoot / reprise 的 pages：按 v2 说明固定使用动作第 3 帧的 origin/pivot。
    act = action
    if act in ("shoot", "reprise") and start > -9998.0:
        spec = _spec(act)
        if spec is not None:
            data = _frame_data(spec, 2)
            if data is not None:
                _rect, pivot = data
                frame = spec["frames"][2]
                origin = frame.get("origin", pivot)
                start_ms = sum(durations_ms(act)[:2])
                elapsed_ms = age * 1000.0 - start_ms
                if not cancelled and 0 <= elapsed_ms < action_ms("pages"):
                    z = h / float(spec["referenceHeight"])
                    d = 1.0 if bool(getattr(b, "anim_flip", False)) else -1.0
                    center = (
                        foot[0] + d * ((pivot[0] - origin[0]) * z + 0.14 * h),
                        foot[1] + (origin[1] - pivot[1]) * z - 0.07 * h,
                    )
                    ratio = (EFFECT_HEIGHT["pages_reprise"]
                             if act == "reprise"
                             else EFFECT_HEIGHT["pages_shoot"])
                    draw_action(screen, "pages", center, elapsed_ms / 1000.0,
                                max(1, int(round(h * ratio))),
                                flip=bool(getattr(b, "anim_flip", False)),
                                loop=False)

    # 副本卡：状态由 A 的 echo / reading / copy_start 决定。
    copy_rect = None
    if getattr(b, "echo", None) is not None and not die_pose:
        copy_start = getattr(b, "copy_start", None)
        elapsed = (now - float(copy_start)
                   if copy_start is not None else 99.0)
        selected = bool(getattr(b, "reading", False))
        idx = copy_frame(elapsed, selected)
        copy_h = max(1, int(round(h * EFFECT_HEIGHT["copy"])))
        copy_anchor = (foot[0] - 0.47 * h, foot[1] - 0.78 * h)
        copy_rect = draw_frame(screen, "copy", idx, copy_anchor, copy_h,
                               flip=False)
    return copy_rect


def copy_frame(elapsed, selected=False):
    """副本卡：前两帧各 60ms 翻开，之后 2=就绪 / 3=选中 常驻。"""
    try:
        elapsed = max(0.0, float(elapsed))
    except (TypeError, ValueError):
        elapsed = 0.0
    if elapsed < 0.06:
        return 0
    if elapsed < 0.12:
        return 1
    return 3 if selected else 2


# ---------------------------------------------------------------- 立绘

def _portrait_source():
    global _portrait_src
    if _portrait_src is _MISSING:
        _portrait_src = (_load_image(PORTRAIT_PATH)
                         if PORTRAIT_PATH.is_file() else None)
    return _portrait_src


def portrait_size(height):
    img = _portrait_source()
    if img is None:
        return None
    h = max(1, int(round(float(height))))
    return (max(1, int(round(h * img.get_width() / float(img.get_height())))),
            h)


def portrait_surface(height):
    img = _portrait_source()
    if img is None:
        return None
    h = max(1, int(round(float(height))))
    hit = _portraits.get(h)
    if hit is not None:
        return hit
    w = max(1, int(round(h * img.get_width() / float(img.get_height()))))
    try:
        surf = pygame.transform.smoothscale(img, (w, h))
    except Exception:
        surf = pygame.transform.scale(img, (w, h))
    _portraits[h] = surf
    return surf


def draw_portrait(screen, cx, bottom_y, height, alpha=255):
    surf = portrait_surface(height)
    if surf is None:
        return False
    pos = surf.get_rect(midbottom=(int(round(cx)),
                                   int(round(bottom_y)))).topleft
    _blit(screen, surf, pos, alpha)
    return True


# ---------------------------------------------------------------- UI 读取

def combo_word(b):
    """返回只读的 Claude 连招快照；为空表示 A 侧还没有提供或当前不适用。"""
    if getattr(b, "run", None) is None or \
            getattr(b.run, "girl_id", None) != "claude":
        return None
    word = str(getattr(b, "word", "") or "")
    if not word:
        return None
    pos = int(getattr(b, "pos", 0) or 0)
    return {
        "word": word,
        "pos": max(0, min(len(word), pos)),
        "gold": word.rindex("C") if "C" in word else -1,
        "recorded": getattr(b, "recorded", None),
        "echo": getattr(b, "echo", None),
        "reading": bool(getattr(b, "reading", False)),
        "active": bool(getattr(b, "active", False)),
        "completed": int(getattr(b, "completed", 0) or 0),
        "played": int(getattr(b, "played", 0) or 0),
    }

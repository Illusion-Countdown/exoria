# -*- coding: utf-8 -*-
"""DeepSeek 静态美术（#182）：立绘、动作图集与小蓝鲸三态。

素材位于仓库根 ``assets/deepseek/``，帧元数据见 ``frames.json``：

- ``rect = [left, top, width, height]``：按帧裁剪，侧跑各帧宽度并不相同；
- ``pivot = [x, y]``：帧内锚点，绘制时对齐角色脚底；
- 缩放比例 = 目标高度 / ``referenceHeight``；
- 向右镜像时同步翻转锚点 x（``width - pivot.x``）；
- ``idle/front/back/side`` 循环，``shoot/hurt/die`` 只播一遍并停在末帧。

这里只做静态美术的读取、缩放、镜像、循环/单次播放和鲸鱼三态绘制，
不修改战斗规则、不结算追击伤害。缺素材时各绘制函数返回 False / None，
由调用方回落到旧表现。
"""
import json

import pygame

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSET_DIR = ROOT / "assets" / "deepseek"
META_PATH = ASSET_DIR / "frames.json"
PORTRAIT_PATH = ASSET_DIR / "portrait.png"

# 动作 → 播放方式。shoot 由调用方在动作结束后切回待机/移动；
# hurt / die 停在哪一帧由这里保证。
LOOP_POSES = ("idle", "front", "back", "side")
ONCE_POSES = ("shoot", "hurt", "die")
POSES = LOOP_POSES + ONCE_POSES
POSE_FPS = {"front": 10.0, "side": 10.0, "back": 10.0, "idle": 3.0,
            "shoot": 14.0, "hurt": 8.0, "die": 8.0}
DEFAULT_FPS = 10.0
SHOOT_SECONDS_DEFAULT = 0.28

# 小蓝鲸：frames.json 中 whale 的左→右三帧。
WHALE_THINK = "think"
WHALE_READY = "ready"
WHALE_CHASE = "chase"
WHALE_STATES = (WHALE_THINK, WHALE_READY, WHALE_CHASE)
WHALE_FRAME = {WHALE_THINK: 0, WHALE_READY: 1, WHALE_CHASE: 2}
# #191 接上 deepseek_last_strike（战斗时间戳）后，短时间内显示追击帧。
WHALE_CHASE_SECONDS = 0.45

_MISSING = object()
_meta = _MISSING
_atlases = {}
_clips = {}
_portrait_src = _MISSING
_portraits = {}


def reset_cache():
    """测试/热重载用：清空元数据与所有缩放帧缓存。"""
    global _meta, _portrait_src
    _meta = _MISSING
    _portrait_src = _MISSING
    _atlases.clear()
    _clips.clear()
    _portraits.clear()


def meta():
    """读取 frames.json；缺失或损坏时返回空字典。"""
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
    """新动作素材是否至少有一份可用元数据。"""
    return bool(meta())


def _load_image(path):
    try:
        img = pygame.image.load(str(path))
    except Exception:
        return None
    # 无显示设备（纯 Surface 单测）时跳过 convert_alpha。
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


def _spec(pose):
    spec = meta().get(pose)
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
    if len(rect) != 4:
        return None
    if len(pivot) != 2:
        return None
    x, y, w, h = rect
    if w <= 0 or h <= 0 or x < 0 or y < 0:
        return None
    return rect, pivot


def frame_count(pose):
    spec = _spec(pose)
    return len(spec["frames"]) if spec is not None else 0


def reference_height(pose):
    spec = _spec(pose)
    return float(spec["referenceHeight"]) if spec is not None else 0.0


def frame_pivot(pose, index):
    """返回 (源帧 pivot, 参考高度)；供特效 sockets 做同一套缩放。"""
    spec = _spec(pose)
    if spec is None:
        return None
    data = _frame_data(spec, index)
    if data is None:
        return None
    return data[1], float(spec["referenceHeight"])


def is_once(pose):
    return pose in ONCE_POSES


def _durations(pose):
    spec = _spec(pose)
    if spec:
        times = spec.get("durationsMs")
        if isinstance(times, list) and len(times) == len(spec["frames"]) and all(
                isinstance(v, (int, float)) and v > 0 for v in times):
            return times
    return None


def pose_seconds(pose):
    """一个完整动作的时长（秒）。shoot 用于决定出牌动作何时恢复。"""
    times = _durations(pose)
    if times:
        return sum(times) / 1000.0
    n = frame_count(pose)
    fps = float(POSE_FPS.get(pose, DEFAULT_FPS)) or DEFAULT_FPS
    if pose == "shoot" and n <= 0:
        return SHOOT_SECONDS_DEFAULT
    return max(0.0, n / fps)


def frame_index(pose, t, fps=None, once=None):
    """按时间取帧序号；once=True 时从第 0 帧线性播放并停在末帧。"""
    n = frame_count(pose)
    if n <= 0:
        return 0
    times = _durations(pose) if fps is None else None
    if times:
        elapsed = max(0.0, float(t)) * 1000
        if not (is_once(pose) if once is None else once):
            elapsed %= sum(times)
        for i, duration in enumerate(times):
            if elapsed < duration:
                return i
            elapsed -= duration
        return n - 1
    fps = float(POSE_FPS.get(pose, DEFAULT_FPS) if fps is None else fps)
    if fps <= 0:
        fps = DEFAULT_FPS
    idx = int(max(0.0, float(t)) * fps)
    if once is None:
        once = is_once(pose)
    if once:
        return min(n - 1, idx)
    return idx % n


def _clip(pose, index, target_height, flip=False):
    """返回 (缩放/镜像后的帧表面, (pivot_x, pivot_y))；素材不可用返回 None。"""
    spec = _spec(pose)
    if spec is None:
        return None
    height = max(1, int(round(float(target_height))))
    key = (pose, int(index), height, bool(flip))
    if key in _clips:
        return _clips[key]
    n = len(spec["frames"])
    index = int(index) % n
    data = _frame_data(spec, index)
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


def frame_surface(pose, index, target_height, flip=False):
    """缩放后的单帧与 pivot。供渲染层/测试直接取帧。"""
    return _clip(pose, index, target_height, flip=flip)


def frame_for(pose, t, target_height, flip=False, fps=None, once=None):
    """按时间选帧，返回 (frame, pivot)；素材不可用返回 None。"""
    if _spec(pose) is None:
        return None
    idx = frame_index(pose, t, fps=fps, once=once)
    return _clip(pose, idx, target_height, flip=flip)


def _blit(screen, surf, pos, alpha=255):
    if alpha is None or int(alpha) >= 255:
        screen.blit(surf, pos)
    else:
        tmp = surf.copy()
        tmp.set_alpha(max(0, min(255, int(alpha))))
        screen.blit(tmp, pos)


def draw_action(screen, anchor, pose, t=0.0, target_height=140,
                flip=False, once=None, fps=None, alpha=255):
    """按 pivot 对齐绘制动作帧；anchor 为脚底锚点坐标。成功返回 True。"""
    got = frame_for(pose, t, target_height, flip=flip, fps=fps, once=once)
    if got is None:
        return False
    surf, pivot = got
    pos = (int(round(anchor[0] - pivot[0])),
           int(round(anchor[1] - pivot[1])))
    _blit(screen, surf, pos, alpha)
    return True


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
    w = max(1, int(round(h * img.get_width() / float(img.get_height()))))
    return w, h


def portrait_surface(height):
    img = _portrait_source()
    if img is None:
        return None
    h = max(1, int(round(float(height))))
    if h in _portraits:
        return _portraits[h]
    w = max(1, int(round(h * img.get_width() / float(img.get_height()))))
    try:
        surf = pygame.transform.smoothscale(img, (w, h))
    except Exception:
        surf = pygame.transform.scale(img, (w, h))
    _portraits[h] = surf
    return surf


def draw_portrait(screen, cx, bottom_y, height, alpha=255):
    """绘制选角立绘：底部居中对齐 (cx, bottom_y)。缺图返回 False。"""
    surf = portrait_surface(height)
    if surf is None:
        return False
    pos = surf.get_rect(midbottom=(int(round(cx)), int(round(bottom_y)))).topleft
    _blit(screen, surf, pos, alpha)
    return True


# ---------------------------------------------------------------- 小蓝鲸

def whale_state(battle):
    """读取可选战斗字段，返回小蓝鲸显示状态；只读，不参与规则结算。

    当前 main 还没有 #191 的字段，默认返回 ``think``。为方便后续接入，
    这里接受下列可选字段（约定期望由 A/B 对齐）：

    - ``battle.deepseek_ready``：bool，准备好一次追击 → ``ready``；
    - ``battle.deepseek_last_strike``：最近一次追击的战斗时间 → 0.45 秒内
      显示 ``chase``（也兼容显式布尔 ``deepseek_chase``）；
    - ``battle.deepseek_whale_state``：显式覆盖 ``"think"/"ready"/"chase"``，
      供 UI/测试占位使用。
    """
    if battle is None:
        return WHALE_THINK
    hint = getattr(battle, "deepseek_whale_state", None)
    if hint in WHALE_STATES:
        return hint
    if bool(getattr(battle, "deepseek_chase", False)):
        return WHALE_CHASE
    last = getattr(battle, "deepseek_last_strike", None)
    if last is not None and not isinstance(last, bool):
        try:
            last_t = float(last)
            now = float(getattr(battle, "time", 0.0) or 0.0)
            if last_t > 0.0 and 0.0 <= now - last_t <= WHALE_CHASE_SECONDS:
                return WHALE_CHASE
        except (TypeError, ValueError):
            pass
    if bool(getattr(battle, "deepseek_ready", False)):
        return WHALE_READY
    return WHALE_THINK


def whale_frame_index(state):
    return WHALE_FRAME.get(state, WHALE_FRAME[WHALE_THINK])


def draw_whale(screen, anchor, state=WHALE_THINK, height=100, flip=False,
               alpha=255):
    """绘制小蓝鲸三态之一；anchor 为帧内 pivot（底部中央）落点。"""
    idx = whale_frame_index(state)
    got = _clip("whale", idx, height, flip=flip)
    if got is None:
        return False
    surf, pivot = got
    pos = (int(round(anchor[0] - pivot[0])),
           int(round(anchor[1] - pivot[1])))
    _blit(screen, surf, pos, alpha)
    return True

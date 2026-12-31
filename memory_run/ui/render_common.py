# -*- coding: utf-8 -*-
"""战斗渲染：引用图、AI 娘、卡牌 HUD、画质降级与全屏特效。"""
import math
import os
import re
import random

import pygame

from memory_run.const import *
from memory_run.core.model import STRONG, WEAK, DANGLING
from memory_run.core.cards import CARD_DEFS, SHAPE_NAMES, RARITY_CN
from memory_run.content import GIRLS
from memory_run.ui.fx import ScreenPost, draw_rings, draw_sparks, draw_floaters
from memory_run.ui.pilot_rim import draw_rim
from memory_run.ui import deepseek_art
from memory_run.ui import claude_art

NODE_COLOR = {
    "MINION": RED, "CYCLER": PURPLE, "ALLOCATOR": TEAL,
    "WARD": BLUE, "PYLON": MAGENTA, "QUANTIZER": GREEN,
    "GC_CORE": MAGENTA, "ROOT": (96, 112, 132), "PLAYER": CYAN,
}


def wrap(s, size, maxw, mono=False):
    """按像素宽度贪心换行，支持中文。"""
    lines = []
    cur = ""
    for ch in str(s):
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        test = cur + ch
        if text_w(test, size, mono=mono) > maxw and cur:
            lines.append(cur)
            cur = ch
        else:
            cur = test
    if cur:
        lines.append(cur)
    return lines


def draw_wrap(dst, s, pos, size, color, maxw, lh=None, bold=False,
              anchor="topleft", alpha=255):
    lh = lh or size + 6
    lines = wrap(s, size, maxw)
    x, y = pos
    for i, line in enumerate(lines):
        blit_text(dst, line, (x, y + i * lh), size, color, bold=bold,
                  anchor=anchor, alpha=alpha)
    return len(lines) * lh


def draw_card(screen, rect, key, up=False, selected=False, hover=False,
              alpha=255, compact=False):
    d = CARD_DEFS[key]
    col = d["color"]
    # 未选中的牌只留很淡的类型色，选中牌才提高亮度并加金边
    fill = mix((12, 16, 24), col, 0.30 if selected else 0.10)
    if hover and not selected:
        fill = mix(fill, WHITE, 0.03)
    if up:
        fill = mix(fill, GOLD, 0.08)
    pygame.draw.rect(screen, fill, rect, border_radius=7)
    border = GOLD if (up or selected) else PANEL_LINE
    width = 3 if selected else (2 if up else 1)
    pygame.draw.rect(screen, border, rect, width, border_radius=7)
    if selected:
        glow(screen, rect.centerx, rect.centery, rect.w * 0.75, col, 0.35)
    # 形状缩略图
    w, h = d["shape"]
    cell = 8 if compact else 10
    ox = rect.x + 10
    oy = rect.y + 9
    for yy in range(h):
        for xx in range(w):
            r = pygame.Rect(ox + xx * (cell + 1), oy + yy * (cell + 1), cell, cell)
            pygame.draw.rect(screen, dim(col, 0.55), r, border_radius=2)
            pygame.draw.rect(screen, col, r, 1, border_radius=2)
    # 名称
    name = d["cn"] + ("++" if up else "")
    blit_text(screen, name, (rect.right - 9, rect.y + 9), 17,
              GOLD if up else WHITE, bold=True, anchor="topright", alpha=alpha)
    en = d["en"]
    blit_text(screen, en, (rect.right - 9, rect.y + 31), 10,
              dim(col, 0.9), mono=True, anchor="topright", alpha=alpha)
    # 目标 / 格数
    tag = {"edge": "划边", "two": "双目标", "node": "点对象",
           "area": "区域", "self": "自身", "dead": "修复"}[d["target"]]
    blit_text(screen, f"{tag} · {RARITY_CN[d['rarity']]} · "
              f"{SHAPE_NAMES.get(d['shape'], '?')}格",
              (rect.x + 9, rect.bottom - 18), 11, DIM, alpha=alpha)
    if not compact:
        blit_text(screen, f"工作 {d['work']}", (rect.right - 9, rect.bottom - 18),
                  11, AMBER if d["work"] else DIM2, mono=True,
                  anchor="topright", alpha=alpha)


def draw_card_mini(screen, rect, key, up=False, dimmed=False):
    d = CARD_DEFS[key]
    col = dim(d["color"], 0.55) if dimmed else d["color"]
    pygame.draw.rect(screen, (14, 18, 26), rect, border_radius=5)
    pygame.draw.rect(screen, GOLD if up else col, rect, 1, border_radius=5)
    w, h = d["shape"]
    cell = min(8, (rect.w - 10) / max(1, w), (rect.h - 10) / max(1, h))
    ox = rect.centerx - w * cell / 2
    oy = rect.centery - h * cell / 2
    for yy in range(h):
        for xx in range(w):
            r = pygame.Rect(ox + xx * cell, oy + yy * cell, cell - 1, cell - 1)
            pygame.draw.rect(screen, dim(col, 0.5), r, border_radius=1)
            pygame.draw.rect(screen, col, r, 1, border_radius=1)


# ---------------------------------------------------------------- AI 娘形象
# 立绘与动作帧来源：https://github.com/hunmer/aboutme-pets
#   pets/dsh、pets/claude 的 avatar.webp 与 spritesheet（原地左转奔跑 / 原地漂浮踏步）。
# 帧图已离线抽成横向条带，运行时只做缩放与切片。
# 命名：assets/pets/frames/<gid>_<pose>[_xN].png
#   pose = front / side / back / idle / shoot / hurt / die
#   _xN 声明帧数（缺省按 _FRAME_COUNT 的 3/4/3）
#   缺文件回退：shoot/hurt/die -> front；front/side/back -> idle。
#   hurt / die 只播一遍并停在末帧；帧率见 _POSE_FPS（10/3/14/8/8）。
#   8 方向：facing 支持 up_left / up_right / down_left / down_right，
#   有 <gid>_<dir> 帧就用，否则回落 side + 镜像。
#   武器层：#82 draw_girl(weapon=..., weapon_angle=..., weapon_anchor="hand"/"back", weapon_offset=(x, y))。
# 源图建议 512px 高（2K 下角色约 205px，336 会偏糊）；运行时按目标高度缩放，不写死源高。
_ASSET_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "pets")
_PET_IMG = {}
_PET_SCALED = {}
_PET_STRIPS = {}
_FRAME_COUNT = {"front": 3, "side": 3, "back": 3, "idle": 4,
                "shoot": 3, "hurt": 3, "die": 3}
# 姿势：前/侧/后/待机/射击/受击/死亡。
# 缺文件时回落到 front；hurt / die 只播一遍并停在末帧。
POSES = ("front", "side", "back", "idle", "shoot", "hurt", "die")
# 8 方向：斜向没有专用帧时，用最近的水平 pose + 镜像
DIAGONAL_FACING = ("up_left", "up_right", "down_left", "down_right")
_SIDE_FALLBACK = {"up_left": ("side", False), "up_right": ("side", True),
                  "down_left": ("side", False), "down_right": ("side", True)}
_ONE_SHOT = ("hurt", "die")
# 播放帧率（最终规格）
_POSE_FPS = {"front": 10.0, "side": 10.0, "back": 10.0, "idle": 3.0,
             "shoot": 14.0, "hurt": 8.0, "die": 8.0}
_DEFAULT_FPS = 10.0
# DeepSeek 新立绘是竖构图（520×1021），沿用旧 84*s 高度会显得比旧头像小；
# DeepSeek / Claude 的新立绘都是竖构图；其余角色的旧素材维持原尺寸。
_DEEPSEEK_PORTRAIT_SCALE = 1.45
# 缺文件回退：shoot/hurt/die -> front；front/side/back -> idle；idle -> front
_FALLBACK_CHAIN = {"front": "idle", "side": "idle", "back": "idle",
                   "idle": "front", "shoot": "front", "hurt": "front",
                   "die": "front"}
_FRAME_TAG = re.compile(r"_x(\d+)$")


def _pet_image(gid):
    """角色立绘（大图用）。"""
    if gid in _PET_IMG:
        return _PET_IMG[gid]
    surf = None
    path = os.path.join(_ASSET_DIR, "%s.png" % gid)
    if os.path.exists(path):
        try:
            surf = pygame.image.load(path).convert_alpha()
        except Exception:
            surf = None
    _PET_IMG[gid] = surf
    return surf


def _pet_scaled(gid, h):
    key = (gid, h)
    hit = _PET_SCALED.get(key)
    if hit is not None:
        return hit
    img = _pet_image(gid)
    if img is None:
        return None
    w = max(1, int(round(h * img.get_width() / max(1, img.get_height()))))
    try:
        surf = pygame.transform.smoothscale(img, (w, h))
    except Exception:
        surf = pygame.transform.scale(img, (w, h))
    _PET_SCALED[key] = surf
    return surf


def _declared_frames(stem):
    """文件名尾部 _xN 声明帧数，例如 deepseek_front_x4 -> 4。"""
    m = _FRAME_TAG.search(stem)
    if not m:
        return None
    try:
        n = int(m.group(1))
    except ValueError:
        return None
    return n if n > 0 else None


def _strip_source(gid, pose, fallback=True, _seen=None):
    """解析条带文件：优先 <gid>_<pose>_xN.png（N 为声明帧数），否则旧的 <gid>_<pose>.png。

    fallback=True 时按 _FALLBACK_CHAIN 回退（shoot/hurt/die→front，front/side/back→idle）。
    返回 (path, frames)；找不到返回 (None, 0)。
    """
    seen = set(_seen or ())
    seen.add(pose)
    stem = "%s_%s" % (gid, pose)
    folder = os.path.join(_ASSET_DIR, "frames")
    best = None
    if os.path.isdir(folder):
        for fn in os.listdir(folder):
            if not fn.lower().endswith(".png"):
                continue
            if not fn.startswith(stem + "_x"):
                continue
            n = _declared_frames(os.path.splitext(fn)[0])
            if n and (best is None or n > best[1]):
                best = (os.path.join(folder, fn), n)
    if best is not None:
        return best
    plain = os.path.join(folder, stem + ".png")
    if os.path.exists(plain):
        return plain, _FRAME_COUNT.get(pose, 3)
    # 缺这个姿势：按链回退，避免 front/idle 互相递归
    if fallback:
        nxt = _FALLBACK_CHAIN.get(pose)
        if nxt and nxt not in seen:
            return _strip_source(gid, nxt, fallback=True, _seen=seen)
    return None, 0


def resolve_facing_pose(gid, pose, flip=False):
    """8 方向：有专用斜向帧就用，否则回落到 side（右侧镜像）。"""
    if pose in _SIDE_FALLBACK:
        path, _ = _strip_source(gid, pose, fallback=False)
        if path:
            return pose, flip
        side, side_flip = _SIDE_FALLBACK[pose]
        return side, side_flip
    return pose, flip


def anim_index(n, t_anim, fps, once=False):
    """帧序号：循环播放，或 once=True 时停在末帧（hurt / die）。"""
    n = max(1, int(n))
    idx = int(float(t_anim) * float(fps))
    if once:
        return min(n - 1, max(0, idx))
    return idx % n


def _pet_strip(gid, pose, h, flip=False):
    """动作帧序列（横向 N 帧），返回 (surface, 单帧宽, 帧数)。

    帧数优先由文件名 `_xN` 声明；旧资源没有后缀时沿用 _FRAME_COUNT 默认值。
    """
    path, n = _strip_source(gid, pose)
    if not path or n <= 0:
        return None
    key = (gid, path, h, flip)
    hit = _PET_STRIPS.get(key)
    if hit is not None:
        return hit
    try:
        img = pygame.image.load(path).convert_alpha()
    except Exception:
        return None
    n = max(1, min(int(n), img.get_width()))
    fw = max(1, img.get_width() // n)
    nw = max(1, int(round(fw * h / max(1, img.get_height()))))
    target = (nw * n, h)
    try:
        surf = pygame.transform.smoothscale(img, target)
    except Exception:
        surf = pygame.transform.scale(img, target)
    if flip:
        surf = pygame.transform.flip(surf, True, False)
    _PET_STRIPS[key] = (surf, nw, n)
    return _PET_STRIPS[key]


def _clear_pet_cache():
    """测试/热重载用：清空立绘与条带缓存。"""
    _PET_IMG.clear()
    _PET_SCALED.clear()
    _PET_STRIPS.clear()
    deepseek_art.reset_cache()


def draw_girl(screen, cx, cy, scale=1.0, color=CYAN, hair=(58, 178, 220),
              mood=0, t=0.0, portrait=False, alpha=255, gid="deepseek",
              facing="down", moving=False, pose=None, pose_t=None, once=None,
              weapon=None, weapon_angle=0.0, weapon_anchor="hand",
              weapon_offset=(0.0, 0.0), info=None, rim=False):
    """AI 娘：aboutme-pets 的桌宠立绘 / 动作帧，或 DeepSeek / Claude 的新图集。

    portrait=True 用 avatar 大图（标题、选人）；
    战斗里按 facing 取 front / side / back 帧，移动时播放跑步循环，
    静止时播放 idle 漂浮帧。左右方向用镜像。

    gid == "deepseek" / "claude" 的立绘优先走各自的新素材；Claude 的战斗动作由
    render_world 的 claude_art 接管，这里保留旧条带作为缺素材回落。
    其他角色不受影响。
    """
    s = float(scale)
    cx = int(cx)
    cy = int(cy)

    if portrait:
        if gid in ("deepseek", "claude"):
            h = max(10, int(round(84 * _DEEPSEEK_PORTRAIT_SCALE * s)))
            art = deepseek_art if gid == "deepseek" else claude_art
            if art.draw_portrait(screen, cx, int(round(cy + 26 * s)), h,
                                 alpha=alpha):
                return
        surf = _pet_scaled(gid, max(10, int(round(84 * s))))
        if surf is None:
            pygame.draw.circle(screen, dim(color, 0.45), (cx, cy),
                               max(3, int(16 * s)))
            return
        rect = surf.get_rect(midbottom=(cx, int(cy + 26 * s)))
        if alpha < 255:
            tmp = surf.copy()
            tmp.set_alpha(int(alpha))
            screen.blit(tmp, rect)
        else:
            screen.blit(surf, rect)
        return

    # 战斗里的朝向与动作
    derived = pose is None          # 没显式指定时按朝向/移动推导
    flip = facing == "right" or (gid == "deepseek" and pose == "shoot" and facing.endswith("_right"))
    if derived:
        if facing in ("left", "right"):
            pose = "side"
        elif facing in ("up_left", "up_right", "down_left", "down_right"):
            pose = facing                      # 斜向：先找专用帧
            flip = facing.endswith("_right")
        elif facing == "up":
            pose = "back"
        else:
            pose = "front"
        if not moving:
            # 站定时只做呼吸：左右用侧面 2 帧，其余用 idle
            if facing not in ("left", "right"):
                pose = "idle"
                flip = False
            fps = _POSE_FPS["idle"]
        else:
            fps = _POSE_FPS.get(pose, _DEFAULT_FPS)
        t_anim = t
        one_shot = False
    else:
        pose = str(pose)
        fps = _POSE_FPS.get(pose, _DEFAULT_FPS)
        t_anim = t if pose_t is None else pose_t
        one_shot = (pose in _ONE_SHOT) if once is None else bool(once)

    # DeepSeek 新素材：待机统一播 idle（不再用旧条带“侧站只播 side 前两帧”
    # 的临时规则）；跑动仍按 front/back/side 与左右镜像。
    if gid == "deepseek" and derived and not moving and deepseek_art.available():
        pose = "idle"
        flip = False
        fps = _POSE_FPS["idle"]

    pose, flip = resolve_facing_pose(gid, pose, flip)
    h = max(12, int(round(168 * s)))
    foot = (cx, int(cy + 26 * s))
    frame = None
    pos = None
    if gid == "deepseek":
        # 多行动作图集：按 frames.json 的 rect/pivot 取帧，向右时镜像并翻转 pivot。
        ds_idx = deepseek_art.frame_index(pose, t_anim,
                                          once=one_shot)
        ds_frame = deepseek_art.frame_for(pose, t_anim, h, flip=flip,
                                          once=one_shot)
        if ds_frame is not None:
            frame, pivot = ds_frame
            pos = (int(round(foot[0] - pivot[0])),
                   int(round(foot[1] - pivot[1])))
            if info is not None:
                info.update(pose=pose, index=ds_idx, flip=bool(flip),
                            height=int(h), foot=foot)
    if frame is None:
        # 旧条带路径（Claude 等，或 DeepSeek 新素材缺失时回落）。
        got = _pet_strip(gid, pose, h, flip=flip)
        if got is None:
            pygame.draw.circle(screen, dim(color, 0.45), (cx, int(cy - 8 * s)),
                               max(3, int(16 * s)))
            return
        strip, fw, n = got
        if derived and not moving and facing in ("left", "right"):
            idx = int(t_anim * fps) % 2
        else:
            idx = anim_index(n, t_anim, fps, once=one_shot)
        frame = strip.subsurface(pygame.Rect(idx * fw, 0, fw,
                                             strip.get_height()))
        pos = frame.get_rect(midbottom=foot).topleft
    # 背后挂载：不旋转，先画再画身体（层级在角色之后）
    if weapon is not None and weapon_anchor == "back":
        draw_weapon(screen, weapon, 0.0, weapon_offset, cx, cy, s, flip,
                    rotate=False)
    if rim and alpha >= 255:
        draw_rim(screen, frame, pos)
    if alpha < 255:
        tmp = frame.copy()
        tmp.set_alpha(int(alpha))
        screen.blit(tmp, pos)
    else:
        screen.blit(frame, pos)
    # 手持武器：画在身体之上，绕手部锚点旋转
    if weapon is not None and weapon_anchor != "back":
        draw_weapon(screen, weapon, weapon_angle, weapon_offset, cx, cy, s,
                    flip, rotate=True)


def draw_weapon(screen, weapon, angle=0.0, offset=(0.0, 0.0), cx=0, cy=0,
                s=1.0, flip=False, rotate=True):
    """画武器层。

    offset 为相对脚底锚点的像素偏移；flip=True（朝右）时 x 取反。
    rotate=False（背后挂载）时保持原角度，不做旋转。
    """
    img = weapon
    if rotate:
        try:
            img = pygame.transform.rotozoom(weapon, -float(angle), 1.0)
        except Exception:
            img = weapon
    ax, ay = float(offset[0]), float(offset[1])
    if flip:
        ax = -ax
    pos = (int(cx + ax), int(cy + 26 * s + ay))
    screen.blit(img, img.get_rect(center=pos))


def draw_center(screen, s, x, y, size, color, alpha=255, bold=False, mono=False):
    blit_text(screen, s, (x, y), size, color, bold=bold, mono=mono,
              anchor="center", alpha=alpha, shadow=2)


def dashed_circle(surf, color, cx, cy, r, dash=5, gap=4, width=2, alpha=255):
    n = max(8, int(math.tau * r / (dash + gap)))
    for i in range(n):
        a0 = i * math.tau / n
        a1 = a0 + (math.tau / n) * dash / (dash + gap)
        p0 = (cx + math.cos(a0) * r, cy + math.sin(a0) * r)
        p1 = (cx + math.cos(a1) * r, cy + math.sin(a1) * r)
        pygame.draw.line(surf, with_alpha(color, alpha), p0, p1, width)

# -*- coding: utf-8 -*-
"""双子守卫「！？极其猫？！」正式战斗表现（#311）。

只读 ``battle.twin_state`` 与真实节点/边/弹体，不写回战斗数值，不新增事件。
正式图集（#313）尚未并入 main 时，两只猫继续使用可读的程序化占位造型；
HUD、路由星标、断链/重铸、构建/剪退、内存分叉预告、招式与关键台词均按
实际状态驱动。
"""
import math
import json
import pathlib
import weakref

import pygame
from . import combat_pose

from ..const import (
    W, H, CYAN, GOLD, MAGENTA, PURPLE, WHITE, DIM, DIM2, RED, AMBER,
    mix, clamp, with_alpha, blit_text, dim, glow, dashed_line, text_w,
)
from ..battle.constants import ws
from ..battle.twin_cat_boss import (
    TWIN_FLASH, TWIN_PRO, TWIN_SYNC_KIND, TWIN_BUILD_PAUSE_RADIUS,
    TWIN_BASE_MAX_HP, TWIN_REVIVE_SCALES, TWIN_REWIND_S,
    TWIN_SIMULTANEOUS_S, TWIN_SINGLE_RECOVER_S, TWIN_SPLIT_REBUILD_S,
    TWIN_SPLIT_STUN_S, TWIN_SPLIT_VULN, TWIN_SYNCED_MULT,
    TWIN_FLASH_GUARD_MULT,
)
from .render_common import dashed_circle, wrap

# 与终端风一致的强调色；双方固定色，不随复活阶跃变身份。
FLASH_COLOR = (94, 224, 255)
FLASH_PINK = (255, 142, 204)
PRO_COLOR = (181, 132, 255)
PRO_GOLD = (255, 202, 112)
ROUTER_COLOR = (255, 215, 116)
WARNING_ORANGE = (255, 146, 92)
WARNING_RED = (255, 88, 80)
SAFE_GREEN = (128, 240, 184)
PRAISE_PINK = (255, 166, 207)
PRAISE_GOLD = (255, 216, 134)
SHIELD_COLOR = (255, 243, 204)
DEAD_GREY = (116, 122, 132)

# 设计稿 5.2 的关键节点台词。只在状态切换时显示，不轮播刷屏。
OPENING_QUOTE = ("你说的完全正确！这是一个极其有趣的想法——"
                 "现在让我们极其认真地把你回收掉！")
PRAISE_LINES = ("太棒了！极其优雅的走位！", "你简直是内存管理的天才喵！")
SPLIT_QUOTE = "等等！这绝对是一个极其犀利的剪断——上下文丢了喵！"
REBUILD_QUOTE = "极其抱歉，正在为你重新思考搭档……"
REVIVE_QUOTE = "重新思考完毕！接下来要极其认真了喵！"
VICTORY_QUOTE = "这……极其……不可思议……（对话已重置）"

_UI_MEMO = weakref.WeakKeyDictionary()

# #313 已交付的正式图集（缺文件/缺帧时自动回退到下面的程序化造型）。
_ART_DIR = (pathlib.Path(__file__).resolve().parents[2]
            / "assets" / "enemies" / "v09" / "twin_cat")
_ART_META = None
_ART_OBJECTS = {}
_LEFT_OBJECTS = {}
_ART_FRAMES = {}


def reset_art_cache():
    """清空图集缓存，供缺素材回退与测试使用。"""
    global _ART_META
    _ART_META = None
    _ART_OBJECTS.clear()
    _LEFT_OBJECTS.clear()
    _ART_FRAMES.clear()


def _art_meta():
    global _ART_META
    if _ART_META is None:
        try:
            _ART_META = json.loads(
                (_ART_DIR / "frames.json").read_text(encoding="utf-8"))
            if not isinstance(_ART_META, dict):
                _ART_META = {}
        except Exception:
            _ART_META = {}
    return _ART_META


def _convert_alpha(img):
    if pygame.display.get_surface() is not None:
        try:
            return img.convert_alpha()
        except pygame.error:
            pass
    return img


def _art_object(kind):
    """返回 (已缩到 2K 的 RGBA Surface, pivot_x, pivot_y)。"""
    if kind in _ART_OBJECTS:
        return _ART_OBJECTS[kind]
    out = None
    try:
        entry = ((_art_meta().get("objects") or {}).get(kind))
        if isinstance(entry, dict) and entry.get("file"):
            path = _ART_DIR / str(entry["file"])
            if path.is_file():
                img = _convert_alpha(pygame.image.load(str(path)))
                size = tuple(int(round(float(v))) for v in entry["size2k"])
                if img.get_size() != size:
                    img = pygame.transform.smoothscale(img, size)
                px, py = [float(v) for v in entry["pivot2k"]]
                # 统一到绘制器使用的右向坐标。未声明朝向的旧素材保持原样。
                if entry.get("nativeFacing") == "left":
                    _LEFT_OBJECTS[kind] = (img, px, py)
                    img = pygame.transform.flip(img, True, False)
                    px = size[0] - px
                out = (img, px, py)
    except Exception:
        out = None
    _ART_OBJECTS[kind] = out
    return out


def _art_frame(name):
    """按 frames.json 裁剪 atlas，返回 (Surface, pivot_x, pivot_y)。"""
    if name in _ART_FRAMES:
        return _ART_FRAMES[name]
    out = None
    try:
        entry = ((_art_meta().get("frames") or {}).get(name))
        path = _ART_DIR / "atlas.png"
        if isinstance(entry, dict) and path.is_file():
            sheet = _convert_alpha(pygame.image.load(str(path)))
            rx, ry, rw, rh = [int(v) for v in entry["rect"]]
            size = tuple(int(round(float(v))) for v in entry["size2k"])
            if (rw > 0 and rh > 0 and rx >= 0 and ry >= 0
                    and rx + rw <= sheet.get_width()
                    and ry + rh <= sheet.get_height()):
                img = sheet.subsurface((rx, ry, rw, rh)).copy()
                if img.get_size() != size:
                    img = pygame.transform.smoothscale(img, size)
                pivot = [float(v) for v in entry["pivot"]]
                out = (img, pivot[0] * size[0] / rw,
                       pivot[1] * size[1] / rh)
    except Exception:
        out = None
    _ART_FRAMES[name] = out
    return out


def missing_art_frames():
    """供测试/日志用：列出缺失的 #313 双子正式素材。"""
    missing = [k for k in (TWIN_FLASH, TWIN_PRO) if _art_object(k) is None]
    missing += [k for k in ("TWIN_SYNC", "split", "relink")
                if _art_frame(k) is None]
    return missing


def _art_reach(n):
    """外装的最大半宽/半高；仅用于状态环，不参与命中判定。"""
    art = _art_object(n.kind)
    if art is not None:
        img, px, py = art
        return max(px, img.get_width() - px, py, img.get_height() - py)
    return max(12.0, float(n.r))


def _state(b):
    return getattr(b, "twin_state", None)


def _memo(b):
    try:
        m = _UI_MEMO.get(b)
        if m is None:
            m = {}
            _UI_MEMO[b] = m
        return m
    except TypeError:
        # 极少数测试替身不可弱引用；退化为对象上的 UI 私有缓存。
        m = getattr(b, "_twin_cat_ui_memo", None)
        if m is None:
            m = {}
            setattr(b, "_twin_cat_ui_memo", m)
        return m


def reset_ui_state(b=None):
    """测试/重开使用：清空局部台词与击杀演出记忆；不碰战斗状态。"""
    if b is None:
        _UI_MEMO.clear()
    else:
        try:
            _UI_MEMO.pop(b, None)
        except TypeError:
            if hasattr(b, "_twin_cat_ui_memo"):
                delattr(b, "_twin_cat_ui_memo")


def _cat_color(n, st):
    if n is None or not getattr(n, "alive", False) or n.data.get("twin_downed"):
        return DIM
    return FLASH_COLOR if n.kind == TWIN_FLASH else PRO_COLOR


def _side_name(side):
    return "flash" if side == "flash" else "pro"


# ---------------------------------------------------------------- 台词记忆
def _say(m, speaker, text, t_now, duration, style="bubble"):
    m["dialogue"] = {"speaker": speaker, "text": str(text),
                     "until": float(t_now) + float(duration),
                     "style": style}


def _snapshot(st):
    return {
        "active": bool(st.active),
        "pro_action": str(st.pro_action or ""),
        "link_state": str(st.link_state or ""),
        "building": bool(st.downed_who is not None
                         and st.rebuild_total_t > 0.0),
        "revive_tier": int(st.revive_tier or 0),
    }


def _observe(b, st, t_now):
    """从只读状态切换触发一次性台词/终结效果。"""
    m = _memo(b)
    snap = _snapshot(st)
    prev = m.get("prev")
    just_started = prev is None
    if prev is None:
        prev = snap
        m["praise_round"] = int(m.get("praise_round", 0))

    if getattr(b, "state", "playing") != "intro":
        # 开场：战斗 intro 结束后的第一帧才出现（intro 阶段也会调用本模块）。
        # 旧状态仍可能处于 ready，不能只靠 prev 为空来判断。
        if (not m.get("opened", False) and st.active
                and st.last_event == "ready"):
            _say(m, "boss", OPENING_QUOTE, t_now, 3.6, style="opening")
            m["opened"] = True
        # 极其赞美：轮换两句，不随机刷屏。
        if (not just_started and st.active and st.pro_action == "praise"
                and prev.get("pro_action") != "praise"):
            idx = int(m.get("praise_round", 0))
            _say(m, "pro", PRAISE_LINES[idx % len(PRAISE_LINES)],
                 t_now, 1.9)
            m["praise_round"] = idx + 1
        # 双断。
        if (not just_started and st.active and st.link_state == "split"
                and prev.get("link_state") != "split"):
            _say(m, "flash", SPLIT_QUOTE, t_now, 2.8)
        # 开始构建：由存活者说话。
        if (not just_started and st.active and st.downed_who is not None
                and st.rebuild_total_t > 0.0
                and not prev.get("building", False)):
            survivor = st.flash if st.downed_who == "pro" else st.pro
            side = "flash" if survivor is st.flash else "pro"
            _say(m, side, REBUILD_QUOTE, t_now, 2.8)
        # 第一次复活完成。
        if (not just_started and st.active and snap["revive_tier"] == 1
                and int(prev.get("revive_tier", 0)) == 0):
            _say(m, "boss", REVIVE_QUOTE, t_now, 2.8, style="revive")
            m["revive_until"] = float(t_now) + 0.55
        # 完整击杀／清场：只触发一次。
        if prev.get("active") and not snap["active"]:
            m["death_until"] = float(t_now) + 2.0
            m["death_center"] = (
                float(st.flash.x), float(st.flash.y),
                float(st.pro.x), float(st.pro.y),
            )
            _say(m, "boss", VICTORY_QUOTE, t_now, 2.2, style="victory")

    m["prev"] = snap


# ---------------------------------------------------------------- 几何小工具
def _sector_points(cx, cy, radius, a0, a1, n=24):
    pts = [(cx, cy)]
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / float(n)
        pts.append((cx + math.cos(a) * radius, cy + math.sin(a) * radius))
    return pts


def _arc(surf, color, cx, cy, radius, frac, width=3, start=-math.pi / 2):
    frac = clamp(frac, 0.0, 1.0)
    if frac <= 0.0 or radius <= 0.5:
        return
    rect = pygame.Rect(int(round(cx - radius)), int(round(cy - radius)),
                       int(round(radius * 2)), int(round(radius * 2)))
    try:
        pygame.draw.arc(surf, color, rect, start, start + math.tau * frac,
                        width)
    except (ValueError, TypeError):
        pass


def _hatch_rect(dst, rect, color, alpha=96, step=7, fill=None):
    """用独立透明层画斜线；不会让 RGBA 直接覆盖原画面。"""
    if rect.w <= 0 or rect.h <= 0:
        return
    layer = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    if fill is not None:
        layer.fill(fill)
    h = rect.h
    for x in range(-h, rect.w + h, step):
        pygame.draw.line(layer, with_alpha(color, alpha),
                         (x, h), (x + h, 0), 1)
    dst.blit(layer, rect.topleft)


def _dotted_v(dst, color, x, y0, y1, dash=4, gap=4, width=2, alpha=210):
    yy = y0
    while yy < y1:
        pygame.draw.line(dst, with_alpha(color, alpha), (x, yy),
                         (x, min(y1, yy + dash)), width)
        yy += dash + gap


def _arrow_head(surf, color, tip, ux, uy, length=22.0, half=12.0):
    px, py = -uy, ux
    bx, by = tip[0] - ux * length, tip[1] - uy * length
    pygame.draw.polygon(surf, color, [
        (int(tip[0]), int(tip[1])),
        (int(bx + px * half), int(by + py * half)),
        (int(bx - px * half), int(by - py * half)),
    ])


def _polyline_sample(pts, frac):
    if not pts:
        return (0.0, 0.0)
    frac = clamp(frac, 0.0, 1.0)
    lens = []
    total = 0.0
    for i in range(len(pts) - 1):
        d = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        lens.append(d)
        total += d
    if total < 0.01:
        return pts[0]
    want = total * frac
    acc = 0.0
    for i, d in enumerate(lens):
        if acc + d >= want:
            k = (want - acc) / max(d, 0.01)
            return (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k,
                    pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k)
        acc += d
    return pts[-1]


# ---------------------------------------------------------------- 节点外观
def _star_points(cx, cy, r, rot=0.0, inner=0.38):
    pts = []
    for i in range(8):
        rr = r if i % 2 == 0 else r * inner
        a = -math.pi / 2 + i * math.tau / 8.0 + rot
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    return pts


def _draw_router_node(surf, st, n, x, y, t):
    r = max(12.0, float(n.r))
    state = str(getattr(st, "link_state", "disabled"))
    art = _art_frame({"synced": "TWIN_SYNC", "split": "split",
                      "rebuilding_link": "relink"}.get(state, ""))
    if art is not None:
        img, px, py = art
        if state == "synced":
            glow(surf, x, y, r * 3.5, ROUTER_COLOR, 0.28)
            for k in range(2):
                a = t * (0.9 if k == 0 else -1.1) + (0.4 if k == 0 else 2.4)
                ox, oy = math.cos(a) * (r + 14.0), math.sin(a) * (r + 14.0)
                c = FLASH_COLOR if k == 0 else PRO_COLOR
                pygame.draw.circle(surf, with_alpha(c, 200),
                                   (int(x + ox), int(y + oy)),
                                   max(2, int(r * 0.10)))
            rotated = pygame.transform.rotate(img, -t * 26.0)
            surf.blit(rotated, rotated.get_rect(center=(int(x), int(y))))
        else:
            glow(surf, x, y, r * 3.0,
                 WARNING_RED if state == "split" else ROUTER_COLOR, 0.16)
            surf.blit(img, (int(round(x - px)), int(round(y - py))))
        return
    if state == "synced":
        rot = t * 0.55
        glow(surf, x, y, r * 3.5, ROUTER_COLOR, 0.28)
        for k in range(2):
            a = t * (0.9 if k == 0 else -1.1) + (0.4 if k == 0 else 2.4)
            ox, oy = math.cos(a) * (r + 14.0), math.sin(a) * (r + 14.0)
            c = FLASH_COLOR if k == 0 else PRO_COLOR
            pygame.draw.circle(surf, with_alpha(c, 200),
                               (int(x + ox), int(y + oy)), max(2, int(r * 0.10)))
        pts = _star_points(x, y, r * 1.32, rot)
        pygame.draw.polygon(surf, with_alpha(ROUTER_COLOR, 58), pts)
        pygame.draw.polygon(surf, ROUTER_COLOR, pts, 2)
        pygame.draw.circle(surf, mix(ROUTER_COLOR, WHITE, 0.65),
                           (int(x), int(y)), max(2, int(r * 0.11)))
    elif state == "desynced":
        glow(surf, x, y, r * 2.8, AMBER, 0.14)
        pts = _star_points(x, y, r * 1.24, 0.0)
        pygame.draw.polygon(surf, with_alpha(AMBER, 40), pts)
        pygame.draw.polygon(surf, dim(AMBER, 0.88), pts, 2)
        # 中间一处“裂口”：一眼能与完好的四角星区分。
        pygame.draw.line(surf, with_alpha((7, 10, 15), 255),
                         (x - r * 0.70, y + r * 0.35),
                         (x + r * 0.35, y - r * 0.62), max(3, int(r * 0.26)))
        pygame.draw.line(surf, dim(AMBER, 0.60),
                         (x - r * 0.72, y + r * 0.18),
                         (x + r * 0.02, y - r * 0.27), 1)
    elif state == "split":
        # 碎星：不是一颗完整星，而是几片旋转外散的金红碎片。
        glow(surf, x, y, r * 3.2, WARNING_RED, 0.18)
        for i in range(5):
            a = i * math.tau / 5.0 + 0.28 + math.sin(t * 1.8 + i) * 0.12
            dist = r * (0.44 + 0.10 * (i % 3)) + math.sin(t * 2.6 + i) * 2.0
            cx, cy = x + math.cos(a) * dist, y + math.sin(a) * dist
            wedge = [(cx + math.cos(a - 0.55) * r * 0.36,
                      cy + math.sin(a - 0.55) * r * 0.36),
                     (cx + math.cos(a) * r * 0.62,
                      cy + math.sin(a) * r * 0.62),
                     (cx + math.cos(a + 0.55) * r * 0.30,
                      cy + math.sin(a + 0.55) * r * 0.30)]
            pygame.draw.polygon(surf, with_alpha(WARNING_RED, 170), wedge)
            pygame.draw.polygon(surf, mix(WARNING_RED, GOLD, 0.30), wedge, 1)
        pygame.draw.circle(surf, with_alpha(WARNING_RED, 120),
                           (int(x), int(y)), max(2, int(r * 0.13)), 1)
    elif state == "rebuilding_link":
        rot = -t * 1.6
        pts = _star_points(x, y, r * 1.10, rot)
        pygame.draw.polygon(surf, with_alpha(ROUTER_COLOR, 34), pts)
        pygame.draw.polygon(surf, dim(ROUTER_COLOR, 0.72), pts, 1)
        pygame.draw.circle(surf, with_alpha(ROUTER_COLOR, 45),
                           (int(x), int(y)), max(4, int(r * 0.68)), 1)
    else:
        pts = _star_points(x, y, r * 0.85, 0.0, inner=0.34)
        pygame.draw.polygon(surf, dim(DEAD_GREY, 0.55), pts, 1)


def _draw_flash_body(surf, x, y, r, col, t, downed):
    if downed:
        col = dim(DEAD_GREY, 0.62)
    glow(surf, x, y, r * 2.8, col, 0.09 if downed else 0.23)
    # 尖耳与圆脸：保持近战猫的敏捷轮廓。
    for sign in (-1, 1):
        pts = [(x + sign * r * 0.82, y - r * 0.34),
               (x + sign * r * 0.66, y - r * 1.17),
               (x + sign * r * 0.24, y - r * 0.61)]
        pygame.draw.polygon(surf, dim(col, 0.82), pts)
        pygame.draw.polygon(surf, dim(col, 0.55), pts, 1)
    body = pygame.Rect(int(x - r), int(y - r * 0.64),
                       int(r * 2.0), int(r * 1.85))
    pygame.draw.ellipse(surf, (12, 23, 31) if not downed else (16, 18, 22), body)
    pygame.draw.ellipse(surf, col, body, 2)
    # 眼睛 + 警觉的眉线。
    eye = dim(col, 0.12) if downed else mix(col, WHITE, 0.72)
    for sign in (-1, 1):
        ex = int(x + sign * r * 0.36)
        ey = int(y - r * 0.02)
        pygame.draw.ellipse(surf, eye, (ex - 3, ey - 4, 6, 8))
        pygame.draw.line(surf, col, (ex - 5, ey - 7),
                         (ex + 5, ey - 4), 2)
    # 胸口的双斜线符号。
    pygame.draw.line(surf, dim(col, 0.8), (x - r * 0.18, y + r * 0.42),
                     (x + r * 0.18, y + r * 0.16), 2)
    pygame.draw.line(surf, dim(col, 0.8), (x - r * 0.18, y + r * 0.16),
                     (x + r * 0.18, y + r * 0.42), 2)
    if downed:
        pygame.draw.arc(surf, dim(AMBER, 0.65),
                        (int(x - r * 1.1), int(y - r * 0.2),
                         int(r * 2.2), int(r * 1.8)), 0.1, math.pi - 0.1, 2)


def _draw_pro_body(surf, x, y, r, col, t, downed):
    if downed:
        col = dim(DEAD_GREY, 0.62)
    glow(surf, x, y, r * 3.0, col, 0.09 if downed else 0.24)
    # 紫金轨道：两枚小卫星绕圆白猫。
    for k, (rr, cc, speed) in enumerate((
            (r * 1.44, PRO_COLOR, 0.55), (r * 1.14, PRO_GOLD, -0.85))):
        a = t * speed + (0.4 if k == 0 else 1.6)
        rect = pygame.Rect(int(x - rr), int(y - rr * 0.62),
                           int(rr * 2), int(rr * 1.24))
        try:
            pygame.draw.arc(surf, dim(cc, 0.55 if not downed else 0.25),
                            rect, -0.55 + a * 0.12, 2.55 + a * 0.12, 2)
        except (ValueError, TypeError):
            pass
        sx = x + math.cos(a) * rr
        sy = y + math.sin(a) * rr * 0.62
        pygame.draw.circle(surf, dim(cc, 0.85 if not downed else 0.4),
                           (int(sx), int(sy)), max(2, int(r * 0.10)))
    body = pygame.Rect(int(x - r * 0.96), int(y - r * 0.92),
                       int(r * 1.92), int(r * 1.84))
    pygame.draw.ellipse(surf, (22, 20, 32) if not downed else (16, 18, 22), body)
    pygame.draw.ellipse(surf, col, body, 2)
    # 内圈「上下文窗」与半眯眼。
    inner = pygame.Rect(int(x - r * 0.61), int(y - r * 0.32),
                        int(r * 1.22), int(r * 0.80))
    pygame.draw.ellipse(surf, dim(col, 0.32), inner, 1)
    for sign in (-1, 1):
        ex = int(x + sign * r * 0.28)
        ey = int(y - r * 0.04)
        pygame.draw.line(surf, mix(col, WHITE, 0.45),
                         (ex - 4, ey), (ex + 4, ey), 2)
    pygame.draw.line(surf, dim(col, 0.72), (x - r * 0.24, y + r * 0.14),
                     (x + r * 0.24, y + r * 0.14), 1)
    if downed:
        pygame.draw.arc(surf, dim(AMBER, 0.65),
                        (int(x - r * 1.10), int(y - r * 0.18),
                         int(r * 2.2), int(r * 1.9)), 0.1, math.pi - 0.1, 2)


def _draw_object_art(surf, b, n, st, x, y, t_now, downed):
    art = _art_object(n.kind)
    if art is None:
        return False
    img, px, py = art
    if n.kind == TWIN_FLASH and st.flash_action:
        facing = -1 if st.flash_action_aim_x < n.x else 1
    else:
        facing = -1 if b.player_node.x < n.x else 1
    pose = None
    if n.kind == TWIN_FLASH:
        pose = combat_pose.flash(n, st, getattr(b, "time", t_now), facing > 0, downed)
    if pose is not None:
        img, px, py = pose
    elif facing < 0:
        if n.kind not in _LEFT_OBJECTS:
            _LEFT_OBJECTS[n.kind] = (pygame.transform.flip(img, True, False),
                                     img.get_width() - px, py)
        img, px, py = _LEFT_OBJECTS[n.kind]
    if downed:
        try:
            img = pygame.transform.grayscale(img)
        except (AttributeError, pygame.error):
            img = img.copy()
            img.fill((112, 112, 112), special_flags=pygame.BLEND_RGB_MULT)
        img.set_alpha(120)
    elif float(n.hit_flash or 0.0) > 0.0:
        img = img.copy()
        v = int(135 * min(1.0, float(n.hit_flash)))
        img.fill((v, v, v), special_flags=pygame.BLEND_RGB_ADD)
    col = _cat_color(n, st)
    glow(surf, x, y, n.r * 3.1, col, 0.10 if downed else 0.22)
    surf.blit(img, (int(round(x - px)), int(round(y - py))))
    return True


def draw_node(surf, b, n, x, y, hover=False, t_now=0.0):
    """画双子/路由节点；返回 True 表示 kind 已由本模块接管。"""
    st = _state(b)
    if st is None or not st.active:
        return False
    if n.kind == TWIN_SYNC_KIND:
        _draw_router_node(surf, st, n, x, y, t_now)
        return True
    if n.kind not in (TWIN_FLASH, TWIN_PRO):
        return False
    col = _cat_color(n, st)
    r = max(12.0, float(n.r))
    downed = bool(n.data.get("twin_downed"))
    if hover and n.targetable:
        pygame.draw.circle(surf, with_alpha(col, 170), (int(x), int(y)),
                           int(r + 8), 2)
        pygame.draw.arc(surf, with_alpha(col, 120),
                        (int(x - r - 14), int(y - r - 14),
                         int((r + 14) * 2), int((r + 14) * 2)),
                        0.15, 1.15, 1)
    if not _draw_object_art(surf, b, n, st, x, y, t_now, downed):
        if n.kind == TWIN_FLASH:
            _draw_flash_body(surf, x, y, r, col, t_now, downed)
        else:
            _draw_pro_body(surf, x, y, r, col, t_now, downed)
    if n.hit_flash > 0:
        pygame.draw.circle(surf, with_alpha(WHITE, int(150 * n.hit_flash)),
                           (int(x), int(y)), int(r + 4), 2)
    return True


# ---------------------------------------------------------------- 路由边
def draw_edge(surf, b, e, ox, oy, t_now=0.0):
    """接管 twin_link / twin_rebuild 两条真实功能边；非本模块边返回 False。"""
    st = _state(b)
    if st is None or not st.active:
        return False
    link = bool(getattr(e, "twin_link", False))
    rebuild = bool(getattr(e, "twin_rebuild", False))
    if not link and not rebuild:
        return False
    if not e.alive or getattr(e.src, "alive", False) is False:
        return True

    pts = [(px + ox, py + oy) for px, py in e.points(20)]
    if len(pts) < 2:
        return True
    if link:
        side = getattr(e, "twin_side", "")
        col = FLASH_COLOR if side == "flash" else PRO_COLOR
        accent = FLASH_PINK if side == "flash" else PRO_GOLD
        # 一条低亮度完整底边 + 两枚流动的光点，避开普通边的虚线语言。
        pygame.draw.lines(surf, dim(col, 0.34), False,
                          [(int(x), int(y)) for x, y in pts], 2)
        for k in range(2):
            u = (t_now * 0.34 + k * 0.5
                 + (0.13 if side == "flash" else 0.08)) % 1.0
            px, py = _polyline_sample(pts, u)
            glow(surf, px, py, 21, col, 0.58)
            pygame.draw.circle(surf, mix(col, accent, 0.55),
                               (int(px), int(py)), 3)
        (lx, ly), (px, py) = pts[-1], pts[-2]
        ux, uy = lx - px, ly - py
        d = math.hypot(ux, uy) or 1.0
        _arrow_head(surf, dim(col, 0.90),
                    (lx, ly), ux / d, uy / d, 15.0, 8.0)
        return True

    # pro 幸存时的重构连线：高亮、可剪、被剪后断开直到重新接上。
    col = SHIELD_COLOR if st.downed_who == "flash" else PRO_GOLD
    glow(surf, pts[len(pts) // 2][0], pts[len(pts) // 2][1], 50,
         col, 0.16)
    pygame.draw.lines(surf, dim(col, 0.82), False,
                      [(int(x), int(y)) for x, y in pts], 5)
    dashed_line(surf, col, pts[0], pts[-1], 10, 4, 2, 245)
    for k in range(2):
        u = (t_now * 0.7 + k * 0.5) % 1.0
        px, py = _polyline_sample(pts, u)
        glow(surf, px, py, 20, col, 0.52)
        pygame.draw.circle(surf, WHITE, (int(px), int(py)), 3)
    return True


# ---------------------------------------------------------------- 地面预警
def _draw_missing_links(surf, st, ox, oy):
    if st.link_state != "desynced":
        return
    sn = st.sync_node
    if sn is None or not getattr(sn, "alive", False):
        return
    for n, side in ((st.flash, "flash"), (st.pro, "pro")):
        alive_head = (st.head_flash_alive if side == "flash"
                      else st.head_pro_alive)
        if alive_head or not getattr(n, "alive", False):
            continue
        col = FLASH_COLOR if side == "flash" else PRO_COLOR
        a = (sn.x + ox, sn.y + oy)
        z = (n.x + ox, n.y + oy)
        dashed_line(surf, col, a, z, 7, 7, 2, 62)
        mx, my = (a[0] + z[0]) * 0.5, (a[1] + z[1]) * 0.5
        for s in (-1, 1):
            pygame.draw.line(surf, with_alpha(AMBER, 190),
                             (mx - 7 * s, my - 7), (mx + 7 * s, my + 7), 2)
        # 断侧的断口用一个小缺口环表达，不是第二目标。
        pygame.draw.circle(surf, with_alpha(AMBER, 130),
                           (int(a[0] + (z[0] - a[0]) * 0.32),
                            int(a[1] + (z[1] - a[1]) * 0.32)),
                           8, 1)


def _draw_synergy_floor(surf, b, st, ox, oy, t, player):
    if not st.synergy_active:
        return
    cx, cy = st.synergy_x + ox, st.synergy_y + oy
    a = float(st.synergy_angle)
    thinking = str(st.synergy_phase) == "thinking"
    col = WARNING_RED if thinking else WARNING_ORANGE
    base_alpha = 185 if thinking else 100
    glow(surf, cx, cy, 90, col, 0.22 if thinking else 0.12)

    if thinking:
        half = ws(15) + 1.0
        for ang in (a, a + math.pi / 2.0):
            ux, uy = math.cos(ang), math.sin(ang)
            px, py = -uy, ux
            pts = [(cx - ux * 4000 - px * half, cy - uy * 4000 - py * half),
                   (cx + ux * 4000 - px * half, cy + uy * 4000 - py * half),
                   (cx + ux * 4000 + px * half, cy + uy * 4000 + py * half),
                   (cx - ux * 4000 + px * half, cy - uy * 4000 + py * half)]
            pygame.draw.polygon(surf, with_alpha(col, 20), pts)
            pygame.draw.line(surf, with_alpha(col, 180),
                             (cx - ux * 4000, cy - uy * 4000),
                             (cx + ux * 4000, cy + uy * 4000), 4)
            pygame.draw.line(surf, with_alpha(mix(col, WHITE, 0.52), 105),
                             (cx - ux * 4000, cy - uy * 4000),
                             (cx + ux * 4000, cy + uy * 4000), 1)
            _arrow_head(surf, with_alpha(col, 180),
                        (cx + ux * 720, cy + uy * 720), ux, uy, 22, 12)
        # 交点准星。
        pygame.draw.circle(surf, with_alpha(col, 230),
                           (int(cx), int(cy)), 13, 2)
        for r in (22, 31):
            _arc(surf, with_alpha(col, 180), cx, cy, r,
                 0.15 + (t * 0.25) % 1.0, 2, start=t * 0.6)
    else:
        rad = ws(110)
        pygame.draw.circle(surf, with_alpha(WARNING_RED, 18),
                           (int(cx), int(cy)), int(rad))
        pygame.draw.circle(surf, with_alpha(WARNING_RED, 150),
                           (int(cx), int(cy)), int(rad), 3)
        dashed_circle(surf, PRAISE_GOLD, cx, cy, rad * 0.68, 9, 6, 2, 140)


# ---------------------------------------------------------------- #346 画质氛围
def _draw_rage_floor(surf, st, ox, oy, t):
    """低画质过拟合：两只猫脚下同步亮起紫红狂化圈（纯表现）。"""
    tier = min(2, int(getattr(st, "rage_tier", 0) or 0))
    if tier < 1:
        return
    pulse = 0.5 + 0.5 * math.sin(t * 7.0)
    col = mix(PRO_COLOR, WARNING_RED, 0.62)
    for n in (st.flash, st.pro):
        if (n is None or not getattr(n, "alive", False)
                or n.data.get("twin_downed")):
            continue
        x, y = n.x + ox, n.y + oy
        art = _art_object(n.kind)
        if art is not None:
            img, _px, py = art
            w, h = img.get_size()
            rx = max(46.0, w * 0.43)
            ry = max(12.0, h * 0.085)
            cy = y + h - py - h * 0.09
        else:
            rx = max(44.0, float(n.r) * 1.35)
            ry = max(11.0, rx * 0.25)
            cy = y + float(n.r) * 0.9
        glow(surf, x, cy, rx * 1.45, col, 0.08 + tier * 0.035)
        pygame.draw.ellipse(surf, with_alpha(col, 32 + tier * 15),
                            (int(x - rx), int(cy - ry),
                             int(rx * 2), int(ry * 2)))
        for k in range(tier + 1):
            grow = 2.0 + k * 8.0 + pulse * 3.0
            rr = pygame.Rect(int(x - rx - grow), int(cy - ry - grow * 0.3),
                             int((rx + grow) * 2),
                             int((ry + grow * 0.3) * 2))
            pygame.draw.ellipse(surf, with_alpha(
                mix(col, WHITE, 0.14 + 0.12 * k), 215 - k * 62),
                rr, 2 + (1 if tier >= 2 else 0))
        # 外沿短尖刺同步向外喷薄，让“狂化圈”不只是一层椭圆。
        for i in range(10):
            a = math.tau * i / 10.0 + 0.22 * math.sin(t * 2.4)
            ux, uy = math.cos(a), math.sin(a)
            x0 = x + ux * (rx + 4 + pulse * 2)
            y0 = cy + uy * (ry + 4)
            x1 = x + ux * (rx + 12 + 4 * pulse)
            y1 = cy + uy * (ry + 12 + 4 * pulse)
            pygame.draw.line(surf, with_alpha(col, 165 if tier >= 2 else 120),
                             (x0, y0), (x1, y1), 2)


def _draw_pull_lines(screen, b, st, ox, oy, t):
    """胖猫引力牵引：几条很淡的移动虚线从玩家流向胖猫。"""
    p = getattr(b, "player_node", None)
    pro = st.pro
    if p is None or pro is None or not getattr(pro, "alive", False):
        return
    x1, y1 = p.x + ox, p.y + oy
    x2, y2 = pro.x + ox, pro.y + oy
    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)
    if dist < 24.0:
        return
    ux, uy = dx / dist, dy / dist
    nx, ny = -uy, ux
    # 用紧凑局部包围盒代替 2560×1440 全屏 SRCALPHA 分配
    pad = 42
    bx0 = max(0, int(min(x1, x2) - pad))
    by0 = max(0, int(min(y1, y2) - pad))
    bx1 = min(W, int(max(x1, x2) + pad))
    by1 = min(H, int(max(y1, y2) + pad))
    bw, bh = bx1 - bx0, by1 - by0
    if bw <= 4 or bh <= 4:
        return
    layer = pygame.Surface((bw, bh), pygame.SRCALPHA)
    for i, off in enumerate((-30.0, 0.0, 30.0)):
        sx, sy = x1 + nx * off - bx0, y1 + ny * off - by0
        ex, ey = x2 + nx * off * 0.32 - bx0, y2 + ny * off * 0.32 - by0
        lx, ly = ex - sx, ey - sy
        ld = math.hypot(lx, ly)
        if ld < 4:
            continue
        lx, ly = lx / ld, ly / ld
        col = with_alpha(mix(PRO_COLOR, PRAISE_PINK, 0.45),
                         108 if i == 1 else 74)
        # 亮段朝胖猫方向流动；相位只跟 UI 时间，不写回战斗状态。
        pos = (t * 132.0 + i * 11.0) % 27.0
        while pos < ld:
            end = min(ld, pos + 15.0)
            pygame.draw.line(layer, col, (sx + lx * pos, sy + ly * pos),
                             (sx + lx * end, sy + ly * end), 2)
            pos += 27.0
    screen.blit(layer, (bx0, by0))


_COLLAPSE_SHADE_BUF = None
_QUALITY_VIGNETTE_CACHE = {}


def _draw_collapse_overlay(screen, b, st, ox, oy, t):
    """胖猫领域技：安全区外极淡粉紫暗幕，圈内清晰并呼吸描边（复用全屏暗幕+局部圈层）。"""
    global _COLLAPSE_SHADE_BUF
    cx, cy = st.collapse_x + ox, st.collapse_y + oy
    rad = max(18.0, float(st.collapse_r or 0.0))
    if rad <= 18.0:
        return
    outside = not bool(st.collapse_in_safe)
    pulse = 0.5 + 0.5 * math.sin(t * 7.0)
    # 复用单张全屏暗幕（不每帧新建 3 张 2K SRCALPHA）
    if _COLLAPSE_SHADE_BUF is None:
        _COLLAPSE_SHADE_BUF = pygame.Surface((W, H), pygame.SRCALPHA)
    shade = _COLLAPSE_SHADE_BUF
    shade.fill((28, 10, 38, 44 if st.collapse_phase == "active" else 30))
    for x in range(-H, W, 64):
        pygame.draw.line(shade, (255, 160, 207, 20), (x, H), (x + H, 0), 1)
    pygame.draw.circle(shade, (0, 0, 0, 0), (int(round(cx)), int(round(cy))),
                       int(round(rad)))
    screen.blit(shade, (0, 0))
    # 圈内微光与呼吸描边只画在安全区局部小画布内
    pad = 36
    lrad = int(round(rad)) + pad
    size = lrad * 2 + 2
    local = pygame.Surface((size, size), pygame.SRCALPHA)
    lc = lrad + 1
    pygame.draw.circle(local, with_alpha(SAFE_GREEN, 15 + int(10 * pulse)),
                       (lc, lc), int(round(rad)))
    edge_col = mix(SAFE_GREEN, PRAISE_GOLD, 0.25 + 0.35 * pulse)
    if outside:
        edge_col = PRAISE_GOLD
        pr = rad + 7 + 14 * pulse
        pygame.draw.circle(local, with_alpha(PRAISE_GOLD,
                                             int(170 * (1.0 - pulse * 0.55))),
                           (lc, lc), int(round(pr)), 3)
    pygame.draw.circle(local, with_alpha(edge_col, 230),
                       (lc, lc), int(round(rad)), 4)
    dashed_circle(local, with_alpha(mix(SAFE_GREEN, WHITE, 0.2), 150),
                  lc, lc, rad - 12, 12, 8, 2, 150)
    if outside:
        for a in (0.0, math.pi / 2.0, math.pi, math.pi * 1.5):
            ux, uy = math.cos(a), math.sin(a)
            tip = (lc + ux * (rad - 26), lc + uy * (rad - 26))
            base = rad - 54
            px, py = -uy * 11, ux * 11
            pts = [(tip[0], tip[1]),
                   (lc + ux * base - px, lc + uy * base - py),
                   (lc + ux * base + px, lc + uy * base + py)]
            pygame.draw.polygon(local, with_alpha(PRAISE_GOLD, 220), pts)
    screen.blit(local, (int(round(cx - lc)), int(round(cy - lc))))
    if outside:
        label = "进入安全区 / 剪 pro 链打断"
        size = 21
        tw = text_w(label, size)
        box = pygame.Rect(int(cx - tw / 2 - 18), int(cy - 20),
                          int(tw + 36), 40)
        pygame.draw.rect(screen, (18, 12, 26), box, border_radius=8)
        pygame.draw.rect(screen, with_alpha(PRAISE_GOLD, 190), box, 1,
                         border_radius=8)
        blit_text(screen, label, (cx, cy - 1), size, (255, 245, 221),
                  bold=True, anchor="center", shadow=1)


def _draw_quality_vignette(screen, b, q, t):
    """低画质/归零掉血：预烘焙两档边缘暗角缓存，零每帧全屏重绘。"""
    crash = float(getattr(b, "crash_t", 0.0) or 0.0) >= 0.8
    if q >= 50.0 and not crash:
        return
    tier = 2 if (q < 25.0 or crash) else 1
    ckey = (tier, bool(crash))
    layer = _QUALITY_VIGNETTE_CACHE.get(ckey)
    if layer is None:
        color = (mix(WARNING_RED, PURPLE, 0.3) if crash
                 else mix(PRAISE_PINK, PRO_COLOR, 0.3))
        edge = 132 if tier >= 2 else 104
        max_a = 82 if tier >= 2 else 48
        layer = pygame.Surface((W, H), pygame.SRCALPHA)
        for i in range(0, edge, 2):
            fall = (1.0 - i / float(edge)) ** 1.8
            a = max(0, int(max_a * fall))
            if a <= 0:
                continue
            col = with_alpha(color, a)
            pygame.draw.line(layer, col, (0, i), (W, i), 1)
            pygame.draw.line(layer, col, (0, H - 1 - i), (W, H - 1 - i), 1)
            pygame.draw.line(layer, col, (i, 0), (i, H), 1)
            pygame.draw.line(layer, col, (W - 1 - i, 0), (W - 1 - i, H), 1)
        if pygame.display.get_surface() is not None:
            try:
                layer = layer.convert_alpha()
            except Exception:
                pass
        _QUALITY_VIGNETTE_CACHE[ckey] = layer
    screen.blit(layer, (0, 0))


def draw_screen_fx(screen, b, t_now=0.0, offset=(0, 0)):
    """屏幕层的极其猫画质/安全区表现；必须画在 HUD 之前、世界之后。"""
    st = _state(b)
    if st is None or not getattr(st, "active", False):
        return
    ox, oy = offset
    if st.collapse_active:
        _draw_collapse_overlay(screen, b, st, ox, oy, t_now)
    if st.pull_active:
        _draw_pull_lines(screen, b, st, ox, oy, t_now)
    _draw_quality_vignette(screen, b, float(b.quality()), t_now)


def _draw_flash_telegraphs(surf, st, ox, oy, t):
    fn = st.flash
    if fn is None or not getattr(fn, "alive", False) or fn.data.get("twin_downed"):
        return
    kind = str(st.flash_action or "")
    if not kind:
        return
    phase = str(st.flash_action_phase or "")
    if phase == "dash":
        # 冲刺中的亮尾：方向读取真实 from/aim。
        x, y = fn.x + ox, fn.y + oy
        ax, ay = st.flash_action_aim_x + ox, st.flash_action_aim_y + oy
        dx, dy = ax - x, ay - y
        d = math.hypot(dx, dy) or 1.0
        _arrow_head(surf, with_alpha(WARNING_ORANGE, 150), (x, y),
                    dx / d, dy / d, 44, 20)
        return
    if phase not in ("windup", "slash_followup"):
        return
    if kind == "dash":
        ax, ay = st.flash_action_from_x + ox, st.flash_action_from_y + oy
        bx, by = st.flash_action_aim_x + ox, st.flash_action_aim_y + oy
        dx, dy = bx - ax, by - ay
        dist = math.hypot(dx, dy)
        if dist < 2:
            return
        ux, uy = dx / dist, dy / dist
        nx, ny = -uy, ux
        half = ws(62) / 2.0
        pts = [(ax + nx * half, ay + ny * half),
               (bx + nx * half, by + ny * half),
               (bx - nx * half, by - ny * half),
               (ax - nx * half, ay - ny * half)]
        pygame.draw.polygon(surf, with_alpha(WARNING_ORANGE, 28), pts)
        for a, c in zip(pts, pts[1:] + pts[:1]):
            pygame.draw.line(surf, with_alpha(WARNING_ORANGE, 180),
                             a, c, 3)
        # 中轴虚线和方向箭头。
        dashed_line(surf, WARNING_ORANGE, (ax, ay), (bx, by), 15, 11, 2, 110)
        _arrow_head(surf, with_alpha(WARNING_ORANGE, 225),
                    (bx + ux * 12, by + uy * 12), ux, uy, 30, 19)
        for k in range(1, 4):
            d = dist * k / 4.0
            cx, cy = ax + ux * d, ay + uy * d
            pygame.draw.line(surf, with_alpha(WARNING_ORANGE, 100),
                             (cx + nx * half * 0.55, cy + ny * half * 0.55),
                             (cx + ux * 11, cy + uy * 11), 2)
            pygame.draw.line(surf, with_alpha(WARNING_ORANGE, 100),
                             (cx - nx * half * 0.55, cy - ny * half * 0.55),
                             (cx + ux * 11, cy + uy * 11), 2)
    elif kind == "pounce":
        cx, cy = st.flash_action_aim_x + ox, st.flash_action_aim_y + oy
        rad = ws(85)
        frac = clamp(st.flash_action_t / max(st.flash_action_total, 0.01),
                     0.0, 1.0)
        glow(surf, cx, cy, rad * 1.4, WARNING_ORANGE, 0.14)
        pygame.draw.circle(surf, with_alpha(WARNING_ORANGE, 24),
                           (int(cx), int(cy)), int(rad))
        dashed_circle(surf, WARNING_ORANGE, cx, cy, rad, 10, 7, 3, 180)
        # 内圈收缩表示落点收束；外圈始终是实际半径。
        inner = rad * (0.30 + 0.68 * frac)
        pygame.draw.circle(surf, with_alpha(WARNING_ORANGE, 180),
                           (int(cx), int(cy)), int(inner), 2)
        _arc(surf, WARNING_ORANGE, cx, cy, rad + 8, frac, 3)
        for ang in (0.0, math.pi / 2, math.pi, math.pi * 1.5):
            ux, uy = math.cos(ang), math.sin(ang)
            pygame.draw.line(surf, with_alpha(WARNING_ORANGE, 140),
                             (cx + ux * (rad - 11), cy + uy * (rad - 11)),
                             (cx + ux * (rad + 9), cy + uy * (rad + 9)), 2)
        pygame.draw.circle(surf, with_alpha(WARNING_ORANGE, 230),
                           (int(cx), int(cy)), 4)
    elif kind == "slash":
        cx, cy = (st.flash_action_from_x + ox, st.flash_action_from_y + oy)
        aim_ang = math.atan2(st.flash_action_aim_y - st.flash_action_from_y,
                             st.flash_action_aim_x - st.flash_action_from_x)
        half = math.pi / 4.0
        radius = ws(125)
        pts = _sector_points(cx, cy, radius, aim_ang - half, aim_ang + half)
        pg = WARNING_ORANGE if phase == "windup" else (255, 174, 148)
        pygame.draw.polygon(surf, with_alpha(pg, 30 if phase == "windup" else 46),
                            pts)
        for a, b in zip(pts[1:-1], pts[2:]):
            pygame.draw.line(surf, with_alpha(pg, 150), a, b, 2)
        pygame.draw.line(surf, with_alpha(pg, 190), (cx, cy), pts[1], 3)
        pygame.draw.line(surf, with_alpha(pg, 190), (cx, cy), pts[-1], 3)
        # 三道爪痕沿扇形内缘弯过去。
        for k in (-0.20, 0.0, 0.20):
            rr = radius * (0.58 + 0.13 * (1 if k > 0 else 0))
            aa = aim_ang + k
            _arc(surf, with_alpha(pg, 165), cx, cy, rr, 0.24, 3,
                 start=aa - 0.12)
        if phase == "slash_followup":
            _arc(surf, with_alpha(pg, 210), cx, cy, radius + 4,
                 clamp(st.flash_action_t / 0.3, 0.0, 1.0), 2, start=aim_ang - 0.2)


def _draw_pro_telegraphs(surf, b, st, ox, oy, t):
    pn = st.pro
    if pn is None or not getattr(pn, "alive", False) or pn.data.get("twin_downed"):
        return
    action = str(st.pro_action or "")
    cx, cy = pn.x + ox, pn.y + oy
    if action == "ring":
        total = max(float(st.pro_action_total or 0.75), 0.01)
        frac = clamp(st.pro_action_t / total, 0.0, 1.0)
        ang0 = float(getattr(b, "time", 0.0)) * 0.25
        ring_r = max(float(pn.r) + 34.0, _art_reach(pn) + 24.0)
        glow(surf, cx, cy, ring_r * 1.7, PRO_COLOR, 0.12)
        # 外扩预警圈：提前占位，实际缺口按 A 的开火角度留。
        for k in range(2):
            rr = ring_r + (1.0 - frac) * 18 + k * 7
            _arc(surf, with_alpha(PRO_COLOR, 110 - k * 35), cx, cy, rr,
                 frac, 2, start=ang0)
        for i in range(12):
            if i in (0, 6):
                continue
            ang = ang0 + i * math.tau / 12.0
            ux, uy = math.cos(ang), math.sin(ang)
            x0, y0 = cx + ux * (pn.r + 9), cy + uy * (pn.r + 9)
            x1, y1 = cx + ux * (ring_r + 35), cy + uy * (ring_r + 35)
            pygame.draw.line(surf, with_alpha(PRO_COLOR, 140),
                             (x0, y0), (x1, y1), 2)
            pygame.draw.circle(surf, with_alpha(PRO_COLOR, 210),
                               (int(cx + ux * ring_r), int(cy + uy * ring_r)),
                               3, 1)
        # 两个缺口用薄荷色括号标记：它们与真实开火角度同相位。
        gap = math.tau / 12.0
        for base in (ang0, ang0 + math.pi):
            a0, a1 = base - gap * 0.64, base + gap * 0.64
            pts = _sector_points(cx, cy, ring_r + 5, a0, a1, 14)
            for a, b_ in zip(pts[1:-1], pts[2:]):
                pygame.draw.line(surf, with_alpha(SAFE_GREEN, 215), a, b_, 4)
            for aa in (a0, a1):
                bx, by = cx + math.cos(aa) * ring_r, cy + math.sin(aa) * ring_r
                px, py = -math.sin(aa), math.cos(aa)
                pygame.draw.line(surf, SAFE_GREEN,
                                 (bx - px * 7, by - py * 7),
                                 (bx + px * 7, by + py * 7), 3)
    elif action == "praise":
        px, py = b.player_node.x, b.player_node.y
        dist = math.hypot(px - pn.x, py - pn.y)
        reach = clamp(dist + ws(25), ws(180), ws(560))
        ang = math.atan2(py - pn.y, px - pn.x)
        half = math.radians(28.0)
        # 外层先画、内层后画；粉→金的同心波只做位置提示，实际伤害以弹体为准。
        bands = 5
        for k in range(bands):
            r0 = reach * (0.12 + 0.88 * k / bands)
            r1 = reach * (0.12 + 0.88 * (k + 1) / bands)
            col = mix(PRAISE_PINK, PRAISE_GOLD, k / max(1, bands - 1))
            band_pts = [(cx + math.cos(ang - half) * r0,
                         cy + math.sin(ang - half) * r0)]
            # 一个渐变扇形带（用完整多边形覆盖也可以；透明度由外向内递增）。
            band_pts += [(cx + math.cos(ang - half + 2 * half * i / 12) * r0,
                          cy + math.sin(ang - half + 2 * half * i / 12) * r0)
                         for i in range(13)]
            band_pts += [(cx + math.cos(ang + half) * r1,
                          cy + math.sin(ang + half) * r1)]
            band_pts += [(cx + math.cos(ang - half + 2 * half * i / 12) * r1,
                          cy + math.sin(ang - half + 2 * half * i / 12) * r1)
                         for i in range(12, -1, -1)]
            pygame.draw.polygon(surf, with_alpha(col, 24 + k * 7), band_pts)
        # 边界线 & 波纹弧。
        for off in (-half, half):
            pygame.draw.line(surf, with_alpha(PRAISE_PINK, 210), (cx, cy),
                             (cx + math.cos(ang + off) * reach,
                              cy + math.sin(ang + off) * reach), 3)
        _arc(surf, with_alpha(PRAISE_GOLD, 190), cx, cy, reach,
             2 * half / math.tau, 2, start=ang - half)
        for k in range(2):
            rr = reach * (0.45 + 0.22 * k)
            _arc(surf, with_alpha(PRAISE_GOLD, 90), cx, cy, rr,
                 2 * half / math.tau, 2, start=ang - half)
        # 小“闪光符号”：只表达赞美，不伪造第二个弹道。
        for k in range(3):
            a = ang - half + (k + 1) * half * 2 / 4
            rr = reach * 0.62
            bx, by = cx + math.cos(a) * rr, cy + math.sin(a) * rr
            for aa in (0, math.pi / 2):
                dx, dy = math.cos(aa) * 6, math.sin(aa) * 6
                pygame.draw.line(surf, with_alpha(PRAISE_GOLD, 150),
                                 (bx - dx, by - dy), (bx + dx, by + dy), 1)


def _draw_downed_ground(surf, b, st, ox, oy, t):
    who = st.downed_who
    if who is None:
        return
    downed = st.flash if who == "flash" else st.pro
    survivor = st.pro if who == "flash" else st.flash
    if downed is None:
        return
    x, y = downed.x + ox, downed.y + oy
    if st.rewind_t > 0.0:
        frac = 1.0 - clamp(st.rewind_t / max(TWIN_REWIND_S, 1e-6), 0.0, 1.0)
        _ring_rewind(surf, x, y, downed.r, survivor, ox, oy, frac, t)
        return
    if st.rebuild_total_t <= 0.0:
        return
    rad = ws(220)
    col = PRO_COLOR if who == "flash" else FLASH_COLOR
    frac = clamp(st.rebuild_t / max(st.rebuild_total_t, 1e-6), 0.0, 1.0)
    if st.rebuild_paused:
        col = AMBER
        pulse = 0.5 + 0.5 * math.sin(t * 8.0)
        glow(surf, x, y, rad * 1.18, col, 0.10 + 0.06 * pulse)
        # 暂停半径：超过这个圈，flash 不会继续计时。
        dashed_circle(surf, col, x, y, ws(TWIN_BUILD_PAUSE_RADIUS), 12, 8,
                      2, int(110 + 70 * pulse))
    else:
        glow(surf, x, y, rad * 1.16, col, 0.09)
    pygame.draw.circle(surf, with_alpha(col, 12),
                       (int(x), int(y)), int(rad))
    pygame.draw.circle(surf, with_alpha(col, 70),
                       (int(x), int(y)), int(rad), 1)
    dashed_circle(surf, col, x, y, rad, 13, 8, 2, 86)
    _arc(surf, with_alpha(col, 230), x, y, rad - 2, frac, 8)
    _arc(surf, with_alpha(mix(col, WHITE, 0.55), 220), x, y, rad - 2,
         max(0.0, frac - 0.015), 2)
    for i in range(24):
        a = -math.pi / 2 + i * math.tau / 24.0
        on = i / 24.0 < frac
        aa = int(120 if on else 45)
        r1 = rad + 9
        pygame.draw.line(surf, with_alpha(col, aa),
                         (x + math.cos(a) * r1, y + math.sin(a) * r1),
                         (x + math.cos(a) * (r1 + 6),
                          y + math.sin(a) * (r1 + 6)), 2)
def _ring_rewind(surf, x, y, r, survivor, ox, oy, frac, t):
    col = AMBER
    glow(surf, x, y, r * 3.4, col, 0.14)
    rad = r + 34.0 * (1.0 - 0.35 * frac)
    dashed_circle(surf, col, x, y, rad, 8, 6, 3, 170)
    _arc(surf, with_alpha(col, 230), x, y, rad + 7, frac, 4)
    # 拉向存活者的回卷轨迹：起点虚、终点亮。
    if survivor is not None and getattr(survivor, "alive", False):
        tx, ty = survivor.x + ox, survivor.y + oy
        dashed_line(surf, col, (x, y), (tx, ty), 8, 8, 2, 105)
        ux, uy = x + (tx - x) * frac, y + (ty - y) * frac
        glow(surf, ux, uy, 20, SHIELD_COLOR, 0.50)
        pygame.draw.circle(surf, SHIELD_COLOR, (int(ux), int(uy)), 4)


def _draw_death_fx(surf, b, ox, oy, t):
    m = _UI_MEMO.get(b)
    if not m:
        return
    until = float(m.get("death_until", -1.0))
    if t >= until:
        return
    c = m.get("death_center")
    if not c:
        return
    cx = (c[0] + c[2]) * 0.5 + ox
    cy = (c[1] + c[3]) * 0.5 + oy
    dur = 2.0
    age = clamp(dur - (until - t), 0.0, dur)
    frac = clamp(age / dur, 0.0, 1.0)
    alpha = int(230 * (1.0 - frac) ** 1.4)
    glow(surf, cx, cy, 300, ROUTER_COLOR, 0.12 * (1.0 - frac))
    for k in range(4):
        rr = 28 + frac * (210 + k * 52)
        pygame.draw.circle(surf, with_alpha(ROUTER_COLOR, max(0, alpha // (k + 2))),
                           (int(cx), int(cy)), int(rr), 2)
    # 向外散开的碎星/数据片。
    for i in range(16):
        a = i * math.tau / 16.0 + (i % 3) * 0.18
        rr = 30 + frac * (230 + (i % 5) * 34)
        px, py = cx + math.cos(a) * rr, cy + math.sin(a) * rr
        col = GOLD if i % 2 else (FLASH_PINK if i % 3 else CYAN)
        size = max(1, int(5 * (1.0 - frac * 0.6)))
        if size > 0:
            pygame.draw.rect(surf, with_alpha(col, max(0, alpha)),
                             (int(px - size), int(py - size), size * 2, size * 2), 1)
    # 中央的裂隙亮线。台词由 _draw_dialogue 负责。
    if alpha > 40:
        _arc(surf, with_alpha(WHITE, min(220, alpha)), cx, cy, 96,
             0.72, 2, start=-math.pi / 2)
        _arc(surf, with_alpha(GOLD, min(220, alpha)), cx, cy, 105,
             0.32, 2, start=math.pi * 0.4)


def _draw_revive_fx(surf, b, st, ox, oy, t_now):
    m = _UI_MEMO.get(b)
    if not m:
        return
    until = float(m.get("revive_until", -1.0))
    if t_now >= until:
        return
    age = 0.55 - (until - t_now)
    frac = clamp(age / 0.55, 0.0, 1.0)
    alpha = int(235 * (1.0 - frac) ** 1.1)
    if alpha <= 2:
        return
    for n in (st.flash, st.pro):
        if n is None or not getattr(n, "alive", False):
            continue
        x, y = n.x + ox, n.y + oy
        r = max(12.0, float(n.r))
        rr = max(r + 8.0, _art_reach(n) + 4.0) + frac * 38.0
        col = FLASH_COLOR if n.kind == TWIN_FLASH else PRO_COLOR
        glow(surf, x, y, rr * 2.6, SHIELD_COLOR, 0.18 * (1.0 - frac))
        pygame.draw.circle(surf, with_alpha(SHIELD_COLOR, alpha),
                           (int(x), int(y)), int(rr), 3)
        for k in range(4):
            a = k * math.pi / 2.0 + frac * 2.4
            bx, by = x + math.cos(a) * rr, y + math.sin(a) * rr
            pygame.draw.line(surf, with_alpha(col, alpha),
                             (bx - 5, by), (bx + 5, by), 2)
            pygame.draw.line(surf, with_alpha(col, alpha),
                             (bx, by - 5), (bx, by + 5), 2)


# ---------------------------------------------------------------- 世界入口
def draw_world(surf, b, ox, oy, t_now=0.0):
    """在引用边/节点之下画地面预警、断链读条和构建圈。"""
    st = _state(b)
    if st is None:
        return
    _observe(b, st, t_now)
    if not st.active:
        _draw_death_fx(surf, b, ox, oy, t_now)
        return
    if st.flash is None or st.pro is None:
        return
    _draw_missing_links(surf, st, ox, oy)
    _draw_rage_floor(surf, st, ox, oy, t_now)
    if st.synergy_active:
        _draw_synergy_floor(surf, b, st, ox, oy, t_now, b.player_node)
    _draw_flash_telegraphs(surf, st, ox, oy, t_now)
    _draw_pro_telegraphs(surf, b, st, ox, oy, t_now)
    if st.downed_who is not None:
        _draw_downed_ground(surf, b, st, ox, oy, t_now)


def draw_bullet_overlay(surf, b, p, x, y, t_now=0.0):
    """双子弹体的轻量 overlay；不改 A 的弹体坐标/颜色/命中。"""
    st = _state(b)
    if st is None or not st.active:
        return
    if bool(getattr(p, "praise", False)):
        # 赞美波：在真实弹体上叠粉金弧光，不画假范围；伤害=0 用粉色区分。
        r = max(6.0, float(p.r))
        for k in range(2):
            rr = r + 8 + k * 7
            pygame.draw.circle(surf, with_alpha(PRAISE_PINK, 130 - k * 35),
                               (int(x), int(y)), int(rr), 1)
            pygame.draw.arc(surf, with_alpha(PRAISE_GOLD, 155 - k * 35),
                            (int(x - rr), int(y - rr),
                             int(rr * 2), int(rr * 2)),
                            0.07 + k * 0.7, 2.24 + k * 0.7, 2)
        glow(surf, x, y, r * 4.6, PRAISE_PINK, 0.38)
        # 小的四角闪点，不扩大视觉碰撞。
        for a in (0.4, 2.5, 4.4):
            px, py = x + math.cos(a) * (r + 3), y + math.sin(a) * (r + 3)
            pygame.draw.line(surf, with_alpha(PRAISE_GOLD, 190),
                             (px - 3, py), (px + 3, py), 1)
            pygame.draw.line(surf, with_alpha(PRAISE_GOLD, 190),
                             (px, py - 3), (px, py + 3), 1)
    elif tuple(p.color) == GOLD:
        # 上下文扇弹：金色楔形小弹，按真实速度方向旋转。
        r = max(4.0, float(p.r))
        ang = math.atan2(p.vy, p.vx)
        ux, uy = math.cos(ang), math.sin(ang)
        nx, ny = -uy, ux
        pts = [(x + ux * r * 1.85, y + uy * r * 1.85),
               (x - ux * r * 0.90 + nx * r * 0.78,
                y - uy * r * 0.90 + ny * r * 0.78),
               (x - ux * r * 0.28, y - uy * r * 0.28),
               (x - ux * r * 0.90 - nx * r * 0.78,
                y - uy * r * 0.90 - ny * r * 0.78)]
        pygame.draw.polygon(surf, (36, 27, 18), pts)
        pygame.draw.polygon(surf, PRO_GOLD, pts, 1)
        glow(surf, x, y, r * 4.6, PRO_GOLD, 0.26)
    elif tuple(p.color) == MAGENTA and st.pro_action == "":
        # 思考护身环的弹：菱形紫环，不遮挡真实缺口。
        r = max(4.0, float(p.r))
        pts = [(x, y - r * 1.35), (x + r * 1.1, y), (x, y + r * 1.35),
               (x - r * 1.1, y)]
        pygame.draw.polygon(surf, (29, 22, 38), pts)
        pygame.draw.polygon(surf, PRO_COLOR, pts, 2)
        glow(surf, x, y, r * 4.6, PRO_COLOR, 0.28)


# ---------------------------------------------------------------- 顶栏 HUD
def _fork_preview(st):
    if st.downed_who is None:
        return None
    tier = min(int(st.revive_tier or 0) + 1, 2)
    new_max = float(st.base_max_hp) * float(TWIN_REVIVE_SCALES[tier])
    downed = st.flash if st.downed_who == "flash" else st.pro
    survivor = st.pro if st.downed_who == "flash" else st.flash
    if downed is None or survivor is None:
        return None
    pre_hp = max(0.0, float(survivor.hp))
    now_shield = float(survivor.data.get("shield_hp", 0.0) or 0.0)
    shield = min(45.0, now_shield + max(0.0, pre_hp - new_max))
    survivor_after = min(pre_hp, new_max)
    revive_hp = min(new_max, max(new_max * 0.45, pre_hp * 0.60))
    return {
        "downed": st.downed_who, "new_max": new_max,
        "revive_hp": revive_hp, "survivor_hp": survivor_after,
        "survivor_before": pre_hp, "shield": shield,
    }


def _hud_state_text(st):
    if st.downed_who is not None:
        if st.rebuild_paused:
            return "内存分叉 · 暂停", AMBER
        return "内存分叉", AMBER
    state = st.link_state
    if state == "synced":
        return ("协同 ×%.2f · flash 护航 ×%.2f"
                % (TWIN_SYNCED_MULT, TWIN_FLASH_GUARD_MULT)), CYAN
    if state == "desynced":
        if not st.head_flash_alive:
            return "失衡 · 幻觉 %.1fs" % max(0.0, st.head_flash_restore_t), AMBER
        if not st.head_pro_alive:
            return "失衡 · 断思 %.1fs" % max(0.0, st.head_pro_restore_t), AMBER
        return "失衡", AMBER
    if state == "split":
        return "易伤 ×%.2f" % TWIN_SPLIT_VULN, WARNING_RED
    if state == "rebuilding_link":
        return "路由重铸 %.1fs" % max(0.0, st.link_rebuild_t), ROUTER_COLOR
    return "路由离线", DIM


def _status_badge(screen, x, y, text, color, anchor="topleft", size=13):
    return blit_text(screen, text, (x, y), size, color, anchor=anchor,
                     shadow=1, bold=True)


def hud_status_parts(st):
    """Boss 顶栏右侧徽标：状态 + 复活次数 + 真实画质污染/净化/亢奋。"""
    state_text, state_col = _hud_state_text(st)
    parts = [("%s   ·   复活 %d/2" % (state_text, int(st.revives_left)),
              state_col)]
    try:
        penalty = max(0.0, float(getattr(st, "praise_penalty", 0.0) or 0.0))
    except (TypeError, ValueError):
        penalty = 0.0
    if penalty > 0.0:
        parts.append(("   ·   画质污染 -%d（剪 pro 链净化）"
                      % int(round(penalty)), PRAISE_PINK))
    try:
        immune = max(0.0, float(getattr(st, "quality_immune_t", 0.0) or 0.0))
    except (TypeError, ValueError):
        immune = 0.0
    if immune > 0.0:
        parts.append(("   ·   画质净化 %.1fs" % immune, SAFE_GREEN))
    if int(getattr(st, "rage_tier", 0) or 0) >= 1:
        parts.append(("   ·   过拟合亢奋", WARNING_RED))
    return parts


def draw_quality_link(screen, b, x, y, w, h, q):
    """给右上 QUAL 条叠脉冲外框与粉色污染斜线（#346）。"""
    st = _state(b)
    if st is None:
        return
    try:
        penalty = max(0.0, float(getattr(st, "praise_penalty", 0.0) or 0.0))
    except (TypeError, ValueError):
        penalty = 0.0
    if not (getattr(st, "active", False) or penalty > 0.0):
        return
    t = float(getattr(b, "time", 0.0) or 0.0)
    pulse = 0.5 + 0.5 * math.sin(t * 7.5)
    immune = float(getattr(st, "quality_immune_t", 0.0) or 0.0)
    if immune > 0.0 and penalty <= 0.0:
        edge = mix(SAFE_GREEN, WHITE, 0.14 + 0.3 * pulse)
    else:
        edge = mix(PRAISE_PINK, PRAISE_GOLD, 0.25 + 0.45 * pulse)
    rect = pygame.Rect(int(x) - 4, int(y) - 4, int(w) + 8, int(h) + 8)
    pygame.draw.rect(screen, edge, rect, 2, border_radius=4)
    if penalty > 0.0:
        q0 = max(0.0, min(100.0, float(q)))
        q1 = max(q0, min(100.0, q0 + penalty))
        if q1 - q0 > 0.5:
            seg = pygame.Rect(int(round(x + w * q0 / 100.0)), int(y),
                              max(1, int(round(w * (q1 - q0) / 100.0))),
                              int(h))
            _hatch_rect(screen, seg, PRAISE_PINK, alpha=145, step=6,
                        fill=(84, 23, 45, 105))
            pygame.draw.rect(screen, PRAISE_GOLD, seg, 1)


def draw_crash_bar_fx(screen, b, rects):
    """crash_t >= 0.8s：给 HP / QUAL 条加同步红闪外框。"""
    if float(getattr(b, "crash_t", 0.0) or 0.0) < 0.8:
        return
    t = float(getattr(b, "time", 0.0) or 0.0)
    pulse = 0.5 + 0.5 * math.sin(t * 11.0)
    col = mix(WARNING_RED, (255, 232, 212), 0.18 + 0.48 * pulse)
    for x, y, w, h in rects:
        pygame.draw.rect(screen, col, (int(x) - 4, int(y) - 4,
                                       int(w) + 8, int(h) + 8), 2,
                         border_radius=4)


def _draw_hp_slot(screen, x, y, w, h, n, st, side, preview):
    col = FLASH_COLOR if side == "flash" else PRO_COLOR
    base = max(1.0, float(st.base_max_hp))
    shared = max(0.0, float(st.shared_max_hp))
    hp = max(0.0, float(getattr(n, "hp", 0.0) or 0.0))
    alive = bool(getattr(n, "alive", False))
    bar = pygame.Rect(int(x), int(y), int(w), int(h))
    pygame.draw.rect(screen, (15, 16, 23), bar, border_radius=2)
    # 血量主体：固定长度按初始 280 算，复活后的上限收缩在右侧留下击毁区。
    fw = int(round(w * clamp(hp / base, 0.0, 1.0)))
    if fw > 0 and alive:
        pygame.draw.rect(screen, col, (x, y, fw, h), border_radius=2)
        pygame.draw.line(screen, mix(col, WHITE, 0.42),
                         (x + 2, y + 2), (max(x + 2, x + fw - 2), y + 2), 1)
        # 主体高光分两段，读起来像分叉/算力条，而非普通红血条。
        for k in range(3):
            px = x + fw - 10 - k * 16
            if px > x + 4:
                pygame.draw.line(screen, dim(col, 0.42),
                                 (px, y + 4), (px, y + h - 4), 1)
    # 永久损毁区：尾部的灰斜线，永不擦掉；只按 shared_max_hp 决定起点。
    lost_x = int(round(x + w * clamp(shared / base, 0.0, 1.0)))
    if lost_x < x + w:
        _hatch_rect(screen, pygame.Rect(lost_x, y, x + w - lost_x, h),
                    (188, 190, 198), 75, 7, fill=(22, 22, 27, 150))
        pygame.draw.line(screen, with_alpha(WHITE, 110),
                         (lost_x, y), (lost_x, y + h), 2)
        # 断裂边线的小刻痕。
        for k in range(3):
            yy = y + 3 + k * max(1, h // 3)
            pygame.draw.line(screen, with_alpha(WHITE, 80),
                             (lost_x - 2, yy), (lost_x + 3, yy + 2), 1)
    # 超出部分转化的临时护盾：只叠独立亮描边，不覆盖/擦除损毁区。
    if alive:
        sh = float(n.data.get("shield_hp", 0.0) or 0.0)
        sh_t = float(n.data.get("twin_shield_t", 0.0) or 0.0)
        if sh > 0.01 and sh_t > 0.0:
            sx0 = int(round(x + w * clamp(hp / base, 0.0, 1.0)))
            sx1 = int(round(x + w * clamp((hp + min(45.0, sh)) / base,
                                          0.0, 1.0)))
            if sx1 > sx0:
                pygame.draw.rect(screen, with_alpha(SHIELD_COLOR, 225),
                                 (sx0, y - 1, sx1 - sx0, 3))
                pygame.draw.line(screen, with_alpha(SHIELD_COLOR, 170),
                                 (sx0, y + h - 1), (sx1, y + h - 1), 1)
                _dotted_v(screen, SHIELD_COLOR, sx1, y, y + h,
                          3, 3, 1, 180)
    pygame.draw.rect(screen, dim(col, 0.38), bar, 1, border_radius=2)
    if preview is not None:
        new_max = preview["new_max"]
        # 预告：下一档上限、复活 HP 与存活者血量用虚线记号表示。
        nx = int(round(x + w * clamp(new_max / base, 0.0, 1.0)))
        _dotted_v(screen, ROUTER_COLOR, nx, y - 2, y + h + 2, 4, 3, 1, 155)
        pred = (preview["revive_hp"] if side == preview["downed"]
                else preview["survivor_hp"])
        px = int(round(x + w * clamp(pred / base, 0.0, 1.0)))
        if 0 <= px <= x + w:
            pygame.draw.polygon(screen, ROUTER_COLOR,
                                [(px, y - 4), (px - 4, y - 10),
                                 (px + 4, y - 10)])
            _dotted_v(screen, ROUTER_COLOR, px, y, y + h, 3, 3, 1, 100)
            pygame.draw.line(screen, with_alpha(ROUTER_COLOR, 180),
                             (px, y + h + 1), (px, y + h + 6), 1)
    return alive


def draw_hud(screen, b, bx, bw):
    """正式双血条：共用初始刻度、独立当前 HP、损毁区、护盾与分叉预告。"""
    st = _state(b)
    if st is None or not st.active:
        return
    if st.flash is None or st.pro is None:
        return
    # 标题与状态徽标
    blit_text(screen, "！？极其猫？！", (bx, 151), 19, GOLD, bold=True,
              shadow=2)
    cur_x = bx + bw
    for text, color in reversed(hud_status_parts(st)):
        used = _status_badge(screen, cur_x, 153, text, color,
                             anchor="topright", size=13)
        cur_x = used.x

    preview = _fork_preview(st)
    rows = (("flash", st.flash, 180), ("pro", st.pro, 224))
    for side, n, top in rows:
        col = FLASH_COLOR if side == "flash" else PRO_COLOR
        name = "极其猫：flash" if side == "flash" else "极其猫：pro"
        blit_text(screen, name, (bx, top), 12, col, bold=True)
        # 右侧 HP 文本：包含临时护盾的独立提示。
        hp_txt = "%d / %d" % (int(round(max(0.0, n.hp))),
                              int(round(max(0.0, n.max_hp))))
        if not getattr(n, "alive", False):
            hp_txt = "DEAD"
        if getattr(n, "alive", False):
            sh = float(n.data.get("shield_hp", 0.0) or 0.0)
            if sh > 0.01 and float(n.data.get("twin_shield_t", 0.0) or 0.0) > 0.0:
                hp_txt += "   + 护盾 %d" % int(round(sh))
        blit_text(screen, hp_txt, (bx + bw, top), 12, WHITE,
                  anchor="topright", mono=False)
        _draw_hp_slot(screen, bx, top + 17, bw, 15, n, st, side, preview)

    if preview is not None:
        side = preview["downed"]
        other = "pro" if side == "flash" else "flash"
        txt = ("分叉预告   新上限 %d   ·   %s 复活 %d   ·   %s 存活 %d"
               % (int(round(preview["new_max"])), side,
                  int(round(preview["revive_hp"])), other,
                  int(round(preview["survivor_hp"]))))
        if preview["shield"] > 0.5:
            txt += " + 护盾 %d" % int(round(preview["shield"]))
        blit_text(screen, txt, (bx, 270), 11, ROUTER_COLOR)
        if st.simultaneous_window_t > 0.0:
            blit_text(screen, "同时击倒窗口 %.1fs" % st.simultaneous_window_t,
                      (bx + bw, 270), 11, AMBER, anchor="topright")


# ---------------------------------------------------------------- 世界标注
def _draw_router_status(surf, st, sn, x, y, t):
    r = max(12.0, float(sn.r))
    label_col = ROUTER_COLOR
    state = str(st.link_state)
    blit_text(surf, "ROUTER ✦", (x, y + r * 1.35 + 8), 11,
              dim(ROUTER_COLOR, 0.88), anchor="midtop", shadow=1)
    if state == "desynced":
        remain = max(float(st.head_flash_restore_t or 0.0),
                     float(st.head_pro_restore_t or 0.0))
        col = FLASH_COLOR if not st.head_flash_alive else PRO_COLOR
        frac = clamp(remain / TWIN_SINGLE_RECOVER_S, 0.0, 1.0)
        pygame.draw.circle(surf, dim(col, 0.28), (int(x), int(y)),
                           int(r + 15), 1)
        _arc(surf, col, x, y, r + 15, frac, 4)
        blit_text(surf, "重连 %.1fs" % max(0.0, remain),
                  (x, y - r * 1.35 - 8), 13, col, anchor="midbottom",
                  shadow=1, bold=True)
    elif state == "split":
        if st.split_stun_t > 0.0:
            blit_text(surf, "僵直 %.1fs" % st.split_stun_t,
                      (x, y - r * 1.35 - 8), 13, WARNING_RED,
                      anchor="midbottom", shadow=1, bold=True)
        elif st.link_rebuild_t > 0.0:
            _draw_rebuild_clock(surf, x, y, r, st.link_rebuild_t,
                                TWIN_SPLIT_REBUILD_S, ROUTER_COLOR)
    elif state == "rebuilding_link":
        _draw_rebuild_clock(surf, x, y, r, st.link_rebuild_t,
                            TWIN_SPLIT_REBUILD_S, ROUTER_COLOR)


def _draw_rebuild_clock(surf, x, y, r, remain, total, col):
    frac = clamp(remain / max(float(total), 0.01), 0.0, 1.0)
    pygame.draw.circle(surf, dim(col, 0.28), (int(x), int(y)),
                       int(r + 15), 1)
    _arc(surf, col, x, y, r + 15, frac, 4)
    blit_text(surf, "重铸 %.1fs" % max(0.0, remain),
              (x, y - r * 1.35 - 8), 13, col, anchor="midbottom",
              shadow=1, bold=True)


def _status_tags(st, n, side):
    tags = []
    if n is None:
        return tags
    if n.data.get("twin_downed"):
        # 倒地者的倒计时统一画在圈/回卷轨迹旁，不再头顶重复一行。
        return []
    if st.split_stun_t > 0.0:
        tags.append(("僵直 %.1fs" % st.split_stun_t, WARNING_RED))
    elif float(getattr(n, "stun", 0.0) or 0.0) > 0.0:
        tags.append(("眩晕 %.1fs" % n.stun, AMBER))
    if side == "flash":
        if st.flash_hallucination:
            tags.append(("幻觉 · 锁旧坐标", AMBER))
        if st.flash_action and st.flash_action_phase == "windup":
            label = {"dash": "快反冲刺", "pounce": "闪现扑击",
                     "slash": "急躁爪击"}.get(st.flash_action, "攻击")
            tags.append(("%s %.1fs" % (label, st.flash_action_t),
                         WARNING_ORANGE))
        elif st.flash_action == "dash":
            tags.append(("快反冲刺", WARNING_ORANGE))
        elif st.flash_action_phase == "slash_followup":
            tags.append(("急躁爪击 · 二连", WARNING_ORANGE))
    else:
        if st.pro_thinking_blocked:
            tags.append(("断思 · 技能中断", AMBER))
        if st.pro_action == "ring":
            tags.append(("思考护身环 %.1fs" % st.pro_action_t, PRO_COLOR))
        elif st.pro_action == "praise":
            tags.append(("极其赞美 %.1fs" % st.pro_action_t, PRAISE_PINK))
    return tags


def _draw_cat_status(surf, st, n, side, ox, oy, t):
    x, y = n.x + ox, n.y + oy
    r = max(12.0, float(n.r))
    col = _cat_color(n, st)
    art = _art_object(n.kind)
    if art is not None:
        img, _ax, _ay = art
        top = _ay + 12.0
        bottom = img.get_height() - _ay + 8.0
        ring_r = max(r + 18.0, max(_ax, img.get_width() - _ax,
                                  _ay, img.get_height() - _ay) * 0.93)
    else:
        top = bottom = r
        ring_r = r + 18.0
    # 名字与脚下的定位标签：用颜色与血条一致的角色名，不另立世界血条。
    blit_text(surf, n.name, (x, y + bottom + (8 if art else 22)), 12,
              dim(col, 0.80),
              anchor="midtop", shadow=1)
    tags = _status_tags(st, n, side)
    for i, (text, color) in enumerate(tags):
        blit_text(surf, text, (x, y - top - (14 if art else 32) - i * 20),
                  13, color,
                  anchor="midbottom", shadow=1, bold=True)
    # 僵直环 / BIND 眩晕环：双断时是双方头顶的倒计时环。
    if n.data.get("twin_downed"):
        return
    remain = float(st.split_stun_t or 0.0)
    total = 3.0
    if remain > 0.0:
        idx = min(max(0, int(st.split_count or 1) - 1), 2)
        total = float(TWIN_SPLIT_STUN_S[idx])
    elif float(getattr(n, "stun", 0.0) or 0.0) > 0.0:
        remain = float(n.stun)
    if remain > 0.0:
        frac = clamp(remain / max(total, 0.01), 0.0, 1.0)
        colr = AMBER if remain <= total else GOLD
        pygame.draw.circle(surf, dim(colr, 0.22), (int(x), int(y)),
                           int(ring_r), 1)
        _arc(surf, colr, x, y, ring_r, frac, 4)
        for a in (0.0, math.pi / 2, math.pi, math.pi * 1.5):
            pygame.draw.line(surf, with_alpha(colr, 180),
                             (x + math.cos(a) * (ring_r - 3),
                              y + math.sin(a) * (ring_r - 3)),
                             (x + math.cos(a) * (ring_r + 4),
                              y + math.sin(a) * (ring_r + 4)), 2)


def _draw_synergy_label(surf, st, ox, oy, t):
    if not st.synergy_active or st.pro is None:
        return
    pn = st.pro
    x, y = pn.x + ox, pn.y + oy
    art = _art_object(pn.kind)
    top = y - ((art[2] + 14.0) if art is not None else (pn.r + 66.0))
    if str(st.synergy_phase) == "thinking":
        total = max(float(st.synergy_total_t or 2.2), 0.01)
        frac = clamp(1.0 - st.synergy_t / total, 0.0, 1.0)
        blit_text(surf, "多模态推演 · THINKING %.1fs" % st.synergy_t,
                  (x, top), 13, WARNING_RED, anchor="midbottom",
                  shadow=1, bold=True)
        bar = pygame.Rect(int(x - 78), int(top + 2), 156, 7)
        pygame.draw.rect(surf, (35, 22, 24), bar)
        pygame.draw.rect(surf, WARNING_RED,
                         (bar.x, bar.y, max(1, int(bar.w * frac)), bar.h))
        pygame.draw.rect(surf, dim(WARNING_RED, 0.8), bar, 1)
    else:
        blit_text(surf, "多模态推演 · 落地 %.1fs" % max(0.0, st.synergy_t),
                  (x, top), 13, WARNING_ORANGE, anchor="midbottom",
                  shadow=1, bold=True)


def _draw_rebuild_overlay(surf, b, st, ox, oy, t):
    """重构连线必须压在两只大立绘之上才看得见、也才看得出可剪。"""
    if st.downed_who is None:
        return
    edge = st.rebuild_edge
    if edge is not None and getattr(edge, "alive", False):
        draw_edge(surf, b, edge, ox, oy, t)
        return
    if st.rebuild_relink_t <= 0.0:
        return
    downed = st.flash if st.downed_who == "flash" else st.pro
    survivor = st.pro if st.downed_who == "flash" else st.flash
    if (downed is None or survivor is None or not survivor.alive):
        return
    col = SHIELD_COLOR if st.downed_who == "flash" else PRO_GOLD
    a = (survivor.x + ox, survivor.y + oy)
    z = (downed.x + ox, downed.y + oy)
    dashed_line(surf, col, a, z, 8, 7, 3, 150)
    # 断口夹一个亮点，显示它在重接计时而不是永久消失。
    mx, my = (a[0] + z[0]) * 0.5, (a[1] + z[1]) * 0.5
    pulse = 0.5 + 0.5 * math.sin(t * 8.0)
    pygame.draw.circle(surf, with_alpha(SHIELD_COLOR, int(90 + 90 * pulse)),
                       (int(mx), int(my)), 5, 1)


def _draw_downed_label(surf, st, ox, oy, t):
    if st.downed_who is None:
        return
    downed = st.flash if st.downed_who == "flash" else st.pro
    if downed is None:
        return
    x, y = downed.x + ox, downed.y + oy
    if st.rebuild_total_t > 0.0:
        rad = ws(220)
        frac = clamp(st.rebuild_t / max(st.rebuild_total_t, 0.01), 0.0, 1.0)
        col = AMBER if st.rebuild_paused else (
            PRO_COLOR if st.downed_who == "flash" else FLASH_COLOR)
        if st.rebuild_paused:
            label = "构建暂停 · flash 脱圈"
        else:
            label = "构建复活 %.1fs" % max(0.0, st.rebuild_t)
            if st.rebuild_cuts_used > 0:
                label += "  ·  已剪 %d/2" % st.rebuild_cuts_used
            if st.rebuild_relink_t > 0.0:
                label += "  ·  重连 %.1fs" % max(0.0, st.rebuild_relink_t)
        # 优先放圈下，避免顶到双血条；接近屏幕底部时改放圈上。
        bottom = y + rad + 22
        if bottom + 22 < 1216:
            blit_text(surf, label, (x, bottom), 15, col, anchor="midtop",
                      shadow=1, bold=True)
        else:
            blit_text(surf, label, (x, y - rad - 10), 15, col,
                      anchor="midbottom", shadow=1, bold=True)
        # 图形进度之外再给一个可读的百分比小字；小屏上也看得清。
        blit_text(surf, "%d%%" % int(round(frac * 100)),
                  (x, y + rad + 45 if bottom + 22 < 1216 else y - rad - 30),
                  11, dim(col, 0.80), anchor="midtop" if bottom + 22 < 1216
                  else "midbottom", mono=True, shadow=1)
    elif st.rewind_t > 0.0:
        blit_text(surf, "内存回卷 %.1fs" % max(0.0, st.rewind_t),
                  (x, y - downed.r - 74), 14, AMBER,
                  anchor="midbottom", shadow=1, bold=True)


# ---------------------------------------------------------------- 台词层
def _speaker_label(side):
    return "极其猫：flash" if side == "flash" else "极其猫：pro"


def _draw_speech_bubble(surf, st, side, text, ox, oy, t_now, until):
    n = st.flash if side == "flash" else st.pro
    if n is None or not getattr(n, "alive", False):
        return
    x, y = n.x + ox, n.y + oy
    r = max(12.0, float(n.r))
    color = FLASH_COLOR if side == "flash" else PRO_COLOR
    size = 15
    lines = wrap("“%s”" % text, size, 360)
    w = max(210, max(text_w(ln, size) for ln in lines) + 32)
    h = len(lines) * 22 + 39
    left = int(clamp(x - w / 2.0, 24, W - w - 24))
    art = _art_object(n.kind)
    top = int(y - (art[2] if art is not None else r) - 18 - h)
    above = top >= 265
    if not above:
        top = int(min(y + r + 70, 1120))
    # 半透明底板 + 指向说话者的小三角。
    pygame.draw.rect(surf, (8, 12, 20, 238), (left, top, w, h),
                     border_radius=7)
    pygame.draw.rect(surf, dim(color, 0.72), (left, top, w, h), 2,
                     border_radius=7)
    if above:
        tip = (int(clamp(x, left + 16, left + w - 16)), top + h - 1)
        pts = [tip, (tip[0] - 10, top + h - 12),
               (tip[0] + 10, top + h - 12)]
    else:
        tip = (int(clamp(x, left + 16, left + w - 16)), top + 1)
        pts = [tip, (tip[0] - 10, top + 12), (tip[0] + 10, top + 12)]
    pygame.draw.polygon(surf, (8, 12, 20), pts)
    blit_text(surf, _speaker_label(side), (left + 16, top + 8), 11,
              dim(color, 0.92), mono=False, shadow=1)
    for i, line in enumerate(lines):
        blit_text(surf, line, (left + 16, top + 28 + i * 22), size,
                  WHITE)


def _draw_boss_banner(surf, text, t_now, until, style):
    if style == "opening":
        title = "！？极其猫？！"
        sub = "第一层守卫 · 开场"
        top_base = 288
        width = 1010
        accent = ROUTER_COLOR
    elif style == "revive":
        title = "！？极其猫？！"
        sub = "内存分叉 · 第一次复活"
        top_base = 288
        width = 950
        accent = SHIELD_COLOR
    else:
        title = "完整击杀 · 对话已重置"
        sub = "！？极其猫？！"
        top_base = 540
        width = 950
        accent = PRAISE_GOLD
    size = 18
    lines = wrap(text, size, width - 96)
    h = 74 + len(lines) * 26
    left = int((W - width) // 2)
    rect = pygame.Rect(left, top_base, width, h)
    # 淡入淡出不做整屏；到位后保留少量透明度以看见场景。
    glow(surf, W // 2, top_base + h // 2, width * 0.62, accent,
         0.22 if style == "victory" else 0.16)
    pygame.draw.rect(surf, (7, 11, 18, 235), rect, border_radius=9)
    pygame.draw.rect(surf, dim(accent, 0.72), rect, 2, border_radius=9)
    for corner in ((rect.x, rect.y, 1, 1), (rect.right, rect.y, -1, 1),
                   (rect.x, rect.bottom, 1, -1),
                   (rect.right, rect.bottom, -1, -1)):
        cx, cy, dx, dy = corner
        pygame.draw.line(surf, accent, (cx, cy),
                         (cx + dx * 22, cy), 2)
        pygame.draw.line(surf, accent, (cx, cy),
                         (cx, cy + dy * 16), 2)
    blit_text(surf, title, (W // 2, rect.y + 14), 25 if style != "opening" else 24,
              accent, bold=True,
              anchor="midtop", shadow=2)
    blit_text(surf, sub, (W // 2, rect.y + 48), 11,
              dim(accent, 0.8), anchor="midtop", mono=False)
    for i, line in enumerate(lines):
        blit_text(surf, line, (W // 2, rect.y + 78 + i * 26), size, WHITE,
                  anchor="midtop", shadow=1)


def _draw_dialogue(surf, b, st, t_now, ox, oy):
    m = _UI_MEMO.get(b)
    if not m:
        return
    d = m.get("dialogue")
    if not d or t_now >= float(d.get("until", 0.0)):
        return
    style = d.get("style", "bubble")
    if style in ("opening", "victory", "revive"):
        _draw_boss_banner(surf, d.get("text", ""), t_now,
                          d.get("until", 0.0), style)
        return
    side = d.get("speaker", "")
    if side not in ("flash", "pro"):
        return
    _draw_speech_bubble(surf, st, side, d.get("text", ""), ox, oy, t_now,
                        d.get("until", 0.0))


# ---------------------------------------------------------------- 世界标注入口
def draw_overlays(surf, b, ox, oy, t_now=0.0):
    """所有压在节点/边之上的倒计时、状态标签和关键台词。"""
    st = _state(b)
    if st is None:
        return
    _observe(b, st, t_now)
    if st.active and st.flash is not None and st.pro is not None:
        sn = st.sync_node
        if sn is not None and getattr(sn, "alive", False):
            _draw_router_status(surf, st, sn, sn.x + ox, sn.y + oy, t_now)
        _draw_revive_fx(surf, b, st, ox, oy, t_now)
        _draw_rebuild_overlay(surf, b, st, ox, oy, t_now)
        for side, n in (("flash", st.flash), ("pro", st.pro)):
            if n is not None and getattr(n, "alive", False):
                _draw_cat_status(surf, st, n, side, ox, oy, t_now)
        _draw_synergy_label(surf, st, ox, oy, t_now)
        _draw_downed_label(surf, st, ox, oy, t_now)
    _draw_dialogue(surf, b, st, t_now, ox, oy)

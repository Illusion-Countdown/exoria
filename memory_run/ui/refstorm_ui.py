# -*- coding: utf-8 -*-
"""引用风暴 · 溢出者（REFSTORM）的 B 侧表现。

只读 Battle 的 ref_* 字段、引用图和子弹状态，不修改层数、伤害或计时。
Boss、引用锚与弹幕目前是代码绘制的占位稿；D #240 正式素材到位后，
替换本模块的绘制入口即可，状态读取和 HUD 文本保持不变。
"""
import math

import pygame

from memory_run.battle.constants import ws
from memory_run.ui import theme as T
from memory_run.ui.render_deps import (
    STRONG, AMBER, CYAN, WHITE, mix, with_alpha, glow, dashed_circle,
    blit_text, get_font,
)

BOSS_KIND = "REFSTORM"
ANCHOR_KIND = "REF_ANCHOR"
MAX_LAYERS = 4
WARN_LEAD_S = 1.2
STORM_SHOTS = 12
DEFAULT_GAP_ANGLE = 0.0

BOSS_COLOR = (255, 177, 86)
BOSS_PHASE2_COLOR = (255, 112, 86)
ANCHOR_COLOR = (124, 228, 255)
LINK_COLOR = (255, 168, 78)
STORM_COLOR = (255, 140, 78)
EXPOSED_COLOR = (255, 90, 202)
SAFE_COLOR = (126, 242, 174)


def _float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def boss_of(b):
    """当前存活的 REFSTORM；没有则返回 None。"""
    for n in b.graph.nodes:
        if getattr(n, "alive", False) and n.data.get("boss") == "refstorm":
            return n
    return None


def anchors_of(b, boss):
    """优先走 A 的只读查询；旧战斗对象缺方法时退回图遍历。"""
    fn = getattr(b, "refstorm_anchors", None)
    if callable(fn):
        try:
            return list(fn(boss))
        except (TypeError, ValueError):
            pass
    return [n for n in b.graph.nodes
            if getattr(n, "alive", False) and n.data.get("ref_anchor")
            and n.data.get("ref_parent") == getattr(boss, "uid", None)]


def layers_of(b, boss):
    """当前引用层数 0–4；只数非玩家来源的存活 STRONG 入边。"""
    if boss is None:
        return 0
    fn = getattr(b, "refstorm_layers", None)
    if callable(fn):
        try:
            return max(0, min(MAX_LAYERS, int(fn(boss))))
        except (TypeError, ValueError):
            pass
    player = getattr(b, "player_node", None)
    return max(0, min(MAX_LAYERS, sum(
        1 for e in b.graph.incoming(boss, STRONG)
        if e.alive and e.src is not player)))


def phase2(boss):
    return bool(boss is not None and boss.data.get("ref_phase2"))


def gap_angle(boss):
    """A 当前在 0 方向固定留出风暴安全缺口。

    A 若以后改为随机/其他方向，可写 boss.data["ref_storm_gap_angle"]。
    """
    if boss is None:
        return DEFAULT_GAP_ANGLE
    return _float(boss.data.get("ref_storm_gap_angle"), DEFAULT_GAP_ANGLE)


def exposed_remaining(boss):
    return max(0.0, _float(boss.data.get("ref_exposed_t"), 0.0))


def overflow_remaining(boss):
    return max(0.0, _float(boss.data.get("ref_overflow_t"), 0.0))


def exposed_multiplier(b):
    try:
        return max(1.0, float(getattr(b, "REFSTORM_EXPOSED_MULT", 1.5)))
    except (TypeError, ValueError):
        return 1.5


def hud_label(b, boss):
    """Boss 血条下方的引用层数/状态文本。"""
    if boss is None:
        return ""
    exposed = exposed_remaining(boss)
    if exposed > 0:
        return "溢出中断 · 受伤 ×%.1f · %.1fs" % (
            exposed_multiplier(b), exposed)
    text = "引用层数 %d/%d" % (layers_of(b, boss), MAX_LAYERS)
    if phase2(boss):
        text += " · 二阶段"
    return text


def hud_color(b, boss):
    if boss is None:
        return T.UI_AMBER
    if exposed_remaining(boss) > 0:
        return EXPOSED_COLOR
    if phase2(boss):
        return BOSS_PHASE2_COLOR
    if layers_of(b, boss) >= MAX_LAYERS:
        return STORM_COLOR
    return BOSS_COLOR


def bullet_style(p):
    """A 的指针弹用 CYAN，引用风暴弹用 AMBER。"""
    try:
        color = tuple(p.color[:3])
    except (AttributeError, TypeError):
        return ""
    if color == tuple(CYAN):
        return "pointer"
    if color == tuple(AMBER):
        return "storm"
    return ""


def _angle_diff(a, b):
    return (a - b + math.pi) % math.tau - math.pi


def _diamond(x, y, rx, ry):
    return [(x, y - ry), (x + rx, y), (x, y + ry), (x - rx, y)]


def _label_plate(surf, s, pos, size, color, anchor="midbottom",
                 bold=False, mono=False, alpha=164):
    """给世界内预警文字垫一层半透明暗条，避免被引用边穿过。"""
    rendered = get_font(size, bold, mono).render(str(s), True, color)
    rect = rendered.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    plate = pygame.Surface((rect.w + 14, rect.h + 6), pygame.SRCALPHA)
    plate.fill((8, 7, 6, alpha))
    surf.blit(plate, (rect.x - 7, rect.y - 3))
    blit_text(surf, s, pos, size, color, bold=bold, mono=mono,
              anchor=anchor)


def draw_boss(surf, b, n, x, y, hover, t):
    """D #240 正式 Boss 素材到位前使用的程序化占位造型。"""
    is_p2 = phase2(n)
    color = BOSS_PHASE2_COLOR if is_p2 else BOSS_COLOR
    r = max(18.0, float(n.r))
    pulse = 0.5 + 0.5 * math.sin(t * 3.4)
    glow(surf, x, y, r * 2.9, color, 0.15 + 0.07 * pulse)
    pygame.draw.circle(surf, (14, 11, 9), (int(round(x)), int(round(y))),
                       int(round(r)))
    pygame.draw.circle(surf, color, (int(round(x)), int(round(y))),
                       int(round(r)), 3)
    # 三层反向旋转的断续轨道：让占位稿也能和 GC_CORE 一眼区分。
    for k in range(3):
        rr = r * (0.92 + 0.22 * k)
        a0 = t * (0.58 + 0.12 * k) + k * 2.1
        rect = pygame.Rect(int(round(x - rr)), int(round(y - rr)),
                           int(round(rr * 2)), int(round(rr * 2)))
        pygame.draw.arc(surf, with_alpha(color, 176 - k * 32), rect, a0,
                        a0 + 1.45 - 0.22 * k, 3 if k == 0 else 2)
    # 中央的“溢出”菱形核心。
    pts = _diamond(x, y, r * 0.46, r * 0.62)
    pygame.draw.polygon(surf, with_alpha(color, 78), pts)
    pygame.draw.polygon(surf, mix(color, WHITE, 0.32), pts, 2)
    core = max(4, int(round(r * 0.20)))
    pygame.draw.circle(surf, (12, 10, 9), (int(round(x)), int(round(y))), core)
    pygame.draw.circle(surf, with_alpha(color, 210),
                       (int(round(x)), int(round(y))), core, 2)
    for k in range(2):
        ang = t * (1.0 + 0.35 * k) + k * math.pi
        ox = x + math.cos(ang) * r * 1.06
        oy = y + math.sin(ang) * r * 0.70
        pygame.draw.circle(surf, with_alpha(color, 190),
                           (int(round(ox)), int(round(oy))),
                           max(2, int(round(r * 0.09))))
    if is_p2:
        dashed_circle(surf, BOSS_PHASE2_COLOR, x, y, r + ws(9),
                      9, 6, 2, 202)
        for k in range(4):
            ang = t * 0.8 + k * math.tau / 4.0
            px = x + math.cos(ang) * (r + ws(14))
            py = y + math.sin(ang) * (r + ws(14))
            pygame.draw.circle(surf, BOSS_PHASE2_COLOR,
                               (int(round(px)), int(round(py))), 3)
    if hover:
        pygame.draw.circle(surf, with_alpha(WHITE, 150),
                           (int(round(x)), int(round(y))),
                           int(round(r + 6)), 2)


def draw_anchor(surf, b, n, x, y, hover, t):
    """引用锚占位：青色菱形 + 轨道环，和 Boss 的琥珀色区分。"""
    r = max(6.0, min(float(n.r), 28.0))
    pulse = 0.5 + 0.5 * math.sin(t * 4.2 + x * 0.014)
    glow(surf, x, y, r * 2.8, ANCHOR_COLOR, 0.20 + 0.08 * pulse)
    rect = pygame.Rect(int(round(x - r * 1.50)), int(round(y - r * 1.50)),
                       int(round(r * 3.0)), int(round(r * 3.0)))
    a0 = t * 1.8
    pygame.draw.arc(surf, with_alpha(ANCHOR_COLOR, 190), rect,
                    a0, a0 + 1.35, 2)
    pygame.draw.arc(surf, with_alpha(ANCHOR_COLOR, 95), rect,
                    a0 + math.pi, a0 + math.pi + 1.05, 2)
    pts = _diamond(x, y, r * 0.78, r)
    pygame.draw.polygon(surf, (10, 14, 19), pts)
    pygame.draw.polygon(surf, ANCHOR_COLOR, pts, 2)
    pygame.draw.line(surf, with_alpha(WHITE, 150),
                     (x - r * 0.34, y), (x + r * 0.34, y), 2)
    blit_text(surf, "REF", (x, y - r - 14), 9, ANCHOR_COLOR,
              anchor="midbottom", mono=True, shadow=1)
    if hover:
        pygame.draw.circle(surf, with_alpha(WHITE, 150),
                           (int(round(x)), int(round(y))),
                           int(round(r + 5)), 2)


def draw_bullet_overlay(surf, b, p, x, y, t, boss=None):
    """在通用弹幕之上补指针弹/引用风暴弹的轮廓；不改变 A 的命中。"""
    if boss is None:
        boss = boss_of(b)
    if boss is None:
        return
    style = bullet_style(p)
    r = max(4.0, float(p.r))
    if style == "pointer":
        pts = _diamond(x, y, r + 4.0, r + 5.0)
        pygame.draw.polygon(surf, with_alpha(CYAN, 190), pts, 2)
        vx, vy = _float(getattr(p, "vx", 0.0)), _float(getattr(p, "vy", 0.0))
        mag = math.hypot(vx, vy)
        if mag > 0.01:
            tail = (x - vx / mag * (r + 9), y - vy / mag * (r + 9))
            pygame.draw.line(surf, with_alpha(CYAN, 115), (x, y), tail, 2)
    elif style == "storm":
        pygame.draw.circle(surf, with_alpha(AMBER, 190),
                           (int(round(x)), int(round(y))),
                           int(round(r + 3)), 2)
        for k in range(4):
            ang = k * math.tau / 4.0 + t * 2.0
            px = x + math.cos(ang) * (r + 4)
            py = y + math.sin(ang) * (r + 4)
            pygame.draw.line(surf, with_alpha(AMBER, 160),
                             (x, y), (px, py), 2)


def _exposed_visual(surf, b, boss, x, y, r, t, remain):
    pulse = 0.5 + 0.5 * math.sin(t * 8.0)
    glow(surf, x, y, r * 3.0, EXPOSED_COLOR, 0.10 + 0.06 * pulse)
    dashed_circle(surf, EXPOSED_COLOR, x, y, r + ws(14), 10, 6, 2,
                  int(140 + 85 * pulse))
    _label_plate(surf, "溢出中断", (x, y - r - 56), 18,
                 EXPOSED_COLOR, anchor="midbottom", bold=True)
    _label_plate(surf, "受伤 ×%.1f · %.1fs" % (
        exposed_multiplier(b), remain), (x, y - r - 32), 14, WHITE,
        anchor="midbottom")


def _anchor_warning_visual(surf, x, y, r, remain, t):
    pulse = 0.5 + 0.5 * math.sin(t * 9.0)
    ring = r + ws(48)
    dashed_circle(surf, ANCHOR_COLOR, x, y, ring, 10, 6, 2,
                  int(145 + 80 * pulse))
    for k in range(3):
        ang = -math.pi / 2 + k * math.tau / 3.0
        px = x + math.cos(ang) * (ring + ws(7))
        py = y + math.sin(ang) * (ring + ws(7))
        pts = _diamond(px, py, 4, 7)
        pygame.draw.polygon(surf, with_alpha(ANCHOR_COLOR, 150), pts, 1)
    _label_plate(surf, "新引用锚 %.1fs" % remain, (x, y - r - 46), 15,
                 ANCHOR_COLOR, anchor="midbottom", bold=True)


def _storm_warning_visual(surf, x, y, r, remain, gap, t):
    pulse = 0.5 + 0.5 * math.sin(t * 9.0)
    inner = r + ws(20)
    outer = r + ws(54)
    for i in range(STORM_SHOTS):
        ang = i * math.tau / STORM_SHOTS
        if abs(_angle_diff(ang, gap)) < (math.tau / STORM_SHOTS) * 0.48:
            continue
        sx = x + math.cos(ang) * inner
        sy = y + math.sin(ang) * inner
        ex = x + math.cos(ang) * outer
        ey = y + math.sin(ang) * outer
        pygame.draw.line(surf, with_alpha(STORM_COLOR, 145 + 80 * pulse),
                         (sx, sy), (ex, ey), 3)
        # 外端的小三角指向射出的方向。
        tx = x + math.cos(ang) * (outer + ws(8))
        ty = y + math.sin(ang) * (outer + ws(8))
        left = (tx - math.cos(ang - 0.55) * 8,
                ty - math.sin(ang - 0.55) * 8)
        right = (tx - math.cos(ang + 0.55) * 8,
                 ty - math.sin(ang + 0.55) * 8)
        pygame.draw.polygon(surf, with_alpha(STORM_COLOR, 195),
                            [(tx, ty), left, right])
    # 安全缺口：绿色扇区与方向线，提示玩家往这里走。
    half = math.tau / STORM_SHOTS * 0.36
    for k in range(2):
        rr = outer + ws(4) + k * ws(5)
        rect = pygame.Rect(int(round(x - rr)), int(round(y - rr)),
                           int(round(rr * 2)), int(round(rr * 2)))
        pygame.draw.arc(surf, with_alpha(SAFE_COLOR, 170 - k * 50), rect,
                        gap - half, gap + half, 3)
    gx = x + math.cos(gap) * (outer + ws(18))
    gy = y + math.sin(gap) * (outer + ws(18))
    anchor = "midleft" if math.cos(gap) >= 0 else "midright"
    _label_plate(surf, "SAFE GAP", (gx, gy), 11, SAFE_COLOR,
                 anchor=anchor, mono=True)
    _label_plate(surf, "引用风暴 %.1fs" % remain, (x, y - r - 48), 16,
                 STORM_COLOR, anchor="midbottom", bold=True)


def draw_world(surf, b, ox, oy, t):
    """节点之上的 REFSTORM 状态层：外溢预警、暴露窗口。"""
    boss = boss_of(b)
    if boss is None:
        return
    x, y = boss.x + ox, boss.y + oy
    r = max(8.0, float(boss.r))
    exposed = exposed_remaining(boss)
    if exposed > 0:
        _exposed_visual(surf, b, boss, x, y, r, t, exposed)
        return
    overflow = overflow_remaining(boss)
    layers = layers_of(b, boss)
    if not (0.0 < overflow <= WARN_LEAD_S):
        return
    if layers >= MAX_LAYERS:
        _storm_warning_visual(surf, x, y, r, overflow, gap_angle(boss), t)
    elif layers > 0:
        _anchor_warning_visual(surf, x, y, r, overflow, t)


def draw_hud(screen, b, bx, bw, boss=None):
    """Boss 血条下方：4 段引用层数读条 + 状态/暴露倒计时。"""
    if boss is None:
        boss = boss_of(b)
    if boss is None:
        return
    layers = layers_of(b, boss)
    color = hud_color(b, boss)
    fill = 0.0 if exposed_remaining(boss) > 0 else layers / float(MAX_LAYERS)
    T.seg_bar(screen, bx, 205, 220, fill, color, segs=4, h=10, gap=3)
    label = hud_label(b, boss)
    T.txt(screen, label, (bx + 236, 200), 12, color)

# -*- coding: utf-8 -*-
"""梁文峰技能预警与地面特效（#148 / #151 / #155 正式表现层）。

预警以 A 的 ``final_state.warning.shapes`` 为几何主入口；延迟结算的
``final_hazards`` 与保留区 ``final_reserved`` 只读消费，不结算伤害、
不推进计时，也不从 boss.data 猜招式。
"""
import math

import pygame

from .render_deps import *
from . import final_boss_art
from memory_run.battle.constants import ws
from memory_run.core.final_contract import (
    FINAL_PHASE_SWEEP, FINAL_PHASE_COMPACT,
)


_HAZARD_COLORS = {
    "stack_quake": (255, 116, 102),
    "footprint": (255, 168, 96),
    "reference_aftershock": (222, 112, 255),
    "snapshot": (255, 204, 92),
    "boundary": (118, 224, 255),
}
_HAZARD_LABELS = {
    "stack_quake": "STACK QUAKE",
    "footprint": "FOOTPRINT",
    "reference_aftershock": "AFTERSHOCK",
    "snapshot": "SNAPSHOT",
    "boundary": "BOUNDARY",
}
_SKILL_EFFECT = {
    "contact_combo": 2, "stack_quake": 3, "jmp_dash": 4,
    "row_scan": 5, "address_rush": 6, "mark_attach": 10,
    "pulse_shot": 11, "footprint_blast": 12, "short_volley": 13,
    "reserved_zone": 14, "reference_pull": 15,
    "reference_aftershock": 16, "boundary_check": 17,
    "radial_barrage": 18, "snapshot_replay": 19,
    "refill_protocol": 20,
}
# 这些 hazard 是内部延迟触发器（生成弹幕/召唤/足迹/快照），
# 不在这里画假圆圈。
_IMMEDIATE_HAZARDS = {
    "pulse_shot", "short_volley", "radial_barrage",
    "footprint_trail", "snapshot_capture",
}


def _circle_warning(surf, h, ox, oy, t):
    kind = str(h.get("kind") or "hazard")
    x = float(h.get("x", 0.0)) + ox
    y = float(h.get("y", 0.0)) + oy
    r = max(6, int(round(h.get("r", ws(120)))))
    col = _HAZARD_COLORS.get(kind, (255, 104, 96))
    pulse = 0.5 + 0.5 * math.sin(t * 10.0 + r * 0.02)
    rem = max(0.0, float(h.get("t", 0.0)))
    total_t = float(h.get("total_t", 0.0) or 0.0)
    prog = clamp(1.0 - rem / total_t, 0.0, 1.0) if total_t > 1e-4 else (0.48 + 0.24 * pulse)
    # 通过独立 SRCALPHA 层叠半透明填充，避免 pygame.draw.circle 直接覆盖 world alpha 变黑。
    fill_layer = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
    pygame.draw.circle(fill_layer, with_alpha(col, int(34 + 34 * prog)),
                       (r + 2, r + 2), r)
    # 由内向外扩散的进度环（栈震/余震/足迹爆破均清晰可见触发时机）。
    inner_r = max(6, int(r * (0.15 + 0.85 * prog)))
    pygame.draw.circle(fill_layer, with_alpha(col, int(55 + 55 * prog)),
                       (r + 2, r + 2), inner_r)
    surf.blit(fill_layer, (int(x - r - 2), int(y - r - 2)))
    pygame.draw.circle(surf, with_alpha(col, 235), (int(x), int(y)), r, 4)
    pygame.draw.circle(surf, with_alpha((255, 240, 240), 210),
                       (int(x), int(y)), inner_r, 2)
    stage = h.get("stage")
    base_label = _HAZARD_LABELS.get(kind, kind.replace("_", " ").upper())
    label = f"{base_label} #{stage}" if stage else base_label
    try:
        blit_text(surf, label,
                  (x, y - r - 12), 14, col, anchor="midbottom", mono=True,
                  bold=True, shadow=2)
        blit_text(surf, f"{rem:0.1f}s", (x, y), 16, col,
                  anchor="center", mono=True, bold=True, shadow=2)
        if float(h.get("stun", 0.0) or 0.0) > 0.0:
            blit_text(surf, "STUN", (x, y + r + 14), 12, col,
                      anchor="midtop", mono=True, bold=True, shadow=1)
    except Exception:
        pass


def _boundary_warning(surf, h, ox, oy, t):
    col = _HAZARD_COLORS["boundary"]
    side = h.get("side", "left")
    stage = h.get("stage", "warn")
    pos = float(h.get("pos", 0.0))
    thick = float(h.get("thickness", ws(44)))
    gap = float(h.get("gap", 0.22))
    gc = float(h.get("gap_center", 0.5))
    rem = max(0.0, float(h.get("t", 0.0)))
    band = []
    gap_center = (PLAY.centerx + ox, PLAY.centery + oy)
    if side in ("left", "right"):
        x = PLAY.x + pos if side == "left" else PLAY.right - pos - thick
        cy = PLAY.y + PLAY.h * gc
        half = PLAY.h * gap
        band = [
            pygame.Rect(int(x + ox), int(PLAY.y + oy), int(thick),
                        max(0, int(cy - half - PLAY.y))),
            pygame.Rect(int(x + ox), int(cy + half + oy), int(thick),
                        max(0, int(PLAY.bottom - (cy + half)))),
        ]
        gap_center = (x + thick * 0.5 + ox, cy + oy)
    else:
        y = PLAY.y + pos if side == "top" else PLAY.bottom - pos - thick
        cx = PLAY.x + PLAY.w * gc
        half = PLAY.w * gap
        band = [
            pygame.Rect(int(PLAY.x + oy * 0 + ox), int(y + oy),
                        max(0, int(cx - half - PLAY.x)), int(thick)),
            pygame.Rect(int(cx + half + ox), int(y + oy),
                        max(0, int(PLAY.right - (cx + half))), int(thick)),
        ]
        gap_center = (cx + ox, y + thick * 0.5 + oy)
    pulse = 0.5 + 0.5 * math.sin(t * 14.0)
    sweeping = (stage == "sweep")
    fill_alpha = int(135 + 45 * pulse) if sweeping else int(48 + 32 * pulse)
    for rect in band:
        if rect.w <= 0 or rect.h <= 0:
            continue
        layer = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
        layer.fill(with_alpha(col, fill_alpha))
        if sweeping:
            # 高亮激光核心白线
            if side in ("left", "right"):
                cx_l = rect.w // 2
                pygame.draw.line(layer, (240, 252, 255, 245),
                                 (cx_l, 0), (cx_l, rect.h), max(4, rect.w // 4))
            else:
                cy_l = rect.h // 2
                pygame.draw.line(layer, (240, 252, 255, 245),
                                 (0, cy_l), (rect.w, cy_l), max(4, rect.h // 4))
        else:
            for dx in range(-rect.h, rect.w, 34):
                pygame.draw.line(layer, with_alpha(col, 105), (dx, rect.h),
                                 (dx + rect.h, 0), 3)
        surf.blit(layer, rect.topleft)
        pygame.draw.rect(surf, with_alpha(col, 250 if sweeping else 220),
                         rect, 3 if sweeping else 2, border_radius=2)
    try:
        if sweeping:
            blit_text(surf, "GAP", gap_center, 13, (108, 255, 176),
                      anchor="center", mono=True, bold=True, shadow=2)
        else:
            blit_text(surf, "BOUNDARY  %.1fs" % rem, gap_center, 14,
                      (225, 248, 255), anchor="center", mono=True, bold=True,
                      shadow=2)
    except Exception:
        pass


def _rect_warning(surf, r, ox, oy, t, reserved=False):
    col = (255, 124, 228) if reserved else _HAZARD_COLORS.get(
        str(r.get("kind") or ""), (255, 104, 96))
    rect = pygame.Rect(int(float(r.get("x", 0)) + ox),
                       int(float(r.get("y", 0)) + oy),
                       max(4, int(r.get("w", 0))),
                       max(4, int(r.get("h", 0))))
    pulse = 0.5 + 0.5 * math.sin(t * 8.0)
    pygame.draw.rect(surf, with_alpha(col, int(18 + 22 * pulse)),
                     rect, border_radius=3)
    pygame.draw.rect(surf, with_alpha(col, 215), rect, 3, border_radius=3)
    if reserved:
        # 斜纹是「保留区」的固定图案，不与普通圆形预警共用边线。
        layer = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
        for dx in range(-rect.h, rect.w, 34):
            pygame.draw.line(layer, with_alpha(col, 54), (dx, rect.h),
                             (dx + rect.h, 0), 3)
        surf.blit(layer, rect.topleft)
    label = "RESERVED ZONE" if reserved else (
        str(r.get("kind") or "RECT").replace("_", " ").upper())
    blit_text(surf, label, (rect.centerx, rect.y + 16), 12, col,
              anchor="midtop", mono=True, shadow=2)
    rem = max(0.0, float(r.get("t", 0.0)))
    blit_text(surf, f"{rem:0.1f}s", rect.center, 14, col,
              anchor="center", mono=True, bold=True, shadow=2)
    if reserved:
        blit_text(surf, "CUT 可断 · 标记受保护", (rect.centerx,
                                                  rect.bottom - 16),
                  11, col, anchor="midbottom", shadow=1)


# ------------------------------------------------------------ warning.shapes
def _cone_points(cx, cy, radius, facing, half_angle, steps=26):
    pts = [(cx, cy)]
    for i in range(steps + 1):
        a = facing - half_angle + (2.0 * half_angle) * i / steps
        pts.append((cx + math.cos(a) * radius,
                    cy + math.sin(a) * radius))
    return pts


def _draw_cone_warning(surf, s, ox, oy, now, started, skill=""):
    kind = s.get("kind")
    is_row_scan = (kind == "row_scan" or skill == "row_scan")
    cx = float(s.get("x", 0.0)) + ox
    cy = float(s.get("y", 0.0)) + oy
    radius = max(12.0, float(s.get("radius", ws(120))))
    face = float(s.get("facing", 0.0))
    half = max(0.02, float(s.get("half_angle", 0.5)))
    at = float(s.get("at", now))
    rem = max(0.0, at - now)
    total = max(0.01, at - float(started or now))
    k = clamp(1.0 - rem / total, 0.0, 1.0)
    if is_row_scan:
        col = (255, 178, 102)
    else:
        col = (255, 119, 108)
    pts = _cone_points(cx, cy, radius, face, half)
    pygame.draw.polygon(surf, with_alpha(col, int(17 + 24 * k)), pts)
    pygame.draw.lines(surf, with_alpha(col, 70), True, pts, 2)
    # 外沿弧加粗：对侧（半扇以外）保持空缺，不能画成整圈。
    arc = []
    for i in range(31):
        a = face - half + (2.0 * half) * i / 30.0
        arc.append((cx + math.cos(a) * radius,
                    cy + math.sin(a) * radius))
    pygame.draw.lines(surf, with_alpha(col, 205), False, arc, 4)
    for a in (face - half, face + half):
        pygame.draw.line(surf, with_alpha(col, 150), (cx, cy),
                         (cx + math.cos(a) * radius,
                          cy + math.sin(a) * radius), 2)
    # 两段 short arc 的倒计时分别写在外弧附近，便于区分 combo 两拍。
    lx = cx + math.cos(face) * radius * 0.70
    ly = cy + math.sin(face) * radius * 0.70
    if is_row_scan:
        for j in range(3):
            rr = radius * (0.44 + j * 0.19)
            ay = cy - math.sin(face) * 0.0
            arc2 = _cone_points(cx, cy, rr, face, half * 0.82)[1:]
            pygame.draw.lines(surf, with_alpha(col, 70 + j * 25), False,
                              arc2, 1)
        blit_text(surf, "ROW SCAN  %.1fs" % rem, (lx, ly), 13, col,
                  anchor="center", mono=True, bold=True, shadow=2)
    else:
        blit_text(surf, "%.1fs" % rem, (lx, ly), 14, col, anchor="center",
                  mono=True, bold=True, shadow=2)


def _draw_line_warning(surf, s, ox, oy, now):
    col = (255, 142, 107)
    a = s.get("start") or (0.0, 0.0)
    z = s.get("end") or a
    ax, ay = float(a[0]) + ox, float(a[1]) + oy
    bx, by = float(z[0]) + ox, float(z[1]) + oy
    width = max(18.0, float(s.get("width", 180.0)))
    dx, dy = bx - ax, by - ay
    d = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / d * width / 2.0, dx / d * width / 2.0
    quad = [(ax + nx, ay + ny), (bx + nx, by + ny),
            (bx - nx, by - ny), (ax - nx, ay - ny)]
    pygame.draw.polygon(surf, with_alpha(col, 32), quad)
    pygame.draw.lines(surf, with_alpha(col, 170), True, quad, 2)
    dashed_line(surf, col, (ax, ay), (bx, by), 16, 11, 2, alpha=160)
    # 落点方括角 / impact circle
    rr = float(s.get("impact_radius", width / 2.0))
    corner = max(20.0, min(rr * 0.76, 95.0))
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        ex, ey = bx + sx * corner, by + sy * corner
        pygame.draw.line(surf, col, (ex, ey), (ex - sx * 18, ey), 4)
        pygame.draw.line(surf, col, (ex, ey), (ex, ey - sy * 18), 4)
    dashed_circle(surf, col, bx, by, rr, 13, 9, 2, alpha=135)
    rem = max(0.0, float(s.get("at", now)) - now)
    blit_text(surf, "JMP DASH  %.1fs" % rem,
              ((ax + bx) / 2.0, (ay + by) / 2.0 - 22), 13, col,
              anchor="midbottom", mono=True, bold=True, shadow=2)


def _draw_fan_warning(surf, s, ox, oy, now, skill):
    col = (255, 142, 107) if skill == "address_rush" else (107, 224, 255)
    x, y = float(s.get("x", 0.0)) + ox, float(s.get("y", 0.0)) + oy
    angles = [float(a) for a in (s.get("angles") or [])]
    if not angles:
        return
    length = 335.0 if skill == "address_rush" else 430.0
    radius = max(5.0, float(s.get("projectile_radius", ws(6))))
    for a in angles:
        ca, sa = math.cos(a), math.sin(a)
        ex, ey = x + ca * length, y + sa * length
        pygame.draw.line(surf, with_alpha(col, 125), (x, y), (ex, ey), 2)
        pygame.draw.circle(surf, with_alpha(col, 105), (int(ex), int(ey)),
                           int(radius + 6), 2)
        # short cross tick at launch direction
        pygame.draw.line(surf, with_alpha(col, 220),
                         (ex - sa * 11, ey + ca * 11),
                         (ex + sa * 11, ey - ca * 11), 3)
    # 扇面边界和弦，便于看清哪些方向被覆盖。
    for a in (min(angles) - 0.08, max(angles) + 0.08):
        ex, ey = x + math.cos(a) * length, y + math.sin(a) * length
        pygame.draw.line(surf, with_alpha(col, 100), (x, y), (ex, ey), 1)
    rem = max(0.0, float(s.get("at", now)) - now)
    mid = (min(angles) + max(angles)) / 2.0
    lx = x + math.cos(mid) * length * 0.56
    ly = y + math.sin(mid) * length * 0.56
    label = "ADDRESS RUSH ×%d" % len(angles) if skill == "address_rush" \
        else "PULSE SHOT ×%d" % len(angles)
    blit_text(surf, "%s  %.1fs" % (label, rem), (lx, ly), 13, col,
              anchor="center", mono=True, bold=True, shadow=2)


def _draw_radial_warning(surf, s, ox, oy, now):
    col = (90, 240, 220)
    x, y = float(s.get("x", 0.0)) + ox, float(s.get("y", 0.0)) + oy
    angles = [float(a) for a in (s.get("angles") or [])]
    if not angles:
        return
    rem = max(0.0, float(s.get("at", now)) - now)
    for a in angles:
        ca, sa = math.cos(a), math.sin(a)
        p0 = (x + ca * 150, y + sa * 150)
        p1 = (x + ca * 310, y + sa * 310)
        pygame.draw.line(surf, with_alpha(col, 180), p0, p1, 3)
        pygame.draw.circle(surf, col, (int(p1[0]), int(p1[1])), 4)
    # 不攻击的安全角：朝上、朝左两个缺口，用短线标出。
    for a in (s.get("safe_angles") or []):
        a = float(a)
        p0 = (x + math.cos(a) * 130, y + math.sin(a) * 130)
        p1 = (x + math.cos(a) * 315, y + math.sin(a) * 315)
        pygame.draw.line(surf, with_alpha(col, 70), p0, p1, 2)
    blit_text(surf, "RADIAL BARRAGE  %.1fs" % rem,
              (x, y - 352), 13, col, anchor="center", mono=True,
              bold=True, shadow=2)


def _draw_summon_warning(surf, s, ox, oy, now):
    col = (255, 205, 99)
    x, y = float(s.get("x", 0.0)) + ox, float(s.get("y", 0.0)) + oy
    count = max(1, int(s.get("count", 3) or 3))
    rem = max(0.0, float(s.get("at", now)) - now)
    pulse = 0.5 + 0.5 * math.sin(now * 10.0)
    for i in range(count):
        ang = -math.pi / 2 + i * math.tau / count
        cx = x + math.cos(ang) * 38
        cy = y + math.sin(ang) * 26
        pygame.draw.circle(surf, with_alpha(col, 40 + int(40 * pulse)),
                           (int(cx), int(cy)), 23)
        pygame.draw.circle(surf, col, (int(cx), int(cy)), 23, 2)
        pygame.draw.line(surf, col, (cx - 7, cy), (cx + 7, cy), 2)
        pygame.draw.line(surf, col, (cx, cy - 7), (cx, cy + 7), 2)
    blit_text(surf, "SHORT VOLLEY ×%d  %.1fs" % (count, rem),
              (x, y - 66), 13, col, anchor="midbottom", mono=True,
              bold=True, shadow=2)


def _draw_pull_warning(surf, s, ox, oy, now):
    col = (226, 143, 255)
    x, y = float(s.get("x", 0.0)) + ox, float(s.get("y", 0.0)) + oy
    tx = float(s.get("target_x", x)) + ox
    ty = float(s.get("target_y", y)) + oy
    rem = max(0.0, float(s.get("at", now)) - now)
    dashed_line(surf, col, (x, y), (tx, ty), 12, 8, 3, alpha=180)
    for px, py in ((x, y), (tx, ty)):
        pygame.draw.circle(surf, col, (int(px), int(py)), 19, 2)
        pygame.draw.circle(surf, with_alpha(col, 55), (int(px), int(py)),
                           13)
    dx, dy = x - tx, y - ty
    d = math.hypot(dx, dy) or 1.0
    # 三段向梁文峰收拢的小箭头（只表示朝向，不是额外连接线）。
    for i in range(3):
        u = 0.33 + i * 0.19 + (now * 0.35) % 0.13
        if u >= 1.0:
            continue
        px, py = tx + dx * u, ty + dy * u
        ax, ay = -dx / d, -dy / d
        nx, ny = -ay, ax
        tip = (px + ax * 12, py + ay * 12)
        left = (px + nx * 7, py + ny * 7)
        right = (px - nx * 7, py - ny * 7)
        pygame.draw.polygon(surf, with_alpha(col, 190),
                            [tip, left, right])


def _draw_mark_attach_warning(surf, warning, b, ox, oy, now):
    target = warning.get("target") if isinstance(warning, dict) else None
    if not isinstance(target, dict):
        return
    boss = getattr(b, "final_boss", None)
    if boss is None:
        return
    col = (255, 184, 111)
    x = float(target.get("x", 0.0)) + ox
    y = float(target.get("y", 0.0)) + oy
    bx, by = boss.x + ox, boss.y + oy
    dashed_line(surf, col, (x, y), (bx, by), 12, 9, 2, alpha=160)
    pygame.draw.circle(surf, col, (int(x), int(y)), 52, 2)
    pygame.draw.circle(surf, col, (int(x), int(y)), 34, 2)
    role = target.get("role", "")
    cn = {"REFILL": "回血", "WRITE_PROTECT": "防御",
          "SHORT_SPAWN": "召唤", "OVERCLOCK": "攻击"}.get(role, role)
    rem = max(0.0, float(target.get("at", now)) - now)
    blit_text(surf, "MOUNT · %s  %.1fs" % (cn, rem),
              (x, y - 68), 13, col, anchor="midbottom", bold=True,
              shadow=2)


def _draw_mark_protocol_warning(surf, s, ox, oy, now):
    x = float(s.get("x", 0.0)) + ox
    y = float(s.get("y", 0.0)) + oy
    rem = max(0.0, float(s.get("at", now)) - now)
    dashed_circle(surf, (155, 234, 104), x, y, 65, 8, 6, 3, alpha=200)
    blit_text(surf, "REFILL PROTOCOL  %.1fs" % rem,
              (x, y + 84), 13, (155, 234, 104), anchor="midtop",
              bold=True, shadow=2)


def _warning_shapes(surf, b, state, ox, oy, t, now):
    warning = state.warning if isinstance(state.warning, dict) else {}
    skill = str(warning.get("skill") or "")
    started = warning.get("started_at")
    shapes = warning.get("shapes") or []
    for s in shapes:
        if not isinstance(s, dict):
            continue
        kind = s.get("kind")
        if kind == "cone":
            _draw_cone_warning(surf, s, ox, oy, now, started, skill=skill)
        elif kind == "line":
            _draw_line_warning(surf, s, ox, oy, now)
        elif kind == "fan":
            _draw_fan_warning(surf, s, ox, oy, now, skill)
        elif kind == "radial":
            _draw_radial_warning(surf, s, ox, oy, now)
        elif kind == "summon":
            _draw_summon_warning(surf, s, ox, oy, now)
        elif kind == "pull":
            _draw_pull_warning(surf, s, ox, oy, now)
        elif kind == "mark_protocol":
            _draw_mark_protocol_warning(surf, s, ox, oy, now)
        # circle / boundary / rect 由 final_hazards / final_reserved 画，
        # 不在这里重复叠一次。
    if skill == "mark_attach":
        _draw_mark_attach_warning(surf, warning, b, ox, oy, now)


def _skill_effect(surf, b, state, ox, oy, now):
    warning = state.warning if isinstance(state.warning, dict) else {}
    skill = str(warning.get("skill") or "")
    started = warning.get("started_at")
    if not skill or started is None:
        return
    elapsed = float(now) - float(started)
    if elapsed < 0.0 or elapsed > 0.60:
        return
    effect_id = _SKILL_EFFECT.get(skill)
    if effect_id is None:
        return
    boss = getattr(b, "final_boss", None)
    if boss is None:
        return
    alpha = int(230 * min(1.0, max(0.0, (0.60 - elapsed) / 0.22)))
    try:
        final_boss_art.draw_effect(
            surf, effect_id, boss.x + ox, boss.y + oy,
            t_ms=elapsed * 1000.0, width=ws(170), height=ws(170),
            alpha=alpha)
    except Exception:
        pass


def draw_world(surf, b, ox, oy, t):
    """绘制最底层的技能预警；随后引用边/节点/子弹会压在上面。"""
    state = getattr(b, "final_state", None)
    if state is None or not getattr(state, "active", False):
        return
    now = float(getattr(b, "time", 0.0))
    for h in list(getattr(b, "final_hazards", []) or []):
        kind = h.get("kind")
        if kind in _IMMEDIATE_HAZARDS:
            continue
        if kind == "boundary":
            _boundary_warning(surf, h, ox, oy, t)
        elif h.get("rect"):
            _rect_warning(surf, h, ox, oy, t)
        else:
            _circle_warning(surf, h, ox, oy, t)
    r = getattr(b, "final_reserved", None)
    if r:
        _rect_warning(surf, r, ox, oy, t, reserved=True)

    _warning_shapes(surf, b, state, ox, oy, t, now)
    boss = getattr(b, "final_boss", None)
    if boss is None or not boss.alive:
        return
    _skill_effect(surf, b, state, ox, oy, now)

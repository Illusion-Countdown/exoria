# -*- coding: utf-8 -*-
"""普通战斗关特殊玩法（战场异象）渲染：纯程序化高对比视效，只读 battle.mutator_state。"""
import math

import pygame

from memory_run.battle.constants import PLAY
from memory_run.const import (
    W, WHITE, GREEN, GOLD, AMBER, RED, TEAL, CYAN,
    blit_text, clamp, dim, glow, mix, with_alpha,
)
from memory_run.ui import theme as T
from memory_run.ui.render_common import dashed_circle


def draw_world(surf, b, ox, oy, t):
    """在引用边与节点下方绘制战场异象的世界交互区域/激光/中继。"""
    st = getattr(b, "mutator_state", None)
    if not st or not st.get("active"):
        return
    kind = st.get("kind")
    if kind == "VERIFY_BEACON":
        _draw_verify_beacon(surf, st, ox, oy, t)
    elif kind == "CACHE_RELAY":
        _draw_cache_relay(surf, st, ox, oy, t)
    elif kind == "OVERCLOCK_PULSE":
        _draw_overclock_pulse(surf, st, ox, oy, t)
    elif kind == "QUALITY_STORM":
        _draw_quality_storm(surf, st, ox, oy, t)
    elif kind == "LASER_SWEEP":
        _draw_laser_sweep(surf, st, ox, oy, t)


def _draw_verify_beacon(surf, st, ox, oy, t):
    cx, cy = st["x"] + ox, st["y"] + oy
    r = max(16.0, float(st["r"]))
    prog = clamp(float(st.get("progress", 0.0)), 0.0, 1.0)
    pulse = 0.5 + 0.5 * math.sin(t * 6.0)
    glow(surf, cx, cy, r * 1.45, GREEN, 0.14 + 0.12 * prog)
    dashed_circle(surf, GREEN, cx, cy, r, 10, 6, 2, 200)
    pygame.draw.circle(surf, mix(GREEN, WHITE, 0.35), (int(cx), int(cy)), int(r - 7), 1)
    # 进度填充弧
    if prog > 0.01:
        rect = pygame.Rect(int(cx - r), int(cy - r), int(r * 2), int(r * 2))
        pygame.draw.arc(surf, mix(GREEN, WHITE, 0.55), rect,
                        -math.pi / 2, -math.pi / 2 + prog * math.tau, 5)
    # 倒计时外细弧
    t_frac = clamp(float(st["t_left"]) / max(0.1, float(st["t_max"])), 0.0, 1.0)
    orect = pygame.Rect(int(cx - r - 8), int(cy - r - 8), int((r + 8) * 2), int((r + 8) * 2))
    pygame.draw.arc(surf, dim(CYAN, 0.8), orect,
                    -math.pi / 2, -math.pi / 2 + t_frac * math.tau, 2)
    lbl = ("校验中 %d%%" % int(prog * 100)) if prog > 0.02 else "站入校验绿圈"
    blit_text(surf, lbl, (cx, cy - r - 18), 14, mix(GREEN, WHITE, 0.25 + 0.2 * pulse),
              bold=True, anchor="midbottom", shadow=1)


def _draw_cache_relay(surf, st, ox, oy, t):
    ax, ay = st["ax"] + ox, st["ay"] + oy
    bx, by = st["bx"] + ox, st["by"] + oy
    cx, cy = st["x"] + ox, st["y"] + oy
    r = max(14.0, float(st["r"]))
    pulse = 0.5 + 0.5 * math.sin(t * 7.5)
    # 双向金色可剪断能量链
    pygame.draw.line(surf, dim(GOLD, 0.38), (int(ax), int(ay)), (int(bx), int(by)), 12)
    pygame.draw.line(surf, GOLD, (int(ax), int(ay)), (int(bx), int(by)), 4)
    pygame.draw.line(surf, mix(GOLD, WHITE, 0.72), (int(ax), int(ay)), (int(bx), int(by)), 2)
    # 两端锚桩
    for px, py in ((ax, ay), (bx, by)):
        pygame.draw.circle(surf, (18, 14, 6), (int(px), int(py)), 9)
        pygame.draw.circle(surf, GOLD, (int(px), int(py)), 9, 2)
        pygame.draw.circle(surf, WHITE, (int(px), int(py)), 3)
    # 中央炸弹晶核
    glow(surf, cx, cy, r * 2.5, GOLD, 0.28 + 0.14 * pulse)
    pts = [
        (int(cx), int(cy - r)),
        (int(cx + r * 0.85), int(cy)),
        (int(cx), int(cy + r)),
        (int(cx - r * 0.85), int(cy)),
    ]
    pygame.draw.polygon(surf, (24, 18, 6), pts)
    pygame.draw.polygon(surf, mix(GOLD, WHITE, 0.35 + 0.25 * pulse), pts, 3)
    # 血条弧
    hp_frac = clamp(float(st["hp"]) / max(1.0, float(st["max_hp"])), 0.0, 1.0)
    hrect = pygame.Rect(int(cx - r - 6), int(cy - r - 6), int((r + 6) * 2), int((r + 6) * 2))
    pygame.draw.arc(surf, WHITE, hrect, -math.pi / 2, -math.pi / 2 + hp_frac * math.tau, 3)
    blit_text(surf, "剪断 / 击破引爆", (cx, cy - r - 14), 13, GOLD,
              bold=True, anchor="midbottom", shadow=1)


def _draw_overclock_pulse(surf, st, ox, oy, t):
    pulse = 0.5 + 0.5 * math.sin(t * 8.0)
    col = mix(AMBER, GOLD, 0.4 + 0.4 * pulse)
    # 战场边缘闪烁超频能量框
    pygame.draw.rect(surf, col, PLAY.move(int(ox), int(oy)), 3)
    glow(surf, PLAY.centerx + ox, PLAY.centery + oy, 260, AMBER, 0.10 + 0.06 * pulse)
    blit_text(surf, "OVERCLOCK TIDE · 算力恢复 ×2.2 (%.1fs)" % max(0.0, st["t_left"]),
              (PLAY.centerx + ox, PLAY.y + 34 + oy), 15, mix(AMBER, WHITE, 0.35),
              bold=True, anchor="center", shadow=1)


def _draw_quality_storm(surf, st, ox, oy, t):
    cx, cy = st["x"] + ox, st["y"] + oy
    r = max(24.0, float(st["r"]))
    in_safe = float(st.get("progress", 0.0)) > 0.5
    pulse = 0.5 + 0.5 * math.sin(t * 5.0)
    col = GREEN if in_safe else TEAL
    glow(surf, cx, cy, r * 1.4, col, 0.16 + 0.08 * pulse)
    dashed_circle(surf, col, cx, cy, r, 12, 7, 2, 210)
    pygame.draw.circle(surf, mix(col, WHITE, 0.35), (int(cx), int(cy)), int(r - 8), 1)
    lbl = "稳定绿洲 · 回血回算力" if in_safe else "画质稳定区（圈外微降画质）"
    blit_text(surf, lbl, (cx, cy - r - 16), 13, mix(col, WHITE, 0.25),
              bold=True, anchor="midbottom", shadow=1)


def _draw_laser_sweep(surf, st, ox, oy, t):
    axis = st.get("axis", "h")
    pos = float(st["pos"])
    gap_c = float(st["gap_center"])
    gap_h = float(st["gap_half"])
    warn = (st.get("phase") == "warn")
    col = AMBER if warn else RED
    w_outer = 6 if warn else 16
    w_core = 2 if warn else 5
    if axis == "h":
        y = int(round(pos + oy))
        x0, x1 = int(PLAY.x + ox), int(PLAY.right + ox)
        g0 = max(x0, int(round(gap_c - gap_h + ox)))
        g1 = min(x1, int(round(gap_c + gap_h + ox)))
        for seg_a, seg_b in ((x0, g0), (g1, x1)):
            if seg_b > seg_a + 4:
                pygame.draw.line(surf, dim(col, 0.45), (seg_a, y), (seg_b, y), w_outer)
                pygame.draw.line(surf, mix(col, WHITE, 0.55 if not warn else 0.2),
                                 (seg_a, y), (seg_b, y), w_core)
        # 安全缺口绿色提示段
        pygame.draw.line(surf, GREEN, (g0, y), (g1, y), 2)
        for gx in (g0, g1):
            pygame.draw.circle(surf, GREEN, (gx, y), 5)
        blit_text(surf, "安全缺口" if not warn else "激光预告 · 准备穿行",
                  ((g0 + g1) // 2, y - 16), 13, GREEN if not warn else AMBER,
                  bold=True, anchor="midbottom", shadow=1)
    else:
        x = int(round(pos + ox))
        y0, y1 = int(PLAY.y + oy), int(PLAY.bottom + oy)
        g0 = max(y0, int(round(gap_c - gap_h + oy)))
        g1 = min(y1, int(round(gap_c + gap_h + oy)))
        for seg_a, seg_b in ((y0, g0), (g1, y1)):
            if seg_b > seg_a + 4:
                pygame.draw.line(surf, dim(col, 0.45), (x, seg_a), (x, seg_b), w_outer)
                pygame.draw.line(surf, mix(col, WHITE, 0.55 if not warn else 0.2),
                                 (x, seg_a), (x, seg_b), w_core)
        pygame.draw.line(surf, GREEN, (x, g0), (x, g1), 2)
        for gy in (g0, g1):
            pygame.draw.circle(surf, GREEN, (x, gy), 5)
        blit_text(surf, "安全缺口", (x + 14, (g0 + g1) // 2), 13, GREEN,
                  bold=True, anchor="midleft", shadow=1)


def draw_hud(screen, b):
    """左上记忆网格下方（或顶部空闲安全区）显示简洁的战场异象铭牌，绝不遮挡任务目标。"""
    st = getattr(b, "mutator_state", None)
    if not st or getattr(b, "state", "") != "playing":
        return
    col = st.get("color", CYAN)
    # 放在顶部中央偏右空位（或无 objective 时置中，有 objective 时放其正下方不重叠）
    has_obj = bool(getattr(b, "objective_state", None)
                   and str(b.objective_state.get("mode", "ANNIHILATE")).upper() != "ANNIHILATE")
    rx = 620 if not has_obj else 41
    ry = 14 if not has_obj else 604
    rw = 456 if not has_obj else 388
    rh = 54
    rect = pygame.Rect(rx, ry, rw, rh)
    T.panel_block(screen, rect, (8, 14, 22, 206), dim(col, 0.85))
    pygame.draw.rect(screen, col, (rect.x, rect.y, 4, rect.h))
    state_tag = "ACTIVE" if st.get("active") else ("%.0fs" % max(0.0, float(st.get("timer", 0.0))))
    blit_text(screen, "协议异象 · %s" % st.get("cn", ""),
              (rect.x + 14, rect.y + 15), 14, mix(col, WHITE, 0.30),
              bold=True, anchor="midleft")
    blit_text(screen, state_tag, (rect.right - 12, rect.y + 15), 11,
              col if st.get("active") else dim(col, 0.75),
              bold=True, mono=True, anchor="midright")
    blit_text(screen, st.get("hint", ""),
              (rect.x + 14, rect.y + 38), 11, (186, 206, 220),
              anchor="midleft")

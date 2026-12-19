# -*- coding: utf-8 -*-
"""梁文峰技能预警与地面特效。

只读 Battle 的 final_hazards / final_reserved / final_action 状态；不结算伤害。
"""
import math

import pygame

from memory_run.ui import final_boss_art
from memory_run.ui.render_deps import *
from memory_run.battle.constants import ws
from memory_run.core.final_contract import FINAL_PHASE_SWEEP, FINAL_PHASE_COMPACT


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


def _circle_warning(surf, h, ox, oy, t):
    kind = str(h.get("kind") or "hazard")
    x = float(h.get("x", 0.0)) + ox
    y = float(h.get("y", 0.0)) + oy
    r = max(6, int(round(h.get("r", ws(120)))))
    col = _HAZARD_COLORS.get(kind, (255, 104, 96))
    pulse = 0.5 + 0.5 * math.sin(t * 10.0 + r * 0.02)
    pygame.draw.circle(surf, with_alpha(col, int(18 + 20 * pulse)),
                       (int(x), int(y)), r)
    pygame.draw.circle(surf, with_alpha(col, 190), (int(x), int(y)), r, 3)
    dashed_circle(surf, col, x, y, max(8, int(r * (0.42 + 0.22 * pulse))),
                  8, 6, 2, alpha=170)
    # 剩余时间刻度：让危险区与结算瞬间可读。
    rem = max(0.0, float(h.get("t", 0.0)))
    try:
        blit_text(surf, _HAZARD_LABELS.get(kind, kind.replace("_", " ").upper()),
                  (x, y - r - 12), 11, col, anchor="midbottom", mono=True)
        blit_text(surf, f"{rem:0.1f}s", (x, y), 14, col,
                  anchor="center", mono=True, bold=True)
    except Exception:
        pass


def _boundary_warning(surf, h, ox, oy, t):
    col = _HAZARD_COLORS["boundary"]
    side = h.get("side", "left")
    thick = float(h.get("thickness", ws(150)))
    gap = float(h.get("gap", 0.22))
    band = []
    if side in ("left", "right"):
        x = PLAY.x if side == "left" else PLAY.right - thick
        cy = PLAY.centery
        half = PLAY.h * gap
        band = [
            pygame.Rect(int(x + ox), int(PLAY.y + oy), int(thick),
                        int(cy - half - PLAY.y)),
            pygame.Rect(int(x + ox), int(cy + half + oy), int(thick),
                        int(PLAY.bottom - cy - half)),
        ]
    else:
        y = PLAY.y if side == "top" else PLAY.bottom - thick
        cx = PLAY.centerx
        half = PLAY.w * gap
        band = [
            pygame.Rect(int(PLAY.x + ox), int(y + oy),
                        int(cx - half - PLAY.x), int(thick)),
            pygame.Rect(int(cx + half + ox), int(y + oy),
                        int(PLAY.right - cx - half), int(thick)),
        ]
    pulse = 0.5 + 0.5 * math.sin(t * 9.0)
    for rect in band:
        pygame.draw.rect(surf, with_alpha(col, int(18 + 16 * pulse)),
                         rect, border_radius=2)
        pygame.draw.rect(surf, with_alpha(col, 210), rect, 3, border_radius=2)
    if band:
        rect = band[0]
        blit_text(surf, "BOUNDARY CHECK · SAFE GAP", rect.center,
                  11, col, anchor="center", mono=True)


def draw_world(surf, b, ox, oy, t):
    """绘制最底层的技能预警；随后引用边/节点/子弹会压在上面。"""
    state = getattr(b, "final_state", None)
    if state is None or not getattr(state, "active", False):
        return
    for h in list(getattr(b, "final_hazards", []) or []):
        if h.get("kind") == "boundary":
            _boundary_warning(surf, h, ox, oy, t)
        elif h.get("rect"):
            _rect_warning(surf, h, ox, oy, t)
        else:
            _circle_warning(surf, h, ox, oy, t)
    r = getattr(b, "final_reserved", None)
    if r:
        _rect_warning(surf, r, ox, oy, t, reserved=True)

    boss = getattr(b, "final_boss", None)
    if boss is None or not boss.alive:
        return
    _action_warning(surf, b, boss, ox, oy, t)
    _skill_effect(surf, boss, ox, oy, float(getattr(b, "time", 0.0)))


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
    pygame.draw.rect(surf, with_alpha(col, 210), rect, 3, border_radius=3)
    label = "RESERVED ZONE" if reserved else (
        str(r.get("kind") or "RECT").replace("_", " ").upper())
    blit_text(surf, label, (rect.centerx, rect.y + 16), 11, col,
              anchor="midtop", mono=True)
    rem = max(0.0, float(r.get("t", 0.0)))
    blit_text(surf, f"{rem:0.1f}s", rect.center, 13, col,
              anchor="center", mono=True, bold=True)


def _action_warning(surf, b, boss, ox, oy, t):
    state = getattr(b, "final_state", None)
    action = boss.data.get("final_action")
    if not action:
        return
    bx, by = boss.x + ox, boss.y + oy
    col = (255, 126, 112)
    if state.phase == FINAL_PHASE_SWEEP:
        if action == "contact_combo":
            r = int(ws(145))
            dashed_circle(surf, col, bx, by, r, 9, 7, 2, alpha=175)
            blit_text(surf, "CONTACT COMBO", (bx, by - r - 12), 11, col,
                      anchor="midbottom", mono=True)
        elif action == "row_scan":
            r = int(ws(250))
            pygame.draw.circle(surf, with_alpha(col, 12), (int(bx), int(by)), r)
            dashed_circle(surf, col, bx, by, r, 11, 8, 2, alpha=200)
            blit_text(surf, "ROW SCAN", (bx, by - r - 12), 11, col,
                      anchor="midbottom", mono=True)
        elif action == "jmp_dash":
            tx = boss.data.get("final_target_x")
            ty = boss.data.get("final_target_y")
            if tx is not None and ty is not None:
                a = (bx, by)
                z = (float(tx) + ox, float(ty) + oy)
                dashed_line(surf, col, a, z, 11, 8, 2, alpha=170)
                pygame.draw.circle(surf, with_alpha(col, 220),
                                   (int(z[0]), int(z[1])), int(ws(45)), 2)
                blit_text(surf, "JMP DASH", (z[0], z[1] - ws(55)), 11, col,
                          anchor="midbottom", mono=True)
        elif action == "address_rush":
            edge = getattr(b, "final_player_edge", None)
            if edge is not None and edge.alive:
                dashed_line(surf, col, (edge.src.x + ox, edge.src.y + oy),
                            (edge.dst.x + ox, edge.dst.y + oy),
                            12, 8, 2, alpha=195)
                blit_text(surf, "ADDRESS RUSH", (bx, by - boss.r - 38),
                          11, col, anchor="midbottom", mono=True)
    elif state.phase == FINAL_PHASE_COMPACT:
        if action == "reference_pull":
            edge = getattr(b, "final_pull_edge", None)
            if edge is not None and edge.alive:
                dashed_line(surf, (226, 132, 255),
                            (edge.src.x + ox, edge.src.y + oy),
                            (edge.dst.x + ox, edge.dst.y + oy),
                            12, 8, 2, alpha=205)
        elif action == "reference_aftershock":
            pass


def _skill_effect(surf, boss, ox, oy, now):
    skill = boss.data.get("final_skill")
    if not skill:
        return
    started = boss.data.get("final_skill_t")
    if started is None:
        return
    elapsed = float(now) - float(started)
    if elapsed < 0.0 or elapsed > 0.60:
        return
    effect_id = _SKILL_EFFECT.get(str(skill))
    if effect_id is None:
        return
    alpha = int(230 * min(1.0, max(0.0, (0.60 - elapsed) / 0.22)))
    try:
        final_boss_art.draw_effect(
            surf, effect_id, boss.x + ox, boss.y + oy,
            t_ms=elapsed * 1000.0, width=ws(170), height=ws(170),
            alpha=alpha)
    except Exception:
        pass

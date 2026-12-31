# -*- coding: utf-8 -*-
"""普通战斗关特殊玩法（战场异象）渲染：纯程序化高对比视效，只读 battle.mutator_state。"""
import math

import pygame

from memory_run.battle.constants import PLAY
from memory_run.const import (
    W, WHITE, GREEN, GOLD, AMBER, RED, TEAL, CYAN, MAGENTA,
    blit_text, clamp, dim, glow, mix, with_alpha,
)
from memory_run.ui import theme as T
from memory_run.ui.render_common import dashed_circle


def draw_world(surf, b, ox, oy, t):
    """在引用边与节点下方绘制特殊试炼关卡（弹幕生存/信标解密）或战场异象的世界交互区域。"""
    trial = getattr(b, "special_trial", None)
    if trial and trial.get("active"):
        _draw_special_trial_world(surf, trial, ox, oy, t)
        return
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
    elif kind == "OVERLOAD_RIFT":
        _draw_overload_rift(surf, st, ox, oy, t)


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


def _draw_overload_rift(surf, st, ox, oy, t):
    cx, cy = st["x"] + ox, st["y"] + oy
    r = max(20.0, float(st["r"]))
    in_rift = float(st.get("progress", 0.0)) > 0.5
    pulse = 0.5 + 0.5 * math.sin(t * 7.0)
    col = GOLD if in_rift else MAGENTA
    glow(surf, cx, cy, r * 1.65, col, 0.24 + 0.14 * pulse)
    dashed_circle(surf, col, cx, cy, r, 10, 6, 3, 225)
    # 旋转双弧裂隙环
    rect = pygame.Rect(int(cx - r * 0.78), int(cy - r * 0.78),
                       int(r * 1.56), int(r * 1.56))
    for k in range(3):
        a0 = t * 1.9 + k * (math.tau / 3.0)
        pygame.draw.arc(surf, mix(col, WHITE, 0.45), rect, a0, a0 + 0.85, 3)
    t_frac = clamp(float(st["t_left"]) / max(0.1, float(st["t_max"])), 0.0, 1.0)
    orect = pygame.Rect(int(cx - r - 8), int(cy - r - 8), int((r + 8) * 2), int((r + 8) * 2))
    pygame.draw.arc(surf, GOLD, orect, -math.pi / 2, -math.pi / 2 + t_frac * math.tau, 2)
    lbl = "裂隙超载生效 · 全伤害 ×1.65!" if in_rift else "站入算力裂隙（伤害 ×1.65）"
    blit_text(surf, lbl, (cx, cy - r - 18), 14, mix(col, WHITE, 0.35),
              bold=True, anchor="midbottom", shadow=1)


def _draw_special_trial_world(surf, trial, ox, oy, t):
    pulse = 0.5 + 0.5 * math.sin(t * 6.5)
    mode = trial.get("mode")
    # 公共扫屏激光幕（带绿色安全缺口）
    las = trial.get("laser")
    if las is not None:
        _draw_laser_sweep(surf, las, ox, oy, t)
    if mode == "BULLET_DODGE":
        # 弹幕发射塔装饰环
        for ex, ey in trial.get("emitters", ()):
            x, y = ex + ox, ey + oy
            glow(surf, x, y, 56, CYAN, 0.22 + 0.12 * pulse)
            for i in range(6):
                a = math.tau*i/6+t*.45
                pygame.draw.line(surf,CYAN,(x+21*math.cos(a),y+21*math.sin(a)),
                                 (x+30*math.cos(a),y+30*math.sin(a)),4)
            pygame.draw.circle(surf, (18,51,72),(x,y),17)
            pygame.draw.circle(surf, CYAN,(x,y),12,3)
            dashed_circle(surf, CYAN, x, y, 36, 8, 5, 2, 180)
            blit_text(surf, "EMITTER", (x, y - 46), 11, dim(CYAN, 0.85),
                      bold=True, mono=True, anchor="midbottom", shadow=1)
        # 绿色加速信标球
        orb = trial.get("orb")
        if orb is not None:
            cx, cy = orb["x"] + ox, orb["y"] + oy
            r = max(18.0, float(orb["r"]))
            glow(surf, cx, cy, r * 1.9, GREEN, 0.30 + 0.18 * pulse)
            pygame.draw.circle(surf, (10, 38, 28), (int(cx), int(cy)), int(r))
            pygame.draw.circle(surf, GREEN, (int(cx), int(cy)), int(r), 3)
            dashed_circle(surf, mix(GREEN, WHITE, 0.45), cx, cy, r + 9, 8, 5, 2, 200)
            blit_text(surf, "-2.5s", (cx, cy - 2), 18, WHITE, bold=True, mono=True, anchor="center", shadow=1)
            blit_text(surf, "触碰加速 + 回血", (cx, cy - r - 14), 12, GREEN, bold=True, anchor="midbottom", shadow=1)
        return

    if mode == "BEACON_PUZZLE":
        beacons = trial.get("beacons", [])
        nxt = int(trial.get("next_idx", 0))
        # 1) 绘制序列指引虚线（已点亮为实心金线，下一段为脉动青线）
        for i in range(len(beacons) - 1):
            a, bn = beacons[i], beacons[i + 1]
            p1 = (int(a["x"] + ox), int(a["y"] + oy))
            p2 = (int(bn["x"] + ox), int(bn["y"] + oy))
            if a["lit"] and bn["lit"]:
                pygame.draw.line(surf, dim(GOLD, 0.45), p1, p2, 8)
                pygame.draw.line(surf, GOLD, p1, p2, 3)
            elif i == nxt - 1:
                pygame.draw.line(surf, dim(CYAN, 0.7), p1, p2, 2)
            else:
                pygame.draw.line(surf, (38, 62, 82), p1, p2, 1)
        # 2) 绘制干扰伪信标（红色 ×）
        for tr in trial.get("traps", []):
            tx, ty = tr["x"] + ox, tr["y"] + oy
            r = max(16.0, float(tr["r"]))
            glow(surf, tx, ty, r * 1.4, RED, 0.18 + 0.10 * pulse)
            pygame.draw.circle(surf, (34, 10, 14), (int(tx), int(ty)), int(r))
            pygame.draw.circle(surf, RED, (int(tx), int(ty)), int(r), 2)
            s = int(r * 0.42)
            pygame.draw.line(surf, RED, (int(tx - s), int(ty - s)), (int(tx + s), int(ty + s)), 3)
            pygame.draw.line(surf, RED, (int(tx + s), int(ty - s)), (int(tx - s), int(ty + s)), 3)
            blit_text(surf, "干扰陷阱", (tx, ty + r + 12), 11, RED, bold=True, anchor="midtop", shadow=1)
        # 3) 绘制 numbered 协议信标
        for b_item in beacons:
            bx, by = b_item["x"] + ox, b_item["y"] + oy
            r = max(20.0, float(b_item["r"]))
            idx = b_item["idx"]
            lit = bool(b_item["lit"])
            is_next = (idx == nxt)
            if lit:
                col = GREEN
                fill = (10, 42, 30)
                glow(surf, bx, by, r * 1.4, GREEN, 0.22)
            elif is_next:
                col = GOLD
                fill = (32, 28, 10)
                glow(surf, bx, by, r * 2.0, GOLD, 0.34 + 0.18 * pulse)
                for i in range(4):
                    a = math.tau*i/4+t*.55
                    def tip(angle, distance):
                        return bx+distance*math.cos(angle), by+distance*math.sin(angle)
                    pygame.draw.lines(surf, GOLD,False,[tip(a-.11,r+34),tip(a,r+21),tip(a+.11,r+34)],4)
                dashed_circle(surf, GOLD, bx, by, r + 12 + 4 * pulse, 10, 6, 3, 230)
            else:
                col = dim(CYAN, 0.65)
                fill = (10, 22, 34)
            pygame.draw.circle(surf, fill, (int(bx), int(by)), int(r))
            pygame.draw.circle(surf, col, (int(bx), int(by)), int(r), 3 if (is_next or lit) else 2)
            center_txt = "✓" if lit else str(b_item["num"])
            blit_text(surf, center_txt, (bx, by), 36 if is_next else 30,
                      WHITE if (lit or is_next) else col, bold=True, mono=True, anchor="center", shadow=1)
            if is_next:
                blit_text(surf, "NEXT · 踩入校准", (bx, by - r - 18), 14, GOLD,
                          bold=True, anchor="midbottom", shadow=1)


def draw_hud(screen, b):
    """左上记忆网格下方（或顶部空闲安全区）显示特殊试炼进度或战场异象铭牌。"""
    trial = getattr(b, "special_trial", None)
    if trial and trial.get("active") and getattr(b, "state", "") == "playing":
        mode = trial.get("mode")
        col = CYAN if mode == "BULLET_DODGE" else GOLD
        rw, rh = 752, 84
        rx = (W - rw) // 2
        ry = 14
        rect = pygame.Rect(rx, ry, rw, rh)
        T.panel_block(screen, rect, (8, 14, 24, 226), col)
        pygame.draw.rect(screen, col, (rect.x, rect.y, 5, rect.h))
        if mode == "BULLET_DODGE":
            left = max(0.0, float(trial.get("time_left", 0.0)))
            tot = max(0.1, float(trial.get("time_total", 20.0)))
            frac = clamp(1.0 - left / tot, 0.0, 1.0)
            blit_text(screen, "非战斗试炼 · %s" % trial.get("cn", "弹幕生存"),
                      (rect.x + 18, rect.y + 18), 19, mix(col, WHITE, 0.3), bold=True, anchor="midleft")
            blit_text(screen, "剩余 %.1fs" % left,
                      (rect.right - 16, rect.y + 18), 21, GOLD if left <= 5.0 else WHITE,
                      bold=True, mono=True, anchor="midright")
            bar = pygame.Rect(rect.x + 18, rect.y + 36, rect.w - 36, 9)
            pygame.draw.rect(screen, (18, 34, 48), bar, border_radius=4)
            if frac > 0:
                pygame.draw.rect(screen, col, (bar.x, bar.y, max(6, int(bar.w * frac)), bar.h), border_radius=4)
            blit_text(screen, "躲避弹幕坚持归零即胜 · 触碰绿球 -2.5s / 穿激光缺口 -2.0s",
                      (rect.x + 18, rect.y + 63), 16, (176, 204, 222), anchor="midleft")
        else:
            beacons = trial.get("beacons", [])
            done = int(trial.get("next_idx", 0))
            total = max(1, len(beacons))
            frac = clamp(done / float(total), 0.0, 1.0)
            blit_text(screen, "非战斗解密 · %s" % trial.get("cn", "协议信标解密"),
                      (rect.x + 18, rect.y + 18), 19, mix(col, WHITE, 0.3), bold=True, anchor="midleft")
            blit_text(screen, "校准进度 %d / %d" % (done, total),
                      (rect.right - 16, rect.y + 18), 21, GREEN if done >= total else GOLD,
                      bold=True, mono=True, anchor="midright")
            bar = pygame.Rect(rect.x + 18, rect.y + 36, rect.w - 36, 9)
            pygame.draw.rect(screen, (18, 34, 48), bar, border_radius=4)
            if frac > 0:
                pygame.draw.rect(screen, GREEN, (bar.x, bar.y, max(6, int(bar.w * frac)), bar.h), border_radius=4)
            blit_text(screen, "按 1→%d 顺序依次踩亮金色协议信标即通关（躲开扫描光与红 × 陷阱）" % total,
                      (rect.x + 18, rect.y + 63), 16, (176, 204, 222), anchor="midleft")
        return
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

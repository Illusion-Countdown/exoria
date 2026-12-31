# -*- coding: utf-8 -*-
"""第二层全新双 Boss（九宫门禁·验证码主宰 & 毒舌刺头·Grok）战斗渲染与提示层。

纯读 Battle 状态（captcha_state / grok_state），不改写任何战斗逻辑。
"""
import math

import pygame

from memory_run.const import (
    W, H, WHITE, CYAN, GREEN, RED, GOLD, AMBER, PURPLE,
    blit_text, dim, glow, clamp,
)
from memory_run.ui.render_deps import dashed_circle, with_alpha
from . import new_bosses_art


NEW_BOSS_ART_KINDS = ("CAPTCHA_BOSS", "GROK_BOSS", "GROK_CACHE")


def draw_world(surf, b, ox, oy, t):
    """在节点与连线之下绘制地面校验圈、冲刺预警线与 Boss 专属光环。"""
    _draw_captcha_world(surf, b, ox, oy, t)
    _draw_grok_world(surf, b, ox, oy, t)


def draw_overlay(surf, b, ox, oy, t):
    """在节点之上绘制 Boss 专属本体装饰、进度环、毒舌台词气泡与顶部机制条。"""
    _draw_captcha_overlay(surf, b, ox, oy, t)
    _draw_grok_overlay(surf, b, ox, oy, t)


# ==================================================================== 0. 正式素材
def current_art_state(b, n):
    """按 D 的交付说明选择状态帧；只读 Battle 状态，不推进任何计时。"""
    kind = getattr(n, "kind", None)
    if kind == "CAPTCHA_BOSS":
        st = getattr(b, "captcha_state", None)
        if st is not None:
            boss = getattr(st, "boss", None) or n
            try:
                if float(getattr(st, "exposed_t", 0.0) or 0.0) > 0.0:
                    return "exposed"
                if (float(getattr(boss, "stun", 0.0) or 0.0) <= 0.0
                        and 0.0 < float(getattr(st, "atk_t", 0.0) or 0.0) <= 0.35):
                    return "cast"
            except (TypeError, ValueError):
                pass
        return "idle"
    if kind == "GROK_BOSS":
        st = getattr(b, "grok_state", None)
        if st is not None:
            try:
                if float(getattr(st, "overheat_t", 0.0) or 0.0) > 0.0:
                    return "overheat"
            except (TypeError, ValueError):
                pass
            if str(getattr(st, "dash_phase", "") or "") in ("windup", "dash"):
                return "dash"
        return "idle"
    if kind == "GROK_CACHE":
        return "idle"
    return None


def _grok_faces_right(b, n):
    """原图朝左；冲刺锁定目标或玩家位于右侧时水平镜像。"""
    st = getattr(b, "grok_state", None)
    target = None
    if (st is not None
            and str(getattr(st, "dash_phase", "") or "") in ("windup", "dash")):
        try:
            target = (float(st.dash_tx), float(st.dash_ty))
        except (AttributeError, TypeError, ValueError):
            target = None
    if target is None:
        p = getattr(b, "player_node", None)
        if p is not None:
            try:
                target = (float(p.x), float(p.y))
            except (AttributeError, TypeError, ValueError):
                target = None
    return bool(target is not None and target[0] > float(n.x))


def _frame_for(b, n):
    state = current_art_state(b, n)
    if state is None:
        return None
    flip = bool(n.kind == "GROK_BOSS" and _grok_faces_right(b, n))
    return new_bosses_art.get_frame(n.kind, state, flip=flip)


def _art_bounds_for_frame(frame):
    if frame is None:
        return None
    w, h = frame.get_size()
    return (max(w, h) * 0.5, w * 0.5, h * 0.5)


def art_bounds(b, n):
    """返回当前正式帧的 (外接半径, 半宽, 半高)；缺图/坏图返回 None。"""
    bounds = _art_bounds_for_frame(_frame_for(b, n))
    if bounds is None:
        return None
    return (max(float(getattr(n, "r", 0.0) or 0.0), bounds[0]),
            bounds[1], bounds[2])


def draw_battle_body(surf, b, n, x, y):
    """绘制新 Boss / 缓存卫星的本体；成功接管返回 True，否则保留占位。"""
    if n.kind not in NEW_BOSS_ART_KINDS:
        return False
    state = current_art_state(b, n)
    if state is None:
        return False
    flip = bool(n.kind == "GROK_BOSS" and _grok_faces_right(b, n))
    frame = new_bosses_art.get_frame(n.kind, state, flip=flip)
    if frame is None:
        return False
    flash = float(getattr(n, "hit_flash", 0.0) or 0.0)
    if flash > 0.0:
        frame = frame.copy()
        v = max(0, min(180, int(150 * min(1.0, flash))))
        frame.fill((v, v, v), special_flags=pygame.BLEND_RGB_ADD)
    surf.blit(frame, frame.get_rect(center=(int(round(x)), int(round(y)))))
    return True


# ==================================================================== 1. 九宫门禁
def _draw_captcha_world(surf, b, ox, oy, t):
    st = getattr(b, "captcha_state", None)
    if st is None or not st.active:
        return
    if st.challenge_active:
        zx, zy = st.zone_x + ox, st.zone_y + oy
        zr = int(round(st.zone_r))
        prog = clamp(st.zone_prog / max(0.01, st.zone_need), 0.0, 1.0)
        pulse = 0.5 + 0.5 * math.sin(t * 6.0)
        # 绿色真签收校验圈
        ring_s = pygame.Surface((zr * 2 + 12, zr * 2 + 12), pygame.SRCALPHA)
        rc = (zr + 6, zr + 6)
        pygame.draw.circle(ring_s, GREEN + (int(34 + 34 * prog + 14 * pulse),), rc, zr)
        pygame.draw.circle(ring_s, GREEN + (220,), rc, zr, 3)
        surf.blit(ring_s, (int(zx - zr - 6), int(zy - zr - 6)))
        # 签收进度弧
        if prog > 0.01:
            arc_r = pygame.Rect(int(zx - zr + 6), int(zy - zr + 6), (zr - 6) * 2, (zr - 6) * 2)
            pygame.draw.arc(surf, WHITE, arc_r, -math.pi / 2,
                            -math.pi / 2 + prog * math.tau, 5)
        lbl = "滑块签收 %d%%" % int(round(prog * 100)) if st.phase2 else "站入签收 %d%%" % int(round(prog * 100))
        blit_text(surf, "✓ " + lbl, (zx, zy - 6), 16, WHITE, bold=True, anchor="center", shadow=1)
        blit_text(surf, "剩余 %.1fs" % st.challenge_t, (zx, zy + 18), 13, GREEN,
                  bold=True, mono=True, anchor="center", shadow=1)


def _draw_captcha_overlay(surf, b, ox, oy, t):
    st = getattr(b, "captcha_state", None)
    if st is None or not st.active or st.boss is None or not st.boss.alive:
        return
    boss = st.boss
    bx, by = boss.x + ox, boss.y + oy
    r = max(24, int(round(boss.r)))
    bounds = art_bounds(b, boss)
    ring_r = bounds[0] + 8 if bounds is not None else r + 16
    label_y = by - (bounds[2] + 26 if bounds is not None else r + 24)

    # 无正式素材时才绘制 3x3 占位核心；正式帧已带九宫格，不再覆盖本体。
    if bounds is None:
        cell = max(8, int(r * 0.42))
        gap = 3
        total = cell * 3 + gap * 2
        x0, y0 = int(bx - total // 2), int(by - total // 2)
        col = GOLD if st.exposed_t > 0 else CYAN
        for gy in range(3):
            for gx in range(3):
                lit = ((gx + gy + int(t * 4)) % 3 == 0)
                c = WHITE if (st.exposed_t > 0 and lit) else (col if lit else dim(col, 0.45))
                pygame.draw.rect(surf, c, (x0 + gx * (cell + gap), y0 + gy * (cell + gap), cell, cell),
                                 0 if lit else 1, border_radius=2)
    if st.exposed_t > 0:
        dashed_circle(surf, GOLD, bx, by, ring_r, 10, 5, 3, 230)
        blit_text(surf, "验证通过 · 易伤 %.1fs" % st.exposed_t, (bx, label_y),
                  15, GOLD, bold=True, anchor="midbottom", shadow=1)
    else:
        pygame.draw.circle(surf, with_alpha(CYAN, 175), (int(bx), int(by)), int(round(ring_r)), 3)
        blit_text(surf, "协议屏障 75% 减伤", (bx, label_y),
                  13, CYAN, bold=True, anchor="midbottom", shadow=1)

    # 伪造节点标记
    for n in getattr(b.graph, "nodes", ()):
        if n.alive and n.data.get("captcha_fake_node"):
            fx, fy = n.x + ox, n.y + oy
            dashed_circle(surf, RED, fx, fy, n.r + 10, 6, 4, 2, 220)
            blit_text(surf, "剪断伪造链", (fx, fy - n.r - 12), 12, RED,
                      bold=True, anchor="midbottom", shadow=1)

    # 顶部机制提示条
    if st.challenge_active:
        txt = "人机核验中（%.1fs） · 站进绿圈签收 或 剪断伪造链 %d/%d" % (
            st.challenge_t, st.fake_cuts_done, st.fake_cuts_need)
        _draw_top_pill(surf, txt, GREEN if st.zone_prog > 0 else CYAN)
    elif st.banner_t > 0 and st.banner_line:
        _draw_top_pill(surf, st.banner_line, GOLD if st.exposed_t > 0 else CYAN)


# ==================================================================== 2. 毒舌刺头 Grok
def _draw_grok_world(surf, b, ox, oy, t):
    st = getattr(b, "grok_state", None)
    if st is None or not st.active or st.boss is None or not st.boss.alive:
        return
    boss = st.boss
    bx, by = boss.x + ox, boss.y + oy
    # 二阶段冲刺前摇猩红轨迹线
    if st.dash_phase == "windup":
        tx, ty = st.dash_tx + ox, st.dash_ty + oy
        pygame.draw.line(surf, RED, (bx, by), (tx, ty), 4)
        dashed_circle(surf, RED, tx, ty, 32, 6, 4, 2, 210)
        blit_text(surf, "⚠ 猩红斜切", ((bx + tx) / 2, (by + ty) / 2 - 14),
                  14, RED, bold=True, anchor="center", shadow=1)
    # 算力赌约脉冲红线连向玩家
    if st.wager_active and b.player_node is not None:
        px, py = b.player_node.x + ox, b.player_node.y + oy
        pygame.draw.line(surf, with_alpha(RED, 110), (bx, by), (px, py), 2)


def _draw_grok_overlay(surf, b, ox, oy, t):
    st = getattr(b, "grok_state", None)
    if st is None or not st.active or st.boss is None or not st.boss.alive:
        return
    boss = st.boss
    bx, by = boss.x + ox, boss.y + oy
    r = max(24, int(round(boss.r)))
    bounds = art_bounds(b, boss)
    ring_r = bounds[0] + 8 if bounds is not None else r + 16
    label_y = by - (bounds[2] + 26 if bounds is not None else r + 24)

    # 无正式素材时才绘制 X 交叉占位本体；正式帧自带 X 徽记，不再覆盖。
    if bounds is None:
        arm = int(r * 0.72)
        col = GOLD if st.overheat_t > 0 else (RED if st.phase2 else AMBER)
        pygame.draw.line(surf, WHITE, (bx - arm, by - arm), (bx + arm, by + arm), 4)
        pygame.draw.line(surf, col, (bx + arm, by - arm), (bx - arm, by + arm), 4)

    if st.overheat_t > 0:
        dashed_circle(surf, GOLD, bx, by, ring_r, 8, 5, 3, 235)
        blit_text(surf, "过热宕机 · 1.6× 易伤 %.1fs" % st.overheat_t,
                  (bx, label_y), 15, GOLD, bold=True, anchor="midbottom", shadow=1)
    elif st.wager_active:
        frac = clamp(st.wager_t / max(0.01, st.wager_max_t), 0.0, 1.0)
        arc_radius = bounds[0] + 8 if bounds is not None else r + 14
        arc_r = pygame.Rect(int(bx - arc_radius), int(by - arc_radius),
                            int(arc_radius * 2), int(arc_radius * 2))
        pygame.draw.arc(surf, RED, arc_r, -math.pi / 2, -math.pi / 2 + frac * math.tau, 4)
        blit_text(surf, "算力赌约 %.1fs · 剪链 %d/%d" % (st.wager_t, st.wager_cuts, st.wager_need),
                  (bx, label_y), 15, RED, bold=True, anchor="midbottom", shadow=1)
    else:
        layers = len(b.grok_caches()) if hasattr(b, "grok_caches") else 0
        if layers > 0:
            hint_y = by - (bounds[2] + 26 if bounds is not None else r + 22)
            blit_text(surf, "X-超频 ×%d" % layers, (bx, hint_y),
                      13, AMBER, bold=True, anchor="midbottom", shadow=1)

    # 浮游缓存标记
    for c in (b.grok_caches() if hasattr(b, "grok_caches") else ()):
        cx, cy = c.x + ox, c.y + oy
        c_bounds = art_bounds(b, c)
        c_ring = c_bounds[0] + 8 if c_bounds is not None else c.r + 7
        dashed_circle(surf, AMBER if not st.wager_active else RED, cx, cy, c_ring, 5, 4, 2, 210)
        if st.wager_active:
            cut_y = cy - (c_bounds[2] + 10 if c_bounds is not None else c.r + 10)
            blit_text(surf, "剪！", (cx, cut_y), 12, RED, bold=True, anchor="midbottom", shadow=1)

    # 毒舌台词气泡
    if st.taunt_t > 0 and st.taunt_line:
        ty = by + (bounds[2] + 26 if bounds is not None else r + 24)
        blit_text(surf, st.taunt_line, (bx, ty), 15, (255, 226, 210),
                  bold=True, anchor="midtop", shadow=2)

    if st.wager_active:
        txt = "Grok 算力赌约（%.1fs）：剪断 %d/%d 条浮游缓存链 → 过热宕机 + 回满 WORK！" % (
            st.wager_t, st.wager_cuts, st.wager_need)
        _draw_top_pill(surf, txt, RED)


def _draw_top_pill(surf, text, color):
    pw = min(W - 180, max(540, len(text) * 18 + 64))
    ph = 40
    rx = (W - pw) // 2
    ry = 86
    panel = pygame.Surface((pw, ph), pygame.SRCALPHA)
    pygame.draw.rect(panel, (10, 14, 22, 215), (0, 0, pw, ph), border_radius=12)
    pygame.draw.rect(panel, color + (210,), (0, 0, pw, ph), 2, border_radius=12)
    surf.blit(panel, (rx, ry))
    blit_text(surf, text, (W // 2, ry + ph // 2), 16, WHITE, bold=True, anchor="center", shadow=1)

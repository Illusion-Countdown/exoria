# -*- coding: utf-8 -*-
"""双子守卫「！？极其猫？！」的临时占位表现（#310）。

正式素材与 HUD 由 #311/#313 接；这里只保证本地展示关可读、可玩：
两只猫用不同几何形状区分，路由显示星标与状态，危险招式显示粗线/圆。
"""
import math

import pygame

from ..const import (
    PLAY, CYAN, GOLD, MAGENTA, PURPLE, WHITE, DIM, RED, AMBER,
    mix, clamp, with_alpha, blit_text, dim,
)
from ..battle.twin_cat_boss import (
    TWIN_FLASH, TWIN_PRO, TWIN_SYNC_KIND, TWIN_BUILD_PAUSE_RADIUS,
)


def _state(b):
    return getattr(b, "twin_state", None)


def _cat_color(n, st):
    if n.data.get("twin_downed"):
        return DIM
    if n.kind == TWIN_FLASH:
        return CYAN
    return GOLD if st.revive_tier >= 1 else PURPLE


def draw_node(surf, b, n, x, y, hover=False, t_now=0.0):
    """画出占位节点；返回 True 表示这个 kind 已被本模块接管。"""
    st = _state(b)
    if st is None or not st.active:
        return False
    if n.kind == TWIN_SYNC_KIND:
        r = max(12.0, float(n.r))
        col = GOLD if st.link_state == "synced" else (
            AMBER if st.link_state == "desynced" else DIM)
        if st.link_state in ("split", "rebuilding_link"):
            col = RED if st.link_state == "split" else DIM
        pts = []
        for i in range(8):
            rr = r if i % 2 == 0 else r * 0.38
            a = -math.pi / 2 + i * math.tau / 8 + t_now * 0.4
            pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
        pygame.draw.polygon(surf, with_alpha(col, 65), pts)
        pygame.draw.polygon(surf, col, pts, 2)
        blit_text(surf, "ROUTER", (x, y + r + 8), 10, col,
                  anchor="midtop", mono=True)
        return True
    if n.kind not in (TWIN_FLASH, TWIN_PRO):
        return False

    col = _cat_color(n, st)
    r = max(12.0, float(n.r))
    # 两只猫用耳朵与内圈区分；图片素材由 #313 提供，这里是占位几何体。
    if n.kind == TWIN_FLASH:
        pts = [(x - r * 0.82, y - r * 0.35), (x - r * 0.67, y - r * 1.1),
               (x - r * 0.25, y - r * 0.62)]
        pts2 = [(x + r * 0.82, y - r * 0.35), (x + r * 0.67, y - r * 1.1),
                (x + r * 0.25, y - r * 0.62)]
        pygame.draw.polygon(surf, dim(col, 0.75), pts)
        pygame.draw.polygon(surf, dim(col, 0.75), pts2)
        body = (int(x - r), int(y - r * 0.62), int(r * 2), int(r * 2))
        pygame.draw.ellipse(surf, (14, 23, 28), body)
        pygame.draw.ellipse(surf, col, body, 2)
        pygame.draw.arc(surf, col, (x - r * 0.62, y - r * 0.24,
                                     r * 1.24, r * 0.9), 0, math.pi, 2)
    else:
        body = (int(x - r), int(y - r * 0.78), int(r * 2), int(r * 1.8))
        pygame.draw.ellipse(surf, (20, 18, 16), body)
        pygame.draw.ellipse(surf, col, body, 2)
        pygame.draw.rect(surf, col,
                         (x - r * 0.52, y - r * 0.2,
                          r * 1.04, r * 0.8), 2)
        pygame.draw.line(surf, col, (x - r * 0.45, y), (x + r * 0.45, y), 2)
    label = "FLASH" if n.kind == TWIN_FLASH else "PRO"
    blit_text(surf, label, (x, y - r - 32), 11, col,
              anchor="midtop", mono=True)
    if n.hit_flash > 0:
        pygame.draw.circle(surf, with_alpha(WHITE, int(130 * n.hit_flash)),
                           (int(x), int(y)), int(r + 3), 2)
    # 简单血条：占位 HUD；正式双血条由 #311 实现。
    hpw = max(46, int(r * 2.0))
    bar = pygame.Rect(int(x - hpw / 2), int(y - r - 14), hpw, 5)
    pygame.draw.rect(surf, (28, 22, 22), bar)
    frac = clamp(n.hp / max(1.0, n.max_hp), 0.0, 1.0)
    if frac > 0:
        pygame.draw.rect(surf, col, (bar.x, bar.y, max(1, int(hpw * frac)), 5))
    if n.data.get("twin_downed"):
        blit_text(surf, "DOWN", (x, y + r + 5), 10, DIM,
                  anchor="midtop", mono=True)
    elif n.kind == TWIN_FLASH and st.flash_hallucination:
        blit_text(surf, "HALLUCINATING", (x, y + r + 5), 9, AMBER,
                  anchor="midtop", mono=True)
    if n.kind == TWIN_PRO and st.pro_thinking_blocked:
        blit_text(surf, "THINK BLOCKED", (x, y + r + 19), 9, AMBER,
                  anchor="midtop", mono=True)
    blit_text(surf, n.name, (x, y + r + 33), 9, DIM,
              anchor="midtop")
    return True


def _line(surf, a, b, color, width=2):
    pygame.draw.line(surf, color, (int(a[0]), int(a[1])),
                     (int(b[0]), int(b[1])), width)


def _flash_cone(surf, n, x, y, st, color):
    """用粗扇形线提示爪击；只作占位预警。"""
    ang = math.atan2(st.flash_action_aim_y - st.flash_action_from_y,
                     st.flash_action_aim_x - st.flash_action_from_x)
    radius = 125.0 * 2560.0 / 1920.0
    for off in (-math.pi / 4, 0.0, math.pi / 4):
        a = ang + off
        _line(surf, (x, y),
              (x + math.cos(a) * radius, y + math.sin(a) * radius),
              with_alpha(color, 130), 2)
    pygame.draw.arc(surf, with_alpha(color, 160),
                    (x - radius, y - radius, radius * 2, radius * 2),
                    -(ang + math.pi / 4), -(ang - math.pi / 4), 2)


def draw_world(surf, b, ox, oy, t_now=0.0):
    """在引用边之下画粗占位预警与构建圈；所有状态只读。"""
    st = _state(b)
    if st is None or not st.active:
        return
    px, py = b.player_node.x, b.player_node.y
    cx, cy = PLAY.centerx, PLAY.y

    # 双子协同：两条交叉扫描线 + THINKING 读条。
    if st.synergy_active:
        x, y = st.synergy_x + ox, st.synergy_y + oy
        col = with_alpha(RED, 150) if st.synergy_phase == "thinking" else with_alpha(AMBER, 130)
        a = st.synergy_angle
        for ang in (a, a + math.pi / 2):
            dx, dy = math.cos(ang) * 3000.0, math.sin(ang) * 3000.0
            _line(surf, (x - dx, y - dy), (x + dx, y + dy), col, 4)
        blit_text(surf, "THINKING %.1fs" % max(0.0, st.synergy_t),
                  (x, y - 30), 15, RED, anchor="midbottom", mono=True)

    # flash 攻击预警：长条 / 圆形落点 / 扇形。
    if st.flash is not None and st.flash_action and st.flash_action_phase == "windup":
        if st.flash_action == "dash":
            a = (st.flash_action_from_x + ox, st.flash_action_from_y + oy)
            z = (st.flash_action_aim_x + ox, st.flash_action_aim_y + oy)
            _line(surf, a, z, with_alpha(AMBER, 170), 8)
            blit_text(surf, "FLASH DASH %.1fs" % st.flash_action_t,
                      (z[0], z[1] - 20), 14, AMBER,
                      anchor="midbottom", mono=True)
        elif st.flash_action == "pounce":
            x, y = st.flash_action_aim_x + ox, st.flash_action_aim_y + oy
            rad = 85.0 * 2560.0 / 1920.0
            pygame.draw.circle(surf, with_alpha(AMBER, 80),
                               (int(x), int(y)), int(rad), 2)
            pygame.draw.circle(surf, with_alpha(AMBER, 160),
                               (int(x), int(y)), 5)
            blit_text(surf, "POUNCE %.1fs" % st.flash_action_t,
                      (x, y - rad - 8), 13, AMBER,
                      anchor="midbottom", mono=True)
        elif st.flash_action == "slash" and st.flash is not None:
            _flash_cone(surf, st.flash, st.flash.x + ox, st.flash.y + oy,
                        st, AMBER)
            blit_text(surf, "SLASH", (st.flash.x + ox, st.flash.y + oy + st.flash.r + 25),
                      12, AMBER, anchor="midtop", mono=True)
    # pro 读条。
    if st.pro is not None and st.pro_action in ("ring", "praise"):
        x, y = st.pro.x + ox, st.pro.y + oy
        label = "THINKING RING" if st.pro_action == "ring" else "PRAISE"
        blit_text(surf, "%s %.1fs" % (label, st.pro_action_t),
                  (x, y - st.pro.r - 40), 14, GOLD,
                  anchor="midbottom", mono=True)
        if st.pro_action == "ring":
            pygame.draw.circle(surf, with_alpha(GOLD, 100),
                               (int(x), int(y)), int(st.pro.r + 24), 2)
        else:
            ang = math.atan2(py - st.pro.y, px - st.pro.x)
            for off in (-math.radians(28), math.radians(28)):
                _line(surf, (x, y),
                      (x + math.cos(ang + off) * 420.0,
                       y + math.sin(ang + off) * 420.0),
                      with_alpha(GOLD, 140), 2)

    # 构建圆环 / 暂停状态；只画占位粗圈和进度。
    if st.downed_who is not None:
        downed = st.flash if st.downed_who == "flash" else st.pro
        if downed is not None:
            x, y = downed.x + ox, downed.y + oy
            rad = 220.0 * 2560.0 / 1920.0
            if st.rebuild_total_t > 0.0:
                frac = clamp(st.rebuild_t / st.rebuild_total_t, 0.0, 1.0)
                col = AMBER if st.rebuild_paused else (GOLD if st.downed_who == "pro" else CYAN)
                pygame.draw.circle(surf, with_alpha(col, 120),
                                   (int(x), int(y)), int(rad), 2)
                if frac > 0:
                    pygame.draw.arc(surf, col,
                                    (x - rad, y - rad, rad * 2, rad * 2),
                                    -math.pi / 2,
                                    -math.pi / 2 + math.tau * frac, 5)
                label = "BUILD %.1fs" % max(0.0, st.rebuild_t)
                if st.rebuild_paused:
                    label += "  PAUSED"
                blit_text(surf, label, (x, y - rad - 10), 15, col,
                          anchor="midbottom", mono=True)
            else:
                blit_text(surf, "MEMORY REWIND %.1fs" % max(0.0, st.rewind_t),
                          (x, y - 50), 14, AMBER,
                          anchor="midbottom", mono=True)

    # 占位状态摘要：正式 HUD 由 B #311 替换。
    if st.link_state != "synced":
        blit_text(surf, "ROUTER: %s" % st.link_state.upper(),
                  (cx + ox, cy + oy + 12), 15, AMBER,
                  anchor="midtop", mono=True)


def draw_hud(screen, b, bx, bw):
    """极简占位双血条；正式双血条、上限损失纹理由 B #311 接入。"""
    st = _state(b)
    if st is None or not st.active:
        return
    blit_text(screen, "！？极其猫？！", (bx, 163), 14, GOLD,
              anchor="topleft", bold=True)
    states = {"synced": ("SYNCED", CYAN), "desynced": ("DESYNCED", AMBER),
              "split": ("CONTEXT SPLIT", RED),
              "rebuilding_link": ("REBUILDING LINK", DIM),
              "disabled": ("LINK DISABLED", DIM)}
    text, col = states.get(st.link_state, (st.link_state.upper(), DIM))
    blit_text(screen, "%s · REVIVE %d/2" % (text, st.revives_left),
              (bx + bw, 163), 12, col, anchor="topright", mono=True)
    for i, (label, n) in enumerate((("FLASH", st.flash),
                                    ("PRO", st.pro))):
        if n is None:
            continue
        y = 193 + i * 24
        blit_text(screen, label, (bx, y - 2), 11, _cat_color(n, st),
                  mono=True)
        bar = pygame.Rect(bx + 64, y, bw - 64 - 110, 12)
        pygame.draw.rect(screen, (28, 21, 19), bar)
        frac = clamp(n.hp / max(1.0, n.max_hp), 0.0, 1.0)
        if frac > 0:
            pygame.draw.rect(screen, _cat_color(n, st),
                             (bar.x, bar.y, max(1, int(bar.w * frac)), bar.h))
        blit_text(screen, "%d/%d" % (int(max(0, n.hp)), int(n.max_hp)),
                  (bx + bw, y - 2), 11, WHITE, anchor="topright",
                  mono=True)

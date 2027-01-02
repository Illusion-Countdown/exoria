# -*- coding: utf-8 -*-
"""战斗胜利后的独立结算界面：普通 / Boss 选牌 / 层守卫转层 / 终局。"""
import math
import os
import random

import pygame
from . import item_art

from memory_run.const import W, H, blit_text, text_w, get_font, panel, dim, mix, glow, GREEN
from memory_run.core.cards import CARD_DEFS
from memory_run.ui import item_cards
from memory_run.ui import redesign as R
from memory_run.ui.tooltip import draw_tooltip, card_tooltip_data


MODE_NAME = {
    "ANNIHILATE": "标准歼灭",
    "TIMED_CLEAR": "限时清场",
    "BREAK_CORE": "核心破坏",
    "TIMED_BREAK_CORE": "限时核心破坏",
}

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_VICTORY_BG_CACHE = None
_PORTRAIT_CACHE = {}
_MOTE_SEED = None


def _rarity_cn(v):
    return ("基础", "进阶", "稀有", "史诗")[max(0, min(3, int(v or 0)))]


def _get_motes(count=72):
    global _MOTE_SEED
    if _MOTE_SEED is None or len(_MOTE_SEED) != count:
        rnd = random.Random(20270102)
        _MOTE_SEED = [
            (
                rnd.random() * W,
                rnd.random() * H,
                rnd.uniform(0.35, 1.35),   # speed
                rnd.uniform(0.0, math.tau),  # phase
                rnd.uniform(1.6, 4.4),     # radius
                rnd.random(),              # color bias (gold / cyan / white)
            )
            for _ in range(count)
        ]
    return _MOTE_SEED


def _hero_identity(run):
    """返回当前操控角色的 (girl_id, display_name, accent_color)。"""
    raw_id = str(getattr(run, "girl_id", None) or "deepseek").lower()
    if raw_id in ("claude",):
        girl_id, default_name, accent = "claude", "Claude", (255, 176, 98)
    else:
        girl_id, default_name, accent = "deepseek", "DeepSeek", (102, 226, 255)
    girl = getattr(run, "girl", None)
    name = girl.get("name") if isinstance(girl, dict) else None
    return girl_id, (name or default_name), accent


def _load_hero_portrait(girl_id, target_h=1120):
    gid = "claude" if str(girl_id or "").lower() == "claude" else "deepseek"
    key = (gid, int(target_h))
    if key in _PORTRAIT_CACHE:
        return _PORTRAIT_CACHE[key]
    filename = "dialogue.png" if gid == "claude" else "portrait.png"
    path = os.path.join(_ROOT_DIR, "assets", gid, filename)
    if not os.path.isfile(path) and gid != "deepseek":
        path = os.path.join(_ROOT_DIR, "assets", "deepseek", "portrait.png")
    try:
        raw = pygame.image.load(path).convert_alpha()
    except (OSError, pygame.error):
        _PORTRAIT_CACHE[key] = None
        return None
    rw, rh = raw.get_size()
    if rh <= 0:
        _PORTRAIT_CACHE[key] = None
        return None
    scale = target_h / float(rh)
    nw = max(1, int(round(rw * scale)))
    nh = max(1, int(round(target_h)))
    img = pygame.transform.smoothscale(raw, (nw, nh))
    # 底部柔和渐隐，使立绘自然融入金色晨曦光海
    fade_h = max(1, int(nh * 0.24))
    fade = pygame.Surface((nw, nh), pygame.SRCALPHA)
    fade.fill((255, 255, 255, 255))
    for yy in range(fade_h):
        t = yy / float(fade_h)
        a = int(255 * (1.0 - t * t))
        pygame.draw.line(fade, (255, 255, 255, a), (0, nh - fade_h + yy), (nw, nh - fade_h + yy))
    img.blit(fade, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    _PORTRAIT_CACHE[key] = img
    return img


def _build_victory_bg():
    """终局远征胜利背景：破晓星海 + 金青极光束 + 淡雅 Git 分支星轨脉络。"""
    global _VICTORY_BG_CACHE
    if _VICTORY_BG_CACHE is not None:
        return _VICTORY_BG_CACHE
    surf = pygame.Surface((W, H))
    sea_path = os.path.join(_ROOT_DIR, "assets", "menu", "startup", "sea.png")
    try:
        sea = pygame.image.load(sea_path).convert()
        sea = pygame.transform.smoothscale(sea, (W, H))
        surf.blit(sea, (0, 0))
        # 柔暗纱提纯色阶，再叠上温暖破晓金青氛围
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((8, 12, 26, 138))
        surf.blit(veil, (0, 0))
    except (OSError, pygame.error):
        top, bot = (12, 16, 38), (6, 9, 20)
        for yy in range(H):
            pygame.draw.line(surf, mix(top, bot, yy / float(H - 1)), (0, yy), (W, yy))

    # 破晓暖金 + 青蓝 + 微紫极光光晕（呼应失联雾潮散去）
    glow(surf, int(W * 0.30), int(H * 0.48), 900, (92, 218, 255), 0.24)
    glow(surf, int(W * 0.64), int(H * 0.36), 980, (255, 198, 92), 0.28)
    glow(surf, int(W * 0.80), int(H * 0.72), 720, (132, 240, 190), 0.14)
    glow(surf, int(W * 0.46), int(H * 0.88), 860, (255, 168, 92), 0.18)

    # 柔和斜向曙光射线（小尺寸渲染后双线性放大 + 径向衰减， silky-soft 体积光）
    rw_s, rh_s = 640, 360
    rays = pygame.Surface((rw_s, rh_s), pygame.SRCALPHA)
    ox, oy = int(rw_s * 0.56), -40
    for ang_deg, spread_deg, peak_a, col in (
        (114, 24, 28, (255, 224, 150)),
        (132, 30, 22, (255, 206, 118)),
        (150, 20, 18, (120, 228, 255)),
        (96, 22, 16, (255, 214, 134)),
        (166, 24, 12, (112, 226, 208)),
    ):
        # 多层嵌套窄楔形模拟柔和边缘渐变（无需逐像素慢循环）
        for step in (1.0, 0.72, 0.46, 0.24):
            half = spread_deg * 0.5 * step
            a1 = math.radians(ang_deg - half)
            a2 = math.radians(ang_deg + half)
            dist = 760
            pts = [
                (ox, oy),
                (ox + math.cos(a1) * dist, oy + math.sin(a1) * dist),
                (ox + math.cos(a2) * dist, oy + math.sin(a2) * dist),
            ]
            pygame.draw.polygon(rays, col + (max(2, int(peak_a * 0.36)),), pts)
    # 纵向淡出，让光线温柔融进底部星海
    fade_v = pygame.Surface((rw_s, rh_s), pygame.SRCALPHA)
    for yy in range(rh_s):
        t = yy / float(rh_s - 1)
        a = int(255 * max(0.0, (1.0 - t) ** 1.15))
        pygame.draw.line(fade_v, (255, 255, 255, a), (0, yy), (rw_s, yy))
    rays.blit(fade_v, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    surf.blit(pygame.transform.smoothscale(rays, (W, H)), (0, 0))

    # 淡雅远景 Git 分支星轨弧线（呼应 EXORIA 的分支林海世界观）
    constellation = pygame.Surface((W, H), pygame.SRCALPHA)
    lane_specs = (
        (0.76, -0.18, 0.24, (255, 214, 128, 52), 2),
        (0.81, -0.11, 0.30, (118, 228, 255, 42), 1),
        (0.85, -0.05, 0.36, (255, 198, 112, 34), 1),
    )
    for base_y, lift_y, curve_amp, line_col, lw in lane_specs:
        pts = []
        nodes = []
        for i in range(65):
            t = i / 64.0
            px = -40 + t * (W + 80)
            py = H * (base_y + lift_y * t) - math.sin(t * math.pi) * (H * curve_amp * 0.38)
            py += math.sin(t * math.tau * 1.2 + base_y * 7.0) * 26.0
            pts.append((px, py))
            if i in (8, 18, 29, 41, 52, 60):
                nodes.append((int(px), int(py)))
        pygame.draw.lines(constellation, line_col, False, pts, lw)
        for nx, ny in nodes:
            pygame.draw.circle(constellation, line_col[:3] + (min(160, line_col[3] * 2),), (nx, ny), 5)
            pygame.draw.circle(constellation, (255, 248, 220, 120), (nx, ny), 2)
    surf.blit(constellation, (0, 0))

    # 顶部与底部极柔暗纱，保证文字对比度
    top_fade = pygame.Surface((W, 130), pygame.SRCALPHA)
    for yy in range(130):
        a = int(136 * ((1.0 - yy / 130.0) ** 1.6))
        pygame.draw.line(top_fade, (6, 9, 20, a), (0, yy), (W, yy))
    surf.blit(top_fade, (0, 0))
    bot_fade = pygame.Surface((W, 110), pygame.SRCALPHA)
    for yy in range(110):
        a = int(124 * ((yy / 110.0) ** 1.5))
        pygame.draw.line(bot_fade, (6, 9, 20, a), (0, yy), (W, yy))
    surf.blit(bot_fade, (0, H - 110))

    _VICTORY_BG_CACHE = surf
    return surf


def _draw_astrolabe(screen, cx, cy, outer_r, col, t_sec, alpha_scale=1.0):
    """星盘细环与刻度：轻盈、梦幻且具秩序感的计算机星象语言。"""
    size = int(outer_r * 2 + 24)
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    oc = size // 2
    r1 = int(outer_r)
    r2 = int(outer_r * 0.80)
    r3 = int(outer_r * 0.62)
    a_out = int(58 * alpha_scale)
    a_mid = int(96 * alpha_scale)
    a_tick = int(112 * alpha_scale)
    pygame.draw.circle(surf, col + (a_out,), (oc, oc), r1, 1)
    pygame.draw.circle(surf, col + (a_mid,), (oc, oc), r2, 2)
    pygame.draw.circle(surf, mix(col, (255, 255, 255), 0.35) + (int(44 * alpha_scale),), (oc, oc), r3, 1)
    # 旋转刻度
    rot = t_sec * 0.14
    for i in range(24):
        ang = rot + i * (math.tau / 24.0)
        is_major = (i % 6 == 0)
        len_in = 14 if is_major else 6
        x1 = oc + math.cos(ang) * (r1 - len_in)
        y1 = oc + math.sin(ang) * (r1 - len_in)
        x2 = oc + math.cos(ang) * (r1 + (4 if is_major else 0))
        y2 = oc + math.sin(ang) * (r1 + (4 if is_major else 0))
        pygame.draw.line(surf, col + (a_tick if is_major else int(a_tick * 0.55),),
                         (x1, y1), (x2, y2), 2 if is_major else 1)
    # 轨道星点
    for idx, (rr, spd, phase) in enumerate(((r1, 0.24, 0.4), (r2, -0.32, 2.2), (r3, 0.48, 4.1))):
        ang = t_sec * spd + phase
        sx = int(oc + math.cos(ang) * rr)
        sy = int(oc + math.sin(ang) * rr)
        pygame.draw.circle(surf, (255, 246, 214, int(190 * alpha_scale)), (sx, sy), 4 if idx == 0 else 3)
    screen.blit(surf, (int(cx - oc), int(cy - oc)))


def _draw_motes(screen, t_sec, primary, gold, count=72, alpha_mul=1.0):
    """缓升的微光星尘 / 数据粒子。"""
    motes = _get_motes(count)
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    for bx, by, spd, phase, rad, bias in motes:
        yy = (by - t_sec * 24.0 * spd) % (H + 40) - 20
        xx = bx + math.sin(t_sec * 0.75 * spd + phase) * 18.0
        pulse = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(t_sec * 2.1 + phase * 1.7))
        a = int(145 * pulse * alpha_mul)
        if bias < 0.48:
            col = gold
        elif bias < 0.80:
            col = primary
        else:
            col = (242, 248, 255)
        r = max(1, int(round(rad)))
        if r >= 3:
            # 小菱形高光粒子
            pts = [(xx, yy - r * 1.4), (xx + r, yy), (xx, yy + r * 1.4), (xx - r, yy)]
            pygame.draw.polygon(surf, col + (a,), pts)
        else:
            pygame.draw.circle(surf, col + (a,), (int(xx), int(yy)), r)
    screen.blit(surf, (0, 0))


def _draw_diamond_badge(screen, cx, cy, r, col, inner_col=None):
    """精巧的几何菱形徽章（无杂乱文字压图）。"""
    inner_col = inner_col or mix(col, (255, 255, 255), 0.55)
    glow(screen, cx, cy, int(r * 2.4), col, 0.34)
    surf = pygame.Surface((int(r * 3), int(r * 3)), pygame.SRCALPHA)
    oc = surf.get_width() // 2
    pts_out = [(oc, oc - r), (oc + r * 0.78, oc), (oc, oc + r), (oc - r * 0.78, oc)]
    pts_mid = [(oc, oc - r * 0.66), (oc + r * 0.51, oc), (oc, oc + r * 0.66), (oc - r * 0.51, oc)]
    pts_in = [(oc, oc - r * 0.30), (oc + r * 0.24, oc), (oc, oc + r * 0.30), (oc - r * 0.24, oc)]
    pygame.draw.polygon(surf, mix((14, 20, 36), col, 0.32) + (215,), pts_out)
    pygame.draw.polygon(surf, col + (235,), pts_out, 2)
    pygame.draw.polygon(surf, mix(col, (255, 255, 255), 0.25) + (90,), pts_mid)
    pygame.draw.polygon(surf, inner_col + (185,), pts_mid, 1)
    pygame.draw.polygon(surf, inner_col + (245,), pts_in)
    # 两侧星芒短羽
    for sgn in (-1, 1):
        pygame.draw.line(surf, col + (165,), (oc + sgn * r * 0.94, oc), (oc + sgn * r * 1.38, oc), 2)
        pygame.draw.circle(surf, inner_col + (210,), (int(oc + sgn * r * 1.42), oc), 2)
    screen.blit(surf, (int(cx - oc), int(cy - oc)))


def _draw_card(screen, rect, key, selected, pick_index=None, hover=False):
    item_cards.draw_unified_card(
        screen, rect, key,
        selected=selected,
        hover=hover,
        badge_text=(str(pick_index) if selected else None),
        show_desc=True,
    )


def _draw_shard_crest(screen, cx, cy, col, amount_txt, sub_txt, detail_txt, perfect=False):
    """雕塑感碎片徽章舞台：多面菱形晶核 + 双层星环与刻度 + 柔光，告别生硬纯文字。"""
    t_sec = pygame.time.get_ticks() * 0.001
    pulse = 1.0 + 0.06 * math.sin(t_sec * 2.4)
    glow(screen, cx, cy - 10, int(230 * pulse), col, 0.38 if perfect else 0.26)
    _draw_astrolabe(screen, cx, cy - 10, 178, col, t_sec, alpha_scale=1.15 if perfect else 0.88)
    # 菱形古玉碎片晶体
    if not item_art.draw(screen, "shard", cx, cy - 10, 198):
        r_out = 94
        r_in = 58
        pts_out = [(cx, cy - 10 - r_out), (cx + r_out * 0.72, cy - 10),
                   (cx, cy - 10 + r_out), (cx - r_out * 0.72, cy - 10)]
        pts_in = [(cx, cy - 10 - r_in), (cx + r_in * 0.72, cy - 10),
                  (cx, cy - 10 + r_in), (cx - r_in * 0.72, cy - 10)]
        c_surf = pygame.Surface((W, H), pygame.SRCALPHA)
        pygame.draw.polygon(c_surf, mix((10, 22, 34), col, 0.30) + (210,), pts_out)
        pygame.draw.polygon(c_surf, col + (220,), pts_out, 2)
        pygame.draw.polygon(c_surf, mix(col, (255, 255, 255), 0.35) + (70,), pts_in)
        pygame.draw.polygon(c_surf, col + (145,), pts_in, 1)
        screen.blit(c_surf, (0, 0))
    blit_text(screen, amount_txt, (cx, cy - 10), 78, (248, 252, 255),
              bold=True, mono=True, anchor="center", shadow=3)
    blit_text(screen, sub_txt, (cx, cy + 132), 24, col, bold=True, anchor="center")
    blit_text(screen, detail_txt, (cx, cy + 172), 18, (176, 200, 218), anchor="center")


def _draw_fading_line(screen, x, y, w, col, peak=160):
    s = pygame.Surface((max(2, int(w)), 2), pygame.SRCALPHA)
    for lx in range(s.get_width()):
        f = 1.0 - abs((lx / float(max(1, s.get_width() - 1))) * 2.0 - 1.0)
        a = int(peak * (f ** 1.3))
        s.set_at((lx, 0), col + (a,))
        s.set_at((lx, 1), col + (a // 2,))
    screen.blit(s, (int(x), int(y)))


def _draw_glass_button(screen, rect, label, col, hover=False, glow_strength=0.0):
    bw, bh = rect.w, rect.h
    if glow_strength > 0.0:
        glow(screen, rect.centerx, rect.centery, int(bw * 0.62), col, glow_strength)
    cs = pygame.Surface((bw, bh), pygame.SRCALPHA)
    bg_c = mix((10, 22, 34), col, 0.34 if hover else 0.16)
    pygame.draw.rect(cs, bg_c + (226 if hover else 182,), cs.get_rect(), border_radius=18)
    pygame.draw.rect(cs, mix(col, (255, 255, 255), 0.35 if hover else 0.10) + (245 if hover else 172,),
                     cs.get_rect(), 2 if hover else 1, border_radius=18)
    # 顶部细高光条
    hi = pygame.Surface((bw - 32, 2), pygame.SRCALPHA)
    hi.fill((255, 255, 255, 92 if hover else 48))
    cs.blit(hi, (16, 2))
    screen.blit(cs, rect.topleft)
    blit_text(screen, label, rect.center, 24, (250, 252, 255),
              bold=True, anchor="center", shadow=1)


def _draw_final_victory(screen, run, settlement, layer, map_state, mouse):
    """终局远征胜利舞台：破晓星海 + DeepSeek 主角立绘 + 荣誉战绩碑 + 金光星盘。"""
    t_sec = pygame.time.get_ticks() * 0.001
    gold = (255, 208, 108)
    cyan = (102, 226, 255)
    emerald = (108, 240, 178)

    screen.blit(_build_victory_bg(), (0, 0))
    _draw_motes(screen, t_sec, cyan, gold, count=82, alpha_mul=0.92)

    if map_state is not None:
        R.draw_hud(screen, run, map_state, layer)

    # 左侧舞台：当前操控角色立绘 + 背后星盘圣环（背景保持不变）
    girl_id, hero_name, hero_accent = _hero_identity(run)
    portrait_cx, portrait_cy = 670, 745
    glow(screen, portrait_cx, portrait_cy - 10, 480, hero_accent, 0.22)
    glow(screen, portrait_cx + 70, portrait_cy - 120, 420, gold, 0.18)
    _draw_astrolabe(screen, portrait_cx, portrait_cy - 45, 360, gold, t_sec, alpha_scale=0.90)
    portrait = _load_hero_portrait(girl_id, 1120)
    if portrait is not None:
        bob = math.sin(t_sec * 1.6) * 8.0
        pr = portrait.get_rect(midbottom=(portrait_cx, int(H - 18 + bob)))
        screen.blit(portrait, pr)
    else:
        _draw_diamond_badge(screen, portrait_cx, portrait_cy - 60, 118, gold, emerald)

    # 左下角轻盈角色铭牌（无框浮字）
    blit_text(screen, "PROTAGONIST  //  %s" % hero_name, (200, H - 118), 15, hero_accent,
              bold=True, mono=True, anchor="midleft")
    blit_text(screen, "分支林海远征者  ·  已通关", (200, H - 82), 24, (242, 248, 255),
              bold=True, anchor="midleft", shadow=2)

    # 右侧主舞台：远征完成荣誉碑
    rx = 1130
    rw = W - rx - 170
    top_y = 218

    # 徽章 + 英文眉标
    _draw_diamond_badge(screen, rx + 34, top_y + 38, 30, gold, emerald)
    blit_text(screen, "EXPEDITION COMPLETE  //  远征终局胜利", (rx + 92, top_y + 24),
              18, gold, bold=True, mono=True, anchor="midleft")
    blit_text(screen, "雾潮已退  ·  Git 分支林海重归澄明", (rx + 92, top_y + 58),
              19, (196, 218, 234), anchor="midleft")

    # 主标题（大号金白渐变感阴影）
    title = settlement.get("title") or "远征完成"
    glow(screen, rx + 260, top_y + 150, 340, gold, 0.22)
    blit_text(screen, title, (rx + 4, top_y + 148), 96, (255, 250, 236),
              bold=True, anchor="midleft", shadow=4)
    blit_text(screen, "终审官「梁文峰」已击破", (rx + 10, top_y + 228),
              30, gold, bold=True, anchor="midleft", shadow=2)
    mode = settlement.get("mode") or "ANNIHILATE"
    mode_line = "终战形式 · %s / %s    ·    按下方按钮进入终局总成绩" % (
        mode, MODE_NAME.get(mode, mode))
    blit_text(screen, mode_line, (rx + 10, top_y + 272), 19, (186, 208, 224), anchor="midleft")

    _draw_fading_line(screen, rx, top_y + 318, rw, gold, peak=190)

    # 无框通透战绩矩阵（2×2 开放指标 + 纤细分隔线）
    s = run.summary() if hasattr(run, "summary") else {}
    score = int(s.get("score", 0))
    rooms = int(s.get("rooms", 0))
    perfects = int(s.get("perfects", 0))
    secs = int(s.get("time", 0) or 0)
    time_txt = "%d:%02d" % (secs // 60, secs % 60)

    plate_y = top_y + 356
    plate_h = 286
    plate = pygame.Surface((rw, plate_h), pygame.SRCALPHA)
    pygame.draw.rect(plate, (10, 16, 32, 118), plate.get_rect(), border_radius=24)
    pygame.draw.rect(plate, gold + (62,), plate.get_rect(), 1, border_radius=24)
    # 十字细分隔线
    pygame.draw.line(plate, gold + (48,), (rw // 2, 34), (rw // 2, plate_h - 34), 1)
    pygame.draw.line(plate, gold + (48,), (40, plate_h // 2), (rw - 40, plate_h // 2), 1)
    screen.blit(plate, (rx, plate_y))

    stats = [
        ("FINAL SCORE  ·  最终得分", "%d" % score, gold),
        ("ROOMS CLEARED  ·  通关节点", "%d 间" % rooms, (244, 250, 255)),
        ("PERFECT  ·  无伤通关", "%d 次" % perfects, emerald if perfects > 0 else (196, 214, 228)),
        ("TIME  ·  战斗用时", time_txt, cyan),
    ]
    cell_w = rw // 2
    cell_h = plate_h // 2
    for i, (lab, val, vcol) in enumerate(stats):
        cx0 = rx + (i % 2) * cell_w + 46
        cy0 = plate_y + (i // 2) * cell_h
        blit_text(screen, lab, (cx0, cy0 + 42), 15, (166, 192, 214), mono=True, anchor="midleft")
        blit_text(screen, val, (cx0, cy0 + 96), 48 if i == 0 else 40, vcol,
                  bold=True, mono=True, anchor="midleft", shadow=2)

    # 精简构筑快照带（透明玻璃胶囊，零笨重框）
    snap_y = plate_y + plate_h + 44
    g = getattr(getattr(run, "deck", None), "grid", None)
    grid_txt = ("%d×%d" % (g.w, g.h)) if g is not None else "--"
    plugins = list(getattr(run, "plugins", []) or [])
    cap = int(getattr(run, "plugin_capacity", 3) or 3)
    pills = [
        ("剩余生命", "%d / %d" % (max(0, int(round(run.hp))), int(run.max_hp)), emerald),
        ("结余碎片", "◆ %d" % int(run.shards), gold),
        ("内存网格", grid_txt, cyan),
        ("已装插件", "%d / %d" % (len(plugins), cap), (222, 196, 255)),
    ]
    pill_gap = 20
    pill_w = (rw - pill_gap * (len(pills) - 1)) // len(pills)
    for idx_p, (plab, pval, pcol) in enumerate(pills):
        px = rx + idx_p * (pill_w + pill_gap)
        ps = pygame.Surface((pill_w, 82), pygame.SRCALPHA)
        pygame.draw.rect(ps, (10, 18, 32, 108), ps.get_rect(), border_radius=16)
        pygame.draw.rect(ps, pcol + (76,), ps.get_rect(), 1, border_radius=16)
        screen.blit(ps, (px, snap_y))
        blit_text(screen, plab, (px + pill_w // 2, snap_y + 26), 14, (162, 188, 210), anchor="center")
        blit_text(screen, pval, (px + pill_w // 2, snap_y + 56), 22, pcol,
                  bold=True, mono=True, anchor="center")

    # 底部主按钮
    bw, bh = 460, 82
    confirm = pygame.Rect(rx + rw - bw, H - 178, bw, bh)
    chov = mouse is not None and confirm.collidepoint(mouse)
    _draw_glass_button(screen, confirm, "完成远征  ·  查看成绩  →", gold,
                       hover=chov, glow_strength=0.30 if chov else 0.16)
    return {"confirm": confirm, "cards": {}}


def draw_settlement(screen, run, settlement, choices=None, picked=None,
                    layer="runtime", map_state=None, mouse=None):
    """通透现代结算界面（去重框化 + 晶核徽章 + 弹簧选牌）；返回按钮/卡牌命中区域。"""
    choices = list(choices or [])
    picked = list(picked or [])
    kind = settlement.get("kind")

    if kind == "guardian_final":
        return _draw_final_victory(screen, run, settlement, layer, map_state, mouse)

    th = R.theme_for(layer)
    primary, amber = th["primary"], th["amber"]
    perfect = bool(settlement.get("perfect"))
    accent = amber if (kind in ("boss", "guardian_enter_next") or perfect) else primary
    t_sec = pygame.time.get_ticks() * 0.001

    screen.blit(R.background(layer), (0, 0))
    # 柔和通透全屏氛围暗幕
    veil = pygame.Surface((W, H), pygame.SRCALPHA)
    veil.fill((5, 10, 19, 146))
    screen.blit(veil, (0, 0))
    glow(screen, W // 2, 230, 560, accent, 0.18 if perfect else 0.14)
    if kind not in ("boss",):
        glow(screen, 640, 650, 520, accent, 0.16 if perfect else 0.10)
    _draw_motes(screen, t_sec, primary, amber if perfect else th["secondary"],
                count=44 if perfect else 28, alpha_mul=0.62 if perfect else 0.42)
    if map_state is not None:
        R.draw_hud(screen, run, map_state, layer)

    # 开放布局坐标（居中宽屏舞台）
    x, y, w, h = 220, 168, 2120, 1120
    # 顶部无框抬头
    pygame.draw.circle(screen, accent, (x + 12, y + 32), 5)
    blit_text(screen, "BATTLE SETTLEMENT  //  战斗结算", (x + 28, y + 32),
              15, accent, bold=True, mono=True, anchor="midleft")
    blit_text(screen, settlement.get("title") or "战斗胜利", (x + 10, y + 88),
              58, (246, 251, 255), bold=True, anchor="midleft", shadow=2)
    mode = settlement.get("mode") or "ANNIHILATE"
    mode_txt = "战斗形式  ·  %s / %s" % (mode, MODE_NAME.get(mode, mode))
    blit_text(screen, mode_txt, (x + 14, y + 146), 19, (168, 194, 214), anchor="midleft")
    if mode in ("TIMED_CLEAR", "BREAK_CORE", "TIMED_BREAK_CORE"):
        outcome = {"TIMED_CLEAR": "限时清场完成",
                   "BREAK_CORE": "核心击破完成",
                   "TIMED_BREAK_CORE": "限时核心击破完成"}[mode]
        blit_text(screen, "  ·  目标达成：" + outcome,
                  (x + 14 + text_w(mode_txt, 19) + 14, y + 146), 19,
                  GREEN, bold=True, anchor="midleft")
    # 右上角简洁运行状态
    st = "HP %d / %d    ·    碎片 ◆%d" % (int(round(run.hp)), int(run.max_hp), int(run.shards))
    blit_text(screen, st, (x + w - 16, y + 86), 22, (224, 238, 248), mono=True,
              anchor="midright", shadow=1)
    _draw_fading_line(screen, x, y + 186, w, accent, peak=170)

    ui = {"confirm": None, "cards": {}}
    applied = settlement.get("applied") or {}
    if kind == "boss":
        atk_g = int(round(float(settlement.get("atk_add", 0.0) or 0.0)))
        cr_g = int(round(float(settlement.get("crit_rate_add", 0.0) or 0.0) * 100))
        cd_g = int(round(float(settlement.get("crit_dmg_add", 0.0) or 0.0) * 100))
        chips = [
            ("生命恢复", "+%d HP" % (settlement.get("heal_hp") or 0), th["green"]),
            ("碎片战利品", "+◆%d" % (settlement.get("shards") or 0), th["amber"]),
            ("战后属性成长", "ATK+%d · 暴+%d%%/%d%%" % (atk_g, cr_g, cd_g), (255, 198, 96)),
            ("Boss 选牌", "任选 %d 张" % (settlement.get("card_pick") or 2), th["primary"]),
        ]
        cx = x + 18
        for idx_c, (label, value, col) in enumerate(chips):
            if idx_c > 0:
                pygame.draw.line(screen, (46, 68, 86), (cx - 24, y + 218), (cx - 24, y + 278), 1)
            blit_text(screen, label, (cx, y + 226), 15, (156, 184, 206), anchor="midleft")
            blit_text(screen, value, (cx, y + 262), 25 if idx_c == 2 else 28, col, bold=True, mono=True, anchor="midleft")
            cx += 440 if idx_c == 2 else 310
        need_pick = int(settlement.get("card_pick") or 2)
        blit_text(screen, "从以下候选牌中任选 %d 张（已选 %d / %d · 选中后进入仓库，可在整备界面拖入内存网格）" % (
            need_pick, len(picked), need_pick),
                  (x + 18, y + 324), 19, (192, 214, 230), anchor="midleft")
        cards = list(choices[:5])
        if cards:
            from memory_run.ui import ui_feel
            cw, ch, gap = 324, 446, 34
            total = len(cards) * cw + (len(cards) - 1) * gap
            start_x = x + (w - total) // 2
            cy = y + 368
            for i, key in enumerate(cards):
                cr = pygame.Rect(start_x + i * (cw + gap), cy, cw, ch)
                ui["cards"][i] = cr
                pick_i = picked.index(i) + 1 if i in picked else None
                hov = mouse is not None and cr.collidepoint(mouse)
                lift = ui_feel.FX.spring(("settle_card", i), hov or (i in picked), speed=18.0)
                draw_r = cr.move(0, -int(round(14 * lift))) if lift > 0.01 else cr
                _draw_card(screen, draw_r, key, i in picked, pick_i, hover=hov)
                ui_feel.FX.draw_sheen(screen, draw_r, ("settle_card", i), hov, radius=18)
        else:
            blit_text(screen, "本层卡池暂无可选卡牌", (x + w / 2, y + 560), 26,
                      (173, 197, 215), anchor="center")
        confirm_text = "收下奖励并继续"
        confirm_y = y + h - 104
    elif kind == "guardian_enter_next":
        max_add = int(settlement.get("max_hp_add") or 10)
        g_shards = int(settlement.get("shards") or 0)
        old_max = int(run.max_hp) - max_add
        new_max = int(run.max_hp)
        blit_text(screen, "层守卫已击破  ·  跨层强化完成", (x + w // 2, y + 266),
                  26, (226, 238, 248), bold=True, anchor="center")
        _draw_shard_crest(screen, x + w // 2 - 270, y + 486, amber,
                          "+%d" % max_add, "最大生命上限",
                          "%d  →  %d" % (old_max, new_max), perfect=True)
        rx = x + w // 2 + 60
        blit_text(screen, "生命已全额回满", (rx, y + 412), 17, (158, 186, 208), anchor="midleft")
        blit_text(screen, "%d / %d HP" % (int(run.hp), int(run.max_hp)),
                  (rx, y + 458), 40, th["green"], bold=True, mono=True, anchor="midleft")
        if g_shards > 0:
            blit_text(screen, "跨层远征补给", (rx, y + 516), 17, (158, 186, 208), anchor="midleft")
            blit_text(screen, "+◆%d 碎片" % g_shards,
                      (rx, y + 556), 32, amber, bold=True, mono=True, anchor="midleft")
        atk_g = int(round(float(settlement.get("atk_add", 0.0) or 0.0)))
        cr_g = int(round(float(settlement.get("crit_rate_add", 0.0) or 0.0) * 100))
        cd_g = int(round(float(settlement.get("crit_dmg_add", 0.0) or 0.0) * 100))
        if atk_g > 0 or cr_g > 0 or cd_g > 0:
            blit_text(screen, "跨层面板突破（永久）", (rx, y + 616), 17, (158, 186, 208), anchor="midleft")
            blit_text(screen, "ATK +%d  ·  暴击 +%d%%  ·  暴伤 +%d%%" % (atk_g, cr_g, cd_g),
                      (rx, y + 654), 25, (255, 208, 102), bold=True, mono=True, anchor="midleft")
        blit_text(screen, "即将踏入第二层（应用层）  ·  牌组、插件与碎片全部保留",
                  (x + w // 2, y + 748), 21, (186, 210, 228), anchor="center")
        confirm_text = "进入第二层"
        confirm_y = y + h - 104
    else:
        crest_cx, crest_cy = x + 410, y + 486
        _draw_shard_crest(
            screen, crest_cx, crest_cy, accent,
            "+%d" % int(settlement.get("shards", 0)),
            "完美通关 · 碎片战利品" if perfect else "碎片战利品",
            "基础 %d  +  完美加成 %d" % (
                int(settlement.get("base_shards", 0)), int(settlement.get("bonus_shards", 0))),
            perfect=perfect,
        )
        # 徽章下方精致状态胶囊
        badge_txt = "PERFECT  ·  无伤清除" if perfect else ("LAYER  ·  " + ("应用层" if layer == "application" else "运行时层"))
        bw_tag = max(210, text_w(badge_txt, 15) + 40)
        tag_rect = pygame.Rect(crest_cx - bw_tag // 2, crest_cy + 206, bw_tag, 36)
        ts = pygame.Surface(tag_rect.size, pygame.SRCALPHA)
        pygame.draw.rect(ts, mix((8, 16, 28), accent, 0.20) + (155,), ts.get_rect(), border_radius=18)
        pygame.draw.rect(ts, accent + (145,), ts.get_rect(), 1, border_radius=18)
        screen.blit(ts, tag_rect.topleft)
        blit_text(screen, badge_txt, tag_rect.center, 15, accent, bold=True, mono=True, anchor="center")

        # 右侧轻盈玻璃明细面（无厚重边框，顶部/底部渐隐光丝）
        rows = []
        atk_g = int(round(float(settlement.get("atk_add", 0.0) or 0.0)))
        cr_g = int(round(float(settlement.get("crit_rate_add", 0.0) or 0.0) * 100))
        cd_g = int(round(float(settlement.get("crit_dmg_add", 0.0) or 0.0) * 100))
        growth_parts = []
        if atk_g > 0:
            growth_parts.append("ATK +%d" % atk_g)
        if cr_g > 0:
            growth_parts.append("暴击率 +%d%%" % cr_g)
        if cd_g > 0:
            growth_parts.append("暴伤 +%d%%" % cd_g)
        if growth_parts:
            rows.append(("战后永久成长", "  ·  ".join(growth_parts), (255, 210, 102), True))
        if perfect:
            rows.append(("本场 HP 损失", "0  ·  完美通关", th["amber"], False))
            rows.append(("碎片加成", "+%d（基础碎片的 50%%）" % int(settlement.get("bonus_shards", 0)), th["amber"], False))
            rep = int(applied.get("repair_dead", 0))
            rows.append(("免费修复坏死格", "已修复 %d 格" % rep if rep else "无坏死格（不折算）", th["green"], False))
        else:
            rows.append(("本场 HP 损失", "%.0f  ·  非完美" % float(settlement.get("hp_spent", 0.0)), (182, 206, 224), False))
            heal = int(round(applied.get("heal_hp", 0)))
            rows.append(("通关回血", "+%d HP（不超过上限）" % heal, th["green"], False))
            rows.append(("完美奖励", "未触发（需本场 0 HP 损失）", (148, 174, 194), False))

        rx = x + 810
        rw = w - 850
        panel_y = y + 292
        row_h = 98
        panel_h = len(rows) * row_h + 74
        glass = pygame.Surface((rw, panel_h), pygame.SRCALPHA)
        pygame.draw.rect(glass, (8, 16, 30, 82), glass.get_rect(), border_radius=24)
        screen.blit(glass, (rx, panel_y))
        _draw_fading_line(screen, rx + 24, panel_y, rw - 48, accent, peak=120)
        _draw_fading_line(screen, rx + 24, panel_y + panel_h - 2, rw - 48, accent, peak=85)

        blit_text(screen, "SORTIE SUMMARY  //  本场结算明细", (rx + 40, panel_y + 34),
                  14, (152, 184, 206), bold=True, mono=True, anchor="midleft")
        for i, (label, value, col, highlight) in enumerate(rows):
            ry = panel_y + 58 + i * row_h
            if highlight:
                hl = pygame.Surface((rw - 48, 72), pygame.SRCALPHA)
                pygame.draw.rect(hl, col + (28,), hl.get_rect(), border_radius=14)
                pygame.draw.rect(hl, col + (96,), hl.get_rect(), 1, border_radius=14)
                screen.blit(hl, (rx + 24, ry + 8))
            # 精致菱形光点
            dx, dy = rx + 46, ry + 44
            pygame.draw.polygon(screen, col, [(dx, dy - 6), (dx + 6, dy), (dx, dy + 6), (dx - 6, dy)])
            blit_text(screen, label, (rx + 70, ry + 44), 21, (182, 206, 224), anchor="midleft")
            blit_text(screen, value, (rx + rw - 44, ry + 44), 24, col, bold=True, anchor="midright")
            if i < len(rows) - 1 and not highlight:
                _draw_fading_line(screen, rx + 36, ry + row_h - 6, rw - 72, col, peak=68)

        # 下方简洁当前状态速览
        g = getattr(getattr(run, "deck", None), "grid", None)
        if g is not None:
            quick = "当前构筑  ·  内存网格 %d×%d    ·    已装 %d 张卡牌    ·    剩余 %d / %d HP" % (
                g.w, g.h, len(g.all_cards()), max(0, int(round(run.hp))), int(run.max_hp))
            blit_text(screen, quick, (rx + 18, panel_y + panel_h + 42), 17, (158, 186, 208), anchor="midleft")

        confirm_text = "返回地图"
        confirm_y = y + h - 104

    # 底部通透玻璃确认按钮
    bw, bh = 420, 76
    confirm = pygame.Rect(x + w - 16 - bw, confirm_y, bw, bh)
    chov = mouse is not None and confirm.collidepoint(mouse)
    if kind == "boss" and len(picked) < int(settlement.get("card_pick", 2) or 0) and choices:
        cs = pygame.Surface((bw, bh), pygame.SRCALPHA)
        pygame.draw.rect(cs, (14, 22, 32, 145), cs.get_rect(), border_radius=18)
        pygame.draw.rect(cs, (90, 116, 134, 120), cs.get_rect(), 1, border_radius=18)
        screen.blit(cs, confirm.topleft)
        blit_text(screen, "请先选满 2 张牌", confirm.center, 22, (132, 158, 176),
                  anchor="center")
        ui["confirm"] = None
        ui["_disabled"] = [(confirm, "请先选满奖励卡")]
    else:
        btn_col = amber if kind == "boss" else accent
        _draw_glass_button(screen, confirm, confirm_text + "  →", btn_col,
                           hover=chov, glow_strength=0.22 if chov else 0.08)
        ui["confirm"] = confirm
    if kind == "boss" and mouse is not None:
        for idx, rect in ui.get("cards", {}).items():
            if rect.collidepoint(mouse) and 0 <= idx < len(choices):
                data = card_tooltip_data(choices[idx])
                if data:
                    draw_tooltip(screen, mouse, data)
                break
    return ui

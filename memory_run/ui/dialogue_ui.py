# -*- coding: utf-8 -*-
"""通用 AVG 对话浮窗与立绘舞台组件（复用于 DeepSeek 新手教学与事件对话场景）。

只利用游戏现有美术资源（assets/deepseek、assets/claude、enemy_art 敌人图集），
绝不绘制或生成外部贴图。
"""
import math
from pathlib import Path

import pygame

from memory_run.const import (
    W, H, WHITE, DIM, CYAN, AMBER, GREEN, GOLD,
    blit_text, text_w, panel, dim, mix, glow,
)
from memory_run.ui import enemy_art

ROOT = Path(__file__).resolve().parents[2]
_PORTRAIT_CACHE = {}
_WHALE_CACHE = None


def load_pilot_portrait(girl_id, max_h=780):
    """加载并缓存自机高清立绘（assets/<girl>/portrait.png，缺失时回退 Chibi）。"""
    gid = str(girl_id or "deepseek").lower()
    key = (gid, int(max_h))
    if key in _PORTRAIT_CACHE:
        return _PORTRAIT_CACHE[key]
    surf = None
    candidates = [
        ROOT / "assets" / gid / "portrait.png",
        ROOT / "memory_run" / "assets" / "pets" / ("%s.png" % gid),
        ROOT / "assets" / "deepseek" / "portrait.png",
    ]
    if gid == "claude":
        candidates.insert(0, ROOT / "assets" / "claude" / "dialogue.png")
    for path in candidates:
        if path.is_file():
            try:
                raw = pygame.image.load(str(path))
                if pygame.display.get_surface() is not None:
                    raw = raw.convert_alpha()
                w, h = raw.get_size()
                if h > 0:
                    scale = float(max_h) / float(h)
                    tw = max(1, int(round(w * scale)))
                    th = max(1, int(round(h * scale)))
                    surf = pygame.transform.smoothscale(raw, (tw, th))
                    break
            except Exception:
                continue
    _PORTRAIT_CACHE[key] = surf
    return surf


def load_whale_companion(size=180):
    """复用 assets/deepseek/whale.png 中间帧作为 DeepSeek 旁的小蓝鲸搭档。"""
    global _WHALE_CACHE
    if _WHALE_CACHE is not None and _WHALE_CACHE.get_width() == size:
        return _WHALE_CACHE
    path = ROOT / "assets" / "deepseek" / "whale.png"
    if not path.is_file():
        return None
    try:
        raw = pygame.image.load(str(path))
        if pygame.display.get_surface() is not None:
            raw = raw.convert_alpha()
        rw, rh = raw.get_size()
        fw = rw // 3 if rw >= rh * 2 else rw
        sub = raw.subsurface(pygame.Rect(fw if rw >= rh * 2 else 0, 0, fw, rh)).copy()
        _WHALE_CACHE = pygame.transform.smoothscale(sub, (size, size))
        return _WHALE_CACHE
    except Exception:
        return None


def _wrap_dialogue(text, size, max_w):
    lines = []
    for para in str(text or "").split("\n"):
        if not para:
            lines.append("")
            continue
        cur = ""
        for ch in para:
            if cur and text_w(cur + ch, size) > max_w:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        if cur:
            lines.append(cur)
    return lines or [""]


def draw_enemy_showcase(screen, kind, cx, cy, size=290, accent=AMBER, active=True, t=0.0):
    """在对话舞台右侧展示真实游戏敌人立绘/全息框（复用 enemy_art 贴图）。"""
    bob = 0 if kind == "LOH" else int(math.sin(t * 2.2) * 7)
    r_outer = int(size * 0.62)
    ring_col = accent if active else dim(accent, 0.42)
    if active:
        glow(screen, int(cx), int(cy + bob), int(r_outer * 1.45), accent, 0.20)
    drawn = False
    from . import application_ui
    if application_ui.is_app_kind(kind):
        application_ui.draw_preview(screen, kind, (cx, cy + bob), size * 1.55, t)
        return
    art_kind = {"TURRET": "MARKSMAN"}.get(str(kind or "").upper(), kind)
    if art_kind:
        try:
            drawn = bool(enemy_art.draw_preview(screen, art_kind, int(cx), int(cy + bob), int(size * 1.23)))
        except Exception:
            drawn = False
    if not drawn and art_kind in ("LEAK", "POPUP"):
        x, y = int(cx), int(cy + bob)
        ink = (10, 18, 28)
        if art_kind == "LEAK":
            for i in range(3):
                for j in range(3):
                    if i + j >= 4:
                        continue
                    cell = pygame.Rect(x - 95 + 65*i, y - 95 + 65*j, 55, 55)
                    pygame.draw.rect(screen, dim(ring_col, .35), cell, border_radius=8)
                    pygame.draw.rect(screen, ring_col, cell, 3, border_radius=8)
            for dx, dy, side in [(39, 42, 27), (85, 60, 20), (52, 94, 15), (85, 114, 10)]:
                pygame.draw.rect(screen, ring_col, (x+dx, y+dy, side, side))
        else:
            for offset in (-36, 0, 36):
                r = pygame.Rect(x-86+offset, y-66+offset, 172, 132)
                pygame.draw.rect(screen, ink, r, border_radius=9)
                pygame.draw.rect(screen, ring_col, r, 4, border_radius=9)
                pygame.draw.line(screen, ring_col, (r.x, r.y+28), (r.right, r.y+28), 3)
                for k in (14, 28, 42):
                    pygame.draw.circle(screen, ring_col, (r.x+k, r.y+14), 4)
            for k in (-1, 1):
                pygame.draw.line(screen, ring_col, (r.centerx-23, r.centery+14-k*23),
                                 (r.centerx+23, r.centery+14+k*23), 9)
        return
    if not drawn:
        # 未知/抽象系统实体时用精致终端节点芯片占位
        box = pygame.Rect(int(cx - 72), int(cy + bob - 72), 144, 144)
        panel(screen, box, fill=(14, 24, 38), line=ring_col, radius=18, width=2, alpha=235)
        blit_text(screen, str(kind or "SYS")[:6], box.center, 24, ring_col, bold=True, mono=True, anchor="center")


def draw_pilot_stage(screen, girl_id="deepseek", cx=560, foot_y=1140,
                     max_h=820, active=True, with_whale=True, t=0.0, portrait_top=None):
    """在对话舞台左侧绘制高清自机立绘（说话时亮起微抬，旁听时柔和压暗）。"""
    surf = load_pilot_portrait(girl_id, max_h=max_h)
    lift = -10 if active else 4
    bob = int(math.sin(t * 1.8) * (4 if active else 2))
    if surf is not None:
        if girl_id == "claude" and cx > screen.get_width() // 2:
            key = (girl_id, int(max_h), "right")
            if key not in _PORTRAIT_CACHE:
                _PORTRAIT_CACHE[key] = pygame.transform.flip(surf, True, False)
            surf = _PORTRAIT_CACHE[key]
        if not active:
            surf = surf.copy()
            surf.fill((160, 170, 185, 255), special_flags=pygame.BLEND_RGBA_MULT)
        rect = surf.get_rect(midbottom=(int(cx), int(foot_y + lift + bob)))
        if portrait_top is not None:
            rect.top = portrait_top
        if active:
            glow(screen, int(cx), int(rect.centery), 320, CYAN if girl_id == "deepseek" else AMBER, 0.14)
        screen.blit(surf, rect.topleft)
    if with_whale and str(girl_id or "").lower() == "deepseek":
        whale = load_whale_companion(176)
        if whale is not None:
            wbob = int(math.sin(t * 2.8 + 0.8) * 10)
            wx = int(cx + (346 if portrait_top is not None else 210))
            wy = int(foot_y - max_h * 0.62 + wbob)
            screen.blit(whale, whale.get_rect(center=(wx, wy)).topleft)


def draw_avg_box(screen, speaker, text, t=0.0, accent=CYAN, tag="",
                 progress="", choices=None, skip_label=None,
                 next_label="点击 / Space 继续", mouse=None, box_rect=None,
                 speaker_sub=""):
    """成熟 AVG 风格底部半透明渐变对话带（紧凑无厚重方框、字大舒适、铭牌绝不撞车）。"""
    has_choices = bool(choices)
    if box_rect is not None:
        r = pygame.Rect(box_rect)
    else:
        bh = 268 if has_choices else 224
        r = pygame.Rect(140, H - bh - 52, W - 280, bh)

    # 1. 左右柔化的全宽半透明深色渐变对话带（告别大而空的笨重方框）
    band = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
    for xx in range(r.w):
        edge_f = min(1.0, xx / 120.0, (r.w - 1 - xx) / 120.0)
        a = int(212 * (edge_f ** 0.7))
        pygame.draw.line(band, (6, 12, 22, a), (xx, 0), (xx, r.h - 1))
    screen.blit(band, r.topleft)

    # 顶部极细柔和光丝（中间亮、两端自然渐隐）
    hl = pygame.Surface((r.w, 2), pygame.SRCALPHA)
    for xx in range(r.w):
        edge_f = min(1.0, xx / 180.0, (r.w - 1 - xx) / 180.0)
        a = int(205 * (edge_f ** 0.85))
        hl.set_at((xx, 0), accent + (a,))
        hl.set_at((xx, 1), accent + (a // 2,))
    screen.blit(hl, (r.x, r.y))

    # 2. 左上无框排版式说话人铭牌（支持主名 + 计算机概念副注；彻底消除方框感）
    sp_txt = str(speaker or "SYSTEM")
    sub_txt = str(speaker_sub or "").strip()
    name_x = r.x + 88
    if sub_txt:
        # 柔暗文字托底光雾，无边框
        mist = pygame.Surface((520, 74), pygame.SRCALPHA)
        for mx in range(520):
            f = 1.0 - (mx / 520.0) ** 1.3
            pygame.draw.line(mist, (5, 10, 18, int(175 * f)), (mx, 0), (mx, 73))
        screen.blit(mist, (name_x - 24, r.y - 76))
        pygame.draw.rect(screen, accent, (name_x - 14, r.y - 64, 4, 50), border_radius=2)
        blit_text(screen, sp_txt, (name_x + 4, r.y - 52), 28, WHITE,
                  bold=True, anchor="midleft", shadow=2)
        blit_text(screen, sub_txt, (name_x + 4, r.y - 22), 14,
                  mix(accent, WHITE, 0.32), anchor="midleft", shadow=1)
    else:
        mist = pygame.Surface((420, 56), pygame.SRCALPHA)
        for mx in range(420):
            f = 1.0 - (mx / 420.0) ** 1.3
            pygame.draw.line(mist, (5, 10, 18, int(170 * f)), (mx, 0), (mx, 55))
        screen.blit(mist, (name_x - 24, r.y - 58))
        pygame.draw.rect(screen, accent, (name_x - 14, r.y - 46, 4, 34), border_radius=2)
        blit_text(screen, sp_txt, (name_x + 4, r.y - 30), 28, WHITE,
                  bold=True, anchor="midleft", shadow=2)

    # 顶部右侧元信息区：tag / progress / skip 整齐右对齐，与左侧说话人绝不重叠！
    ui = {"box": r, "skip": None, "choices": []}
    right_x = r.right - 84
    if skip_label:
        sw = max(144, int(text_w(skip_label, 15, bold=True)) + 34)
        sr = pygame.Rect(right_x - sw, r.y - 46, sw, 36)
        shov = mouse is not None and sr.collidepoint(mouse)
        s_surf = pygame.Surface((sr.w, sr.h), pygame.SRCALPHA)
        pygame.draw.rect(s_surf, (26, 40, 58, 210) if shov else (10, 18, 30, 148),
                         s_surf.get_rect(), border_radius=10)
        pygame.draw.rect(s_surf, (accent if shov else dim(accent, 0.55)) + (210 if shov else 125,),
                         s_surf.get_rect(), 1, border_radius=10)
        screen.blit(s_surf, sr.topleft)
        blit_text(screen, skip_label, sr.center, 15,
                  WHITE if shov else (198, 218, 234), bold=True, anchor="center")
        ui["skip"] = sr
        right_x = sr.x - 20
    if progress:
        blit_text(screen, progress, (right_x, r.y - 28), 15, dim(accent, 0.92),
                  mono=True, anchor="midright", shadow=1)
        right_x -= int(text_w(progress, 15, mono=True)) + 24
    if tag:
        blit_text(screen, tag, (right_x, r.y - 28), 14, dim(accent, 0.88),
                  mono=True, anchor="midright", shadow=1)

    # 3. 舒适大字正文（29px，语义关键词自动彩色加粗，减少阅读压力）
    from memory_run.ui import rich_text
    body_lines = rich_text.wrap_rich(text, 29, r.w - 196)
    max_lines = 3 if has_choices else 3
    shown = body_lines[:max_lines]
    if has_choices:
        ty = r.y + 34
    else:
        # 垂直居中偏上，避免大片空洞
        block_h = len(shown) * 48
        ty = r.y + max(28, (r.h - block_h) // 2 - 6)
    for ln in shown:
        rich_text.draw_rich_line(
            screen, ln, (r.x + 92, ty), 29, (242, 248, 254),
            accent=accent, shadow=1, blit_fn=blit_text,
        )
        ty += 48

    # 4. 内嵌操作按钮或右下继续箭头
    if has_choices:
        n = len(choices)
        gap = 24
        bw = min(420, (r.w - 180 - gap * (n - 1)) // max(1, n))
        bh = 56
        total_w = bw * n + gap * (n - 1)
        bx0 = r.centerx - total_w // 2
        by = r.bottom - bh - 20
        for i, item in enumerate(choices):
            key, label, col = item[0], item[1], item[2]
            cr = pygame.Rect(bx0 + i * (bw + gap), by, bw, bh)
            hov = mouse is not None and cr.collidepoint(mouse)
            # 无框通透光带按钮（告别丑陋实心胶囊，悬停柔光淡入 + 底部细光丝）
            bs = pygame.Surface((cr.w, cr.h), pygame.SRCALPHA)
            peak_a = 92 if hov else 28
            for lx in range(cr.w):
                edge_f = min(1.0, lx / 56.0, (cr.w - 1 - lx) / 56.0)
                a = int(peak_a * (edge_f ** 0.9))
                pygame.draw.line(bs, col + (a,), (lx, 4), (lx, cr.h - 4))
                # 底部极细渐变光丝
                la = int((225 if hov else 125) * (edge_f ** 0.85))
                bs.set_at((lx, cr.h - 2), col + (la,))
                if hov:
                    bs.set_at((lx, cr.h - 3), col + (la // 2,))
            screen.blit(bs, cr.topleft)
            pulse = 0.72 + 0.28 * abs(math.sin(t * 3.4))
            tcol = WHITE if hov else mix(WHITE, col, 0.25)
            blit_text(screen, label, cr.center, 22 if hov else 20, tcol,
                      bold=True, anchor="center", shadow=2)
            if n == 1:
                # 单一继续项右侧加呼吸小三角，自然融入对话带
                tw_l = int(text_w(label, 22 if hov else 20, bold=True))
                ax = cr.centerx + tw_l // 2 + 18 + int(math.sin(t * 4.5) * 3)
                ay = cr.centery
                acol = tuple(int(c * pulse) for c in col)
                pygame.draw.polygon(screen, acol, [(ax - 4, ay - 6), (ax + 5, ay), (ax - 4, ay + 6)])
            ui["choices"].append((key, cr))
    elif next_label:
        pulse = 0.55 + 0.45 * abs(math.sin(t * 3.6))
        ncol = WHITE if mouse and r.collidepoint(mouse) else tuple(int(c * pulse) for c in accent)
        blit_text(screen, next_label, (r.right - 116, r.bottom - 30), 16,
                  dim(accent, 0.92), anchor="midright", shadow=1)
        cx, cy = r.right - 90, r.bottom - 30 + int(math.sin(t * 5.0) * 3)
        pygame.draw.polygon(screen, ncol, [(cx - 7, cy - 5), (cx + 7, cy - 5), (cx, cy + 5)])
    return ui


def draw_title_teacup_buttons(screen, t=0.0, done=False, mouse=None):
    """融入标题居室茶几左侧双热茶杯的两个独立交互入口：左茶杯=「新手教程」，右茶杯=「设置」。"""
    r_tut = pygame.Rect(1386, 1134, 134, 236)
    r_set = pygame.Rect(1522, 1118, 118, 252)
    cy_lbl = 1346

    # ---- 左茶杯：新手教程（steam[0] ≈ 1475, 1197）
    hov_t = mouse is not None and r_tut.collidepoint(mouse)
    col_t = CYAN if not done else (238, 212, 168)
    cx_t = 1453
    if hov_t or not done:
        pulse = 0.17 if hov_t else (0.06 + 0.05 * (0.5 + 0.5 * math.sin(t * 2.8)))
        glow(screen, cx_t + 16, 1218, 98, col_t, pulse)
    if hov_t:
        ring = pygame.Surface((122, 36), pygame.SRCALPHA)
        pygame.draw.ellipse(ring, col_t + (145,), ring.get_rect(), 2)
        screen.blit(ring, (cx_t - 45, 1254))
    blit_text(screen, "新手教程", (cx_t, cy_lbl), 25,
              WHITE if hov_t else (236, 240, 246), bold=True, anchor="center", shadow=2)
    if not done:
        pygame.draw.circle(screen, CYAN, (cx_t - 62, cy_lbl), 5)

    # ---- 右茶杯：设置（steam[1] ≈ 1573, 1179）
    hov_s = mouse is not None and r_set.collidepoint(mouse)
    col_s = AMBER
    cx_s = 1581
    if hov_s:
        glow(screen, cx_s - 4, 1206, 94, col_s, 0.16)
        ring2 = pygame.Surface((112, 34), pygame.SRCALPHA)
        pygame.draw.ellipse(ring2, col_s + (145,), ring2.get_rect(), 2)
        screen.blit(ring2, (cx_s - 60, 1244))
    blit_text(screen, "设置", (cx_s, cy_lbl), 25,
              WHITE if hov_s else (236, 240, 246), bold=True, anchor="center", shadow=2)

    return {"tutorial": r_tut, "settings": r_set}


def draw_title_tutorial_button(screen, t=0.0, done=False, mouse=None):
    """兼容旧调用：返回左茶杯「新手教程」热区。"""
    return draw_title_teacup_buttons(screen, t=t, done=done, mouse=mouse)["tutorial"]

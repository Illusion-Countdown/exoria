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
    bob = int(math.sin(t * 2.2) * 7)
    r_outer = int(size * 0.62)
    ring_col = accent if active else dim(accent, 0.42)
    if active:
        glow(screen, int(cx), int(cy + bob), int(r_outer * 1.45), accent, 0.20)
    # 科技感全息展台光环
    pygame.draw.circle(screen, (10, 18, 28), (int(cx), int(cy + bob)), r_outer)
    pygame.draw.circle(screen, ring_col, (int(cx), int(cy + bob)), r_outer, 2)
    pygame.draw.circle(screen, dim(ring_col, 0.35), (int(cx), int(cy + bob)), r_outer - 14, 1)
    drawn = False
    art_kind = {"WORKER": "SHORT", "TURRET": "MARKSMAN"}.get(str(kind or "").upper(), kind)
    if art_kind:
        try:
            drawn = bool(enemy_art.draw_preview(screen, art_kind, int(cx), int(cy + bob), int(size * 0.86)))
        except Exception:
            drawn = False
    if not drawn:
        # 未知/抽象系统实体时用精致终端节点芯片占位
        box = pygame.Rect(int(cx - 72), int(cy + bob - 72), 144, 144)
        panel(screen, box, fill=(14, 24, 38), line=ring_col, radius=18, width=2, alpha=235)
        blit_text(screen, str(kind or "SYS")[:6], box.center, 24, ring_col, bold=True, mono=True, anchor="center")


def draw_pilot_stage(screen, girl_id="deepseek", cx=560, foot_y=1140,
                     max_h=820, active=True, with_whale=True, t=0.0):
    """在对话舞台左侧绘制高清自机立绘（说话时亮起微抬，旁听时柔和压暗）。"""
    surf = load_pilot_portrait(girl_id, max_h=max_h)
    lift = -10 if active else 4
    bob = int(math.sin(t * 1.8) * (4 if active else 2))
    if surf is not None:
        if not active:
            surf = surf.copy()
            surf.fill((160, 170, 185, 255), special_flags=pygame.BLEND_RGBA_MULT)
        rect = surf.get_rect(midbottom=(int(cx), int(foot_y + lift + bob)))
        if active:
            glow(screen, int(cx), int(rect.centery), 320, CYAN if girl_id == "deepseek" else AMBER, 0.14)
        screen.blit(surf, rect.topleft)
    if with_whale and str(girl_id or "").lower() == "deepseek":
        whale = load_whale_companion(176)
        if whale is not None:
            wbob = int(math.sin(t * 2.8 + 0.8) * 10)
            wx = int(cx + 210)
            wy = int(foot_y - max_h * 0.62 + wbob)
            screen.blit(whale, whale.get_rect(center=(wx, wy)).topleft)


def draw_avg_box(screen, speaker, text, t=0.0, accent=CYAN, tag="",
                 progress="", choices=None, skip_label=None,
                 next_label="点击 / Space 继续", mouse=None, box_rect=None,
                 speaker_sub=""):
    """绘制底部 AVG 视觉小说风格对话框，返回热区字典 ``{"box", "skip", "choices"}``。"""
    r = pygame.Rect(box_rect) if box_rect is not None else pygame.Rect(160, 998, W - 320, 356)
    # 柔和半透明玻璃暗底 + 顶部科技高光线
    panel(screen, r, fill=(7, 13, 22), line=dim(accent, 0.82), radius=22, width=2, alpha=240)
    pygame.draw.rect(screen, accent, (r.x + 28, r.y + 1, r.w - 56, 4), border_radius=2)
    # 左上说话人铭牌（支持「主名 + 下方小字计算机概念注释」双行展示）
    sp_txt = str(speaker or "SYSTEM")
    sub_txt = str(speaker_sub or "").strip()
    if sub_txt:
        sp_w = max(230, int(text_w(sp_txt, 24, bold=True)) + 68,
                   int(text_w(sub_txt, 13)) + 68)
        name_r = pygame.Rect(r.x + 34, r.y - 44, sp_w, 68)
        panel(screen, name_r, fill=(11, 22, 36), line=accent, radius=14, width=2, alpha=250)
        pygame.draw.circle(screen, accent, (name_r.x + 22, name_r.y + 24), 6)
        blit_text(screen, sp_txt, (name_r.x + 40, name_r.y + 23), 24, WHITE,
                  bold=True, anchor="midleft")
        blit_text(screen, sub_txt, (name_r.x + 40, name_r.y + 50), 13,
                  mix(accent, WHITE, 0.35), anchor="midleft")
    else:
        sp_w = max(210, int(text_w(sp_txt, 26, bold=True)) + 64)
        name_r = pygame.Rect(r.x + 34, r.y - 34, sp_w, 56)
        panel(screen, name_r, fill=(11, 22, 36), line=accent, radius=14, width=2, alpha=250)
        pygame.draw.circle(screen, accent, (name_r.x + 22, name_r.centery), 6)
        blit_text(screen, sp_txt, (name_r.x + 40, name_r.centery), 25, WHITE,
                  bold=True, anchor="midleft")
    if tag:
        blit_text(screen, tag, (name_r.right + 20, r.y - 12), 15, dim(accent, 0.92),
                  mono=True, anchor="midleft")

    ui = {"box": r, "skip": None, "choices": []}

    # 右上进度 + 跳过按钮
    right_x = r.right - 32
    if skip_label:
        sw = max(150, int(text_w(skip_label, 16, bold=True)) + 38)
        sr = pygame.Rect(right_x - sw, r.y + 18, sw, 42)
        shov = mouse is not None and sr.collidepoint(mouse)
        panel(screen, sr, fill=(24, 34, 48) if shov else (12, 20, 32),
              line=accent if shov else (68, 92, 114), radius=10,
              width=2 if shov else 1, alpha=235)
        blit_text(screen, skip_label, sr.center, 16,
                  WHITE if shov else (186, 204, 220), bold=True, anchor="center")
        ui["skip"] = sr
        right_x = sr.x - 18
    if progress:
        blit_text(screen, progress, (right_x, r.y + 39), 15, dim(accent, 0.85),
                  mono=True, anchor="midright")

    # 正文多行渲染
    body_lines = _wrap_dialogue(text, 27, r.w - 110)
    ty = r.y + 72
    for ln in body_lines[:4]:
        blit_text(screen, ln, (r.x + 54, ty), 27, (238, 246, 252))
        ty += 46

    # 内嵌按钮（用于欢迎浮窗/课后选择）或右下角继续提示
    if choices:
        n = len(choices)
        gap = 24
        bw = min(460, (r.w - 108 - gap * (n - 1)) // max(1, n))
        bh = 58
        total_w = bw * n + gap * (n - 1)
        bx0 = r.centerx - total_w // 2
        by = r.bottom - bh - 24
        for i, item in enumerate(choices):
            key, label, col = item[0], item[1], item[2]
            cr = pygame.Rect(bx0 + i * (bw + gap), by, bw, bh)
            hov = mouse is not None and cr.collidepoint(mouse)
            panel(screen, cr, fill=mix((12, 22, 34), col, 0.28 if hov else 0.14),
                  line=col if hov else dim(col, 0.82), radius=14,
                  width=3 if hov else 2, alpha=248)
            blit_text(screen, label, cr.center, 20, WHITE, bold=True, anchor="center")
            ui["choices"].append((key, cr))
    elif next_label:
        pulse = 0.55 + 0.45 * abs(math.sin(t * 3.6))
        ncol = tuple(int(c * pulse) for c in accent)
        blit_text(screen, next_label, (r.right - 74, r.bottom - 34), 17,
                  dim(accent, 0.92), anchor="midright")
        # 右下动态倒三角提示
        cx, cy = r.right - 46, r.bottom - 34 + int(math.sin(t * 5.0) * 3)
        pygame.draw.polygon(screen, ncol, [(cx - 8, cy - 5), (cx + 8, cy - 5), (cx, cy + 6)])
    return ui


def draw_title_tutorial_button(screen, t=0.0, done=False, mouse=None):
    """在标题顶栏图鉴左侧空白处绘制「新手教学」入口按钮，避免压住右侧隐藏键。"""
    r = pygame.Rect(1124, 24, 266, 70)
    hov = mouse is not None and r.collidepoint(mouse)
    col = CYAN if not done else (154, 198, 214)
    if not done:
        pulse = 0.10 + 0.08 * (0.5 + 0.5 * math.sin(t * 3.2))
        glow(screen, r.centerx, r.centery, 118, CYAN, pulse)
    panel(screen, r, fill=(14, 30, 44) if hov else (9, 19, 30),
          line=col if (hov or not done) else (62, 86, 106),
          radius=14, width=2 if (hov or not done) else 1, alpha=232)
    pygame.draw.circle(screen, CYAN if not done else GREEN, (r.x + 28, r.centery), 7)
    title = "新手教学" if done else "新手教学 · 推荐"
    blit_text(screen, title, (r.x + 48, r.centery - 9), 18, WHITE, bold=True, anchor="midleft")
    sub = "重温 DeepSeek 引导" if done else "DeepSeek 亲自演示"
    blit_text(screen, sub, (r.x + 48, r.centery + 15), 12,
              dim(col, 0.92), anchor="midleft")
    return r

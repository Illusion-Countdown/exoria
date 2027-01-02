# -*- coding: utf-8 -*-
"""《系统教学手册》程序化界面 + 右上角非阻塞新机制解锁提示条。

风格：高质感计算机终端 / 全息原理图，纯程序化绘制（无外部贴图依赖）。
"""
import math

import pygame

from memory_run.const import (
    W, H, WHITE, DIM, DIM2, CYAN, AMBER, GREEN, GOLD, PURPLE, RED,
    blit_text, text_w, dim, mix, glow, panel,
)
from memory_run.content.manual_catalog import CATEGORIES
from memory_run.ui import rich_text

CAT_COLOR = {
    "核心战斗": CYAN,
    "内存资源": AMBER,
    "远征地图": GREEN,
    "整备进阶": GOLD,
}


def _wrap(text, size, max_w, bold=False):
    lines = []
    for raw in str(text).split("\n"):
        cur = ""
        for ch in raw:
            if cur and text_w(cur + ch, size, bold=bold) > max_w:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        if cur:
            lines.append(cur)
    return lines or [""]


def _draw_diagram(screen, rect, kind, accent, t):
    """按词条类型绘制高颜值计算机机制原理示意图。"""
    panel(screen, rect, fill=(9, 15, 24), line=dim(accent, 0.55), radius=18, width=2, alpha=245)
    cx, cy = rect.centerx, rect.centery
    # 背景细网格
    for gx in range(rect.x + 28, rect.right - 16, 44):
        pygame.draw.line(screen, (18, 28, 42), (gx, rect.y + 12), (gx, rect.bottom - 12), 1)
    for gy in range(rect.y + 24, rect.bottom - 12, 44):
        pygame.draw.line(screen, (18, 28, 42), (rect.x + 12, gy), (rect.right - 12, gy), 1)

    if kind == "refcount":
        p0 = (cx - 210, cy)
        p1 = (cx, cy - 36)
        p2 = (cx + 210, cy + 28)
        pygame.draw.line(screen, CYAN, p0, p1, 4)
        pygame.draw.line(screen, PURPLE, p0, (cx, cy + 54), 2)
        pygame.draw.line(screen, CYAN, p1, p2, 4)
        # 剪刀斜划特效
        mx, my = (p0[0] + p1[0]) // 2, (p0[1] + p1[1]) // 2
        pygame.draw.line(screen, GOLD, (mx - 26, my - 34), (mx + 26, my + 34), 4)
        for pos, col, lbl in ((p0, WHITE, "ROOT"), (p1, CYAN, "ref=1 -> 0"), (p2, RED, "GC!")):
            pygame.draw.circle(screen, (12, 22, 34), pos, 30)
            pygame.draw.circle(screen, col, pos, 30, 3)
            blit_text(screen, lbl, (pos[0], pos[1] + 46), 14, col, bold=True, mono=True, anchor="center")
        blit_text(screen, "CUT 剪断 STRONG 边", (mx, my - 54), 15, GOLD, bold=True, anchor="center")
    elif kind == "gc":
        p0 = (cx - 190, cy)
        c1 = (cx, cy - 52)
        c2 = (cx, cy + 52)
        c3 = (cx + 190, cy)
        for a, b in ((p0, c1), (p0, c2), (c1, c3), (c2, c3)):
            pygame.draw.line(screen, dim(CYAN, 0.7), a, b, 3)
        pulse = 44 + int(22 * (0.5 + 0.5 * math.sin(t * 3.0)))
        pygame.draw.circle(screen, GOLD, c3, pulse, 2)
        for pos, col, txt in ((p0, WHITE, "ROOT"), (c1, CYAN, "子对象 A"), (c2, CYAN, "子对象 B"), (c3, GOLD, "级联 GC")):
            pygame.draw.circle(screen, (14, 24, 36), pos, 26)
            pygame.draw.circle(screen, col, pos, 26, 2)
            blit_text(screen, txt, (pos[0], pos[1] + 40), 13, col, anchor="center")
    elif kind == "grid":
        cell = 48
        gx = cx - 2 * cell - 80
        gy = cy - 2 * cell
        for r in range(4):
            for c in range(4):
                box = pygame.Rect(gx + c * (cell + 6), gy + r * (cell + 6), cell, cell)
                if (r, c) in ((0, 0), (1, 0)):
                    fill, line = dim(CYAN, 0.35), CYAN
                elif (r, c) == (0, 1):
                    fill, line = dim(AMBER, 0.35), AMBER
                elif (r, c) == (3, 3):
                    fill, line = (64, 18, 22), RED
                else:
                    fill, line = (16, 28, 40), dim(GREEN, 0.65)
                pygame.draw.rect(screen, fill, box, border_radius=6)
                pygame.draw.rect(screen, line, box, 2, border_radius=6)
        rx = cx + 80
        blit_text(screen, "已装卡牌格 = 进入牌堆", (rx, cy - 48), 16, CYAN, anchor="midleft")
        blit_text(screen, "空闲留白格 = WORK 上限", (rx, cy), 16, GREEN, anchor="midleft")
        blit_text(screen, "红色坏死格 = 永久占位", (rx, cy + 48), 16, RED, anchor="midleft")
    elif kind == "quality":
        bw, bh = 520, 34
        bx, by = cx - bw // 2, cy - 24
        for i in range(20):
            col = GREEN if i < 6 else (AMBER if i < 14 else RED)
            pygame.draw.rect(screen, col, (bx + i * 26, by, 22, bh), border_radius=4)
        blit_text(screen, "100% 清晰", (bx, by - 22), 14, GREEN)
        blit_text(screen, "< 75% 低画质增伤", (cx, by - 22), 14, AMBER, anchor="midtop")
        blit_text(screen, "0% 渲染崩溃掉血", (bx + bw, by - 22), 14, RED, anchor="topright")
        blit_text(screen, "使用 ECC 纠错码或等待 WORK 恢复即可回升画质", (cx, by + 68), 16, WHITE, anchor="center")
    elif kind == "dash":
        p0 = (cx - 190, cy)
        p1 = (cx + 150, cy)
        for i in range(4):
            a = int(60 + i * 45)
            s = pygame.Surface((48, 48), pygame.SRCALPHA)
            pygame.draw.circle(s, (*CYAN, a), (24, 24), 18, 3)
            screen.blit(s, (p0[0] + i * 85 - 24, cy - 24))
        pygame.draw.line(screen, CYAN, p0, p1, 3)
        blit_text(screen, "E 冲刺无敌帧", (cx - 20, cy - 52), 17, CYAN, bold=True, anchor="center")
        blit_text(screen, "中键按住 = 消耗 FOCUS 慢放瞄准", (cx, cy + 56), 16, PURPLE, bold=True, anchor="center")
    elif kind == "deck":
        # 左侧两张未升级牌 -> 右侧金色 ++ 牌 + 旋转图标
        r1 = pygame.Rect(cx - 250, cy - 42, 92, 84)
        r2 = pygame.Rect(cx - 130, cy - 42, 92, 84)
        r3 = pygame.Rect(cx + 80, cy - 46, 130, 92)
        for r, txt in ((r1, "单剪"), (r2, "单剪")):
            panel(screen, r, fill=(14, 28, 42), line=CYAN, radius=10, width=2)
            blit_text(screen, txt, r.center, 18, WHITE, bold=True, anchor="center")
        blit_text(screen, "+", (cx - 144, cy), 24, WHITE, bold=True, anchor="center")
        blit_text(screen, "→", (cx + 22, cy), 28, GOLD, bold=True, anchor="center")
        panel(screen, r3, fill=(38, 30, 12), line=GOLD, radius=12, width=3)
        blit_text(screen, "单剪++", (r3.centerx, r3.centery - 10), 20, GOLD, bold=True, anchor="center")
        blit_text(screen, "R 旋转 90°", (r3.centerx, r3.centery + 20), 13, WHITE, anchor="center")
    elif kind == "necro":
        # 坏死弹 -> 坏死格 -> ECC / 指定修复 原理图
        bx, by = cx - 220, cy
        glow(screen, bx, by, 54, (255, 62, 132), 0.26)
        pts_d = [(bx, by - 22), (bx + 22, by), (bx, by + 22), (bx - 22, by)]
        pygame.draw.polygon(screen, (72, 12, 34), pts_d)
        pygame.draw.polygon(screen, (255, 78, 138), pts_d, 3)
        blit_text(screen, "紫红坏死弹 / 硬打高血怪", (bx, by + 46), 14, (255, 118, 152), bold=True, anchor="center")
        blit_text(screen, "→", (cx - 86, by), 28, RED, bold=True, anchor="center")
        cell = pygame.Rect(cx - 46, by - 36, 72, 72)
        pygame.draw.rect(screen, (64, 16, 26), cell, border_radius=10)
        pygame.draw.rect(screen, RED, cell, 3, border_radius=10)
        pygame.draw.line(screen, RED, (cell.x + 14, cell.y + 14), (cell.right - 14, cell.bottom - 14), 4)
        pygame.draw.line(screen, RED, (cell.right - 14, cell.y + 14), (cell.x + 14, cell.bottom - 14), 4)
        blit_text(screen, "坏死格(只烧空格)", (cell.centerx, by + 56), 14, RED, bold=True, anchor="center")
        blit_text(screen, "→", (cx + 76, by), 28, GREEN, bold=True, anchor="center")
        ok = pygame.Rect(cx + 120, by - 36, 176, 72)
        panel(screen, ok, fill=(14, 38, 28), line=GREEN, radius=12, width=2)
        blit_text(screen, "ECC / 整备点选修复", ok.center, 15, GREEN, bold=True, anchor="center")
    elif kind == "levels":
        # 15 级成长进度条示意
        bw, bh = 520, 26
        bx, by = cx - bw // 2, cy - 30
        pygame.draw.rect(screen, (16, 28, 42), (bx, by, bw, bh), border_radius=10)
        fill_w = int(bw * (0.45 + 0.15 * math.sin(t * 2.0)))
        pygame.draw.rect(screen, GOLD, (bx, by, fill_w, bh), border_radius=10)
        blit_text(screen, "Lv.1 起步", (bx, by - 22), 14, CYAN, bold=True, mono=True)
        blit_text(screen, "每级固定数值成长", (cx, by - 22), 15, GOLD, bold=True, anchor="midtop")
        blit_text(screen, "Lv.15 满级上限", (bx + bw, by - 22), 14, GREEN, bold=True, mono=True, anchor="topright")
        tags = ("攻击 +4", "暴击 +5%", "暴伤 +15%", "洗回 +1轮", "回复 +12%")
        tx0 = cx - 260
        for i, tg in enumerate(tags):
            tr = pygame.Rect(tx0 + i * 108, by + 48, 98, 36)
            panel(screen, tr, fill=(16, 26, 40), line=dim(GOLD, 0.7), radius=8, width=1)
            blit_text(screen, tg, tr.center, 13, WHITE, bold=True, anchor="center")
    elif kind == "loss":
        # 撕毁/移除弹窗示意
        c_rect = pygame.Rect(cx - 210, cy - 44, 150, 88)
        panel(screen, c_rect, fill=(48, 16, 24), line=RED, radius=12, width=2)
        pygame.draw.line(screen, (255, 118, 138), (c_rect.x + 12, c_rect.y + 16), (c_rect.right - 12, c_rect.bottom - 16), 3)
        blit_text(screen, "卡牌 / 插件", c_rect.center, 16, WHITE, bold=True, anchor="center")
        blit_text(screen, "→", (cx - 28, cy), 28, RED, bold=True, anchor="center")
        tip = pygame.Rect(cx + 8, cy - 44, 248, 88)
        panel(screen, tip, fill=(24, 14, 22), line=(255, 110, 134), radius=12, width=2)
        blit_text(screen, "醒目「撕毁/移除」弹窗", (tip.centerx, tip.centery - 14), 16, (255, 128, 148), bold=True, anchor="center")
        blit_text(screen, "写明失去名称与具体原因", (tip.centerx, tip.centery + 16), 14, WHITE, anchor="center")
    elif kind == "plugin":
        for i, (txt, col) in enumerate((("内联缓存", CYAN), ("冗余副本", GREEN), ("校验位", AMBER))):
            bx = cx - 260 + i * 136
            r = pygame.Rect(bx, cy - 34, 114, 68)
            panel(screen, r, fill=(14, 24, 34), line=col, radius=10, width=2)
            blit_text(screen, txt, r.center, 14, col, bold=True, anchor="center")
        blit_text(screen, "→", (cx + 158, cy), 28, GOLD, bold=True, anchor="center")
        dr = pygame.Rect(cx + 190, cy - 42, 140, 84)
        panel(screen, dr, fill=(40, 30, 14), line=GOLD, radius=12, width=3)
        blit_text(screen, "守护进程", dr.center, 18, GOLD, bold=True, anchor="center")
    else:
        # 通用分支节点原理图（map / shop / event / rewind / applayer）
        pts = [(cx - 210, cy), (cx - 60, cy - 46), (cx - 60, cy + 46), (cx + 90, cy - 46), (cx + 90, cy + 46), (cx + 220, cy)]
        for a, b in ((0, 1), (0, 2), (1, 3), (2, 4), (3, 5), (4, 5)):
            pygame.draw.line(screen, dim(accent, 0.7), pts[a], pts[b], 3)
        labels = ("HEAD", "战斗", "事件", "补给", "商店", "守卫")
        cols = (WHITE, CYAN, PURPLE, GREEN, GOLD, RED)
        for pos, lbl, col in zip(pts, labels, cols):
            pygame.draw.circle(screen, (12, 22, 34), pos, 22)
            pygame.draw.circle(screen, col, pos, 22, 2)
            blit_text(screen, lbl, (pos[0], pos[1] + 34), 13, col, anchor="center")


def draw_unlock_toast(screen, entry, t, age, duration=5.5, scene=""):
    """右上角非阻塞新机制解锁提示条（类似原神新教程提示，点击或按 H 即可查阅）。"""
    if entry is None or age > duration:
        return None
    # 平滑滑入与淡出
    k_in = min(1.0, age / 0.22)
    k_out = min(1.0, max(0.0, (duration - age) / 0.35))
    k = min(k_in, k_out)
    ease = 1.0 - (1.0 - k) ** 3
    w, h = 440, 84
    x = int(W - 44 - w + (1.0 - ease) * 120)
    y = 148
    if scene == "map":
        x, y = (W - w) // 2, H - h - 64
    if scene in ("deck", "shop", "end", "battle"):
        x = (W - w)//2
        if scene == "deck":
            x = 396
        y = {"deck": 1284, "shop": 262, "end": H-153, "battle": H-244}[scene]
        if scene == "battle":
            x = W - w - 40
    rect = pygame.Rect(x, y, w, h)
    col = CAT_COLOR.get(entry.category, CYAN)
    panel(screen, rect, fill=(10, 18, 28), line=col, radius=14, width=2,
          alpha=int(238 * ease))
    pygame.draw.rect(screen, col, (rect.x + 2, rect.y + 12, 5, rect.h - 24), border_radius=2)
    blit_text(screen, "教学手册已收录新机制  ·  按 H 查看",
              (rect.x + 22, rect.y + 24), 13, col, bold=True, anchor="midleft")
    blit_text(screen, "「%s」" % entry.title,
              (rect.x + 22, rect.y + 56), 21, WHITE, bold=True, anchor="midleft")
    badge = pygame.Rect(rect.right - 84, rect.centery - 18, 66, 36)
    panel(screen, badge, fill=(18, 34, 46), line=col, radius=8, width=1, alpha=int(235 * ease))
    blit_text(screen, "查看", badge.center, 15, WHITE, bold=True, anchor="center")
    return rect


def draw_manual_panel(screen, store, t, selected_index=0, scroll=0, mouse=None):
    """绘制《系统教学手册》全屏窗口；未解锁的词条完全不显示。"""
    from .signal_field import paint, flow
    paint(screen)
    flow(screen, t)
    frame = pygame.Rect(140, 96, W - 280, H - 192)
    panel(screen, frame, fill=(10, 15, 22), line=dim(CYAN, 0.72), radius=24, width=2, alpha=189)

    # 抬头
    blit_text(screen, "SYSTEM MANUAL  //  渐进式教学手册",
              (frame.x + 42, frame.y + 34), 14, CYAN, bold=True, mono=True)
    blit_text(screen, "教学手册", (frame.x + 42, frame.y + 62), 42, WHITE, bold=True)
    unlocked = store.unlocked_entries()
    progress_txt = "已收录  %d / %d  项机制（随远征进度自动收录，未遇机制不提前展示）" % (
        len(unlocked), store.total_count)
    blit_text(screen, progress_txt, (frame.x + 250, frame.y + 82), 17, (164, 188, 208))

    close_r = pygame.Rect(frame.right - 216, frame.y + 44, 174, 52)
    hov_close = mouse is not None and close_r.collidepoint(mouse)
    panel(screen, close_r, fill=(22, 34, 48) if hov_close else (14, 20, 30),
          line=CYAN if hov_close else DIM, radius=12, width=2 if hov_close else 1)
    blit_text(screen, "返回  ESC", close_r.center, 18, WHITE, bold=True, anchor="center")
    pygame.draw.line(screen, (36, 52, 70), (frame.x + 36, frame.y + 128),
                     (frame.right - 36, frame.y + 128), 1)

    ui = {"close": close_r, "rows": []}
    from memory_run.ui import codex_ui as _cui
    ui.update(_cui.draw_archive_tabs(screen, "manual", mouse=mouse, cy=frame.y + 70))
    if not unlocked:
        blit_text(screen, "尚未收录任何机制词条",
                  (frame.centerx, frame.centery - 24), 32, WHITE, bold=True, anchor="center")
        blit_text(screen, "进入远征地图、整备、商店或战斗后，遇到的核心机制会自动收纳于此，供随时回看。",
                  (frame.centerx, frame.centery + 26), 20, DIM, anchor="center")
        return ui

    sel = max(0, min(len(unlocked) - 1, int(selected_index)))
    left = pygame.Rect(frame.x + 38, frame.y + 150, 620, frame.h - 190)
    right = pygame.Rect(left.right + 36, frame.y + 150, frame.right - left.right - 74, frame.h - 190)
    panel(screen, left, fill=(8, 12, 18), line=(32, 46, 62), radius=18, width=1)
    panel(screen, right, fill=(9, 14, 22), line=(38, 56, 76), radius=18, width=1)

    # 左侧已解锁词条列表（支持滚动）
    row_h = 78
    gap = 10
    vis = max(1, (left.h - 32) // (row_h + gap))
    max_scroll = max(0, len(unlocked) - vis)
    sc = max(0, min(max_scroll, int(scroll)))
    for i in range(sc, min(len(unlocked), sc + vis)):
        entry = unlocked[i]
        ry = left.y + 18 + (i - sc) * (row_h + gap)
        rr = pygame.Rect(left.x + 16, ry, left.w - 32, row_h)
        col = CAT_COLOR.get(entry.category, CYAN)
        is_sel = (i == sel)
        hov = mouse is not None and rr.collidepoint(mouse)
        fill = mix((12, 20, 30), col, 0.24 if is_sel else (0.12 if hov else 0.04))
        panel(screen, rr, fill=fill, line=col if is_sel else (46, 64, 82),
              radius=12, width=2 if is_sel else 1)
        pygame.draw.rect(screen, col, (rr.x + 2, rr.y + 10, 5, rr.h - 20), border_radius=2)
        blit_text(screen, entry.category, (rr.x + 22, rr.y + 19), 12, col, bold=True, anchor="midleft")
        blit_text(screen, entry.title, (rr.x + 22, rr.y + 49), 21, WHITE, bold=True, anchor="midleft")
        if store.is_unread(entry.id):
            nr = pygame.Rect(rr.right - 72, rr.y + 12, 56, 24)
            panel(screen, nr, fill=(24, 58, 38), line=GREEN, radius=8, width=1)
            blit_text(screen, "NEW", nr.center, 12, GREEN, bold=True, mono=True, anchor="center")
        ui["rows"].append((i, rr))

    # 右侧词条详情 + 原理示意图
    cur = unlocked[sel]
    accent = CAT_COLOR.get(cur.category, CYAN)
    rx = right.x + 42
    rw = right.w - 84
    blit_text(screen, "%s  //  %s" % (cur.category, cur.en),
              (rx, right.y + 34), 14, accent, bold=True, mono=True)
    blit_text(screen, cur.title, (rx, right.y + 62), 38, WHITE, bold=True)
    y = right.y + 122
    y += rich_text.draw_rich_wrap(
        screen, cur.summary, (rx, y), 22, (212, 226, 240), rw, lh=34, accent=accent,
    )

    diag_rect = pygame.Rect(rx, y + 14, rw, 220)
    _draw_diagram(screen, diag_rect, cur.diagram, accent, t)
    y = diag_rect.bottom + 24

    blit_text(screen, "核心要点", (rx, y), 18, accent, bold=True)
    y += 32
    for idx_p, pt in enumerate(cur.points):
        pygame.draw.circle(screen, accent, (rx + 10, y + 12), 5)
        h_used = rich_text.draw_rich_wrap(
            screen, pt, (rx + 28, y), 19, WHITE, rw - 36, lh=30, accent=accent,
        )
        y += max(34, h_used + 8)

    # 底部操作键位标签
    if cur.keys:
        ky = right.bottom - 76
        kx = rx
        for ktxt in cur.keys:
            kw = int(text_w(ktxt, 15, bold=True) + 28)
            if kx + kw > right.right - 36:
                break
            kr = pygame.Rect(kx, ky, kw, 40)
            panel(screen, kr, fill=(14, 24, 36), line=dim(accent, 0.72), radius=10, width=1)
            blit_text(screen, ktxt, kr.center, 15, WHITE, bold=True, anchor="center")
            kx += kw + 14

    return ui

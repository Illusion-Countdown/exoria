# -*- coding: utf-8 -*-
"""层守卫入口的插件容量提醒弹窗（不改地图节点状态）。"""
import pygame

from memory_run.const import (
    W, H, blit_text, text_w, get_font, panel, dim, mix,
)
from memory_run.ui import redesign as R


def draw_guardian_notice(screen, run, layer="runtime", guardian_title=""):
    """画居中的确认弹窗；返回 (按钮字典, 是否按下了直接挑战的默认值)。

    这里只负责绘制与返回按钮区域，真正的流程拦截由 App 处理。
    """
    th = R.theme_for(layer)
    primary, amber = th["primary"], th["amber"]
    overlay = pygame.Surface((W, H), pygame.SRCALPHA)
    overlay.fill((2, 6, 13, 150))
    screen.blit(overlay, (0, 0))
    rect = pygame.Rect(750, 366, 1060, 700)
    R.draw_panel(screen, rect, amber, fill=(8, 16, 29), alpha=250, radius=34, width=2)
    x, y, w, h = rect
    # 顶部小标签 + 标题
    badge = pygame.Rect(x + 54, y + 44, 228, 34)
    R.draw_panel(screen, badge, amber, fill=mix((28, 24, 20), amber, .10),
                 alpha=220, radius=17, width=1)
    pygame.draw.circle(screen, amber, (badge.x + 20, badge.centery), 5)
    blit_text(screen, "LAYER GUARD  //  入口确认", (badge.x + 36, badge.centery), 12,
              amber, bold=True, mono=True, anchor="midleft")
    blit_text(screen, "挑战层守卫？", (x + 54, y + 108), 48, (245, 250, 255),
              bold=True, anchor="midleft")
    if guardian_title:
        blit_text(screen, "目标：" + str(guardian_title), (x + 58, y + 162), 18,
                  (159, 185, 202), anchor="midleft")

    # 容量卡片：六个槽位示意，实心为当前可用，暗框为尚未扩展。
    box = pygame.Rect(x + 54, y + 204, w - 108, 152)
    R.draw_panel(screen, box, primary, fill=(9, 22, 34), alpha=230, radius=20, width=1)
    cap = max(1, min(6, int(getattr(run, "plugin_capacity", 3) or 3)))
    used = len(getattr(run, "plugins", []) or [])
    blit_text(screen, "当前插件容量", (box.x + 26, box.y + 35), 15, (145, 173, 192),
              anchor="midleft")
    blit_text(screen, str(cap), (box.x + 26, box.y + 82), 45, amber if cap < 6 else primary,
              bold=True, mono=True, anchor="midleft")
    blit_text(screen, "/ 6", (box.x + 58, box.y + 93), 20, (154, 177, 195),
              mono=True, anchor="midleft")
    blit_text(screen, "已装 %d" % used, (box.x + 26, box.y + 123), 12, (143, 170, 189),
              anchor="midleft")
    gap, sw, sh = 12, 76, 62
    slots_w = 6 * sw + 5 * gap
    sx = box.right - 28 - slots_w
    sy = box.centery - sh // 2
    for i in range(6):
        sr = pygame.Rect(sx + i * (sw + gap), sy, sw, sh)
        if i < cap:
            R.draw_panel(screen, sr, primary if i < 4 else amber,
                         fill=mix((8, 22, 34), primary, .16), alpha=245, radius=14,
                         width=2)
            if i < used:
                from .showcase import chip
                if chip(screen,run.plugins[i],*sr.center,60):
                    continue
            # 小芯片图标
            cx, cy = sr.center
            pygame.draw.rect(screen, dim(primary, .82), (cx - 15, cy - 15, 30, 30), 2,
                             border_radius=6)
            pygame.draw.rect(screen, dim(primary, .45), (cx - 7, cy - 7, 14, 14), 2,
                             border_radius=3)
            for d in (-8, 0, 8):
                pygame.draw.line(screen, dim(primary, .70), (cx + d, cy - 21),
                                 (cx + d, cy - 15), 2)
                pygame.draw.line(screen, dim(primary, .70), (cx + d, cy + 15),
                                 (cx + d, cy + 21), 2)
        else:
            R.draw_panel(screen, sr, (70, 100, 122), fill=(6, 13, 25), alpha=220,
                         radius=14, width=1)
            # 小锁：未扩展的容量槽
            cx, cy = sr.center
            pygame.draw.arc(screen, (82, 111, 132),
                            pygame.Rect(cx - 10, cy - 17, 20, 22), 0.15, 2.99, 2)
            pygame.draw.rect(screen, (74, 101, 121), (cx - 14, cy - 2, 28, 21), 2,
                             border_radius=4)
            pygame.draw.circle(screen, (110, 140, 159), (cx, cy + 7), 2)

    # 说明正文
    body_y = y + 401
    pygame.draw.line(screen, (46, 72, 93), (x + 56, body_y - 24), (x + w - 56, body_y - 24), 1)
    lines = [
        ("地图上还有机会找到提高插件容量的奖励，", (205, 222, 235)),
        ("建议先继续探索，再回来挑战。", (205, 222, 235)),
        ("也可以直接挑战，不影响进入。", (143, 178, 192)),
    ]
    for i, (line, col) in enumerate(lines):
        blit_text(screen, line, (x + 56, body_y + i * 39), 25 if i < 2 else 18,
                  col, anchor="midleft")

    # 按钮：左侧安全返回，右侧仍然直接挑战
    by = y + h - 106
    back = pygame.Rect(x + 54, by, 446, 76)
    challenge = pygame.Rect(x + w - 54 - 446, by, 446, 76)
    R.draw_panel(screen, back, primary, fill=(8, 22, 34), alpha=245, radius=20, width=2)
    pygame.draw.line(screen, primary, (back.x + 28, back.centery), (back.x + 48, back.centery), 3)
    pygame.draw.lines(screen, primary, False,
                      [(back.x + 38, back.centery - 8), (back.x + 28, back.centery),
                       (back.x + 38, back.centery + 8)], 3)
    blit_text(screen, "返回地图继续探索", (back.x + 68, back.centery - 1), 23,
              (231, 244, 250), bold=True, anchor="midleft")
    blit_text(screen, "ESC", (back.right - 22, back.centery), 11, primary, mono=True,
              anchor="midright")
    R.draw_panel(screen, challenge, amber, fill=(30, 23, 15), alpha=245, radius=20, width=2)
    blit_text(screen, "直接挑战", (challenge.x + 45, challenge.centery), 27,
              (255, 232, 188), bold=True, anchor="midleft")
    blit_text(screen, "仍然进入", (challenge.right - 24, challenge.centery), 13, amber,
              anchor="midright")
    return {"guardian_back": back, "guardian_challenge": challenge}

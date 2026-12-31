# -*- coding: utf-8 -*-
"""林海远征初始选牌界面：与 Boss / 奖励选牌同源风格（5 张基础牌随机 3 张，自选 2 张出发）。"""
import pygame

from memory_run.const import W, H, WHITE, GOLD, CYAN, blit_text, dim, mix, glow
from memory_run.ui import item_cards
from memory_run.ui import redesign as R
from memory_run.ui import ui_feel
from memory_run.ui.tooltip import draw_tooltip, card_tooltip_data


def _fading_line(screen, x, y, w, col, peak=160):
    s = pygame.Surface((max(2, int(w)), 2), pygame.SRCALPHA)
    for lx in range(s.get_width()):
        f = 1.0 - abs((lx / float(max(1, s.get_width() - 1))) * 2.0 - 1.0)
        a = int(peak * (f ** 1.3))
        s.set_at((lx, 0), col + (a,))
        s.set_at((lx, 1), col + (a // 2,))
    screen.blit(s, (int(x), int(y)))


def confirm_rect():
    return pygame.Rect(W-220-440, H-159, 440, 78)


def draw_starter_draft(screen, choices, picked, t=0.0, mouse=None, layer="runtime"):
    """绘制奖励风格的初始 3 选 2 选牌界面；返回 {'cards': {i: Rect}, 'confirm': Rect|None, 'back': Rect}。"""
    choices = list(choices or [])[:3]
    picked = list(picked or [])
    th = R.theme_for(layer)
    primary, amber = th["primary"], th["amber"]

    screen.blit(R.background(layer), (0, 0))
    veil = pygame.Surface((W, H), pygame.SRCALPHA)
    veil.fill((5, 10, 19, 156))
    screen.blit(veil, (0, 0))
    glow(screen, W // 2, 230, 560, primary, 0.16)
    glow(screen, W // 2, H // 2 + 40, 480, amber if len(picked) >= 2 else primary, 0.08)

    # 顶部无框抬头（与战斗结算 / 奖励选牌完全统一）
    x, y, w = 220, 132, 2120
    pygame.draw.circle(screen, primary, (x + 12, y + 30), 5)
    blit_text(screen, "INITIAL LOADOUT  //  初始构筑", (x + 28, y + 30),
              15, primary, bold=True, mono=True, anchor="midleft")
    blit_text(screen, "选择你的初始牌组", (x + 10, y + 86),
              56, (246, 251, 255), bold=True, anchor="midleft", shadow=2)
    blit_text(screen, "从 5 张基础牌中随机抽取 3 张  ·  自选 2 张出发（无需必带单剪）",
              (x + 14, y + 144), 20, (176, 200, 218), anchor="midleft")
    blit_text(screen, "已选  %d / 2" % len(picked), (x + w - 16, y + 86),
              30, amber if len(picked) >= 2 else primary, bold=True, mono=True,
              anchor="midright", shadow=1)
    _fading_line(screen, x, y + 184, w, primary, peak=170)

    # 中央 3 张大号竖版实体卡牌（悬浮抬升 + 玻璃斜向流光 + 选中编号徽标）
    cw, ch, gap = 466, 654, 86
    total_w = len(choices) * cw + max(0, len(choices) - 1) * gap
    start_x = (W - total_w) // 2
    cy = 400
    card_rects = {}
    hovered_key = None
    for i, key in enumerate(choices):
        cr = pygame.Rect(start_x + i * (cw + gap), cy, cw, ch)
        card_rects[i] = cr
        selected = i in picked
        pick_idx = picked.index(i) + 1 if selected else None
        hov = mouse is not None and cr.collidepoint(mouse)
        if hov:
            hovered_key = key
            hovered_rect = cr
        lift = ui_feel.FX.spring(("starter_card", i), hov or selected, speed=18.0)
        draw_r = cr.move(0, -int(round(18 * lift))) if lift > 0.01 else cr
        if selected:
            glow(screen, draw_r.centerx, draw_r.centery, int(cw * 0.72), amber, 0.22)
        item_cards.draw_unified_card(
            screen, draw_r, key,
            selected=selected,
            hover=hov,
            badge_text=(str(pick_idx) if selected else None),
            show_desc=True,
        )
        ui_feel.FX.draw_sheen(screen, draw_r, ("starter_card", i), hov, radius=18)
        # 底部按键提示
        blit_text(screen, "[%d]  %s" % (i + 1, "已选择 · 点击取消" if selected else "点击选择"),
                  (draw_r.centerx, draw_r.bottom + 42), 23,
                  amber if selected else ((220, 238, 250) if hov else (142, 168, 190)),
                  bold=selected or hov, anchor="center")

    for j in range(2):
        cx, cy = W // 2 - 35 + 70*j, 1190
        points = [(cx, cy-19), (cx+19, cy), (cx, cy+19), (cx-19, cy)]
        filled = j < len(picked)
        if filled:
            glow(screen, cx, cy, 54, amber, .4)
        pygame.draw.polygon(screen, amber if filled else dim(primary, .55), points, 0 if filled else 2)
    # 底部操作条（左下返回入口 + 右下确认出发）
    btn_y = H - 156
    back_r = pygame.Rect(x, btn_y, 260, 72)
    bhov = mouse is not None and back_r.collidepoint(mouse)
    bs = pygame.Surface((back_r.w, back_r.h), pygame.SRCALPHA)
    pygame.draw.rect(bs, mix((10, 18, 28), primary, 0.16 if bhov else 0.05) + (195 if bhov else 140,),
                     bs.get_rect(), border_radius=18)
    pygame.draw.rect(bs, primary + (190 if bhov else 95,), bs.get_rect(), 1, border_radius=18)
    screen.blit(bs, back_r.topleft)
    blit_text(screen, "←  返回入口", back_r.center, 20,
              WHITE if bhov else (188, 210, 228), bold=True, anchor="center")

    confirm_w, confirm_h = 440, 78
    confirm_r = confirm_rect()
    ready = len(picked) == 2
    chov = mouse is not None and confirm_r.collidepoint(mouse)
    cs = pygame.Surface((confirm_w, confirm_h), pygame.SRCALPHA)
    if ready:
        bg_c = mix((10, 22, 34), amber, 0.30 if chov else 0.16)
        glow(screen, confirm_r.centerx, confirm_r.centery, 220, amber, 0.24 if chov else 0.14)
        pygame.draw.rect(cs, bg_c + (226 if chov else 188,), cs.get_rect(), border_radius=18)
        pygame.draw.rect(cs, amber + (245 if chov else 180,), cs.get_rect(), 2 if chov else 1, border_radius=18)
        screen.blit(cs, confirm_r.topleft)
        blit_text(screen, "收下初始牌组并出发  →", confirm_r.center, 24,
                  (250, 252, 255), bold=True, anchor="center", shadow=1)
        confirm_out = confirm_r
    else:
        pygame.draw.rect(cs, (14, 22, 32, 145), cs.get_rect(), border_radius=18)
        pygame.draw.rect(cs, (90, 116, 134, 120), cs.get_rect(), 1, border_radius=18)
        screen.blit(cs, confirm_r.topleft)
        blit_text(screen, "请先选择 %d 张牌" % (2 - len(picked)), confirm_r.center, 22,
                  (132, 158, 176), anchor="center")
        confirm_out = None

    blit_text(screen, "数字键 1 / 2 / 3 选择  ·  Enter 确认出发  ·  Esc 返回入口",
              (W // 2, H - 46), 15, (148, 176, 198), anchor="center")

    if hovered_key and mouse is not None:
        tip = card_tooltip_data(hovered_key)
        if tip:
            draw_tooltip(screen, mouse, tip, avoid=hovered_rect)

    return {"cards": card_rects, "confirm": confirm_out, "back": back_r}

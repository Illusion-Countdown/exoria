# -*- coding: utf-8 -*-
"""战斗胜利后的独立结算界面：普通 / Boss 选牌 / 层守卫转层 / 终局。"""
import pygame

from memory_run.const import W, H, blit_text, text_w, get_font, panel, dim, mix, glow, GREEN
from memory_run.core.cards import CARD_DEFS
from memory_run.ui import redesign as R
from memory_run.ui.tooltip import draw_tooltip, card_tooltip_data


MODE_NAME = {
    "ANNIHILATE": "标准歼灭",
    "TIMED_CLEAR": "限时清场",
    "BREAK_CORE": "核心破坏",
    "TIMED_BREAK_CORE": "限时核心破坏",
}


def _rarity_cn(v):
    return ("基础", "进阶", "稀有", "史诗")[max(0, min(3, int(v or 0)))]


def _draw_card(screen, rect, key, selected, pick_index=None, hover=False):
    d = CARD_DEFS.get(key, {})
    col = tuple(d.get("color", (160, 200, 220))[:3])
    fill = mix((9, 19, 32), col, .18 if selected else (.14 if hover else .09))
    line = col if (selected or hover) else mix((38, 62, 80), col, .48)
    R.draw_panel(screen, rect, line, fill=fill, alpha=252, radius=22,
                 width=4 if selected else (3 if hover else 2))
    pygame.draw.line(screen, col, (rect.x + 4, rect.y + 4), (rect.right - 4, rect.y + 4), 4)
    blit_text(screen, "CARD  ·  %s" % _rarity_cn(d.get("rarity", 0)),
              (rect.x + 24, rect.y + 38), 12, dim(col, .92), mono=True, anchor="midleft")
    # 形状小格
    sw, sh = d.get("shape", (1, 1))
    cell, gap = 14, 4
    ox = rect.right - 24 - (sw * cell + (sw - 1) * gap)
    oy = rect.y + 23
    for rr in range(sh):
        for cc in range(sw):
            bx = ox + cc * (cell + gap)
            by = oy + rr * (cell + gap)
            pygame.draw.rect(screen, dim(col, .48), (bx, by, cell, cell), 0, border_radius=3)
            pygame.draw.rect(screen, col, (bx, by, cell, cell), 1, border_radius=3)
    blit_text(screen, d.get("cn") or key, (rect.x + 24, rect.y + 98), 38,
              (245, 251, 255), bold=True, anchor="midleft")
    blit_text(screen, d.get("en") or key, (rect.x + 26, rect.y + 143), 13,
              dim(col, .92), mono=True, anchor="midleft")
    pygame.draw.line(screen, mix((42, 64, 78), col, .35),
                     (rect.x + 24, rect.y + 170), (rect.right - 24, rect.y + 170), 1)
    desc = str(d.get("desc") or "")
    lines = R.wrap_lines(desc, get_font(19), rect.w - 48, 3)
    for i, line in enumerate(lines):
        blit_text(screen, line, (rect.x + 24, rect.y + 198 + i * 30), 19,
                  (188, 208, 223), anchor="midleft")
    tags = "%s  ·  Work %s  ·  %d×%d" % (
        _rarity_cn(d.get("rarity", 0)), d.get("work", 0), sw, sh)
    blit_text(screen, tags, (rect.x + 24, rect.bottom - 32), 13,
              dim(col, .86), anchor="midleft")
    if selected:
        badge = pygame.Rect(rect.right - 80, rect.y + 22, 56, 34)
        panel(screen, badge, fill=(255, 218, 143), line=None, radius=17, width=0, alpha=255)
        blit_text(screen, str(pick_index or 1), badge.center, 19, (34, 27, 15),
                  bold=True, mono=True, anchor="center")


def draw_settlement(screen, run, settlement, choices=None, picked=None,
                    layer="runtime", map_state=None, mouse=None):
    """画结算界面；返回按钮/卡牌命中区域。"""
    choices = list(choices or [])
    picked = list(picked or [])
    th = R.theme_for(layer)
    primary, amber = th["primary"], th["amber"]
    accent = primary
    screen.blit(R.background(layer), (0, 0))
    if map_state is not None:
        R.draw_hud(screen, run, map_state, layer)
    # 中心大面板
    kind = settlement.get("kind")
    panel_rect = pygame.Rect(220, 178, 2120, 1100)
    R.draw_panel(screen, panel_rect, primary if kind != "boss" else amber,
                 fill=(8, 17, 30), alpha=242, radius=34, width=2)
    x, y, w, h = panel_rect
    corner = pygame.Rect(x + 44, y + 40, 310, 34)
    R.draw_panel(screen, corner, primary, fill=(10, 24, 38), alpha=220,
                 radius=17, width=1)
    pygame.draw.circle(screen, primary, (corner.x + 20, corner.centery), 5)
    blit_text(screen, "BATTLE SETTLEMENT  //  结算", (corner.x + 36, corner.centery),
              12, primary, bold=True, mono=True, anchor="midleft")
    blit_text(screen, settlement.get("title") or "战斗胜利", (x + 48, y + 108),
              52, (245, 251, 255), bold=True, anchor="midleft")
    mode = settlement.get("mode") or "ANNIHILATE"
    mode_txt = "战斗形式  ·  %s / %s" % (mode, MODE_NAME.get(mode, mode))
    blit_text(screen, mode_txt, (x + 52, y + 165), 18,
              (157, 185, 204), anchor="midleft")
    if mode in ("TIMED_CLEAR", "BREAK_CORE", "TIMED_BREAK_CORE"):
        outcome = {"TIMED_CLEAR": "限时清场完成",
                   "BREAK_CORE": "核心击破完成",
                   "TIMED_BREAK_CORE": "限时核心击破完成"}[mode]
        blit_text(screen, "  ·  目标达成：" + outcome,
                  (x + 52 + text_w(mode_txt, 18) + 14, y + 165), 18,
                  GREEN, bold=True, anchor="midleft")
    # 右上角运行状态
    st = "HP %d / %d    碎片 %d" % (int(round(run.hp)), int(run.max_hp), int(run.shards))
    blit_text(screen, st, (x + w - 54, y + 62), 22, (215, 231, 243), mono=True,
              anchor="midright")
    pygame.draw.line(screen, (46, 76, 98), (x + 48, y + 204), (x + w - 48, y + 204), 1)

    ui = {"confirm": None, "cards": {}}
    applied = settlement.get("applied") or {}
    if kind == "boss":
        # 奖励摘要行
        chips = [
            ("生命恢复", "+%d HP" % (settlement.get("heal_hp") or 0), th["green"]),
            ("碎片", "+%d" % (settlement.get("shards") or 0), th["amber"]),
            ("卡牌", "任选 %d 张" % (settlement.get("card_pick") or 2), th["primary"]),
        ]
        cx = x + 52
        for label, value, col in chips:
            cr = pygame.Rect(cx, y + 232, 350, 74)
            R.draw_panel(screen, cr, col, fill=mix((10, 22, 35), col, .10),
                         alpha=235, radius=18, width=1)
            blit_text(screen, label, (cr.x + 22, cr.y + 24), 14, (155, 181, 201),
                      anchor="midleft")
            blit_text(screen, value, (cr.x + 22, cr.y + 51), 25, col, bold=True,
                      mono=True, anchor="midleft")
            cx += 370
        need_pick = int(settlement.get("card_pick") or 2)
        blit_text(screen, "从以下候选牌中任选 %d 张（已选 %d / %d · 选中后进入仓库，可在整备界面拖入内存网格）" % (
            need_pick, len(picked), need_pick),
                  (x + 54, y + 344), 19, (184, 207, 223), anchor="midleft")
        cards = list(choices[:5])
        if cards:
            cw, ch, gap = 368, 388, 26
            total = len(cards) * cw + (len(cards) - 1) * gap
            start_x = x + (w - total) // 2
            cy = y + 386
            for i, key in enumerate(cards):
                cr = pygame.Rect(start_x + i * (cw + gap), cy, cw, ch)
                ui["cards"][i] = cr
                pick_i = picked.index(i) + 1 if i in picked else None
                hov = mouse is not None and cr.collidepoint(mouse)
                _draw_card(screen, cr, key, i in picked, pick_i, hover=hov)
        else:
            blit_text(screen, "本层卡池暂无可选卡牌", (x + w / 2, y + 560), 26,
                      (173, 197, 215), anchor="center")
        confirm_text = "收下奖励并继续"
        confirm_y = y + h - 100
    elif kind == "guardian_enter_next":
        # 跨层强化展示
        max_add = int(settlement.get("max_hp_add") or 10)
        g_shards = int(settlement.get("shards") or 0)
        old_max = int(run.max_hp) - max_add
        new_max = int(run.max_hp)
        box = pygame.Rect(x + 270, y + 330, w - 540, 320)
        R.draw_panel(screen, box, amber, fill=mix((10, 22, 35), amber, .08),
                     alpha=235, radius=26, width=2)
        blit_text(screen, "层守卫已击破  ·  进入第二层前强化", (x + w / 2, y + 390),
                  24, (201, 222, 236), anchor="center")
        blit_text(screen, "+%d" % max_add, (x + w / 2 - 260, y + 500), 94, amber, bold=True,
                  mono=True, anchor="center")
        blit_text(screen, "最大生命", (x + w / 2 - 260, y + 580), 22, (224, 235, 244),
                  anchor="center")
        blit_text(screen, "%d  →  %d" % (old_max, new_max), (x + w / 2 + 130, y + 495),
                  42, (241, 250, 255), bold=True, mono=True, anchor="center")
        blit_text(screen, "生命回满 %d / %d" % (int(run.hp), int(run.max_hp)),
                  (x + w / 2 + 130, y + 558), 24, th["green"], anchor="center")
        if g_shards > 0:
            blit_text(screen, "跨层补给：+%d 碎片" % g_shards,
                      (x + w / 2 + 130, y + 602), 22, amber, bold=True, anchor="center")
        blit_text(screen, "第二层新地图重新开始  ·  牌组、插件与碎片保留",
                  (x + w / 2, y + 710), 20, (168, 193, 212), anchor="center")
        confirm_text = "进入第二层"
        confirm_y = y + h - 100
    elif kind == "guardian_final":
        blit_text(screen, "最终层守卫已击破", (x + w / 2, y + 400), 38,
                  (244, 251, 255), bold=True, anchor="center")
        blit_text(screen, "本次远征完成。没有下一层，不再发放可消费奖励。",
                  (x + w / 2, y + 478), 24, (169, 194, 213), anchor="center")
        blit_text(screen, "按结算按钮查看最终成绩。", (x + w / 2, y + 538), 20,
                  (144, 175, 197), anchor="center")
        confirm_text = "完成远征"
        confirm_y = y + h - 100
    else:
        perfect = bool(settlement.get("perfect"))
        accent = amber if perfect else primary
        # 大号碎片结果
        blit_text(screen, "+%d" % int(settlement.get("shards", 0)),
                  (x + 360, y + 380), 140, accent, bold=True, mono=True, anchor="center")
        blit_text(screen, "碎片", (x + 360, y + 492), 28, (233, 244, 252),
                  anchor="center")
        blit_text(screen, "基础 %d  +  完美加成 %d" % (
            int(settlement.get("base_shards", 0)), int(settlement.get("bonus_shards", 0))),
            (x + 360, y + 552), 19, (164, 190, 209), anchor="center")
        # 右侧奖励明细
        rows = []
        if perfect:
            rows.append(("本场 HP 损失", "0  ·  完美通关", th["amber"]))
            rows.append(("碎片加成", "+%d（基础碎片的 50%%）" % int(settlement.get("bonus_shards", 0)), th["amber"]))
            rep = int(applied.get("repair_dead", 0))
            rows.append(("免费修复坏死格", "已修复 %d 格" % rep if rep else "无坏死格（不折算）", th["green"]))
            rows.append(("基础通关回血", "完美通关不回血", (165, 180, 195)))
        else:
            rows.append(("本场 HP 损失", "%.0f  ·  非完美" % float(settlement.get("hp_spent", 0.0)), (170, 195, 211)))
            heal = int(round(applied.get("heal_hp", 0)))
            rows.append(("通关回血", "+%d HP（不超过上限）" % heal, th["green"]))
            rows.append(("完美奖励", "未触发（需本场 0 HP 损失）", (145, 170, 188)))
        rx = x + 770
        for i, (label, value, col) in enumerate(rows):
            ry = y + 292 + i * 86
            row = pygame.Rect(rx, ry, w - 850, 68)
            R.draw_panel(screen, row, col, fill=mix((9, 21, 34), col, .07),
                         alpha=230, radius=16, width=1)
            pygame.draw.circle(screen, col, (row.x + 24, row.centery), 5)
            blit_text(screen, label, (row.x + 40, row.centery), 18, (145, 173, 192),
                      anchor="midleft")
            blit_text(screen, value, (row.right - 24, row.centery), 21, col, bold=True,
                      anchor="midright")
        confirm_text = "返回地图"
        confirm_y = y + h - 100

    # 底部确认按钮
    bw, bh = 440, 76
    confirm = pygame.Rect(x + w - 48 - bw, confirm_y, bw, bh)
    if kind == "boss" and len(picked) < int(settlement.get("card_pick", 2) or 0) and choices:
        # 不足选满时保留按钮位置但不给可用的亮色
        R.draw_panel(screen, confirm, (70, 95, 112), fill=(9, 17, 27), alpha=230,
                     radius=20, width=1)
        blit_text(screen, "请先选满 2 张牌", confirm.center, 22, (118, 145, 162),
                  anchor="center")
        ui["confirm"] = None
    else:
        R.draw_panel(screen, confirm, accent if kind != "boss" else amber,
                     fill=mix((8, 22, 35), amber if kind == "boss" else primary, .16),
                     alpha=248, radius=20, width=2)
        blit_text(screen, confirm_text, confirm.center, 25, (245, 251, 255),
                  bold=True, anchor="center")
        ui["confirm"] = confirm
    if kind == "boss" and mouse is not None:
        for idx, rect in ui.get("cards", {}).items():
            if rect.collidepoint(mouse) and 0 <= idx < len(choices):
                data = card_tooltip_data(choices[idx])
                if data:
                    draw_tooltip(screen, mouse, data)
                break
    return ui

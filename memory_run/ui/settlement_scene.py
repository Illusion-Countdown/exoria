# -*- coding: utf-8 -*-
"""战斗胜利后的独立结算界面：普通 / Boss 选牌 / 层守卫转层 / 终局。"""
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


def _rarity_cn(v):
    return ("基础", "进阶", "稀有", "史诗")[max(0, min(3, int(v or 0)))]


def _draw_card(screen, rect, key, selected, pick_index=None, hover=False):
    item_cards.draw_unified_card(
        screen, rect, key,
        selected=selected,
        hover=hover,
        badge_text=(str(pick_index) if selected else None),
        show_desc=True,
    )


def _draw_shard_crest(screen, cx, cy, col, amount_txt, sub_txt, detail_txt, perfect=False):
    """雕塑感碎片徽章舞台：多面菱形晶核 + 双层星环 + 柔光，告别生硬纯文字。"""
    glow(screen, cx, cy - 10, 210, col, 0.34 if perfect else 0.24)
    # 外星轨细环
    ring = pygame.Surface((380, 380), pygame.SRCALPHA)
    pygame.draw.circle(ring, col + (56,), (190, 190), 156, 1)
    pygame.draw.circle(ring, col + (92,), (190, 190), 124, 2)
    screen.blit(ring, (cx - 190, cy - 200))
    # 菱形古玉碎片晶体
    if not item_art.draw(screen, "shard", cx, cy - 10, 195):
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
    blit_text(screen, sub_txt, (cx, cy + 126), 24, col, bold=True, anchor="center")
    blit_text(screen, detail_txt, (cx, cy + 166), 18, (176, 200, 218), anchor="center")


def _draw_fading_line(screen, x, y, w, col, peak=160):
    s = pygame.Surface((max(2, int(w)), 2), pygame.SRCALPHA)
    for lx in range(s.get_width()):
        f = 1.0 - abs((lx / float(max(1, s.get_width() - 1))) * 2.0 - 1.0)
        a = int(peak * (f ** 1.3))
        s.set_at((lx, 0), col + (a,))
        s.set_at((lx, 1), col + (a // 2,))
    screen.blit(s, (int(x), int(y)))


def draw_settlement(screen, run, settlement, choices=None, picked=None,
                    layer="runtime", map_state=None, mouse=None):
    """通透现代结算界面（去重框化 + 晶核徽章 + 弹簧选牌）；返回按钮/卡牌命中区域。"""
    choices = list(choices or [])
    picked = list(picked or [])
    th = R.theme_for(layer)
    primary, amber = th["primary"], th["amber"]
    kind = settlement.get("kind")
    perfect = bool(settlement.get("perfect"))
    accent = amber if (kind in ("boss", "guardian_enter_next", "guardian_final") or perfect) else primary

    screen.blit(R.background(layer), (0, 0))
    # 柔和通透全屏氛围暗幕（不再套巨大的厚重实心外框）
    veil = pygame.Surface((W, H), pygame.SRCALPHA)
    veil.fill((5, 10, 19, 152))
    screen.blit(veil, (0, 0))
    glow(screen, W // 2, 240, 560, accent, 0.16)
    if map_state is not None:
        R.draw_hud(screen, run, map_state, layer)

    # 开放布局坐标（居中宽屏舞台）
    x, y, w, h = 220, 168, 2120, 1120
    # 顶部无框抬头
    pygame.draw.circle(screen, accent, (x + 12, y + 32), 5)
    blit_text(screen, "BATTLE SETTLEMENT  //  战斗结算", (x + 28, y + 32),
              15, accent, bold=True, mono=True, anchor="midleft")
    blit_text(screen, settlement.get("title") or "战斗胜利", (x + 10, y + 88),
              56, (246, 251, 255), bold=True, anchor="midleft", shadow=2)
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
        # 无框横向奖励摘要带（告别 3 个厚重嵌套小框）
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
    elif kind == "guardian_final":
        _draw_shard_crest(screen, x + w // 2, y + 448, amber,
                          "CLEAR", "终审官「梁文峰」已击破",
                          "本次林海远征圆满达成 · 按下方按钮查看终局成绩", perfect=True)
        confirm_text = "完成远征"
        confirm_y = y + h - 104
    else:
        _draw_shard_crest(
            screen, x + 420, y + 492, accent,
            "+%d" % int(settlement.get("shards", 0)),
            "完美通关 · 碎片战利品" if perfect else "碎片战利品",
            "基础 %d  +  完美加成 %d" % (
                int(settlement.get("base_shards", 0)), int(settlement.get("bonus_shards", 0))),
            perfect=perfect,
        )
        # 右侧去框化明细列表（细底线 + 左侧光点，告别 4 个沉重方框）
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
            rows.append(("战后永久成长", "  ·  ".join(growth_parts), (255, 210, 102)))
        if perfect:
            rows.append(("本场 HP 损失", "0  ·  完美通关", th["amber"]))
            rows.append(("碎片加成", "+%d（基础碎片的 50%%）" % int(settlement.get("bonus_shards", 0)), th["amber"]))
            rep = int(applied.get("repair_dead", 0))
            rows.append(("免费修复坏死格", "已修复 %d 格" % rep if rep else "无坏死格（不折算）", th["green"]))
        else:
            rows.append(("本场 HP 损失", "%.0f  ·  非完美" % float(settlement.get("hp_spent", 0.0)), (170, 195, 211)))
            heal = int(round(applied.get("heal_hp", 0)))
            rows.append(("通关回血", "+%d HP（不超过上限）" % heal, th["green"]))
            rows.append(("完美奖励", "未触发（需本场 0 HP 损失）", (145, 170, 188)))
        rx = x + 820
        rw = w - 880
        for i, (label, value, col) in enumerate(rows):
            ry = y + 320 + i * 96
            pygame.draw.circle(screen, col, (rx + 12, ry + 30), 5)
            blit_text(screen, label, (rx + 32, ry + 30), 20, (166, 194, 214), anchor="midleft")
            blit_text(screen, value, (rx + rw - 16, ry + 30), 23, col, bold=True, anchor="midright")
            _draw_fading_line(screen, rx, ry + 72, rw, col, peak=85)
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
        cs = pygame.Surface((bw, bh), pygame.SRCALPHA)
        bg_c = mix((10, 22, 34), btn_col, 0.28 if chov else 0.14)
        pygame.draw.rect(cs, bg_c + (216 if chov else 172,), cs.get_rect(), border_radius=18)
        pygame.draw.rect(cs, btn_col + (235 if chov else 155,), cs.get_rect(), 2 if chov else 1, border_radius=18)
        screen.blit(cs, confirm.topleft)
        blit_text(screen, confirm_text + "  →", confirm.center, 24, (248, 252, 255),
                  bold=True, anchor="center", shadow=1)
        ui["confirm"] = confirm
    if kind == "boss" and mouse is not None:
        for idx, rect in ui.get("cards", {}).items():
            if rect.collidepoint(mouse) and 0 <= idx < len(choices):
                data = card_tooltip_data(choices[idx])
                if data:
                    draw_tooltip(screen, mouse, data)
                break
    return ui

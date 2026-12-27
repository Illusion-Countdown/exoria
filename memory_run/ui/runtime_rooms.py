# -*- coding: utf-8 -*-
"""运行层事件 / 奖励房间的面板绘制。

只读 ``RuntimeSession`` 与 ``RunState``，返回可点击区域 ``ui``；不改状态、不结算。
"""
import pygame

from memory_run.const import (
    W, H, WHITE, DIM, CYAN, AMBER, GREEN, GOLD, PURPLE, RED, MAGENTA,
    blit_text, text_w, glow,
)
from memory_run.core.cards import CARD_DEFS
from memory_run.content import plugin_pool
from memory_run.run import event_effects
from memory_run.ui import reward_gallery

EVENT_COLOR = (110, 168, 232)
REWARD_COLOR = (118, 198, 130)
PUNISH_COLOR = (238, 102, 118)
BG = (7, 9, 13)
PANEL_BG = (11, 15, 21)
PANEL_LINE = (42, 52, 66)
TEXT_MID = (196, 206, 218)
COST_COLOR = (255, 156, 144)
GAIN_COLOR = (124, 238, 186)


# ---------------------------------------------------------------- 文案
def _card_cn(key):
    return str((CARD_DEFS.get(key) or {}).get("cn") or key)


def effect_text(eff):
    """把一条效果写成玩家能看懂的代价 / 收益文案（实际数值）。"""
    kind = eff.get("type")
    delta = int(eff.get("delta", 0) or 0)
    count = int(eff.get("count", 1) or 1)
    if kind == "memory_cells":
        return "内存格 +%d" % delta
    if kind == "work_cap":
        return "工作内存上限 +%d" % delta
    if kind == "write_power":
        return "写入基础伤害 +%d" % delta
    if kind == "backpack_capacity":
        return "存储扩容 +%d 格（每 2 格 +1 手牌上限）" % delta
    if kind == "work_regen_pct":
        return "工作内存恢复速度 +%d%%" % int(eff.get("pct", 0) or 0)
    if kind == "write_damage_pct":
        return "写入伤害 +%d%%" % int(eff.get("pct", 0) or 0)
    if kind == "rewind":
        return "回溯次数 +%d" % delta
    if kind == "jump":
        return "跳跃次数 +%d" % delta
    if kind == "card_draft":
        tier = eff.get("rarity")
        tag = ("稀有牌" if tier == 2
               else ("稀有度 ≥%s 的牌" % tier if tier is not None else "卡牌"))
        show = max(1, int(eff.get("show", 4) or 4))
        return "%s %d 选 %d%s" % (
            tag, show, min(show, max(1, count)),
            "（已升级）" if eff.get("upgraded") else "")
    if kind == "card_work_discount":
        show = eff.get("show")
        where = "从 %d 张候选牌中" % int(show) if show else "自选"
        return "%s选择 %d 张，工作内存消耗 −1" % (where, count)
    if kind == "grant_set_piece":
        return "自选 %d 枚套装组件（集齐后改选可用插件）" % count
    if kind == "uninstall_random_plugin":
        return "自选卸下 %d 枚已装插件（保留插件槽）" % count
    if kind == "hp":
        return "恢复 %d 点生命值" % delta if delta > 0 else "失去 %d 点生命值（最低剩 1 点）" % (-delta)
    if kind == "max_hp":
        if delta > 0 and eff.get("heal_same"):
            return "生命上限 +%d，并回复等量生命值" % delta
        return "生命上限 +%d" % delta if delta > 0 else "生命上限 -%d" % (-delta)
    if kind == "speed":
        return "移速 +%d" % delta if delta > 0 else "移速 -%d" % (-delta)
    if kind == "shards":
        return "获得碎片 ×%d" % delta if delta > 0 else "支付碎片 ×%d" % (-delta)
    if kind == "card":
        return "获得「%s」×%d" % (_card_cn(eff.get("key")), count)
    if kind == "card_random":
        return "随机获得 %d 张牌" % count
    if kind == "card_random_upgraded":
        return "随机获得 %d 张 ++ 牌" % count
    if kind == "repair_dead":
        return "修复 %d 个坏死格" % count
    if kind == "lose_card":
        return "随机失去 %d 张牌" % count if count > 1 else "随机失去 1 张牌"
    if kind == "remove_card":
        return "交出「%s」×%d" % (_card_cn(eff.get("key")), count)
    if kind == "remove_rarity_card":
        return "交出 %d 张稀有牌" % count
    if kind == "remove_upgraded_card":
        return "交出 %d 张 ++ 牌" % count
    if kind == "uninstall_plugin":
        return "自选交出 %d 枚已装插件" % count
    if kind == "plugin_draft":
        show = max(1, int(eff.get("show", 3) or 3))
        return "从 %d 枚未拥有插件中自选 %d 枚" % (show, min(show, max(1, count)))
    if kind == "hand_limit":
        return "手牌上限 +%d（永久，最多 5）" % delta
    if kind == "copy_card":
        return "复制牌组中任意 %d 张牌（保留 ++）" % count
    if kind == "upgrade_card":
        key = eff.get("key")
        return ("升级「%s」到 ++" % _card_cn(key) if key
                else "自选 %d 张已有牌升级为 ++" % count)
    if kind == "grant_plugin":
        if eff.get("id"):
            return "获得插件「%s」" % plugin_pool.plugin_name(eff.get("id"))
        return "随机获得一个插件"
    if kind == "lose_plugin":
        return "随机失去 %d 枚已装插件" % count
    if kind == "plugin_capacity":
        return "插件容量 +%d" % delta if delta > 0 else "插件容量 -%d" % (-delta)
    if kind == "necro":
        return "增加 %d 个坏死格" % count
    return str(kind)


def effects_text(effects, empty="无"):
    texts = [effect_text(eff) for eff in (effects or [])]
    return "、".join(texts) if texts else empty


def option_cost_text(opt, empty="无"):
    parts = [event_effects.require_text(req) for req in (opt.get("requires") or [])]
    parts.extend(effect_text(eff) for eff in (opt.get("cost") or []))
    return "；".join(parts) if parts else empty


def _localize_log(lines):
    """把结算器日志里的卡牌 key 换成玩家看到的中文卡名。"""
    out = []
    keys = sorted(CARD_DEFS, key=len, reverse=True)
    for raw in lines or []:
        text = str(raw)
        for key in keys:
            text = text.replace("「%s」" % key, "「%s」" % _card_cn(key))
            text = text.replace(key, "「%s」" % _card_cn(key))
        text = text.replace("随机获得 「", "随机获得「")
        text = text.replace("work", "工作内存").replace("WRITE", "写入")
        out.append(text)
    return out


def _wrap(text, size, max_w, bold=False):
    lines = []
    for raw in str(text).split("\n"):
        if not raw:
            lines.append("")
            continue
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


def _paragraphs(screen, paragraphs, x, y, max_w, size=24, color=WHITE,
                line_h=42, gap=16, bold=False):
    for para in paragraphs or []:
        for line in _wrap(para, size, max_w, bold):
            blit_text(screen, line, (x, y), size, color, bold=bold)
            y += line_h
        y += gap
    return y


# ---------------------------------------------------------------- 部件
def _button(screen, rect, label, color, enabled=True, selected=False, size=24, hover=False):
    r = pygame.Rect(rect)
    fill = (24, 34, 46) if (hover and enabled) else ((17, 24, 33) if enabled else (12, 14, 18))
    if selected and enabled:
        fill = (22, 38, 44)
        glow(screen, r.centerx, r.centery, r.w * 0.48, color, 0.10)
    pygame.draw.rect(screen, fill, r, border_radius=12)
    pygame.draw.rect(screen, color if enabled else (46, 54, 66), r,
                     3 if (selected or (hover and enabled)) else 2, border_radius=12)
    blit_text(screen, label, r.center, size,
              WHITE if enabled else DIM, bold=True, anchor="center")
    return r


def _background(screen, t, accent):
    screen.fill(BG)
    for x in range(0, W + 1, 96):
        pygame.draw.line(screen, (12, 17, 24), (x, 0), (x, H), 1)
    for y in range(0, H + 1, 96):
        pygame.draw.line(screen, (12, 17, 24), (0, y), (W, y), 1)
    # 顶部色带与两侧角标
    pygame.draw.rect(screen, (10, 14, 20), (0, 0, W, 190))
    pygame.draw.line(screen, accent, (150, 188), (W - 150, 188), 2)
    for i in range(4):
        x = 170 + i * 34
        pygame.draw.rect(screen, accent if i == 0 else (40, 54, 72),
                         (x, 54, 18, 8), border_radius=4)


def _status(screen, run):
    if run is None:
        return
    g = getattr(getattr(run, "deck", None), "grid", None)
    mem_str = ("%d×%d(坏%d)" % (int(g.w), int(g.h), len(g.dead))) if g is not None else "--"
    plg_str = "%d/%d" % (len(getattr(run, "plugins", []) or []),
                         int(getattr(run, "plugin_capacity", 4) or 4))
    text = "HP %.0f/%.0f   碎片 %d   内存 %s   插件 %s   移速 %.0f" % (
        float(run.hp), float(run.max_hp), int(getattr(run, "shards", 0)),
        mem_str, plg_str, float(getattr(run, "speed", 0)))
    blit_text(screen, text, (W - 160, 150), 19, TEXT_MID, anchor="topright", mono=True)


def _option_card(screen, rect, label, cost, gain, accent, selected=False,
                 unavailable=False, show_cost=True, cost_str=None, reason="",
                 index=None, hover=False):
    r = pygame.Rect(rect)
    if selected:
        fill = (19, 34, 38)
    elif unavailable:
        fill = (12, 15, 20)
    elif hover:
        fill = (22, 31, 44)
    else:
        fill = (15, 20, 28)
    pygame.draw.rect(screen, fill, r, border_radius=14)
    pygame.draw.rect(screen, accent if not unavailable else (62, 70, 84), r,
                     3 if (selected or (hover and not unavailable)) else 2, border_radius=14)
    prefix = ("[%d] " % (index + 1)) if index is not None else ""
    title_x = r.x + 22
    blit_text(screen, prefix + label, (title_x, r.y + (12 if show_cost else 20)), 22,
              WHITE if not unavailable else DIM, bold=True)
    if show_cost:
        c_text = cost_str if cost_str is not None else effects_text(cost)
        c_lines = _wrap("代价/条件：" + c_text, 16, r.w - 44)[:2]
        cy = r.y + 46
        for ln in c_lines:
            blit_text(screen, ln, (title_x, cy), 16,
                      COST_COLOR if not unavailable else (130, 118, 126))
            cy += 22
        gain_y = cy + 4
    else:
        gain_y = r.y + 60
    g_lines = _wrap("收益：" + effects_text(gain), 16, r.w - 44)[:2]
    for ln in g_lines:
        if gain_y + 18 <= r.bottom - 6:
            blit_text(screen, ln, (title_x, gain_y), 16,
                      GAIN_COLOR if not unavailable else DIM)
            gain_y += 22
    if selected:
        blit_text(screen, "已选", (r.right - 22, r.y + 14), 16, accent,
                  anchor="topright", bold=True)
    elif unavailable:
        badge_txt = reason if reason and len(reason) <= 18 else "条件未满足"
        blit_text(screen, badge_txt, (r.right - 22, r.y + 14), 15, COST_COLOR,
                  anchor="topright")


# ---------------------------------------------------------------- 主入口
def draw_runtime_session(screen, session, run, t=0.0, mouse=None):
    """绘制当前事件/奖励/惩罚会话；返回 {"options": [...], "confirm": Rect, ...}。"""
    if session.kind == "reward" or getattr(session, "picker", None) is not None:
        return reward_gallery.draw(screen, session, run, t,
                                   effects_text, _localize_log, mouse=mouse)
    accent = (PUNISH_COLOR if session.kind == "punishment"
              else (EVENT_COLOR if session.kind == "event" else REWARD_COLOR))
    _background(screen, t, accent)
    kind_label = ("PUNISHMENT NODE  //  惩罚节点" if session.kind == "punishment"
                  else ("EVENT NODE  //  偶遇事件" if session.kind == "event"
                        else "REWARD NODE  //  奖励房"))
    blit_text(screen, kind_label, (150, 96), 22, accent, bold=True, mono=False)
    blit_text(screen, session.title, (150, 126), 46, WHITE, bold=True)
    _status(screen, run)

    left = pygame.Rect(150, 225, 1480, 1080)
    right = pygame.Rect(1680, 225, 730, 1080)
    pygame.draw.rect(screen, PANEL_BG, left, border_radius=22)
    pygame.draw.rect(screen, PANEL_LINE, left, 2, border_radius=22)
    pygame.draw.rect(screen, PANEL_BG, right, border_radius=22)
    pygame.draw.rect(screen, PANEL_LINE, right, 2, border_radius=22)

    ui = {"options": [], "confirm": None, "back": None, "continue": None}
    lines = session.content.get("body") or []
    if session.kind == "event" and session.content.get("structure") == "linear" \
            and session.phase == "after":
        lines = session.content.get("after") or []

    if session.kind == "reward":
        blit_text(screen, "R E W A R D", (left.centerx, left.y + 150), 58, accent,
                  bold=True, mono=True, anchor="midtop")
        blit_text(screen, session.title, (left.centerx, left.y + 235), 38, WHITE,
                  bold=True, anchor="midtop")
        y = left.y + 340
        y = _paragraphs(screen, [
            "奖励房的灯亮着，桌上放着几样东西。",
            "从下列 %d 项奖励中选择 %d 项；奖励全部是纯收益，不需要支付任何代价。" % (
                len(session.options), session.pick),
        ], left.x + 110, y, left.w - 220, size=26, color=TEXT_MID, line_h=46, gap=24)
        blit_text(screen, "选中后可再次点击取消；选够 %d 项即可领取。" % session.pick,
                  (left.x + 110, y + 40), 22, DIM)
    else:
        y = left.y + 54
        _paragraphs(screen, lines, left.x + 64, y, left.w - 128, size=25,
                    color=WHITE, line_h=43, gap=17)

    # ------------------------------------------------------------ 右栏
    rx = right.x + 38
    rw = right.w - 76

    if session.kind == "reward":
        if session.phase == "choose":
            blit_text(screen, "选择 %d 项" % session.pick, (rx, right.y + 38), 28,
                      WHITE, bold=True)
            y = right.y + 100
            for i, opt in enumerate(session.options):
                rect = pygame.Rect(rx, y, rw, 126)
                _option_card(screen, rect, opt.get("label", "?"), [],
                             opt.get("gain") or [], accent,
                             selected=i in (session.selected or []), show_cost=False)
                ui["options"].append(rect)
                y += 146
            confirm = pygame.Rect(rx, right.bottom - 130, rw, 72)
            _button(screen, confirm, "确认领取（已选 %d/%d）" % (
                len(session.selected or []), session.pick), accent,
                enabled=session.reward_ready, size=26)
            ui["confirm"] = confirm
        else:
            blit_text(screen, "奖励已领取", (rx, right.y + 54), 34, accent, bold=True)
            _paragraphs(screen, _localize_log(session.result.get("log")) or ["奖励已入库。"],
                        rx, right.y + 132, rw, size=24, color=WHITE, line_h=42, gap=14)
            cont = pygame.Rect(rx, right.bottom - 130, rw, 72)
            _button(screen, cont, "继续", accent, size=26)
            ui["continue"] = cont
    elif session.content.get("structure") == "linear":
        blit_text(screen, "出口前 · 无分支", (rx, right.y + 46), 28, accent, bold=True)
        if session.phase == "intro":
            cont = pygame.Rect(rx, right.bottom - 150, rw, 84)
            _button(screen, cont, session.content.get("continue_label") or "继续",
                    accent, size=27)
            ui["continue"] = cont
        else:
            blit_text(screen, "歌词大了一点。", (rx, right.y + 130), 25, TEXT_MID)
            cont = pygame.Rect(rx, right.bottom - 150, rw, 84)
            _button(screen, cont, "继续前进", accent, size=27)
            ui["continue"] = cont
    elif session.kind == "punishment":
        if session.phase == "choose":
            blit_text(screen, "选择你要承担的惩罚", (rx, right.y + 38), 28, accent, bold=True)
            y = right.y + 100
            for i, opt in enumerate(session.options):
                rect = pygame.Rect(rx, y, rw, 152)
                errors = event_effects.check_option(run, opt)
                hov = mouse is not None and rect.collidepoint(mouse)
                _option_card(screen, rect, opt.get("label", "?"), opt.get("cost") or [],
                             opt.get("gain") or [], accent,
                             selected=False, unavailable=bool(errors),
                             cost_str=option_cost_text(opt),
                             reason=(errors[0] if errors else ""),
                             index=i, hover=hov)
                ui["options"].append(rect)
                y += 168
            blit_text(screen, "数字键 1–3 或点击选择一项代价后继续。", (rx, right.bottom - 92),
                      19, DIM)
        elif session.phase == "intro":
            blit_text(screen, "系统惩罚", (rx, right.y + 38), 28, accent, bold=True)
            effs = list(session.content.get("cost") or session.content.get("effects") or [])
            _paragraphs(screen, ["代价：" + effects_text(effs)], rx, right.y + 120,
                        rw, size=25, color=COST_COLOR, line_h=42, gap=14)
            confirm = pygame.Rect(rx, right.bottom - 140, rw, 76)
            _button(screen, confirm, "接受惩罚", accent, size=27)
            ui["confirm"] = confirm
        else:
            blit_text(screen, "惩罚已生效", (rx, right.y + 38), 28, accent, bold=True)
            feedback = ""
            if isinstance(session.selected, int) and 0 <= session.selected < len(session.options):
                feedback = session.options[session.selected].get("feedback", "")
            log_lines = _localize_log((session.result or {}).get("log") or [])
            body_out = [feedback] if feedback else []
            body_out.extend(log_lines)
            _paragraphs(screen, body_out or ["已记录。"], rx, right.y + 118, rw,
                        size=24, color=WHITE, line_h=42, gap=14)
            cont = pygame.Rect(rx, right.bottom - 130, rw, 72)
            _button(screen, cont, "继续", accent, size=26)
            ui["continue"] = cont
    else:
        if session.phase == "choose":
            blit_text(screen, "你要怎么做？", (rx, right.y + 38), 28, WHITE, bold=True)
            y = right.y + 100
            for i, opt in enumerate(session.options):
                rect = pygame.Rect(rx, y, rw, 156)
                errors = event_effects.check_option(run, opt)
                hov = mouse is not None and rect.collidepoint(mouse)
                _option_card(screen, rect, opt.get("label", "?"), opt.get("cost") or [],
                             opt.get("gain") or [], accent,
                             selected=False, unavailable=bool(errors),
                             cost_str=option_cost_text(opt),
                             reason=(errors[0] if errors else ""),
                             index=i, hover=hov)
                ui["options"].append(rect)
                y += 172
            blit_text(screen, "数字键 1–3 或点击选项预览代价与收益，再确认。", (rx, right.bottom - 92),
                      19, DIM)
        elif session.phase == "preview":
            preview = session.preview() or {}
            blit_text(screen, "确认选择", (rx, right.y + 38), 28, accent, bold=True)
            blit_text(screen, preview.get("label", ""), (rx, right.y + 96), 30, WHITE, bold=True)
            y = right.y + 184
            blit_text(screen, "选择前 · 代价 / 条件", (rx, y), 21, COST_COLOR, bold=True)
            y = _paragraphs(screen, [option_cost_text(preview)], rx + 20, y + 40,
                            rw - 40, size=24, color=WHITE, line_h=40, gap=8)
            y += 42
            blit_text(screen, "选择前 · 收益", (rx, y), 21, GAIN_COLOR, bold=True)
            _paragraphs(screen, [effects_text(preview.get("gain"))], rx + 20, y + 40,
                        rw - 40, size=24, color=WHITE, line_h=40, gap=8)
            blit_text(screen, "确认后立即结算，不能撤销（Esc 返回重选）。", (rx, right.y + 760), 20, DIM)
            confirm = pygame.Rect(rx, right.bottom - 220, rw, 76)
            _button(screen, confirm, "确认选择", accent, size=27,
                    hover=(mouse is not None and confirm.collidepoint(mouse)))
            back = pygame.Rect(rx, right.bottom - 126, rw, 64)
            _button(screen, back, "返回重选", (120, 132, 150), size=22,
                    hover=(mouse is not None and back.collidepoint(mouse)))
            ui["confirm"] = confirm
            ui["back"] = back
        else:
            blit_text(screen, "选择后 · 反馈", (rx, right.y + 38), 28, accent, bold=True)
            feedback = ""
            if isinstance(session.selected, int) and 0 <= session.selected < len(session.options):
                feedback = session.options[session.selected].get("feedback", "")
            _paragraphs(screen, feedback.split("\n"), rx, right.y + 118, rw, size=26,
                        color=WHITE, line_h=46, gap=18)
            cont = pygame.Rect(rx, right.bottom - 130, rw, 72)
            _button(screen, cont, "继续", accent, size=26,
                    hover=(mouse is not None and cont.collidepoint(mouse)))
            ui["continue"] = cont

    if session.error:
        blit_text(screen, _localize_log([session.error])[0],
                  (rx, right.bottom - 42), 19, COST_COLOR)
    return ui

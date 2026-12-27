# -*- coding: utf-8 -*-
"""运行层事件 / 奖励 / 惩罚房间的面板绘制（AVG 对话先行 → 随后弹出决策选项卡片）。

只读 ``RuntimeSession`` 与 ``RunState``，返回可点击区域 ``ui``；不改状态、不结算。
复用现有游戏美术资源（自机高清立绘 + enemy_art 真实敌人/进程图集）。
"""
import pygame

from memory_run.const import (
    W, H, WHITE, DIM, CYAN, AMBER, GREEN, GOLD, PURPLE, RED, MAGENTA,
    blit_text, text_w, glow, panel, dim, mix,
)
from memory_run.core.cards import CARD_DEFS
from memory_run.content import plugin_pool
from memory_run.run import event_effects
from memory_run.ui import dialogue_ui
from memory_run.ui import redesign as R
from memory_run.ui import reward_gallery

EVENT_COLOR = (110, 196, 245)
REWARD_COLOR = (118, 214, 152)
PUNISH_COLOR = (242, 106, 122)
BG = (7, 10, 16)
PANEL_BG = (10, 16, 25)
PANEL_LINE = (46, 66, 86)
TEXT_MID = (196, 210, 224)
COST_COLOR = (255, 158, 146)
GAIN_COLOR = (122, 240, 188)

# 按事件/惩罚 ID 或 NPC 关键词映射到游戏内已有敌人贴图，充分复用美术资源。
_NPC_ART_HINTS = (
    ("LOH", "LOH"),
    ("GATE", "GATE"),
    ("CYCLER", "CYCLER"),
    ("RETRY", "RUNNER"),
    ("LOOP", "RUNNER"),
    ("CACHE", "LEAK"),
    ("HOT_SWAP", "WARD"),
    ("RECURSION", "SPLITTER"),
    ("ORPHAN", "WORKER"),
    ("AUDIT", "AD_SERVER"),
    ("POPUP", "POPUP"),
    ("AD_", "AD_SERVER"),
    ("WEBHOOK", "MARKSMAN"),
    ("CIRCUIT", "GATE"),
    ("SERVICE", "WARD"),
    ("ZERO_DOWNTIME", "WARD"),
    ("OOM", "BRUTE"),
    ("DEADLOCK", "GATE"),
    ("LEAK", "LEAK"),
    ("THRASH", "RUNNER"),
    ("CORRUPT", "SHORT"),
)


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
                line_h=40, gap=12, bold=False):
    for para in paragraphs or []:
        for line in _wrap(para, size, max_w, bold):
            blit_text(screen, line, (x, y), size, color, bold=bold)
            y += line_h
        y += gap
    return y


def _npc_name(content):
    chars = [str(c) for c in (content.get("characters") or []) if str(c) and str(c) != "我"]
    return chars[0] if chars else ""


def _npc_enemy_kind(content):
    eid = str(content.get("id") or "").upper()
    for token, kind in _NPC_ART_HINTS:
        if token in eid:
            return kind
    if content.get("mode") == "npc":
        return "WORKER"
    return None


def _pilot_name(run):
    girl = getattr(run, "girl", None)
    if isinstance(girl, dict) and girl.get("name"):
        return str(girl["name"])
    gid = str(getattr(run, "girl_id", "deepseek") or "deepseek")
    return "DeepSeek" if gid == "deepseek" else gid.upper()


def _parse_speaker(line, pilot_name, npc_name):
    """按对话内容智能判断说话人与站位（left=自机 / right=NPC / center=旁白）。"""
    s = str(line or "").strip()
    if npc_name:
        if ("我问" in s or "我说" in s or "我答" in s or "我仰头" in s or s.startswith("「") and "我" in s and "它" not in s):
            return pilot_name, "left", "自机回应"
        if ("「" in s and ("它" in s or "说" in s or "喊" in s or "问" in s or npc_name in s)):
            return npc_name, "right", "现场对象"
    if s.startswith("「") and not npc_name:
        return "系统提示", "right", "TERMINAL"
    if "我" in s[:6]:
        return pilot_name, "left", "现场观察"
    return ("系统记录", "center", "EVENT LOG")


# ---------------------------------------------------------------- 部件
def _button(screen, rect, label, color, enabled=True, selected=False, size=24, hover=False):
    r = pygame.Rect(rect)
    fill = (24, 36, 50) if (hover and enabled) else ((15, 23, 34) if enabled else (11, 14, 19))
    if selected and enabled:
        fill = (22, 38, 46)
        glow(screen, r.centerx, r.centery, r.w * 0.48, color, 0.12)
    pygame.draw.rect(screen, fill, r, border_radius=14)
    pygame.draw.rect(screen, color if enabled else (52, 62, 76), r,
                     3 if (selected or (hover and enabled)) else 2, border_radius=14)
    blit_text(screen, label, r.center, size,
              WHITE if enabled else DIM, bold=True, anchor="center")
    return r


def _stage_bg(screen, run, accent, t):
    layer = "runtime"
    if run is not None and getattr(run, "map", None) is not None:
        layer = str((getattr(run.map, "data", None) or {}).get("layer") or "runtime")
    screen.blit(R.background(layer), (0, 0))
    # 柔和暗化四周，突出中间立绘与下方对话/选项卡片
    veil = pygame.Surface((W, H), pygame.SRCALPHA)
    veil.fill((4, 8, 15, 118))
    screen.blit(veil, (0, 0))
    # 顶部标题条
    top = pygame.Rect(0, 0, W, 138)
    pygame.draw.rect(screen, (7, 12, 20), top)
    pygame.draw.line(screen, dim(accent, 0.72), (100, 136), (W - 100, 136), 2)


def _header(screen, session, run, accent):
    kind_label = ("PUNISHMENT  //  系统惩罚" if session.kind == "punishment"
                  else ("EVENT  //  偶遇事件" if session.kind == "event"
                        else "REWARD  //  补给节点"))
    blit_text(screen, kind_label, (112, 30), 17, accent, bold=True, mono=True)
    blit_text(screen, session.title, (112, 62), 40, WHITE, bold=True)
    if run is None:
        return
    g = getattr(getattr(run, "deck", None), "grid", None)
    mem_str = ("%d×%d(坏%d)" % (int(g.w), int(g.h), len(g.dead))) if g is not None else "--"
    plg_str = "%d/%d" % (len(getattr(run, "plugins", []) or []),
                         int(getattr(run, "plugin_capacity", 4) or 4))
    text = "HP %.0f/%.0f   ·   碎片 %d   ·   内存 %s   ·   插件 %s   ·   移速 %.0f" % (
        float(run.hp), float(run.max_hp), int(getattr(run, "shards", 0)),
        mem_str, plg_str, float(getattr(run, "speed", 0)))
    blit_text(screen, text, (W - 220, 82), 19, TEXT_MID, anchor="topright", mono=True)


def _draw_stage_characters(screen, session, run, accent, speaking_side, t, compact=False):
    gid = str(getattr(run, "girl_id", "deepseek") or "deepseek")
    npc_name = _npc_name(session.content)
    npc_kind = _npc_enemy_kind(session.content)
    foot_y = 660 if compact else 1130
    max_h = 490 if compact else 810
    left_cx = 390 if compact else 560
    right_cx = 2160 if compact else 1960
    right_cy = 415 if compact else 580

    dialogue_ui.draw_pilot_stage(
        screen, girl_id=gid, cx=left_cx, foot_y=foot_y,
        max_h=max_h, active=(speaking_side in ("left", "both", "center")),
        with_whale=(not compact), t=t,
    )
    if npc_kind or npc_name:
        dialogue_ui.draw_enemy_showcase(
            screen, npc_kind, cx=right_cx, cy=right_cy,
            size=240 if compact else 300, accent=accent,
            active=(speaking_side in ("right", "both")), t=t,
        )
        if npc_name:
            nr = pygame.Rect(right_cx - 150, right_cy + (162 if compact else 200), 300, 40)
            panel(screen, nr, fill=(10, 18, 28), line=dim(accent, 0.7), radius=10, width=1, alpha=224)
            blit_text(screen, npc_name, nr.center, 18, WHITE, bold=True, anchor="center")


def _draw_choice_card(screen, rect, opt, index, accent, unavailable=False,
                      reason="", hover=False):
    """宽幅决策选项卡片（AVG 对话结束后在下半屏并排展开）。"""
    r = pygame.Rect(rect)
    if unavailable:
        fill = (11, 14, 19)
        border = (56, 66, 80)
    elif hover:
        fill = mix((14, 24, 36), accent, 0.16)
        border = accent
    else:
        fill = (11, 19, 30)
        border = dim(accent, 0.68)
    panel(screen, r, fill=fill, line=border, radius=20,
          width=3 if (hover and not unavailable) else 2, alpha=244)
    pygame.draw.rect(screen, border if not unavailable else (56, 66, 80),
                     (r.x + 20, r.y + 1, r.w - 40, 4), border_radius=2)
    # 左上编号徽章
    badge = pygame.Rect(r.x + 22, r.y + 22, 46, 36)
    panel(screen, badge, fill=(18, 30, 44) if not unavailable else (16, 18, 22),
          line=accent if not unavailable else (68, 76, 88), radius=10, width=1, alpha=240)
    blit_text(screen, str(index + 1), badge.center, 20,
              WHITE if not unavailable else DIM, bold=True, mono=True, anchor="center")
    if unavailable:
        tag = reason if reason and len(reason) <= 18 else "条件未满足"
        blit_text(screen, tag, (r.right - 22, r.y + 40), 15, COST_COLOR,
                  bold=True, anchor="midright")
    else:
        blit_text(screen, "点击 / 按 %d" % (index + 1), (r.right - 22, r.y + 40), 14,
                  dim(accent, 0.88), mono=True, anchor="midright")

    # 选项标题（支持最多 2 行）
    title_lines = _wrap(opt.get("label", "?"), 25, r.w - 48, bold=True)[:2]
    ty = r.y + 74
    for ln in title_lines:
        blit_text(screen, ln, (r.x + 24, ty), 25, WHITE if not unavailable else DIM, bold=True)
        ty += 34

    pygame.draw.line(screen, (38, 56, 74), (r.x + 24, ty + 8), (r.right - 24, ty + 8), 1)
    cy = ty + 24

    # 代价 / 条件块
    cost_txt = option_cost_text(opt)
    blit_text(screen, "代价 / 条件", (r.x + 24, cy), 15,
              COST_COLOR if not unavailable else (142, 126, 134), bold=True)
    cy += 26
    for ln in _wrap(cost_txt, 18, r.w - 48)[:3]:
        blit_text(screen, ln, (r.x + 24, cy), 18,
                  (246, 198, 192) if not unavailable else (128, 122, 128))
        cy += 26

    cy += 14
    # 收益块
    gain_effs = opt.get("gain") or []
    blit_text(screen, "预期收益", (r.x + 24, cy), 15,
              GAIN_COLOR if not unavailable else DIM, bold=True)
    cy += 26
    for ln in _wrap(effects_text(gain_effs), 18, r.w - 48)[:3]:
        if cy + 20 <= r.bottom - 18:
            blit_text(screen, ln, (r.x + 24, cy), 18,
                      (178, 246, 214) if not unavailable else DIM)
            cy += 26


# ---------------------------------------------------------------- 主入口
def draw_runtime_session(screen, session, run, t=0.0, mouse=None):
    """绘制当前事件/奖励/惩罚会话；返回 {"options": [...], "confirm": Rect, ...}。"""
    if session.kind == "reward" or getattr(session, "picker", None) is not None:
        return reward_gallery.draw(screen, session, run, t,
                                   effects_text, _localize_log, mouse=mouse)
    accent = PUNISH_COLOR if session.kind == "punishment" else EVENT_COLOR
    _stage_bg(screen, run, accent, t)
    _header(screen, session, run, accent)

    ui = {
        "options": [], "confirm": None, "back": None, "continue": None,
        "dialogue_next": None, "dialogue_skip": None, "dialogue_replay": None,
    }
    pilot = _pilot_name(run)
    npc = _npc_name(session.content)
    lines = session.dialogue_lines

    # ---- 阶段 1：AVG 对话先行（逐句推进，支持跳过直接做决策）
    if (not getattr(session, "dialogue_done", True)) and session.phase in ("choose", "intro") and lines:
        idx = max(0, min(len(lines) - 1, int(getattr(session, "dialogue_idx", 0))))
        cur_line = lines[idx]
        speaker, side, tag = _parse_speaker(cur_line, pilot, npc)
        _draw_stage_characters(screen, session, run, accent, side, t, compact=False)
        is_last = (idx >= len(lines) - 1)
        box_ui = dialogue_ui.draw_avg_box(
            screen,
            speaker=speaker,
            text=cur_line,
            t=t,
            accent=accent if side != "left" else CYAN,
            tag=tag,
            progress="对话 %d / %d" % (idx + 1, len(lines)),
            skip_label="跳过对话 → 选项",
            next_label=("点击 / Space 进入决策" if is_last else "点击 / Space 下一句"),
            mouse=mouse,
        )
        ui["dialogue_next"] = box_ui["box"]
        ui["dialogue_skip"] = box_ui["skip"]
        return ui

    # ---- 无分支线性事件（保留兼容）
    if session.content.get("structure") == "linear":
        _draw_stage_characters(screen, session, run, accent, "both", t, compact=False)
        text_seq = (session.content.get("after") if session.phase == "after"
                    else session.content.get("body")) or ["..."]
        body_txt = "\n".join(str(x) for x in text_seq[:3])
        btn_lbl = (session.content.get("continue_label") or "继续") if session.phase == "intro" else "继续前进"
        box_ui = dialogue_ui.draw_avg_box(
            screen, speaker=session.title, text=body_txt, t=t, accent=accent,
            tag="出口事件", choices=[("continue", btn_lbl, accent)],
            next_label=None, mouse=mouse,
        )
        if box_ui["choices"]:
            ui["continue"] = box_ui["choices"][0][1]
        return ui

    # ---- 阶段 2：选项决策（上方立绘 + 对话摘要，下方 3 张宽幅决策卡）
    if session.phase == "choose":
        _draw_stage_characters(screen, session, run, accent, "both", t, compact=True)
        # 中上：精炼剧情摘要框 + 重看对话按钮
        sum_r = pygame.Rect(690, 200, 1180, 410)
        panel(screen, sum_r, fill=(8, 15, 25), line=dim(accent, 0.55), radius=22, width=2, alpha=232)
        blit_text(screen, "SCENE SUMMARY  //  现场情势", (sum_r.x + 32, sum_r.y + 28),
                  13, accent, bold=True, mono=True)
        if lines:
            rep_r = pygame.Rect(sum_r.right - 168, sum_r.y + 18, 144, 36)
            rhov = mouse is not None and rep_r.collidepoint(mouse)
            panel(screen, rep_r, fill=(22, 34, 48) if rhov else (12, 20, 32),
                  line=accent if rhov else (66, 88, 110), radius=10, width=1, alpha=235)
            blit_text(screen, "重看对话", rep_r.center, 15, WHITE if rhov else TEXT_MID,
                      bold=True, anchor="center")
            ui["dialogue_replay"] = rep_r
        # 显示最后 3 段关键对话/现场描述
        shown_paras = lines[-3:] if len(lines) > 3 else lines
        _paragraphs(screen, shown_paras, sum_r.x + 32, sum_r.y + 66,
                    sum_r.w - 64, size=21, color=(226, 236, 245), line_h=34, gap=10)
        prompt = ("请选择一项要承担的代价：" if session.kind == "punishment"
                  else "做出你的决策（点击或按数字键 1–3）：")
        blit_text(screen, prompt, (140, 686), 24, WHITE, bold=True)

        opts = session.options
        n = max(1, len(opts))
        gap = 32
        total_w = W - 280
        cw = min(740, (total_w - gap * (n - 1)) // n)
        ch = 510
        x0 = W // 2 - (cw * n + gap * (n - 1)) // 2
        y0 = 738
        for i, opt in enumerate(opts):
            cr = pygame.Rect(x0 + i * (cw + gap), y0, cw, ch)
            errors = event_effects.check_option(run, opt)
            hov = mouse is not None and cr.collidepoint(mouse)
            _draw_choice_card(
                screen, cr, opt, i, accent,
                unavailable=bool(errors),
                reason=(errors[0] if errors else ""),
                hover=hov,
            )
            ui["options"].append(cr)
        if session.error:
            blit_text(screen, _localize_log([session.error])[0],
                      (W // 2, H - 72), 20, COST_COLOR, bold=True, anchor="center")
        return ui

    # ---- 强制单步惩罚 intro
    if session.kind == "punishment" and session.phase == "intro":
        _draw_stage_characters(screen, session, run, accent, "right", t, compact=False)
        effs = list(session.content.get("cost") or session.content.get("effects") or [])
        body = "代价：" + effects_text(effs)
        box_ui = dialogue_ui.draw_avg_box(
            screen, speaker="系统惩罚", text=body, t=t, accent=accent,
            tag="MANDATORY", choices=[("confirm", "接受惩罚", accent)],
            next_label=None, mouse=mouse,
        )
        if box_ui["choices"]:
            ui["confirm"] = box_ui["choices"][0][1]
        return ui

    # ---- 阶段 3：确认预览浮窗（确认选择 / 返回重选）
    if session.phase == "preview":
        _draw_stage_characters(screen, session, run, accent, "both", t, compact=True)
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((3, 6, 12, 148))
        screen.blit(ov, (0, 0))
        preview = session.preview() or {}
        box = pygame.Rect(W // 2 - 580, 290, 1160, 740)
        panel(screen, box, fill=(10, 17, 27), line=accent, radius=26, width=2, alpha=248)
        pygame.draw.rect(screen, accent, (box.x + 28, box.y + 1, box.w - 56, 4), border_radius=2)
        blit_text(screen, "CONFIRM DECISION  //  确认决策", (box.x + 44, box.y + 34),
                  15, accent, bold=True, mono=True)
        blit_text(screen, preview.get("label", ""), (box.x + 44, box.y + 72),
                  36, WHITE, bold=True)
        pygame.draw.line(screen, (42, 62, 82), (box.x + 44, box.y + 132),
                         (box.right - 44, box.y + 132), 1)
        yy = box.y + 162
        blit_text(screen, "代价 / 条件", (box.x + 44, yy), 20, COST_COLOR, bold=True)
        yy = _paragraphs(screen, [option_cost_text(preview)], box.x + 64, yy + 38,
                         box.w - 128, size=24, color=WHITE, line_h=38, gap=10)
        yy += 24
        blit_text(screen, "预期收益", (box.x + 44, yy), 20, GAIN_COLOR, bold=True)
        _paragraphs(screen, [effects_text(preview.get("gain"))], box.x + 64, yy + 38,
                    box.w - 128, size=24, color=(190, 248, 220), line_h=38, gap=10)
        blit_text(screen, "确认后立即执行并不可撤销（按 Esc 返回重选）",
                  (box.centerx, box.bottom - 134), 18, DIM, anchor="center")
        back = pygame.Rect(box.x + 84, box.bottom - 96, 360, 68)
        confirm = pygame.Rect(box.right - 564, box.bottom - 96, 480, 68)
        _button(screen, back, "返回重选  ESC", (128, 146, 166), size=22,
                hover=(mouse is not None and back.collidepoint(mouse)))
        _button(screen, confirm, "确认执行  Enter", accent, size=25,
                hover=(mouse is not None and confirm.collidepoint(mouse)))
        ui["confirm"] = confirm
        ui["back"] = back
        if session.error:
            blit_text(screen, _localize_log([session.error])[0],
                      (box.centerx, box.bottom + 26), 20, COST_COLOR, bold=True, anchor="center")
        return ui

    # ---- 阶段 4：结算反馈（回到 AVG 对话框展示角色反应与实际数值变化）
    _draw_stage_characters(screen, session, run, accent, "left", t, compact=False)
    feedback = ""
    if isinstance(session.selected, int) and 0 <= session.selected < len(session.options):
        feedback = session.options[session.selected].get("feedback", "")
    log_lines = _localize_log((session.result or {}).get("log") or [])
    if log_lines:
        log_bar = pygame.Rect(160, 892, W - 320, 74)
        panel(screen, log_bar, fill=(9, 20, 30), line=dim(GAIN_COLOR if session.kind == "event" else accent, 0.72),
              radius=14, width=1, alpha=236)
        blit_text(screen, "结算结果  ·  " + "  /  ".join(log_lines[:3]),
                  log_bar.center, 20, GAIN_COLOR if session.kind == "event" else COST_COLOR,
                  bold=True, anchor="center")
    box_ui = dialogue_ui.draw_avg_box(
        screen,
        speaker=pilot if session.kind == "event" else "系统回执",
        text=feedback or ("；".join(log_lines) if log_lines else "已记录本次决策。"),
        t=t,
        accent=GAIN_COLOR if session.kind == "event" else accent,
        tag="SETTLED // 决策反馈",
        choices=[("continue", "继续前进  Enter", accent)],
        next_label=None,
        mouse=mouse,
    )
    if box_ui["choices"]:
        ui["continue"] = box_ui["choices"][0][1]
    return ui

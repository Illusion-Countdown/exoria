# -*- coding: utf-8 -*-
"""梁文峰最终 Boss 的正式 HUD 与世界状态层（#148 / #151 / #155）。

只消费 A 的 ``Battle.final_state``、``final_state.warning``、
``battle.final_hazards`` 与战斗事件；不推进计时、不改 HP 或图形判定。
画面结构：
- 顶部：阶段标题、P1 投影/召唤/清场面板、P2/P3 连接/护盾/CUT/寄存段
- 世界：四标记身份/Buff/耐久/CUT 冷却、连接强化与玩家连接强调
- 过渡：Mark → Sweep → Compact 的中央阶段横幅
"""
import pygame

from .render_deps import *
from . import theme as T
from memory_run.core.final_contract import (
    FINAL_MARK_KIND,
    FINAL_PHASE_MARK, FINAL_PHASE_SWEEP, FINAL_PHASE_COMPACT,
    FINAL_P1_SUMMON_MARKS, FINAL_P1_CLEAR_ECHOES, FINAL_P1_CLEARED,
    FINAL_MARK_LAYOUT, FINAL_MARK_UNITS, FINAL_MARK_UNIT_HP,
)
from memory_run.ui import final_boss_art

ROLE_CN = {
    "REFILL": "回血", "WRITE_PROTECT": "防御",
    "SHORT_SPAWN": "召唤", "OVERCLOCK": "攻击",
}
ROLE_BUFF = {
    "REFILL": "强力回血/s", "WRITE_PROTECT": "护盾 ×0.55",
    "SHORT_SPAWN": "补刷 SHORT", "OVERCLOCK": "增伤 ×1.20",
}
ROLE_COLOR = {
    "REFILL": (155, 234, 104), "WRITE_PROTECT": (106, 223, 255),
    "SHORT_SPAWN": (207, 137, 255), "OVERCLOCK": (255, 182, 88),
}
PHASE_META = {
    FINAL_PHASE_MARK: ("01", "MARK", "标记", (128, 230, 255)),
    FINAL_PHASE_SWEEP: ("02", "SWEEP", "清扫", (255, 176, 112)),
    FINAL_PHASE_COMPACT: ("03", "COMPACT", "压缩", (224, 147, 255)),
}
PHASE_HINT = {
    FINAL_PHASE_MARK: "投影与休眠标记不可选中、不可伤害",
    FINAL_PHASE_SWEEP: "实体阶段 · 最多 3 条连接 · 剪断增益线",
    FINAL_PHASE_COMPACT: "四标记可回收 · Boss 30% 寄存 · 四线全连",
}
P1_STAGE = {
    "projection": ("PROJECTION", "投影扫描"),
    "summon_marks": ("SUMMON MARKS", "召唤四标记"),
    "clear_echoes": ("CLEAR ECHOES", "清理游标与回声"),
    "cleared": ("CLEARED", "离开 MARK"),
}
_LINK_COLOR = (129, 218, 255)
_WHITE = (246, 242, 230)
_DIM = (133, 150, 169)
_AMBER = T.UI_AMBER
_PINK = (255, 145, 224)


def _state(b):
    state = getattr(b, "final_state", None)
    if state is None or not getattr(state, "active", False):
        return None
    return state


def is_final(b):
    return _state(b) is not None and getattr(b, "final_boss", None) is not None


def is_final_boss(b, boss):
    return is_final(b) and boss is getattr(b, "final_boss", None)


def handles_edge(b, e):
    """最终 Boss 的连接边由本模块上色，避免与通用引用边重复绘制。"""
    state = _state(b)
    if state is None:
        return False
    if (e is getattr(b, "final_player_edge", None)
            or e is getattr(b, "final_pull_edge", None)):
        return True
    boss = getattr(b, "final_boss", None)
    return bool(boss is not None and e.src is boss and e.kind == STRONG
                and getattr(e.dst, "kind", None) == FINAL_MARK_KIND)


def phase_caption(b):
    state = _state(b)
    if state is None:
        return ""
    if state.phase not in PHASE_META:
        return ""
    return "FINAL BOSS · 梁文峰"


def _memo(b):
    memo = getattr(b, "_final_boss_ui_memo", None)
    if not isinstance(memo, dict):
        memo = {}
        setattr(b, "_final_boss_ui_memo", memo)
    return memo


def _clock(b):
    try:
        return float(getattr(b, "time", 0.0))
    except (TypeError, ValueError):
        return 0.0


def _fmt_s(value):
    return "%.1fs" % max(0.0, float(value or 0.0))


# ---------------------------------------------------------------- 世界：标记状态
def _role_state(st, phase):
    """返回 (短状态, 颜色)。只读 FinalMarkState。"""
    color = ROLE_COLOR.get(st.role, _WHITE)
    if not st.alive:
        return "已回收", _DIM
    if phase == FINAL_PHASE_MARK:
        return "休眠", _DIM
    if phase == FINAL_PHASE_SWEEP:
        if st.final_lockout > 0.0:
            return "CUT冷却 " + _fmt_s(st.final_lockout), _AMBER
        if st.linked:
            return ROLE_BUFF.get(st.role, "连接"), color
        return "待连接", _DIM
    # Compact / P3
    if st.final_lockout > 0.0:
        return "CUT冷却 " + _fmt_s(st.final_lockout), _AMBER
    if st.final_refill_protocol > 0.0:
        return "回填 " + _fmt_s(st.final_refill_protocol), color
    if st.protected:
        return "保留区保护", _PINK
    if st.final_refill_used and st.role == "REFILL":
        return "回填已用", _DIM
    if st.linked:
        return "连接", color
    return "待重连", _DIM


def _draw_mark_bar(surf, x, y, st):
    """P3 的分格耐久条：4/2/2/2，按真实 max_hp / units 逐格等比扣减，并显示具体 HP 数值。"""
    role = st.role
    base = ROLE_COLOR.get(role, _WHITE)
    units = max(1, int(FINAL_MARK_UNITS.get(role, 1) or 1))
    width, height, gap = 136, 13, 4
    seg_w = (width - gap * (units - 1)) / float(units)
    hp = max(0.0, float(st.hp))
    max_hp = max(1.0, float(getattr(st, "max_hp", 0.0) or (units * FINAL_MARK_UNIT_HP)))
    unit_hp = max(1.0, max_hp / float(units))
    pending = None
    if st.final_refill_protocol > 0.0 and st.alive:
        pending = min(units - 1, int(hp // unit_hp))
    left = x - width / 2.0
    for i in range(units):
        rect = pygame.Rect(int(round(left + i * (seg_w + gap))), int(y),
                           max(1, int(round(seg_w))), int(height))
        pygame.draw.rect(surf, (8, 12, 20), rect, border_radius=2)
        frac = clamp((hp - i * unit_hp) / unit_hp, 0.0, 1.0)
        if frac > 0.0:
            fill = pygame.Rect(rect.x, rect.y,
                               max(1, int(round(rect.w * frac))), rect.h)
            pygame.draw.rect(surf, base, fill, border_radius=2)
        pygame.draw.rect(surf, dim(base, 0.72), rect, 1, border_radius=2)
        if i == pending:
            pygame.draw.rect(surf, _AMBER, rect.inflate(2, 2), 1,
                             border_radius=2)
    return width


def _draw_mark_slot(surf, x, y, role):
    """已回收标记留下的暗槽，不再保留增益。"""
    col = ROLE_COLOR.get(role, _DIM)
    dashed_circle(surf, dim(col, 0.45), x, y, 47, 8, 7, 2, alpha=130)
    pygame.draw.circle(surf, with_alpha(col, 24), (int(x), int(y)), 28)
    blit_text(surf, "已回收", (x, y), 15, _DIM, anchor="center", shadow=1)


def draw_world_overlays(surf, b, ox, oy, t=0.0):
    """节点之上的最终 Boss 状态文字：身份、耐久、Buff、CUT 冷却。"""
    state = _state(b)
    if state is None:
        return
    phase = state.phase
    if phase == FINAL_PHASE_MARK and state.p1_state not in (
            FINAL_P1_SUMMON_MARKS, FINAL_P1_CLEAR_ECHOES,
            FINAL_P1_CLEARED):
        return
    for slot, spec in FINAL_MARK_LAYOUT.items():
        st = state.marks.get(slot)
        if st is None:
            continue
        node = getattr(b, "final_marks", {}).get(slot)
        if node is not None:
            x, y = float(node.x) + ox, float(node.y) + oy
        else:
            p = spec.get("p") or (0.5, 0.5)
            x, y = b.final_pos(p)
            x, y = x + ox, y + oy
        role = st.role or spec.get("role", "")
        col = ROLE_COLOR.get(role, _WHITE)
        if not st.alive and phase == FINAL_PHASE_COMPACT:
            _draw_mark_slot(surf, x, y, role)
            blit_text(surf, "%s · 已回收" % ROLE_CN.get(role, role),
                      (x, y - 60), 15, _DIM, anchor="midbottom", shadow=1)
            continue
        status, scolor = _role_state(st, phase)
        if role == "REFILL" and st.linked and phase in (FINAL_PHASE_SWEEP, FINAL_PHASE_COMPACT):
            if hasattr(b, "final_refill_heal_rate"):
                status = "+%d HP/s" % int(round(b.final_refill_heal_rate(getattr(b, "final_boss", None), phase)))
        label = "%s · %s" % (ROLE_CN.get(role, role), status)
        if phase == FINAL_PHASE_MARK:
            label_col = _DIM
        elif st.linked:
            label_col = col
            if st.protected:
                label_col = _PINK
        else:
            label_col = scolor if st.final_lockout > 0.0 else _DIM
            if st.protected:
                label_col = _PINK
        blit_text(surf, label, (x, y - 56), 15, label_col, bold=True,
                  anchor="midbottom", shadow=1)
        if phase == FINAL_PHASE_COMPACT:
            _draw_mark_bar(surf, x, y + 54, st)
            blit_text(surf, "%d/%d" % (max(0, int(round(st.hp))),
                                       int(round(st.max_hp))),
                      (x, y + 71), 14, _WHITE, bold=True, mono=True,
                      anchor="midtop", shadow=1)
        if 0.0 < st.final_mark_iframe:
            pygame.draw.circle(surf, with_alpha(_WHITE, 185),
                               (int(x), int(y)), 54, 2)
        if st.final_refill_protocol > 0.0:
            dashed_circle(surf, _AMBER, x, y, 53, 8, 7, 2, alpha=175)
        if phase == FINAL_PHASE_COMPACT and st.final_refill_used \
                and st.role == "REFILL":
            blit_text(surf, "回填已用", (x, y + 87), 11, _DIM,
                      anchor="midtop", shadow=1)

    boss = getattr(b, "final_boss", None)
    if (phase == FINAL_PHASE_COMPACT and boss is not None
            and not any(st.alive for st in state.marks.values())):
        blit_text(surf, "ALL MARKS RECLAIMED · 虚弱", (boss.x + ox,
                     boss.y + oy - boss.r - 142), 18, _PINK, bold=True,
                  anchor="center", shadow=2)


def draw_links(surf, b, ox, oy, t=0.0):
    """给最终 Boss 的标记连接和玩家连接上色（判定仍是 A 的 STRONG 边）。"""
    state = _state(b)
    boss = getattr(b, "final_boss", None)
    if state is None or boss is None:
        return
    if state.phase not in (FINAL_PHASE_SWEEP, FINAL_PHASE_COMPACT):
        return
    bx, by = boss.x + ox, boss.y + oy
    for slot, spec in FINAL_MARK_LAYOUT.items():
        st = state.marks.get(slot)
        if st is None or not st.alive or not st.linked:
            continue
        node = getattr(b, "final_marks", {}).get(slot)
        if node is None:
            continue
        col = ROLE_COLOR.get(st.role, _LINK_COLOR)
        mx, my = node.x + ox, node.y + oy
        dashed_line(surf, col, (bx, by), (mx, my), 12, 7, 4, alpha=170)
        # 双向小端扣，强调“可被 CUT 的增益线”而不是普通引用边。
        for px, py in ((bx + (mx - bx) * 0.16, by + (my - by) * 0.16),
                       (bx + (mx - bx) * 0.84, by + (my - by) * 0.84)):
            pygame.draw.polygon(surf, col, [(px, py - 6), (px + 6, py),
                                             (px, py + 6), (px - 6, py)], 0)
    edge = getattr(b, "final_pull_edge", None)
    pull = edge is not None and getattr(edge, "alive", False)
    if not pull:
        edge = getattr(b, "final_player_edge", None)
    if edge is not None and getattr(edge, "alive", False):
        a = (edge.src.x + ox, edge.src.y + oy)
        z = (edge.dst.x + ox, edge.dst.y + oy)
        col = (231, 147, 255) if pull else (255, 207, 111)
        dashed_line(surf, col, a, z, 10, 6, 5, alpha=235)
        pygame.draw.circle(surf, col, (int(a[0]), int(a[1])), 9, 2)
        pygame.draw.circle(surf, col, (int(z[0]), int(z[1])), 9, 2)
        mx, my = (a[0] + z[0]) / 2.0, (a[1] + z[1]) / 2.0
        pygame.draw.polygon(surf, col, [(mx, my - 8), (mx + 8, my),
                                        (mx, my + 8), (mx - 8, my)], 0)


# ---------------------------------------------------------------- 顶部 HUD
def _draw_p1_status(screen, b, state):
    now = _clock(b)
    p1 = state.p1_state
    en, cn = P1_STAGE.get(p1, (p1.upper(), p1))
    col = PHASE_META[FINAL_PHASE_MARK][3]
    bw = 896
    cx = W // 2
    T.txt(screen, "%s · %s" % (en, cn), (cx, 160), 18, col,
          anchor="midtop", bloom=0.25)
    duration = float(getattr(state, "p1_state_duration", 0.0) or 0.0)
    if duration > 0.0:
        rem = max(0.0, float(state.p1_state_ends) - now)
        T.seg_bar(screen, cx - 230, 214, 460, 1.0 - rem / duration, col,
                  segs=24, h=7, gap=2)
        T.txt(screen, "%.1fs" % rem, (cx + 248, 210), 12, col,
              mono=True)
    else:
        T.seg_bar(screen, cx - 230, 214, 460, 1.0, col, segs=24, h=7,
                  gap=2)
    visible_echo = (len(state.echo_ids) if p1 in (
        FINAL_P1_CLEAR_ECHOES, FINAL_P1_CLEARED) else 0)
    parts = ["债务 %d" % int(state.debt_count),
             "场上回声 %d" % visible_echo]
    if p1 in (FINAL_P1_CLEAR_ECHOES, FINAL_P1_CLEARED) and state.cursor_id:
        parts.append("游标 1")
    T.txt(screen, "   ·   ".join(parts), (cx, 238), 13, T.UI_WHITE,
          anchor="midtop")
    if p1 == FINAL_P1_CLEAR_ECHOES:
        tip = "清掉游标和回声后进入 SWEEP"
    elif p1 == FINAL_P1_CLEARED:
        tip = "清场完成 · 即将进入 SWEEP"
    else:
        tip = "投影不可选中 / 不可伤害 · 四标记休眠"
    T.txt(screen, tip, (cx, 264), 12, _DIM, anchor="midtop")


def draw_boss_bar(screen, b, boss, bx, bw):
    """在通用 Boss 血条下方画最终 Boss 专属状态；不改战斗数值。"""
    state = _state(b)
    if state is None:
        return
    phase = state.phase
    limit = 4 if phase == FINAL_PHASE_COMPACT else 3
    linked = min(limit, int(getattr(state, "linked_mark_count", 0) or 0))
    T.seg_bar(screen, bx, 205, 220, linked / float(max(1, limit)),
              _LINK_COLOR, segs=limit, h=10, gap=3)
    x = bx + 236
    T.txt(screen, "连接 %d/%d" % (linked, limit), (x, 200), 12,
          _LINK_COLOR if linked else T.UI_AMBER_M)
    x += 126
    mult = float(getattr(state, "boss_shield_mult", 1.0) or 1.0)
    shield_on = mult < 0.999
    T.txt(screen, "护盾 ×%.2f" % mult if shield_on else "护盾 —",
          (x, 200), 12, (119, 224, 255) if shield_on else T.UI_AMBER_L)
    x += 150
    lock_vals = [float(st.final_lockout) for st in state.marks.values()
                 if st.alive and float(st.final_lockout or 0.0) > 0.0]
    if lock_vals:
        T.txt(screen, "CUT冷却 %.1fs" % max(lock_vals), (x, 200), 12,
              _AMBER)
        x += 165
    if float(getattr(boss, "stun", 0.0) or 0.0) > 0.0:
        T.txt(screen, "STUN %.1fs" % float(boss.stun), (x, 200), 12,
              _AMBER)
        x += 140
    if phase == FINAL_PHASE_COMPACT:
        top = state.marks.get("top")
        locked = bool(top is not None and top.alive
                      and not top.final_destroyed)
        if locked:
            lock_w = int(bw * 0.30)
            layer = pygame.Surface((lock_w, 9), pygame.SRCALPHA)
            layer.fill((18, 9, 26, 115))
            for lx in range(-9, lock_w, 9):
                pygame.draw.line(layer, (246, 190, 255, 150),
                                 (lx, 8), (lx + 9, 0), 2)
            screen.blit(layer, (bx, 189))
            _heart(screen, bx + lock_w // 2, 193, 5, (255, 211, 130))
            T.txt(screen, "30% 寄存", (x, 200), 12, (255, 213, 141))
        else:
            T.txt(screen, "30% 锁已解除", (x, 200), 12, T.UI_GREEN)
            x += 150
        if top is not None and not top.alive:
            T.txt(screen, "ALL MARKS RECLAIMED · 虚弱", (x + 150, 200),
                  12, _PINK)


def _heart(screen, cx, cy, r, color):
    pts = [(cx, cy + r), (cx - r, cy - r * 0.20),
           (cx - r * 0.92, cy - r * 0.78), (cx - r * 0.45, cy - r),
           (cx, cy - r * 0.55), (cx + r * 0.45, cy - r),
           (cx + r * 0.92, cy - r * 0.78), (cx + r, cy - r * 0.20)]
    pygame.draw.polygon(screen, color, pts)


def _draw_transition(screen, b, state):
    """阶段横幅：Mark→Sweep、Sweep→Compact；只依赖状态切换，不推进计时。"""
    memo = _memo(b)
    phase = state.phase
    now = _clock(b)
    if memo.get("phase") != phase:
        memo["prev_phase"] = memo.get("phase")
        memo["phase"] = phase
        memo["phase_at"] = now
    # Mark 阶段有自己的 P1 状态面板；不要再叠一个开场大横幅。
    if phase == FINAL_PHASE_MARK:
        return
    age = max(0.0, now - float(memo.get("phase_at", now)))
    if age > 1.75:
        return
    meta = PHASE_META[phase]
    if phase == FINAL_PHASE_MARK:
        title = "MARK · 投影阶段"
        sub = "PROJECTION → SUMMON → CLEAR"
    elif phase == FINAL_PHASE_SWEEP:
        title = "SWEEP · 实体显形"
        sub = "MARK CLEARED · 梁文峰进入战场"
    else:
        title = "COMPACT · 30% 寄存"
        sub = "SWEEP CRASHED · 四标记可回收"
    if age > 1.25:
        alpha = int(255 * max(0.0, (1.75 - age) / 0.5))
    else:
        alpha = 255
    col = meta[3]
    T.txt(screen, title, (W // 2, 282), 24, col, anchor="center",
          mono=False, alpha=alpha, bloom=0.32)
    T.txt(screen, sub, (W // 2, 318), 12, T.UI_WHITE, anchor="center",
          mono=True, alpha=alpha)
    if age < 0.25:
        pass


def draw_hud(screen, b):
    """每个战斗帧在 draw_top 之后调用：阶段标题、P1 HUD、过渡横幅。"""
    state = _state(b)
    if state is None:
        return
    phase = state.phase
    meta = PHASE_META.get(phase)
    if meta is None:
        return
    col = meta[3]
    T.txt(screen, "PHASE %s / %s · %s" % (meta[0], meta[1], meta[2]),
          (45, 116), 15, col, mono=True)
    T.txt(screen, PHASE_HINT.get(phase, ""), (45, 144), 12,
          T.UI_AMBER_M)
    if phase == FINAL_PHASE_MARK:
        _draw_p1_status(screen, b, state)
    _draw_transition(screen, b, state)

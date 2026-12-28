# -*- coding: utf-8 -*-
"""#335 战斗任务目标正式 HUD、核心标记与超时/达成反馈。

本模块只读 ``battle.objective_state`` 和 ``battle.is_core_node(node)``，
不读判定规则、不改 Battle、不新增事件/资源条/键位。
- ANNIHILATE 不显示额外目标 HUD，保持原战斗界面。
- TIMED_CLEAR / TIMED_BREAK_CORE：顶部还剩时间、最后 10 秒警示（用
  ``elapsed_s`` 做相位，所以暂停/结算/顿帧时不会自己跳动）。
- BREAK_CORE / TIMED_BREAK_CORE：每个核心节点带核心框、核心血条、护盾/
  GATE 锁态/分裂代数标识；SPLITTER 子代继续由 ``is_core_node`` 标记。
- 目标达成、限时失败与结算页给明确的文字反馈。
"""
import math

import pygame

from memory_run.const import (
    WHITE, dim, mix, clamp, with_alpha, glow, panel, bracket,
)
from memory_run.ui import theme as T

MODE_NAME = {
    "ANNIHILATE": "标准歼灭",
    "TIMED_CLEAR": "限时清场",
    "BREAK_CORE": "核心破坏",
    "TIMED_BREAK_CORE": "限时核心破坏",
}

# 固定在地形/计时器左侧的顶栏缺口；右侧 20px 才到 RUN 计时器。
HUD_RECT = pygame.Rect(620, 4, 486, 118)
TIME_WARNING_S = 10.0
CORE_COLOR = (255, 216, 124)
CORE_WHITE = (255, 242, 207)
CORE_SHIELD = (118, 224, 255)
CORE_LOCK = (255, 170, 108)
CORE_RED = (255, 112, 88)


def state_of(battle):
    """返回需要正式 HUD 的 objective_state；ANNIHILATE 返回 None。"""
    try:
        state = getattr(battle, "objective_state", None)
    except Exception:
        return None
    if not isinstance(state, dict):
        return None
    mode = str(state.get("mode") or "ANNIHILATE").upper()
    if mode == "ANNIHILATE":
        return None
    if not state.get("timed") and not state.get("has_core"):
        return None
    return state


def fmt_remaining(seconds):
    """给玩家看的 MM:SS；向上取整，临门一脚时不会提前跳成 00:00。"""
    if seconds is None:
        return "--:--"
    try:
        val = max(0.0, float(seconds))
    except (TypeError, ValueError):
        val = 0.0
    total = int(math.ceil(val - 1e-6))
    return "%02d:%02d" % (total // 60, total % 60)


def is_critical(state):
    """仅 active 限时目标、剩余 <=10s 时进入警示态。"""
    if not state or not state.get("timed") or state.get("status") != "active":
        return False
    remain = state.get("time_remaining_s")
    try:
        return remain is not None and float(remain) <= TIME_WARNING_S
    except (TypeError, ValueError):
        return False


def _pending_wave_text(pending):
    offsets = sorted({int(w.get("wave_offset") or 1) for w in pending})
    if not offsets:
        return ""
    wave = "+%s" % "/".join(str(x) for x in offsets)
    return "待刷 WAVE %s ×%d" % (wave, len(pending))


def core_breakdown(state):
    """返回 (左侧大数字, 副说明)。计数完全取 objective_state，不自行判定。"""
    live = len(state.get("core_remaining") or [])
    pending = list(state.get("core_pending_waves") or [])
    total = int(state.get("core_remaining_count", live + len(pending)) or 0)
    status = str(state.get("status") or "")
    if status == "won":
        sub = "全部核心击破"
    elif pending:
        sub = "在场 %d · %s" % (live, _pending_wave_text(pending))
    else:
        sub = "在场 %d" % live
    return total, sub


def hud_texts(state):
    """纯文本摘要：绘制/测试共用，避免两处各写一套文案。"""
    mode = str(state.get("mode") or "ANNIHILATE").upper()
    timed = bool(state.get("timed"))
    has_core = bool(state.get("has_core"))
    out = {
        "title": "OBJECTIVE // %s" % MODE_NAME.get(mode, mode),
        "mode": mode,
        "timed": timed,
        "has_core": has_core,
        "critical": is_critical(state),
    }
    if timed:
        remaining = state.get("time_remaining_s")
        limit = state.get("time_limit_s") or 0.0
        out["timer"] = fmt_remaining(remaining)
        try:
            out["time_detail"] = "剩余 %.1fs / %.0fs" % (
                max(0.0, float(remaining or 0.0)), float(limit))
        except (TypeError, ValueError):
            out["time_detail"] = "剩余 --"
    if has_core:
        total, sub = core_breakdown(state)
        out["core_count"] = total
        out["core_main"] = "核心剩余 %d" % total
        out["core_detail"] = sub
        out["core_small"] = "核心剩余 %d · %s" % (total, sub)
    if timed and not has_core:
        out["hint"] = "在倒计时内清空全部敌对目标"
    elif has_core and not timed:
        out["hint"] = "击破全部核心即可胜利"
    elif timed and has_core:
        out["hint"] = "限时内击破全部核心"
    status = str(state.get("status") or "")
    if status == "pending":
        out["badge"] = "READY"
    elif status == "won":
        out["badge"] = "CLEAR"
    elif status == "failed":
        out["badge"] = "TIMEOUT" if state.get("fail_reason") == "timeout" else "FAILED"
    elif out["critical"]:
        out["badge"] = "LOW TIME"
    else:
        out["badge"] = "LIVE"
    return out


def _accent(state):
    if state.get("status") == "failed":
        return CORE_RED
    if state.get("status") == "won":
        return T.UI_GREEN
    if state.get("mode") == "TIMED_CLEAR":
        return T.UI_CYAN
    return CORE_COLOR


def _badge_color(state):
    if state.get("status") == "failed" or is_critical(state):
        return CORE_RED
    if state.get("status") == "won":
        return T.UI_GREEN
    return _accent(state)


def _time_color(state, pulse):
    if state.get("status") == "won":
        return T.UI_GREEN
    if is_critical(state) or state.get("status") == "failed":
        if is_critical(state):
            return mix(CORE_RED, T.UI_WHITE, 0.18 + 0.24 * pulse)
        return CORE_RED
    return T.UI_WHITE


def _pulse(state):
    # 用 elapsed_s 而不是 wall clock/renderer.t：暂停、结算、顿帧时冻结。
    try:
        elapsed = float(state.get("elapsed_s") or 0.0)
    except (TypeError, ValueError):
        elapsed = 0.0
    return 0.5 + 0.5 * math.sin(elapsed * 8.5)


def draw_hud(screen, battle):
    """正式目标 HUD。ANNIHILATE 不画任何像素。"""
    state = state_of(battle)
    if state is None:
        return
    info = hud_texts(state)
    rect = HUD_RECT
    accent = _accent(state)
    critical = bool(info.get("critical"))
    pulse = _pulse(state)
    border = CORE_RED if critical or state.get("status") == "failed" else dim(accent, 0.42)
    # 轻量半透明玻璃目标栏（去重框化，仅保留左缘强光条与柔暗渐层）
    bg = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    pygame.draw.rect(bg, (8, 15, 24, 176), bg.get_rect(), border_radius=12)
    pygame.draw.rect(bg, border + (120,), bg.get_rect(), 1, border_radius=12)
    screen.blit(bg, rect.topleft)
    # 左缘强调条；警示态更亮并随 elapsed_s 呼吸。
    edge = (CORE_RED if critical else accent)
    edge_alpha = int((200 + 55 * pulse) if critical else 210)
    pygame.draw.rect(screen, with_alpha(edge, edge_alpha),
                     (rect.x + 1, rect.y + 10, 4, rect.h - 20), border_radius=2)

    T.txt(screen, info["title"], (rect.x + 18, rect.y + 7), 11, accent,
          bold=True, mono=True, bloom=0.25)
    T.txt_px(screen, info["badge"], (rect.right - 18, rect.y + 8), 9,
             _badge_color(state), mono=True, anchor="topright")

    x = rect.x
    y = rect.y
    rx = x + 184
    if info["timed"]:
        tcol = _time_color(state, pulse)
        T.txt(screen, info["timer"], (x + 18, y + 31), 26, tcol,
              mono=True, bloom=0.30 + (0.35 * pulse if critical else 0.0))
        if info["has_core"]:
            T.txt(screen, info["core_main"], (rx, y + 31), 10,
                  CORE_COLOR, mono=True)
        else:
            T.txt(screen, info["time_detail"], (rect.right - 18, y + 31), 10,
                  tcol, mono=True, anchor="topright")
        remain = float(state.get("time_remaining_s") or 0.0)
        limit = max(1e-9, float(state.get("time_limit_s") or 1.0))
        frac = clamp(remain / limit, 0.0, 1.0)
        T.seg_bar(screen, rx, y + 63, rect.right - 18 - rx, frac,
                  CORE_RED if critical else (T.UI_GREEN if state.get("status") == "won" else accent),
                  segs=12, h=10)
        if info["has_core"]:
            T.txt(screen, info["core_detail"], (rx, y + 80), 9,
                  CORE_COLOR, mono=True)
        else:
            T.txt(screen, info["hint"], (rx, y + 80), 9,
                  dim(accent, 0.85))
    elif info["has_core"]:
        # 无时限的核心破坏：大数字 + 右侧明细。
        T.txt(screen, "%02d" % int(info["core_count"]), (x + 18, y + 31),
              26, CORE_COLOR, mono=True, bloom=0.30)
        T.txt(screen, "核心剩余", (x + 94, y + 36), 12, WHITE, bold=True)
        T.txt(screen, info["core_detail"], (rect.right - 18, y + 36), 10,
              CORE_COLOR, mono=True, anchor="topright")
        T.txt(screen, info["hint"], (x + 94, y + 80), 9,
              dim(CORE_COLOR, 0.78))


# ---------------------------------------------------------------- 战场核心标记
def _core_tag(info, compact=False):
    gen = int(info.get("split_gen") or 0)
    if compact and gen > 0:
        return "核心·%d代" % gen
    parts = ["核心目标"]
    if gen > 0:
        parts.append("第%d代" % gen)
    kind = str(info.get("kind") or "")
    locks = int(info.get("gate_locks") or 0)
    if kind == "GATE":
        parts.append("锁 %d" % locks if locks > 0 else "已解锁")
    shield = float(info.get("shield_hp") or 0.0)
    if shield > 0.5:
        parts.append("护盾 %d" % int(round(shield)))
    if info.get("targetable") is False:
        parts.append("不可选中")
    return " · ".join(parts)


def _live_core_entries(state):
    out = {}
    for ent in state.get("core_remaining") or []:
        if isinstance(ent, dict):
            out[ent.get("uid")] = ent
    return out


def core_marker_models(battle, state=None):
    """供绘制/测试：实际核心节点与来自 objective_state 的只读数值。

    核心判定只调用 battle.is_core_node；缺失状态条目时回退节点只读字段。
    """
    state = state if state is not None else state_of(battle)
    if not state or not state.get("has_core"):
        return []
    by_uid = _live_core_entries(state)
    rows = []
    for n in battle.graph.nodes:
        if not battle.is_core_node(n):
            continue
        info = by_uid.get(getattr(n, "uid", None))
        if info is None:
            info = {
                "kind": getattr(n, "kind", ""), "name": getattr(n, "name", ""),
                "hp": float(getattr(n, "hp", 0.0) or 0.0),
                "max_hp": float(getattr(n, "max_hp", 1.0) or 1.0),
                "shield_hp": float(n.data.get("shield_hp", 0.0) or 0.0),
                "split_gen": int(n.data.get("split_gen", 0) or 0),
                "gate_locks": 0,
                "targetable": bool(getattr(n, "targetable", True)),
            }
        rows.append((n, info))
    return rows


def _marker_widths(rows):
    """同一排挨得近的分裂核心用统一窄面板，避免 4 只 2 代子体的标签互相覆盖。"""
    if not rows:
        return []
    count = len(rows)
    widths = [300] * count
    seen = [False] * count
    for start in range(count):
        if seen[start]:
            continue
        stack = [start]
        seen[start] = True
        cluster = []
        while stack:
            i = stack.pop()
            cluster.append(i)
            ni = rows[i][0]
            ri = float(getattr(ni, "r", 20.0))
            for j in range(count):
                if seen[j] or i == j:
                    continue
                nj = rows[j][0]
                rj = float(getattr(nj, "r", 20.0))
                if abs(ni.x - nj.x) > 624:
                    continue
                # _draw_core_marker 的标签/血条面板垂直范围（只用只读几何）。
                top_i, bot_i = ni.y - ri - 56, ni.y - ri - 5
                top_j, bot_j = nj.y - rj - 56, nj.y - rj - 5
                if min(bot_i, bot_j) <= max(top_i, top_j):
                    continue
                seen[j] = True
                stack.append(j)
        if len(cluster) > 1:
            gaps = []
            for a in range(len(cluster)):
                for b in range(a + 1, len(cluster)):
                    gaps.append(abs(rows[cluster[a]][0].x - rows[cluster[b]][0].x))
            limit = max(88, int(min(gaps) - 16))
            for i in cluster:
                widths[i] = min(300, limit)
    return widths


def _draw_core_marker(surf, state, n, info, ox, oy, width=300):
    x, y = n.x + ox, n.y + oy
    r = max(8.0, float(getattr(n, "r", 20.0)))
    pulse = _pulse(state)
    # 四角框比已标记的圆环语言更“目标锁定”，不遮住角色主体。
    half = r + 13
    glow(surf, x, y, r * 2.9, CORE_COLOR, 0.10 + 0.05 * pulse)
    T.corners(surf, (x - half, y - half, half * 2, half * 2),
              CORE_COLOR, l=max(10, int(r * 0.28)), w=2,
              alpha=int(195 + 55 * pulse))
    # 顶/底的小方位刻度，帮助在大群敌人里辨认核心框。
    for ang in (0.0, math.pi):
        cx = x + math.cos(ang) * half
        cy = y + math.sin(ang) * half
        pygame.draw.polygon(surf, CORE_COLOR, [
            (cx + math.cos(ang) * 7, cy + math.sin(ang) * 7),
            (cx + math.cos(ang + 1.0) * 5, cy + math.sin(ang + 1.0) * 5),
            (cx + math.cos(ang - 1.0) * 5, cy + math.sin(ang - 1.0) * 5),
        ])

    hp = max(0.0, float(info.get("hp", 0.0) or 0.0))
    mx = max(1.0, float(info.get("max_hp", getattr(n, "max_hp", 1.0)) or 1.0))
    shield = max(0.0, float(info.get("shield_hp", 0.0) or 0.0))
    frac = clamp(hp / mx, 0.0, 1.0)
    w = int(width)
    compact = w < 220
    bar = pygame.Rect(int(x - w / 2), int(y - r - 23), w, 13)
    # 一行标签 + HP：标签在左、数值在右，血条放下一行，避免文字压血条。
    tag = _core_tag(info, compact=compact)
    label_y = bar.y - 30
    panel(surf, pygame.Rect(bar.x - 6, label_y - 3, w + 12,
                            30 + bar.h + 8),
          (11, 15, 21), dim(CORE_COLOR, 0.28), 4, alpha=228)
    T.txt(surf, tag, (bar.x + 2, label_y), 10, CORE_WHITE, mono=False,
          bold=True)
    hp_text = "%d / %d" % (int(round(hp)), int(round(mx)))
    if not compact:
        T.txt(surf, hp_text, (bar.right, label_y), 10, WHITE, mono=True,
              anchor="topright")
    # 血条：暗底 -> 核心血量 -> 额外护盾的青色尾段（不改数值）。
    pygame.draw.rect(surf, (23, 20, 17), bar, border_radius=3)
    fill_w = max(0, int(round(bar.w * frac)))
    if fill_w > 0:
        col = mix(CORE_RED, CORE_COLOR, clamp(frac * 1.5, 0.0, 1.0))
        pygame.draw.rect(surf, col, (bar.x, bar.y, fill_w, bar.h),
                         border_radius=3)
    if shield > 0.1 and frac < 1.0:
        end = int(round(bar.w * clamp((hp + shield) / mx, 0.0, 1.0)))
        if end > fill_w:
            pygame.draw.rect(surf, with_alpha(CORE_SHIELD, 200),
                             (bar.x + fill_w, bar.y, end - fill_w, bar.h),
                             border_radius=2)
            pygame.draw.rect(surf, CORE_SHIELD,
                             (bar.x + fill_w, bar.y, end - fill_w, bar.h), 1,
                             border_radius=2)
            if end - fill_w >= 36:
                T.txt(surf, "护盾", (bar.x + fill_w + 4, bar.y - 1), 9,
                      CORE_SHIELD, mono=False)
    pygame.draw.rect(surf, dim(CORE_COLOR, 0.80), bar, 1, border_radius=3)
    if shield > 0.1:
        # 满血时主血条没有余量画护盾尾段；这条独立青线让护盾始终可见。
        meter_w = max(8, int(round(bar.w * min(1.0, shield / mx))))
        pygame.draw.rect(surf, CORE_SHIELD,
                         (bar.x, bar.y + bar.h + 2, meter_w, 3),
                         border_radius=2)
    # 盾牌 / GATE 锁态的小图标落在标签行右侧的空隙里。
    if shield > 0.5:
        # 图标与 HP 文本不争空间：放在面板外侧的右上角。
        sx, sy = bar.right + 25, label_y - 3
        pygame.draw.polygon(surf, CORE_SHIELD, [
            (sx, sy + 8), (sx - 7, sy + 4), (sx - 7, sy - 5),
            (sx, sy - 7), (sx + 7, sy - 5), (sx + 7, sy + 4)])
        pygame.draw.line(surf, (8, 20, 27), (sx, sy - 4), (sx, sy + 5), 2)
    if str(info.get("kind") or "") == "GATE":
        lock = int(info.get("gate_locks") or 0)
        lx, ly = bar.right + 20, label_y + 2
        if lock > 0:
            pygame.draw.rect(surf, CORE_LOCK, (lx, ly, 10, 9), 1)
            pygame.draw.arc(surf, CORE_LOCK, (lx + 1, ly - 6, 8, 8),
                            math.pi, math.tau, 1)
        else:
            pygame.draw.line(surf, T.UI_GREEN, (lx - 1, ly + 3),
                             (lx + 3, ly + 7), 2)
            pygame.draw.line(surf, T.UI_GREEN, (lx + 3, ly + 7),
                             (lx + 10, ly - 4), 2)


def draw_world(surf, battle, ox, oy, t_now=0.0):
    """在节点之上画所有核心目标标记；没有核心模式时不做任何事。"""
    state = state_of(battle)
    if state is None or not state.get("has_core"):
        return
    rows = core_marker_models(battle, state)
    widths = _marker_widths(rows)
    for (n, info), width in zip(rows, widths):
        _draw_core_marker(surf, state, n, info, ox, oy, width=width)


# ---------------------------------------------------------------- 结果文案
def outcome_model(state):
    """返回战斗结束瞬间的目标反馈。只处理非 ANNIHILATE 的目标态。"""
    if not state or str(state.get("mode") or "ANNIHILATE") == "ANNIHILATE":
        return None
    status = str(state.get("status") or "")
    mode = str(state.get("mode") or "")
    if status == "won":
        if mode == "TIMED_CLEAR":
            detail = "限时清场 · 目标达成，倒计时内清空全部敌人"
        elif mode == "TIMED_BREAK_CORE":
            detail = "限时核心击破 · 目标达成，全部核心已破坏"
        else:
            detail = "核心击破 · 目标达成，全部核心已破坏"
        return {"kind": "won", "title": "目标达成", "detail": detail,
                "color": T.UI_GREEN, "short": "目标达成"}
    if status == "failed" and state.get("fail_reason") == "timeout":
        extra = ""
        if state.get("has_core"):
            total, _sub = core_breakdown(state)
            extra = " · 核心剩余 %d" % total
        return {"kind": "timeout", "title": "TIME OUT",
                "detail": "倒计时归零 — 未能在限时内完成目标" + extra,
                "color": CORE_RED, "short": "时间耗尽"}
    return None

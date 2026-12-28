# -*- coding: utf-8 -*-
"""第一层 Git 地图界面（#131）。

布局：左侧图例、中间可拖动/缩放的路线图、右侧节点预览。
地图只读 MapState；进入 / merge / revert 都交回 App 的回调。
"""
import math
from functools import lru_cache

import pygame

from memory_run.const import (
    W, H, WHITE, DIM, DIM2, CYAN, AMBER, GREEN, GOLD, PURPLE,
    blit_text, dim, get_font, text_w,
)
from memory_run.platform import audio
from memory_run.run.mapstate import (
    MERGE_LIMIT, REVERT_LIMIT, REWIND_LIMIT, JUMP_LIMIT,
)
from memory_run.content.level_catalog import (
    BOSS_FALLBACK_LEVEL as _BOSS_FALLBACK_LEVEL,
    BOSS_LEVEL_CODES as _BOSS_LEVEL_CODES,
)


# ------------------------------------------------------------------ 主题
PANEL_BG = (10, 12, 16)
PANEL_LINE = (42, 50, 62)
PILL_BG = (16, 18, 22)
TEXT_DIM = (150, 160, 172)
TEXT_MID = (198, 206, 216)

TYPE_META = {
    "start": ("起点", (140, 200, 255), "每层从 HEAD 开始"),
    "battle": ("战斗", (232, 120, 92), "普通战斗房间"),
    "boss": ("区 BOSS", (226, 96, 200), "区段闸门，带增益池"),
    "guardian": ("层守卫", GOLD, "层末守卫，通关进入下一层"),
    "event": ("事件", (110, 168, 232), "事件选择与代价"),
    "shop": ("商店", (236, 190, 92), "用碎片买卡/插件"),
    "reward": ("奖励", (118, 198, 130), "三选一奖励"),
    "punishment": ("惩罚房", (176, 122, 232), "惩罚房"),
}
LEGEND_KINDS = ("start", "battle", "boss", "guardian", "event", "shop",
                "reward")

# 节点在 Git 历史里的前缀。名称优先读 content 的 name，没有则用 commit id。
TYPE_PREFIX = {
    "start": "init",
    "battle": "feat",
    "event": "docs",
    "shop": "chore",
    "reward": "fix",
    "punishment": "revert",
    "boss": "merge",
    "guardian": "release",
}

STATE_LABEL = {
    "head": "HEAD",
    "cleared": "已通关",
    "reachable": "可达",
    "visible": "视野内",
    "hidden": "未探索",
}

# 路线图布局。世界坐标 x 以中间 lane 为 0，y 从起点向上递减。
NODE_R = 26
LANE_GAP = 330
RANK_GAP = 150
MIN_ZOOM = 0.70
MAX_ZOOM = 2.10
CAMERA_AHEAD = 120.0
CAMERA_MARGIN_X = 170.0
CAMERA_MARGIN_Y = 180.0

LEGEND_RECT = (120, 180, 430, 1090)
MAP_RECT = (580, 180, 1250, 1090)
PREVIEW_RECT = (1860, 180, 580, 1090)


def _clamp(value, lo, hi):
    return lo if value < lo else (hi if value > hi else value)


def _round_rect(screen, rect, color, radius=18, width=0):
    pygame.draw.rect(screen, color, rect, width, border_radius=radius)


def commit_prefix(kind):
    return TYPE_PREFIX.get(kind, "commit")


def commit_display_name(commit):
    """Git 风格名称：feat（b1）/ merge（d4）…。"""
    kind = commit.get("type", "battle")
    prefix = commit_prefix(kind)
    raw = str(commit.get("name") or commit.get("id") or "?").strip()
    if raw.startswith(prefix + "（") or raw.startswith(prefix + "("):
        return raw
    return "%s（%s）" % (prefix, raw)


# 与 App 共用 content.level_catalog 的 Boss 路由：地图 boss 节点没有 level 字段，
# 靠同一映射取关卡名/简介，避免 UI 预览与实际入口漂移。


def _clean_preview_text(value):
    """去掉剧情文本里的 Markdown 记号，压成单行/短摘要。"""
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    text = str(value or "").replace("`", "").replace("**", "")
    return " ".join(text.split()).strip()


@lru_cache(maxsize=1)
def _preview_tables():
    """一次性读入事件、奖励、惩罚、关卡表，供 hover / 右侧预览显示真实名称与概况。"""
    events, rewards, levels = {}, {}, {}
    try:
        from memory_run.content import content_pools
        events = {str(e.get("id")): e for e in content_pools.load_events(layer="all")}
        rewards = {str(r.get("id")): r for r in content_pools.load_rewards(layer="all")}
    except Exception:
        pass
    try:
        from memory_run.content.level_schema import load_levels
        levels = {str(lv.get("code")): lv for lv in load_levels()}
    except Exception:
        pass
    return events, rewards, levels


def _node_level_code(commit):
    kind = commit.get("type", "battle")
    code = commit.get("level")
    if code:
        return str(code)
    if kind in ("boss", "guardian"):
        return _BOSS_LEVEL_CODES.get(str(commit.get("boss") or ""),
                                    _BOSS_FALLBACK_LEVEL)
    return ""


def node_preview_info(commit, revealed=True):
    """返回地图节点在 hover/右侧预览里显示的真实名称、概况和补充字段。

    ``revealed=False`` 时，对未进入的 event / reward / punishment 节点统一隐藏具体标题，
    只展示按色相区分的「林海事件」信号倾向（防止提前剧透或无脑绕开异变节点）。
    """
    if not isinstance(commit, dict):
        return {"title": "未知节点", "summary": "", "facts": []}
    kind = commit.get("type", "battle")
    _label, _col, type_desc = TYPE_META.get(kind, ("未知", DIM, ""))
    fallback = commit_display_name(commit)
    if commit.get("status") == "placeholder":
        if kind == "shop":
            return {"title": "黑市（占位）",
                    "summary": "占位商店：内容暂未开放，当前不售卖商品。",
                    "facts": []}
        return {"title": fallback, "summary": "占位房间：内容暂未开放。",
                "facts": []}
    if not revealed and kind in ("event", "reward", "punishment"):
        if kind == "reward":
            return {
                "title": "澄光事件",
                "summary": "泛着翡翠微光的林海事件信号：高概率为正向补给与成长强化，进入后揭晓具体内容。",
                "facts": [("信号色相", "翠绿 · 澄光"), ("收益倾向", "偏向正向补给")],
            }
        if kind == "punishment":
            return {
                "title": "异变事件",
                "summary": "剧烈脉动的绯紫异常信号：高概率需承受系统代价，但小概率（25%–30%）触发异变逆转，免疫代价并爆发强力增强！",
                "facts": [("信号色相", "绯紫 · 高危异变"), ("博弈机制", "约 25-30% 逆转暴击")],
            }
        return {
            "title": "林海事件",
            "summary": "林海中的天青事件信号：可能偶遇原住民、交易官或未知奇遇，进入后揭晓。",
            "facts": [("信号色相", "天青 · 常规事件"), ("收益倾向", "随机奇遇与抉择")],
        }
    events, rewards, levels = _preview_tables()
    if kind == "event":
        event = events.get(str(commit.get("event") or ""))
        if event:
            title = _clean_preview_text(event.get("title")) or fallback
            body = event.get("body") or []
            if isinstance(body, (list, tuple)):
                summary = _clean_preview_text(body[0] if body else "")
            else:
                summary = _clean_preview_text(body)
            facts = []
            options = event.get("options") or []
            if options:
                facts.append(("选项", "%d 个可选方向" % len(options)))
                costs = [bool(o.get("cost")) for o in options]
                if all(costs):
                    facts.append(("代价", "全部选项都需要付出"))
                elif any(not c for c in costs):
                    facts.append(("代价", "含无代价选项"))
            return {"title": title, "summary": summary or type_desc, "facts": facts}
    elif kind == "reward":
        # 奖励落位是 "模板id@段位"（数值奖励按段解析）；统一走 content_pools 解析。
        from memory_run.content import content_pools
        reward = content_pools.get_reward(str(commit.get("reward") or ""))
        if reward:
            title = _clean_preview_text(reward.get("title")) or fallback
            options = reward.get("options") or []
            pick = int(reward.get("pick") or 1)
            labels = [_clean_preview_text(o.get("label")) for o in options
                      if isinstance(o, dict) and o.get("label")]
            summary = type_desc
            if labels:
                summary = "纯收益补给 · %d 选 %d：%s" % (
                    len(labels), pick, " / ".join(labels))
            facts = []
            if reward.get("segment") is not None:
                facts.append(("档位", "第 %s 段" % reward.get("segment")))
            return {"title": title, "summary": summary, "facts": facts}
    elif kind in ("battle", "boss", "guardian"):
        code = _node_level_code(commit)
        level = levels.get(code)
        if level:
            title = _clean_preview_text(level.get("cn") or level.get("title")) or fallback
            summary = _clean_preview_text(
                level.get("intro") or level.get("hint") or type_desc)
            facts = [("关卡", code)]
            if level.get("danger") is not None:
                facts.append(("危险度", str(level.get("danger"))))
            return {"title": title, "summary": summary, "facts": facts}
    elif kind == "punishment":
        from memory_run.content import content_pools
        pun = content_pools.get_punishment(str(commit.get("punishment") or ""))
        if pun:
            title = _clean_preview_text(pun.get("title")) or fallback
            summary = _clean_preview_text(pun.get("body") or type_desc)
            opts = pun.get("options") or []
            facts = [("类型", "系统惩罚"), ("选项", "%d 项代价择一" % len(opts))] if opts else [("类型", "系统惩罚")]
            return {"title": title, "summary": summary or type_desc, "facts": facts}
    elif kind == "start":
        return {"title": "起点", "summary": "从 HEAD 出发，选择一条前进路线。",
                "facts": []}
    elif kind == "shop":
        title = _clean_preview_text(commit.get("name")) or fallback
        facts = []
        segment = commit.get("segment")
        if (isinstance(segment, int) and not isinstance(segment, bool)
                and 1 <= segment <= 3):
            facts.append(("段位", "第 %d 段" % segment))
        return {"title": title, "summary": type_desc, "facts": facts}
    return {"title": fallback, "summary": type_desc, "facts": []}


def _segment_name(rank):
    rank = int(rank)
    if rank == 0:
        return "起点"
    if 1 <= rank <= 3:
        return "第一段"
    if rank == 4:
        return "区 Boss A"
    if 5 <= rank <= 6:
        return "第二段"
    if rank == 7:
        return "区 Boss B"
    if 8 <= rank <= 9:
        return "第三段"
    if rank >= 10:
        return "层守卫"
    return ""


def _bezier(p0, p1, p2, p3, steps=28):
    pts = []
    for i in range(steps + 1):
        t = i / float(steps)
        u = 1.0 - t
        x = (u ** 3) * p0[0] + 3 * (u ** 2) * t * p1[0] \
            + 3 * u * (t ** 2) * p2[0] + (t ** 3) * p3[0]
        y = (u ** 3) * p0[1] + 3 * (u ** 2) * t * p1[1] \
            + 3 * u * (t ** 2) * p2[1] + (t ** 3) * p3[1]
        pts.append((x, y))
    return pts


def _dashed_polyline(screen, color, pts, dash=12.0, gap=9.0, width=2):
    """沿折线/曲线画虚线，保持屏幕上的 dash/gap 长度稳定。"""
    if len(pts) < 2:
        return
    remaining = dash
    drawing = True
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        seg_len = math.hypot(bx - ax, by - ay)
        if seg_len <= 1e-6:
            continue
        ux, uy = (bx - ax) / seg_len, (by - ay) / seg_len
        pos = 0.0
        while pos < seg_len - 1e-6:
            step = min(remaining, seg_len - pos)
            if drawing:
                p0 = (ax + ux * pos, ay + uy * pos)
                p1 = (ax + ux * (pos + step), ay + uy * (pos + step))
                pygame.draw.line(screen, color, p0, p1, width)
            pos += step
            remaining -= step
            if remaining <= 1e-6:
                drawing = not drawing
                remaining = dash if drawing else gap


class MapScene:
    """Git 路线图渲染与交互。"""
    HIDE_UNVISITED_EVENTS = False

    def __init__(self, map_state, enter_fn=None, leave_fn=None,
                 merge_fn=None, revert_fn=None, rewind_fn=None, jump_fn=None):
        self.map = map_state
        self.enter_fn = enter_fn
        self.leave_fn = leave_fn
        self.merge_fn = merge_fn
        self.revert_fn = revert_fn
        self.rewind_fn = rewind_fn
        self.jump_fn = jump_fn
        self.hover = None
        self.hover_action = None
        self.selected = map_state.head if map_state else None
        self.legend_detail = False
        self.notice = ""
        self.notice_t = 0.0
        self.t = 0.0
        self.zoom = 1.0
        self.cam = [0.0, 0.0]
        self.dragging = False
        self._drag_last = None
        self._action_rects = {}
        self._last_head = map_state.head if map_state else None
        if map_state and self.selected:
            self._focus_on(self.selected, ahead=CAMERA_AHEAD)

    # ------------------------------------------------------------ 布局
    def _legend_rect(self):
        return pygame.Rect(*LEGEND_RECT)

    def _map_rect(self):
        return pygame.Rect(*MAP_RECT)

    def _view_rect(self):
        r = self._map_rect()
        return pygame.Rect(r.x + 16, r.y + 84, r.w - 32, r.h - 100)

    def _preview_rect(self):
        return pygame.Rect(*PREVIEW_RECT)

    def _legend_button_rect(self):
        r = self._legend_rect()
        return pygame.Rect(r.x + 35, r.bottom + 30, r.w - 70, 72)

    def _lane_x(self, lane):
        idx = self.map._lane_index(lane)
        if idx < 0 or not self.map.lanes:
            return 0.0
        mid = (len(self.map.lanes) - 1) / 2.0
        return (idx - mid) * LANE_GAP

    def _node_world(self, cid):
        commit = self.map.commits[cid]
        return self._lane_x(commit.get("lane")), -int(commit["rank"]) * RANK_GAP

    def _to_screen(self, wx, wy):
        view = self._view_rect()
        return (view.centerx + (wx - self.cam[0]) * self.zoom,
                view.centery + (wy - self.cam[1]) * self.zoom)

    def _to_world(self, sx, sy):
        view = self._view_rect()
        return (self.cam[0] + (sx - view.centerx) / self.zoom,
                self.cam[1] + (sy - view.centery) / self.zoom)

    def _node_screen(self, cid):
        wx, wy = self._node_world(cid)
        return self._to_screen(wx, wy)

    def _world_bounds(self):
        xs, ys = [], []
        for cid in self.map.commits:
            x, y = self._node_world(cid)
            xs.append(x)
            ys.append(y)
        if not xs:
            return -300.0, 300.0, -300.0, 300.0
        return (min(xs) - CAMERA_MARGIN_X, max(xs) + CAMERA_MARGIN_X,
                min(ys) - CAMERA_MARGIN_Y, max(ys) + CAMERA_MARGIN_Y)

    def _clamp_camera(self):
        min_x, max_x, min_y, max_y = self._world_bounds()
        self.cam[0] = _clamp(self.cam[0], min_x, max_x)
        self.cam[1] = _clamp(self.cam[1], min_y, max_y)

    def _focus_on(self, cid, ahead=0.0):
        if cid not in self.map.commits:
            return
        wx, wy = self._node_world(cid)
        xs = [self._lane_x(lane) for lane in self.map.lanes] or [0.0]
        center_x = (min(xs) + max(xs)) / 2.0
        span = (max(xs) - min(xs) + 240.0) * self.zoom
        view = self._view_rect()
        self.cam[0] = center_x if span <= view.w else wx
        self.cam[1] = wy - ahead
        self._clamp_camera()

    def _sync_head(self):
        if self.map.head == self._last_head:
            return
        self._last_head = self.map.head
        self.selected = self.map.head
        self.hover = None
        self.hover_action = None
        self._focus_on(self.selected, ahead=CAMERA_AHEAD)

    def _node_radius(self, cid):
        base = NODE_R * self.zoom
        if cid == self.hover or cid == self.selected:
            base *= 1.11
        return max(12.0, base)

    def _ensure_visible(self, cid, margin=84):
        view = self._view_rect().inflate(-margin * 2, -margin * 2)
        x, y = self._node_screen(cid)
        if view.collidepoint(x, y):
            return
        self._focus_on(cid, ahead=0.0)

    # ------------------------------------------------------------ 状态
    def _state_of(self, cid):
        m = self.map
        if cid == m.head:
            return "head"
        if cid in m.cleared:
            return "cleared"
        if cid in m.reachable():
            return "reachable"
        if cid in m.visible():
            return "visible"
        return "hidden"

    def _is_verified(self, cid):
        return any(link.get("kind") == "merge" and link.get("to") == cid
                   for link in self.map._links())

    def _segment_progress(self):
        rank = self.map.rank_of(self.map.head)
        if rank <= 3:
            return 1
        if rank <= 6:
            return 2
        if rank <= 9:
            return 3
        return 3

    # ------------------------------------------------------------ 交互
    def handle(self, ev):
        self._sync_head()
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                if self.legend_detail:
                    self.legend_detail = False
                    return None
                if self.leave_fn:
                    self.leave_fn()
                return "leave"
            if ev.key == pygame.K_TAB:
                self.legend_detail = not self.legend_detail
                audio.play("ui")
                return None
            if ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._try_enter(self.selected)
                return None
            if ev.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT,
                          pygame.K_RIGHT, pygame.K_a, pygame.K_d,
                          pygame.K_w, pygame.K_s):
                self._move_selection(ev.key)
                return None
        if ev.type == pygame.MOUSEWHEEL:
            if self.legend_detail:
                return None
            pos = getattr(ev, "pos", None) or getattr(self, "_mouse_pos", self._view_rect().center)
            if self._view_rect().collidepoint(pos):
                self._zoom_at(pos, ev.y)
            return None
        if ev.type == pygame.MOUSEMOTION:
            self._mouse_pos = ev.pos
            if self.dragging:
                self._drag_to(ev.pos)
                return None
            if self.legend_detail:
                self.hover = None
                self.hover_action = None
                return None
            self.hover_action = self._action_at(ev.pos)
            if self.hover_action is None:
                self.hover = self._node_at(ev.pos)
            else:
                self.hover = None
            return None
        if ev.type == pygame.MOUSEBUTTONDOWN:
            if ev.button in (4, 5):
                if not self.legend_detail and self._view_rect().collidepoint(ev.pos):
                    self._zoom_at(ev.pos, 1 if ev.button == 4 else -1)
                return None
            if ev.button == 1:
                if self._legend_button_rect().collidepoint(ev.pos):
                    self.legend_detail = not self.legend_detail
                    audio.play("ui")
                    return None
                if self.legend_detail:
                    self.legend_detail = False
                    audio.play("ui")
                    return None
                action = self._action_at(ev.pos)
                if action is not None:
                    self._do_action(action)
                    return None
                cid = self._node_at(ev.pos)
                if cid is not None:
                    self.selected = cid
                    self.hover = cid
                    self.hover_action = None
                    audio.play("select")
                    return None
                if self._view_rect().collidepoint(ev.pos):
                    self.dragging = True
                    self._drag_last = ev.pos
                    self.hover = None
                    self.hover_action = None
                return None
        if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            if self.dragging:
                self._drag_to(ev.pos)
                self.dragging = False
                self._drag_last = None
            return None
        return None

    def _drag_to(self, pos):
        if not self.dragging or self._drag_last is None:
            return
        dx = pos[0] - self._drag_last[0]
        dy = pos[1] - self._drag_last[1]
        if dx or dy:
            self.cam[0] -= dx / self.zoom
            self.cam[1] -= dy / self.zoom
            self._clamp_camera()
        self._drag_last = pos

    def _zoom_at(self, pos, direction):
        old_zoom = self.zoom
        factor = 1.13 ** int(direction)
        new_zoom = _clamp(old_zoom * factor, MIN_ZOOM, MAX_ZOOM)
        if abs(new_zoom - old_zoom) < 1e-6:
            return
        wx, wy = self._to_world(*pos)
        view = self._view_rect()
        self.zoom = new_zoom
        self.cam[0] = wx - (pos[0] - view.centerx) / self.zoom
        self.cam[1] = wy - (pos[1] - view.centery) / self.zoom
        self._clamp_camera()
        self.hover = None
        self.hover_action = None

    def _try_enter(self, cid):
        if cid is None:
            return
        if cid in self.map.reachable():
            audio.play("select")
            if self.enter_fn:
                self.enter_fn(cid)
            return
        audio.play("deny")
        self.notice = "不可到达：先沿路径前进"
        self.notice_t = 1.4

    def _try_merge(self, cid):
        ok, reason = self.map.can_merge(cid)
        if not ok:
            audio.play("deny")
            self.notice = reason or "当前不能 MERGE"
            self.notice_t = 1.6
            return
        done = False
        if self.merge_fn is not None:
            done = bool(self.merge_fn(cid))
        elif self.jump_fn is not None:
            done = bool(self.jump_fn(cid))
        if done:
            audio.play("select")
            self.notice = "MERGE 分支合并完成：已连通并附加随机效应"
            self.notice_t = 2.0
            self.hover_action = None
        else:
            audio.play("deny")
            self.notice = self.map.last_error or "MERGE 失败"
            self.notice_t = 1.6

    def _try_revert(self, cid):
        ok, reason = self.map.can_revert(cid)
        if not ok:
            audio.play("deny")
            self.notice = reason or "当前不能 REVERT"
            self.notice_t = 1.6
            return
        done = False
        if self.revert_fn is not None:
            done = bool(self.revert_fn(cid))
        elif self.rewind_fn is not None:
            done = bool(self.rewind_fn())
        if done:
            audio.play("select")
            self.notice = "REVERT 已撤销上一步提交并还原快照"
            self.notice_t = 1.8
            self._sync_head()
        else:
            audio.play("deny")
            self.notice = self.map.last_error or "REVERT 失败"
            self.notice_t = 1.6

    def _try_rewind(self):
        self._try_revert(None)

    def _try_jump(self, cid):
        self._try_merge(cid)

    def _do_action(self, action):
        if action == "enter":
            self._try_enter(self.selected)
        elif action == "merge":
            self._try_merge(self.selected)
        elif action == "revert":
            self._try_revert(self.selected)
        elif action == "rewind":
            self._try_rewind()
        elif action == "jump":
            self._try_jump(self.selected)

    def _move_selection(self, key):
        visible = [cid for cid in self.map.visible()]
        if not visible:
            return
        cur = self._node_world(self.selected) if self.selected else (0.0, 0.0)
        best, best_score = None, None
        for cid in visible:
            if cid == self.selected:
                continue
            x, y = self._node_world(cid)
            dx, dy = x - cur[0], y - cur[1]
            if key in (pygame.K_RIGHT, pygame.K_d):
                if dx <= 8:
                    continue
                score = dx + abs(dy) * 0.6
            elif key in (pygame.K_LEFT, pygame.K_a):
                if dx >= -8:
                    continue
                score = -dx + abs(dy) * 0.6
            elif key in (pygame.K_UP, pygame.K_w):
                if dy >= -8:
                    continue
                score = -dy + abs(dx) * 0.6
            else:
                if dy <= 8:
                    continue
                score = dy + abs(dx) * 0.6
            if best_score is None or score < best_score:
                best, best_score = cid, score
        if best is not None:
            self.selected = best
            self._ensure_visible(best)
            audio.play("ui")

    def _node_at(self, pos):
        if not self._view_rect().collidepoint(pos):
            return None
        for cid in self.map.commits:
            x, y = self._node_screen(cid)
            radius = NODE_R * self.zoom + 11
            if (pos[0] - x) ** 2 + (pos[1] - y) ** 2 <= radius * radius:
                return cid
        return None

    def _action_at(self, pos):
        for key, rect in self._action_rects.items():
            if rect.collidepoint(pos):
                return key
        return None

    # ------------------------------------------------------------ 绘制
    def draw(self, screen, t, dt=0.0):
        self._sync_head()
        self.t = t
        if self.notice_t > 0:
            self.notice_t = max(0.0, self.notice_t - dt)
        self._bg(screen)
        self._top(screen)
        self._legend(screen)
        self._map_panel(screen)
        self._preview(screen)
        self._legend_button(screen)
        if self.legend_detail:
            self._legend_overlay(screen)
        if self.notice_t > 0 and self.notice:
            blit_text(screen, self.notice, (W // 2, H - 92), 16, AMBER,
                      anchor="midbottom")

    def _bg(self, screen):
        screen.fill((7, 9, 13))
        for i in range(0, W, 96):
            pygame.draw.line(screen, (11, 14, 19), (i, 0), (i, H), 1)
        for j in range(0, H, 96):
            pygame.draw.line(screen, (11, 14, 19), (0, j), (W, j), 1)

    def _top(self, screen):
        prog = self._segment_progress()
        left = pygame.Rect(120, 36, 620, 104)
        _round_rect(screen, left, PILL_BG, 26)
        pygame.draw.rect(screen, PANEL_LINE, left, 1, border_radius=26)
        blit_text(screen, "层进度", (left.x + 34, left.centery - 14), 22,
                  TEXT_MID, bold=True, anchor="midleft")
        blit_text(screen, "%d/3" % prog, (left.right - 34, left.centery), 30,
                  WHITE, bold=True, anchor="midright")
        for i in range(3):
            bx = left.x + 200 + i * 120
            col = CYAN if i < prog else (36, 44, 54)
            pygame.draw.rect(screen, col, (bx, left.centery - 6, 96, 12),
                             border_radius=6)
        right = pygame.Rect(W - 660, 36, 540, 104)
        _round_rect(screen, right, PILL_BG, 26)
        pygame.draw.rect(screen, PANEL_LINE, right, 1, border_radius=26)
        pygame.draw.circle(screen, GOLD, (right.x + 52, right.centery), 22)
        pygame.draw.circle(screen, (90, 64, 20), (right.x + 52, right.centery),
                           22, 3)
        blit_text(screen, str(self.map.gop), (right.x + 96, right.centery), 30,
                  WHITE, bold=True, anchor="midleft")
        blit_text(screen, self.map.data.get("title", ""),
                  (right.right - 34, right.centery - 15), 16, TEXT_DIM,
                  anchor="midright")
        stock = "MERGE %d/%d  ·  REVERT %d/%d" % (
            getattr(self.map, "merge_left", 0), MERGE_LIMIT,
            getattr(self.map, "revert_left", 0), REVERT_LIMIT)
        blit_text(screen, stock, (right.right - 34, right.centery + 17), 14,
                  TEXT_MID, anchor="midright")

    # ------------------------------------------------------------ 图例
    def _legend(self, screen):
        rect = self._legend_rect()
        _round_rect(screen, rect, PANEL_BG, 24)
        pygame.draw.rect(screen, PANEL_LINE, rect, 1, border_radius=24)
        blit_text(screen, "· LEGEND ·", (rect.centerx, rect.y + 26), 15,
                  TEXT_DIM, anchor="midtop", mono=True)
        y = rect.y + 70
        for kind in LEGEND_KINDS:
            label, col, _desc = TYPE_META[kind]
            icon = pygame.Rect(rect.x + 28, y, 36, 36)
            self._icon(screen, kind, icon, col, 1.0)
            blit_text(screen, label, (rect.x + 78, icon.centery + 1), 18,
                      TEXT_MID, anchor="midleft")
            y += 56
        y += 6
        pygame.draw.line(screen, PANEL_LINE, (rect.x + 28, y),
                         (rect.right - 28, y), 1)
        y += 22
        blit_text(screen, "状态", (rect.x + 30, y), 14, TEXT_DIM, mono=True)
        y += 30
        for state, col in (("head", CYAN), ("cleared", GREEN),
                           ("reachable", AMBER), ("visible", TEXT_MID),
                           ("hidden", DIM2)):
            pygame.draw.circle(screen, col, (rect.x + 42, y + 8), 8,
                               2 if state == "head" else 0)
            blit_text(screen, STATE_LABEL[state], (rect.x + 64, y), 15,
                      TEXT_MID if state != "hidden" else DIM2)
            y += 28
        y += 4
        pygame.draw.line(screen, PANEL_LINE, (rect.x + 28, y),
                         (rect.right - 28, y), 1)
        y += 22
        blit_text(screen, "操作", (rect.x + 30, y), 14, TEXT_DIM, mono=True)
        y += 28
        for text in ("点击节点查看右侧预览",
                     "右侧按钮：进入 / 回溯 / 跳跃",
                     "Merge / Revert 仍可改变 Git 历史",
                     "拖动平移 · 滚轮缩放",
                     "方向键 / WASD 选择",
                     "Enter 确认进入 · Tab 图例",
                     "Esc 返回标题"):
            blit_text(screen, text, (rect.x + 30, y), 13, DIM2)
            y += 26

    def _legend_button(self, screen):
        rect = self._legend_button_rect()
        _round_rect(screen, rect, (14, 16, 20), 20)
        pygame.draw.rect(screen, PANEL_LINE, rect, 1, border_radius=20)
        blit_text(screen, "图例详情", rect.center, 20, TEXT_MID,
                  anchor="center")

    # ------------------------------------------------------------ 地图
    def _map_panel(self, screen):
        rect = self._map_rect()
        _round_rect(screen, rect, PANEL_BG, 24)
        pygame.draw.rect(screen, PANEL_LINE, rect, 1, border_radius=24)
        head = pygame.Rect(rect.x + 16, rect.y + 16, rect.w - 32, 56)
        _round_rect(screen, head, (13, 15, 19), 16)
        blit_text(screen, "· MAP ·", (head.x + 24, head.centery), 16,
                  TEXT_DIM, anchor="midleft", mono=True)
        blit_text(screen, "拖动平移 · 滚轮缩放 · %d%%"
                  % int(round(self.zoom * 100)),
                  (head.right - 24, head.centery), 13, TEXT_DIM,
                  anchor="midright")
        view = self._view_rect()
        screen.set_clip(view)
        try:
            self._draw_edges(screen)
            for cid in self.map.commits:
                self._node(screen, cid)
            for cid in self.map.commits:
                self._node_label(screen, cid)
            if self.hover is not None:
                self._tooltip(screen, self.hover)
        finally:
            screen.set_clip(None)

    def _edge_curve(self, a, b, kind):
        ax, ay = self._node_world(a)
        bx, by = self._node_world(b)
        dx, dy = bx - ax, by - ay
        if kind == "rung":
            # 横向换 lane：画一道轻微上拱的弧。
            dist = max(1.0, abs(dx))
            bulge = -max(26.0, dist * 0.18)
            c1 = (ax + dx * 0.30, ay + bulge)
            c2 = (ax + dx * 0.70, ay + bulge)
        elif abs(dy) < abs(dx) * 0.65:
            # 同 rank 的连接（例如横向 merge）：同样轻微上拱。
            dist = max(1.0, abs(dx))
            bulge = -max(24.0, dist * 0.14)
            c1 = (ax + dx * 0.30, ay + bulge)
            c2 = (ax + dx * 0.70, ay + bulge)
        else:
            # 纵向分支：控制点沿纵向拉伸，在转弯处成为 S 曲线。
            c1 = (ax, ay + dy * 0.45)
            c2 = (bx, by - dy * 0.45)
        pts = _bezier((ax, ay), c1, c2, (bx, by), 28)
        return [self._to_screen(x, y) for x, y in pts]

    def _draw_edges(self, screen):
        for link in self.map._links():
            a, b = link.get("from"), link.get("to")
            if a not in self.map.commits or b not in self.map.commits:
                continue
            kind = link.get("kind")
            pts = self._edge_curve(a, b, kind)
            if kind == "rung":
                _dashed_polyline(screen, (70, 82, 96), pts, 8, 7,
                                 self._line_width(2))
            elif kind == "merge":
                pygame.draw.lines(screen, GOLD, False,
                                  [(int(x), int(y)) for x, y in pts],
                                  self._line_width(3))
            else:
                done = (a in self.map.cleared) and (b in self.map.cleared)
                col = (58, 74, 88) if done else (38, 46, 56)
                _dashed_polyline(screen, col, pts, 10, 8,
                                 self._line_width(2))

    def _line_width(self, base):
        return max(1, int(round(base * min(1.3, max(0.75, self.zoom)))))

    def _node(self, screen, cid):
        commit = self.map.commits[cid]
        kind = commit.get("type", "battle")
        _label, col, _desc = TYPE_META.get(kind, ("未知", DIM, ""))
        x, y = self._node_screen(cid)
        state = self._state_of(cid)
        hover = cid == self.hover
        selected = cid == self.selected
        r = self._node_radius(cid)

        if state == "hidden":
            col = dim(col, 0.30)
        elif state == "visible":
            col = dim(col, 0.68)

        if state in ("reachable", "head", "cleared"):
            phase = 0.55 + 0.25 * math.sin(
                self.t * 4 + (sum(ord(ch) for ch in cid) % 7))
            glow_size = int(max(12, r * 5.2))
            glow_s = pygame.Surface((glow_size, glow_size), pygame.SRCALPHA)
            pygame.draw.circle(glow_s, (*col, int(40 * phase)),
                               (glow_size // 2, glow_size // 2),
                               int(r * 2.2))
            screen.blit(glow_s, (x - glow_size / 2, y - glow_size / 2))

        pygame.draw.circle(screen, (13, 15, 19), (x, y), int(r + 6))
        ring_col = col if state in ("head", "reachable") else dim(col, 0.6)
        pygame.draw.circle(screen, ring_col, (x, y), int(r + 6),
                           3 if state == "head" else 1)
        icon_box = pygame.Rect(int(x - r), int(y - r), int(r * 2), int(r * 2))
        self._icon(screen, kind, icon_box, col,
                   0.72 if state == "hidden" else 1.0)

        if state == "reachable":
            pygame.draw.circle(screen, AMBER, (x, y), int(r + 11), 2)
        if selected:
            pygame.draw.circle(screen, WHITE, (x, y), int(r + 15), 2)
        if state == "cleared":
            br = max(7, int(r * 0.36))
            bx, by = x + r * 0.78, y + r * 0.78
            pygame.draw.circle(screen, GREEN, (int(bx), int(by)), br)
            pygame.draw.line(screen, (8, 20, 10),
                             (bx - br * 0.48, by), (bx - br * 0.16, by + br * 0.34),
                             max(2, int(round(3 * self.zoom))))
            pygame.draw.line(screen, (8, 20, 10),
                             (bx - br * 0.16, by + br * 0.34),
                             (bx + br * 0.40, by - br * 0.34),
                             max(2, int(round(3 * self.zoom))))
        if self._is_verified(cid):
            br = max(7, int(r * 0.34))
            bx, by = x - r * 0.78, y - r * 0.78
            pygame.draw.circle(screen, (22, 70, 44), (int(bx), int(by)), br)
            pygame.draw.circle(screen, GREEN, (int(bx), int(by)), br, 2)
            pygame.draw.line(screen, GREEN,
                             (bx - br * 0.42, by), (bx - br * 0.10, by + br * 0.32),
                             max(2, int(round(2 * self.zoom))))
            pygame.draw.line(screen, GREEN,
                             (bx - br * 0.10, by + br * 0.32),
                             (bx + br * 0.36, by - br * 0.32),
                             max(2, int(round(2 * self.zoom))))
        if state == "head":
            blit_text(screen, "HEAD", (x, y - r - 18), 13, CYAN,
                      anchor="midbottom", mono=True)

    def _node_label(self, screen, cid):
        commit = self.map.commits[cid]
        kind = commit.get("type", "battle")
        _label, col, _desc = TYPE_META.get(kind, ("未知", DIM, ""))
        x, y = self._node_screen(cid)
        state = self._state_of(cid)
        r = self._node_radius(cid)
        hover = cid == self.hover or cid == self.selected
        if state == "hidden":
            color = dim(col, 0.48)
        elif state == "visible":
            color = dim(col, 0.68)
        else:
            color = dim(col, 0.92)
        if hover:
            color = WHITE
        size = max(10, min(19, int(round(13 * self.zoom))))
        text = commit_display_name(commit)
        bold = hover
        name_w = text_w(text, size, bold=bold)
        verified = self._is_verified(cid)
        suffix = " verified" if verified else ""
        suffix_w = text_w(suffix, size, bold=bold) if suffix else 0
        x0 = x - (name_w + suffix_w) / 2.0
        y0 = y + r + 7
        blit_text(screen, text, (x0, y0), size, color, bold=bold, shadow=1)
        if suffix:
            blit_text(screen, suffix, (x0 + name_w, y0), size, GREEN,
                      bold=bold, shadow=1)

    # ------------------------------------------------------------ 悬停条
    def _tooltip_metrics(self, cid, x, y, r):
        commit = self.map.commits[cid]
        kind = commit.get("type", "battle")
        label, col, _desc = TYPE_META.get(kind, ("未知", DIM, ""))
        state = self._state_of(cid)
        revealed = (not getattr(self, "HIDE_UNVISITED_EVENTS", False)) or (cid in self.map.cleared)
        info = node_preview_info(commit, revealed=revealed)
        title = info["title"]
        summary = info.get("summary") or ""
        summary_lines = self._wrap_text(summary, 13, 380, max_lines=2) if summary else []
        suffix = "%s · %s" % (label, STATE_LABEL[state])
        if self._is_verified(cid):
            suffix += " · verified"
        title_w = text_w(title, 14, bold=True)
        suffix_w = text_w(suffix, 12)
        summary_w = max([text_w(line, 13) for line in summary_lines] or [0])
        width = int(max(240.0, title_w + suffix_w + 50, summary_w + 38))
        summary_h = (len(summary_lines) * 19 + 10) if summary_lines else 0
        height = 42 + summary_h
        view = self._view_rect()
        bx = _clamp(x - width / 2.0, view.x + 8, view.right - width - 8)
        by = y - r - 22 - height
        if by < view.y + 8:
            by = y + r + 14
        by = _clamp(by, view.y + 8, view.bottom - height - 8)
        return (pygame.Rect(int(bx), int(by), width, height), title, suffix,
                col, summary_lines)

    def _tooltip(self, screen, cid):
        x, y = self._node_screen(cid)
        r = self._node_radius(cid)
        rect, title, suffix, col, summary_lines = self._tooltip_metrics(
            cid, x, y, r)
        _round_rect(screen, rect, (12, 14, 18), 21)
        pygame.draw.rect(screen, dim(col, 0.95), rect, 2, border_radius=21)
        top_y = rect.y + 21
        blit_text(screen, title, (rect.x + 18, top_y), 14, WHITE,
                  bold=True, anchor="midleft")
        blit_text(screen, suffix, (rect.right - 16, top_y), 12,
                  dim(col, 0.95), anchor="midright")
        for i, line in enumerate(summary_lines):
            blit_text(screen, line, (rect.x + 18, rect.y + 48 + i * 19), 13,
                      TEXT_MID, anchor="midleft")

    # ------------------------------------------------------------ 预览
    def _preview_actions(self, cid):
        if cid is None:
            return []
        actions = []
        if self.enter_fn and cid in self.map.reachable():
            actions.append(("enter", "确认进入", CYAN))
        if (self.merge_fn or self.jump_fn) and self.map.can_merge(cid)[0]:
            actions.append(("merge", "MERGE 合并到此 · 剩 %d 次（随机效应/35%%冲突）"
                            % self.map.merge_left, GOLD))
        if ((self.revert_fn or self.rewind_fn)
                and self.map.can_revert(cid)[0]):
            prev = self.map.revert_target()
            label = ("REVERT 撤销上一步 · 剩 %d 次" % self.map.revert_left
                     if cid == self.map.head
                     else "REVERT 退回此处 · 剩 %d 次" % self.map.revert_left)
            if prev:
                actions.append(("revert", label, PURPLE))
        return actions

    def _wrap_text(self, text, size, max_width, bold=False, max_lines=2):
        font = get_font(size, bold=bold)
        lines, cur = [], ""
        for ch in str(text):
            if not cur or font.size(cur + ch)[0] <= max_width:
                cur += ch
            else:
                lines.append(cur)
                cur = ch
                if len(lines) >= max_lines:
                    break
        if len(lines) < max_lines and cur:
            lines.append(cur)
        if len(lines) == max_lines:
            # 还有没显示完的字符时，最后一行留省略号。
            full = "".join(lines)
            if len(full) < len(str(text)):
                lines[-1] = lines[-1][:-1] + "…"
        return lines

    def _info_row(self, screen, x, y, label, value, color=TEXT_MID,
                  value_size=17):
        blit_text(screen, label, (x, y), 13, TEXT_DIM)
        blit_text(screen, value, (x + 96, y - 1), value_size, color)

    def _preview(self, screen):
        rect = self._preview_rect()
        _round_rect(screen, rect, PANEL_BG, 24)
        pygame.draw.rect(screen, PANEL_LINE, rect, 1, border_radius=24)
        blit_text(screen, "· NODE PREVIEW ·", (rect.x + 30, rect.y + 26), 15,
                  TEXT_DIM, mono=True)
        self._action_rects = {}
        cid = self.selected
        if cid is None or cid not in self.map.commits:
            blit_text(screen, "点击地图节点查看预览", (rect.centerx, rect.centery),
                      17, TEXT_DIM, anchor="center")
            return
        commit = self.map.commits[cid]
        kind = commit.get("type", "battle")
        label, col, desc = TYPE_META.get(kind, ("未知", DIM, ""))
        info = node_preview_info(commit)
        state = self._state_of(cid)
        x0 = rect.x + 32
        y = rect.y + 66
        icon_box = pygame.Rect(x0, y, 58, 58)
        self._icon(screen, kind, icon_box, col, 0.72 if state == "hidden" else 1.0)
        title = info["title"]
        title_size = 25
        title_lines = self._wrap_text(title, title_size, rect.w - 168,
                                     bold=True, max_lines=2)
        tx = x0 + 78
        for line in title_lines:
            blit_text(screen, line, (tx, y - 2), title_size, WHITE, bold=True)
            y += 30
        y = max(y, icon_box.bottom + 10)
        # 类型与状态
        blit_text(screen, label, (tx, y), 16, col)
        state_col = {"head": CYAN, "cleared": GREEN, "reachable": AMBER,
                     "visible": TEXT_MID, "hidden": DIM2}.get(state, TEXT_MID)
        blit_text(screen, "· " + STATE_LABEL[state],
                  (tx + text_w(label, 16) + 10, y), 15, state_col)
        if self._is_verified(cid):
            vx = tx + text_w(label, 16) + 18 + text_w(
                "· " + STATE_LABEL[state], 15) + 6
            blit_text(screen, "· verified", (vx, y), 15, GREEN)
        y += 42
        pygame.draw.line(screen, PANEL_LINE, (rect.x + 30, y),
                         (rect.right - 30, y), 1)
        y += 22
        if commit.get("status") == "placeholder":
            blit_text(screen, "占位房间 · 内容暂未开放",
                      (rect.x + 32, y), 15, AMBER)
            y += 32
        self._info_row(screen, rect.x + 32, y, "ID", str(cid))
        y += 36
        self._info_row(screen, rect.x + 32, y, "位置",
                       "%s · rank %d · %s"
                       % (commit.get("lane", "?"), int(commit.get("rank", 0)),
                          _segment_name(commit.get("rank", 0))),
                       value_size=16)
        y += 36
        text = "" if commit.get("status") == "placeholder" else (
            info.get("summary") or desc)
        lines = self._wrap_text(text, 16, rect.w - 72, max_lines=4)
        for line in lines:
            blit_text(screen, line, (rect.x + 32, y), 16, TEXT_MID)
            y += 28
        y += 8
        fields = list(info.get("facts") or [])
        for name, value in fields:
            self._info_row(screen, rect.x + 32, y, name, value,
                           value_size=16)
            y += 34
        children = []
        for link in self.map._links():
            if link.get("from") != cid:
                continue
            target = link.get("to")
            if target in self.map.commits:
                children.append(node_preview_info(
                    self.map.commits[target])["title"])
        if children:
            next_text = " / ".join(children)
            next_lines = self._wrap_text(next_text, 15, rect.w - 128,
                                         max_lines=2)
            blit_text(screen, "下一步", (rect.x + 32, y), 13, TEXT_DIM)
            for line in next_lines:
                blit_text(screen, line, (rect.x + 128, y), 15, TEXT_MID)
                y += 26

        actions = self._preview_actions(cid)
        if actions:
            n = len(actions)
            cell_h = 54
            gap = 12
            total_h = n * cell_h + (n - 1) * gap
            y = rect.bottom - 88 - total_h
            for i, (key, text, btn_col) in enumerate(actions):
                r = pygame.Rect(rect.x + 40, y + i * (cell_h + gap),
                                rect.w - 80, cell_h)
                self._action_rects[key] = r
                hover = self.hover_action == key
                fill = (22, 28, 34) if not hover else dim(btn_col, 0.28)
                _round_rect(screen, r, fill, 15)
                pygame.draw.rect(screen, btn_col, r, 2 if hover else 1,
                                 border_radius=15)
                blit_text(screen, text, r.center, 18,
                          WHITE if hover else btn_col, anchor="center")
        else:
            if cid == self.map.head:
                hint = "当前 HEAD"
            elif state == "cleared":
                hint = "已通关节点"
            elif state == "visible":
                hint = "视野内，但当前不可直接进入"
            elif state == "hidden":
                hint = "未探索区域"
            else:
                hint = "当前不可进入"
            blit_text(screen, hint, (rect.centerx, rect.bottom - 70), 15,
                      TEXT_DIM, anchor="center")
        blit_text(screen, "点击按钮确认 · MERGE 跨支线合并（随机效应/35%冲突） · REVERT 单步撤销",
                  (rect.centerx, rect.bottom - 28), 12, DIM2, anchor="center")

    # ------------------------------------------------------------ 图标
    def _icon(self, screen, kind, box, col, alpha_scale=1.0):
        """简洁几何图标；不依赖 D 的正式素材。"""
        c = dim(col, alpha_scale) if alpha_scale < 1.0 else col
        cx, cy = box.center
        s = box.w * 0.28
        lw = max(2, int(round(box.w * 0.050)))
        if kind in ("battle", "boss"):
            pygame.draw.line(screen, c, (cx - s, cy - s), (cx + s, cy + s), lw)
            pygame.draw.line(screen, c, (cx + s, cy - s), (cx - s, cy + s), lw)
            if kind == "boss":
                pygame.draw.circle(screen, c, (cx, cy), s * 1.5, max(2, lw - 1))
        elif kind == "guardian":
            pts = [(cx, cy - s * 1.4), (cx + s * 1.2, cy - s * 0.4),
                   (cx + s * 0.8, cy + s * 1.2), (cx - s * 0.8, cy + s * 1.2),
                   (cx - s * 1.2, cy - s * 0.4)]
            pygame.draw.polygon(screen, c, pts, lw)
            pygame.draw.circle(screen, c, (cx, cy), max(3, int(s * 0.22)))
        elif kind == "event":
            pygame.draw.rect(screen, c, (cx - s * 0.5, cy - s * 1.2,
                                         s, s * 1.8), lw, border_radius=4)
            pygame.draw.circle(screen, c, (cx, cy + s * 1.3), 3)
        elif kind == "shop":
            pygame.draw.rect(screen, c, (cx - s * 1.2, cy - s * 0.4,
                                         s * 2.4, s * 1.4), lw, border_radius=3)
            pygame.draw.arc(screen, c, (cx - s * 0.8, cy - s * 1.3,
                                        s * 1.6, s * 1.6), 0, math.pi, lw)
        elif kind == "reward":
            pygame.draw.line(screen, c, (cx - s, cy), (cx + s, cy), lw)
            pygame.draw.line(screen, c, (cx, cy - s), (cx, cy + s), lw)
            pygame.draw.circle(screen, c, (cx, cy), s * 1.5, max(2, lw - 1))
        elif kind == "punishment":
            pts = [(cx, cy - s * 1.3), (cx + s * 1.3, cy + s),
                   (cx - s * 1.3, cy + s)]
            pygame.draw.polygon(screen, c, pts, lw)
            pygame.draw.line(screen, c, (cx, cy - s * 0.2), (cx, cy + s * 0.5),
                             lw)
        else:  # start
            pygame.draw.circle(screen, c, (cx, cy), s * 1.1, lw)
            pygame.draw.circle(screen, c, (cx, cy), max(3, int(s * 0.35)))

    def _legend_overlay(self, screen):
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((4, 6, 9, 210))
        screen.blit(ov, (0, 0))
        rect = pygame.Rect(480, 220, 1600, 960)
        _round_rect(screen, rect, PANEL_BG, 26)
        pygame.draw.rect(screen, PANEL_LINE, rect, 2, border_radius=26)
        blit_text(screen, "图例详情", (rect.x + 50, rect.y + 40), 34, WHITE,
                  bold=True)
        blit_text(screen, "· 节点类型 · 状态 · 操作 ·", (rect.right - 50,
                                                        rect.y + 52), 16,
                  TEXT_DIM, anchor="topright", mono=True)
        y = rect.y + 120
        for kind in LEGEND_KINDS:
            label, col, desc = TYPE_META[kind]
            icon = pygame.Rect(rect.x + 50, y, 38, 38)
            self._icon(screen, kind, icon, col)
            blit_text(screen, label, (rect.x + 108, y + 4), 20, TEXT_MID)
            blit_text(screen, desc, (rect.x + 300, y + 8), 17, TEXT_DIM)
            y += 56
        y += 10
        pygame.draw.line(screen, PANEL_LINE, (rect.x + 50, y),
                         (rect.right - 50, y), 1)
        y += 30
        tips = [
            ("状态", "HEAD 当前提交 / 已通关 / 可达 / 视野内 / 未探索"),
            ("预览", "点击节点在右侧查看；确认进入，Merge/Revert 也在右侧"),
            ("移动", "拖动平移地图，滚轮缩放"),
            ("键盘", "方向键或 WASD 选择，Enter 确认，Tab 开关图例，Esc 返回"),
        ]
        for key, text in tips:
            blit_text(screen, key, (rect.x + 50, y), 18, AMBER, mono=True)
            blit_text(screen, text, (rect.x + 160, y), 18, TEXT_MID)
            y += 42
        blit_text(screen, "点击空白处 / Tab 关闭", (rect.centerx, rect.bottom - 40),
                  16, DIM2, anchor="midbottom")

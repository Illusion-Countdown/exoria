# -*- coding: utf-8 -*-
"""主界面改版：斜向盘山栈道路线、可收放左右说明、地图左下角整备入口。"""
import math

import pygame
from . import branch_art as route_art

from memory_run.const import (
    W, H, WHITE, DIM, DIM2, CYAN, AMBER, GREEN, GOLD, PURPLE,
    blit_text, dim, mix, text_w, glow, get_font, panel,
)
from memory_run.platform import audio
from memory_run.run.mapstate import REWIND_LIMIT, JUMP_LIMIT
from memory_run.ui.map_scene import (
    MapScene as _LegacyMapScene, TYPE_META, STATE_LABEL, node_preview_info,
)
from memory_run.ui import redesign as R
from memory_run.ui import window_fx as WFX
from memory_run.ui.map_layouts import normalized_layout, variant_for_map


_CENTERS = {
    "runtime": [0.82, 0.70, 0.585, 0.47, 0.355, 0.255, 0.235, 0.315,
                0.425, 0.535, 0.645, 0.72, 0.73, 0.635, 0.50, 0.345],
    "application": [0.82, 0.79, 0.74, 0.70, 0.64, 0.61, 0.54, 0.50,
                    0.46, 0.40, 0.36, 0.31, 0.29, 0.25, 0.22, 0.18],
}


def _interp(values, t):
    t = max(0.0, min(1.0, float(t)))
    f = t * (len(values) - 1)
    i = min(len(values) - 2, int(f))
    k = f - i
    return values[i] * (1 - k) + values[i + 1] * k


class MapSceneRedesign(_LegacyMapScene):
    # 世界画布比可视区域大，拖动才有意义的探索空间；不再把整张图缩死在当前
    # 玩家视野里。初始把 HEAD 放在左侧黄金区，往左拖即可一路看到终点。
    WORLD_SCALE = 3.90
    VERTICAL_SCALE = 0.50
    INITIAL_ZOOM = 0.54
    HIDE_UNVISITED_EVENTS = True

    def __init__(self, map_state, enter_fn=None, leave_fn=None,
                 merge_fn=None, revert_fn=None, rewind_fn=None, jump_fn=None,
                 run=None):
        self.run = run
        self.left_open = False
        self.right_open = False
        self._left_anim = 0.0
        self._right_anim = 0.0
        self._left_panel_rect = pygame.Rect(52, 152, 470, 1130)
        self._right_panel_rect = pygame.Rect(1938, 152, 570, 1130)
        self.pan_x = 0.0
        self.pan_y = 0.0
        self._pan_vx = 0.0
        self._pan_vy = 0.0
        self._target_zoom = self.INITIAL_ZOOM
        self.prep_rect = None
        self._theme = R.theme_for((map_state.data.get("layer") if map_state else "runtime"))
        self.variant = variant_for_map(map_state.data if map_state else {})
        self._norm = {}
        self._travel = None
        self._trail_fade = None
        super().__init__(map_state, enter_fn=enter_fn, leave_fn=leave_fn,
                         merge_fn=merge_fn, revert_fn=revert_fn,
                         rewind_fn=rewind_fn, jump_fn=jump_fn)
        self.pan_x = self.pan_y = 0.0
        self._pan_vx = self._pan_vy = 0.0
        self.zoom = self.INITIAL_ZOOM
        self._target_zoom = self.INITIAL_ZOOM
        self._rebuild_layout()
        if self._norm and self.map is not None:
            self._focus_on(self.map.head)

    # ------------------------------------------------------------ 几何
    def _rebuild_layout(self):
        if not self.map or not self.map.commits:
            self._norm = {}
            return
        # 入口预览与正式地图共用同一套五图布局；seed 决定 map_variant。
        self.variant = variant_for_map(self.map.data)
        self._norm = normalized_layout(self.map.data)

    def _view_rect(self):
        # 地图视口保持恒定完整尺寸，展开左/右面板时以浮层覆盖显示，绝不挤压地图。
        return pygame.Rect(110, 168, W - 220, 1150)

    def _map_view_rect(self):
        return self._view_rect()

    def _node_world(self, cid):
        return self._norm.get(cid, (0.5, 0.5))

    def _node_screen(self, cid):
        r = self._view_rect()
        nx, ny = self._norm.get(cid, (0.5, 0.5))
        span_x = r.w * 0.94 * self.zoom * self.WORLD_SCALE
        span_y = r.h * self.VERTICAL_SCALE * self.zoom * self.WORLD_SCALE
        return (r.centerx + self.pan_x + (nx - 0.5) * span_x,
                r.centery + self.pan_y + (ny - 0.5) * span_y)

    def _node_radius(self, cid):
        kind = self.map.commits[cid].get("type")
        base = max(16., (55 if kind in ("guardian","boss") else 41) * self.zoom)
        if cid == self.hover or cid == self.selected:
            return base * 1.22
        return max(12.0, base)

    def _focus_on(self, cid, ahead=0.0):
        if not hasattr(self, "_norm") or not self._norm or cid not in self._norm:
            return
        r = self._view_rect()
        nx, ny = self._norm[cid]
        dx = (nx - 0.5) * r.w * 0.94 * self.zoom * self.WORLD_SCALE
        dy = (ny - 0.5) * r.h * self.VERTICAL_SCALE * self.zoom * self.WORLD_SCALE
        self.pan_x = (r.left + r.w * 0.14) - (r.centerx + dx)
        target_y = r.top + r.h * max(0.24, min(0.78, ny))
        self.pan_y = target_y - (r.centery + dy)
        self._clamp_pan()

    def _sync_head(self):
        if self.map is None:
            return
        if self.map.head != getattr(self, "_last_head", None):
            self._last_head = self.map.head
            self.selected = self.map.head
            self.hover = None
            self.hover_action = None
            # 不因 HEAD 变化重置 pan：玩家拖到哪里就保持哪里，地图不锁死在
            # “当前角色视野”。需要回看 HEAD 可按 F/Home。

    def _node_at(self, pos):
        if not self._view_rect().collidepoint(pos):
            return None
        if ((self.left_open and self._left_panel_rect.collidepoint(pos)) or
                (self.right_open and self._right_panel_rect.collidepoint(pos))):
            return None
        best, best_d = None, None
        for cid in self.map.commits:
            x, y = self._node_screen(cid)
            d = (pos[0] - x) ** 2 + (pos[1] - y) ** 2
            rad = self._node_radius(cid) + 14
            if d <= rad * rad and (best_d is None or d < best_d):
                best, best_d = cid, d
        return best

    def _clamp_pan(self):
        r = self._view_rect()
        if not self._norm:
            self.pan_x = self.pan_y = 0.0
            return
        span_x = r.w * 0.94 * self.zoom * self.WORLD_SCALE
        span_y = r.h * self.VERTICAL_SCALE * self.zoom * self.WORLD_SCALE
        xs = [(nx - 0.5) * span_x for nx, _ in self._norm.values()]
        ys = [(ny - 0.5) * span_y for _, ny in self._norm.values()]
        margin_x = max(202.0, r.w * 0.08)
        margin_y = max(120.0, r.h * 0.09)

        def clamp_axis(values, center, view_start, view_end, margin, current):
            world_lo = center + min(values)
            world_hi = center + max(values)
            if world_hi - world_lo + 2 * margin <= view_end - view_start:
                return (view_start+view_end-world_lo-world_hi)*.5
            lo = view_end - margin - world_hi
            hi = view_start + margin - world_lo
            return max(lo, min(hi, current))

        self.pan_x = clamp_axis(xs, r.centerx, r.left, r.right, margin_x, self.pan_x)
        self.pan_y = clamp_axis(ys, r.centery, r.top, r.bottom, margin_y, self.pan_y)

    def _drag_to(self, pos):
        if not self.dragging or self._drag_last is None:
            return
        dx = pos[0] - self._drag_last[0]
        dy = pos[1] - self._drag_last[1]
        if dx or dy:
            self.pan_x += dx
            self.pan_y += dy
            # 记录拖尾惯性速度，松手后在星图上丝滑滑行减速
            self._pan_vx = max(-1400.0, min(1400.0, dx * 34.0))
            self._pan_vy = max(-1400.0, min(1400.0, dy * 34.0))
            self._clamp_pan()
        self._drag_last = pos

    def _zoom_at(self, pos, direction):
        old = float(getattr(self, "_target_zoom", self.zoom))
        new = max(0.36, min(1.6, old * (1.12 ** int(direction))))
        if abs(new - old) < 1e-5:
            return
        self._target_zoom = new
        if pygame.display.get_driver() == "dummy":
            self.zoom = new
        self._clamp_pan()
        self.hover = None
        self.hover_action = None

    def _move_selection(self, key):
        visible = list(self.map.visible())
        if not visible:
            return
        cur = self._node_screen(self.selected) if self.selected in self._norm else self._view_rect().center
        best, best_score = None, None
        for cid in visible:
            if cid == self.selected:
                continue
            x, y = self._node_screen(cid)
            dx, dy = x - cur[0], y - cur[1]
            if key in (pygame.K_RIGHT, pygame.K_d) and dx <= 6:
                continue
            if key in (pygame.K_LEFT, pygame.K_a) and dx >= -6:
                continue
            if key in (pygame.K_UP, pygame.K_w) and dy >= -6:
                continue
            if key in (pygame.K_DOWN, pygame.K_s) and dy <= 6:
                continue
            score = abs(dx) + abs(dy)
            if best_score is None or score < best_score:
                best, best_score = cid, score
        if best is not None:
            self.selected = best
            audio.play("ui")

    # ------------------------------------------------------------ 按钮热区
    @staticmethod
    def _left_tab_rect():
        return pygame.Rect(26, 618, 54, 150)

    @staticmethod
    def _right_tab_rect():
        return pygame.Rect(W - 80, 618, 54, 150)

    @staticmethod
    def _left_close_rect():
        return pygame.Rect(458, 174, 44, 44)

    @staticmethod
    def _right_close_rect():
        return pygame.Rect(2444, 174, 44, 44)

    def _calc_prep_rect(self):
        r = self._view_rect()
        bw, bh = 196, 64
        # 左侧浮层展开时，整备按钮平滑避让到左浮层右侧，不被盖住。
        left_edge = int(round(r.x + 20 + (546 - (r.x + 20)) * WFX.ease_out_cubic(self._left_anim)))
        return pygame.Rect(left_edge, H - bh - 25, bw, bh)

    def _action_at(self, pos):
        for key, rect in self._action_rects.items():
            if rect.collidepoint(pos):
                return key
        return None

    def _try_enter(self, cid):
        if cid is None:
            return
        if self._travel is not None:
            # 正在播放移动轨迹时再次确认可直接跳过并进入
            self._finish_travel()
            return
        if cid in self.map.reachable():
            audio.play("select")
            headless = (pygame.display.get_driver() == "dummy"
                        or not self._norm
                        or self.map.head not in self._norm
                        or cid not in self._norm)
            if headless or not self.enter_fn:
                if self.enter_fn:
                    self.enter_fn(cid)
                return
            # 播放玩家沿 Git 枝干前往下一节点的平滑移动轨迹动画
            src = self.map.head
            edge_idx = 0
            for idx, link in enumerate(self.map._links()):
                if link.get("from") == src and link.get("to") == cid:
                    edge_idx = idx
                    break
            self.right_open = False
            self._travel = {
                "from": src,
                "to": cid,
                "idx": edge_idx,
                "t": 0.0,
                "dur": 0.44,
            }
            audio.play("travel")
            return
        audio.play("deny")
        self.notice = "不可到达：先沿路径前进"
        self.notice_t = 1.4

    def _finish_travel(self):
        tr = self._travel
        if tr is None:
            return
        self._travel = None
        self._trail_fade = {
            "from": tr["from"], "to": tr["to"], "idx": tr["idx"],
            "t": 0.0, "dur": 0.55,
        }
        try:
            from memory_run.ui import ui_feel
            tx, ty = self._node_screen(tr["to"])
            # 地图落点只给柔和扩散光环，不震屏、不爆重火花
            ui_feel.FX.click_ripple((tx, ty), self._theme["primary"], 0.85)
        except Exception:
            pass
        if self.enter_fn:
            self.enter_fn(tr["to"])

    # ------------------------------------------------------------ 输入
    def handle(self, ev):
        self._sync_head()
        if self._travel is not None:
            if (ev.type == pygame.KEYDOWN and ev.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE)) or (
                    ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1):
                self._finish_travel()
            return None
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                if self.right_open:
                    self.right_open = False
                    return None
                if self.left_open:
                    self.left_open = False
                    return None
                if self.leave_fn:
                    self.leave_fn()
                return "leave"
            if ev.key == pygame.K_TAB:
                self.left_open = not self.left_open
                self.hover = None
                audio.play("ui")
                return None
            if ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                self._try_enter(self.selected)
                return None
            if ev.key in (pygame.K_f, pygame.K_HOME):
                self._focus_on(self.map.head)
                return None
            if ev.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT,
                          pygame.K_RIGHT, pygame.K_a, pygame.K_d,
                          pygame.K_w, pygame.K_s):
                self._move_selection(ev.key)
                return None
        if ev.type == pygame.MOUSEWHEEL:
            pos = getattr(ev, "pos", None) or getattr(self, "_mouse_pos", self._view_rect().center)
            if self._view_rect().collidepoint(pos):
                self._zoom_at(pos, ev.y)
            return None
        if ev.type == pygame.MOUSEMOTION:
            self._mouse_pos = ev.pos
            if self.dragging:
                self._drag_to(ev.pos)
                return None
            self.hover_action = (self._action_at(ev.pos) if self.right_open else None)
            self.hover = None if self.hover_action else self._node_at(ev.pos)
            return None
        if ev.type == pygame.MOUSEBUTTONDOWN:
            if ev.button in (4, 5):
                if self._view_rect().collidepoint(ev.pos):
                    self._zoom_at(ev.pos, 1 if ev.button == 4 else -1)
                return None
            # 中键可以在任何位置开始拖图，避免节点密集处没有空白可拖。
            if ev.button == 2 and self._view_rect().collidepoint(ev.pos):
                self.dragging = True
                self._drag_last = ev.pos
                self.hover = None
                self.hover_action = None
                return None
            if ev.button != 1:
                return None
            if self.left_open and self._left_close_rect().collidepoint(ev.pos):
                self.left_open = False
                audio.play("ui")
                return None
            if not self.left_open and self._left_tab_rect().collidepoint(ev.pos):
                self.left_open = True
                audio.play("ui")
                return None
            if self.right_open and self._right_close_rect().collidepoint(ev.pos):
                self.right_open = False
                audio.play("ui")
                return None
            if not self.right_open and self._right_tab_rect().collidepoint(ev.pos):
                self.right_open = True
                audio.play("ui")
                return None
            if self.right_open:
                action = self._action_at(ev.pos)
                if action is not None:
                    self._do_action(action)
                    return None
                if self._right_panel_rect.collidepoint(ev.pos):
                    return None
            if self.left_open and self._left_panel_rect.collidepoint(ev.pos):
                return None
            cid = self._node_at(ev.pos)
            if cid is not None:
                self.selected = cid
                self.hover = cid
                self.hover_action = None
                self.right_open = True
                audio.play("select")
                return None
            if self._view_rect().collidepoint(ev.pos):
                self.dragging = True
                self._drag_last = ev.pos
                self.hover = None
                self.hover_action = None
            return None
        if ev.type == pygame.MOUSEBUTTONUP and ev.button in (1, 2):
            if self.dragging:
                self._drag_to(ev.pos)
                self.dragging = False
                self._drag_last = None
            return None
        return None

    # ------------------------------------------------------------ 绘制
    def _curve(self, a, b, idx):
        p0, p1 = self._node_screen(a), self._node_screen(b)
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        dist = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / dist, dx / dist
        # 严格对齐 c6d77e6 弦向法线微摆公式（amp = dist * 0.16，上限 44px，不再重复乘 self.zoom）
        sign = 1.0 if idx % 2 == 0 else -1.0
        amp = min(44.0, max(10.0, dist * 0.16)) * sign
        c1 = (p0[0] + dx * 0.28 + nx * amp, p0[1] + dy * 0.28 + ny * amp)
        c2 = (p0[0] + dx * 0.72 - nx * amp * 0.72, p0[1] + dy * 0.72 - ny * amp * 0.72)
        pts = []
        for i in range(41):
            t = i / 40.0
            mt = 1.0 - t
            x = (mt ** 3) * p0[0] + 3 * (mt ** 2) * t * c1[0] + 3 * mt * t * t * c2[0] + t ** 3 * p1[0]
            y = (mt ** 3) * p0[1] + 3 * (mt ** 2) * t * c1[1] + 3 * mt * t * t * c2[1] + t ** 3 * p1[1]
            pts.append((x, y))
        return pts

    def _draw_map(self, screen):
        th = self._theme
        primary, second = th["primary"], th["secondary"]
        from . import expedition_art as art
        view = self._view_rect()
        # The pad belongs to the node, so it follows camera pan and zoom.
        for cid, commit in self.map.commits.items():
            x,y = self._node_screen(cid)
            if not view.inflate(360,360).collidepoint(x,y):
                continue
            kind = commit.get("type","battle")
            major = kind in ("boss","guardian") or cid == self.map.head
            r = round((55 if kind in ("boss","guardian") else 41)*self.zoom)
            if kind in ("start","guardian") and view.collidepoint(x,y):
                art.uplink(screen,x,y,self.t,self.map.data.get("layer")=="application",kind=="guardian")
            pad_col = R.TYPE_COLOR.get(kind, primary)
            st_pad = self._state_of(cid)
            if st_pad not in ("head", "cleared", "reachable") and cid != self.hover:
                luma = int(pad_col[0] * 0.30 + pad_col[1] * 0.59 + pad_col[2] * 0.11)
                gray_base = (luma, min(255, int(luma * 1.06) + 8), min(255, int(luma * 1.18) + 18))
                pad_col = dim(mix(pad_col, gray_base, 0.72 if kind in ("boss", "guardian") else 0.84),
                              0.58 if kind in ("boss", "guardian") else 0.44)
            art.landing(screen,x,y,max(15,r),pad_col,major)
        links = list(self.map._links())
        reachable_set = set(self.map.reachable())
        paths = {}
        # 底层 glow 边
        for idx, link in enumerate(links):
            a, b = link.get("from"), link.get("to")
            if a not in self._norm or b not in self._norm:
                continue
            active = (a in self.map.cleared and b in self.map.cleared)
            pts = paths[idx] = self._curve(a, b, idx)
            if not view.inflate(180,180).clipline(pts[0],pts[-1]):
                continue
            # Low-intensity side strands separate at the fork and converge at the socket.
            if self.zoom > .88 and (active or a == self.map.head):
                for sign in (-1,1):
                    strand = [(x+sign*12*math.sin(i*.157),y+sign*16*math.sin(i*.0785))
                              for i,(x,y) in enumerate(pts)]
                    pygame.draw.aalines(screen,dim(primary,.24),False,strand)
            if active:
                pygame.draw.lines(screen, dim(second, .36), False, pts, max(7, int(16 * self.zoom)))
        for idx, link in enumerate(links):
            a, b = link.get("from"), link.get("to")
            if a not in self._norm or b not in self._norm:
                continue
            active = (a in self.map.cleared and b in self.map.cleared)
            next_edge = (a == self.map.head and b in reachable_set)
            pts = paths[idx]
            kind = link.get("kind")
            if active:
                pygame.draw.aalines(screen, second, False, pts)
                pygame.draw.lines(screen, second, False, pts, max(4, int(round(6.8 * self.zoom))))
            elif kind == "merge":
                # MERGE 金色合并支线
                pygame.draw.lines(screen, dim(GOLD, 0.38), False, pts,
                                  max(9, int(round(15 * self.zoom))))
                pygame.draw.aalines(screen, GOLD, False, pts)
                pygame.draw.lines(screen, GOLD, False, pts,
                                  max(4, int(round(6.8 * self.zoom))))
                if next_edge and len(pts) >= 2:
                    frac = (float(getattr(self, "t", 0.0) or 0.0) * 0.65 + idx * 0.17) % 1.0
                    pos_f = frac * (len(pts) - 1)
                    i0 = int(pos_f)
                    i1 = min(len(pts) - 1, i0 + 1)
                    k = pos_f - i0
                    px = pts[i0][0] + (pts[i1][0] - pts[i0][0]) * k
                    py = pts[i0][1] + (pts[i1][1] - pts[i0][1]) * k
                    glow(screen, int(px), int(py), max(10, int(18 * self.zoom)), GOLD, 0.60)
                    pygame.draw.circle(screen, (255, 248, 224), (int(px), int(py)),
                                       max(3, int(round(4.5 * self.zoom))))
            elif next_edge:
                width = max(7, round(12 * self.zoom))
                pygame.draw.lines(screen, dim(primary,.44), False, pts, width + 16)
                pygame.draw.lines(screen, (9, 22, 36), False, pts, width + 10)
                pygame.draw.lines(screen, primary, False, pts, width)
                pygame.draw.aalines(screen, (207, 255, 250), False, pts)
                if len(pts) >= 2:
                    frac = (float(getattr(self, "t", 0.0) or 0.0) * 0.58 + idx * 0.17) % 1.0
                    pos_f = frac * (len(pts) - 1)
                    i0 = int(pos_f)
                    i1 = min(len(pts) - 1, i0 + 1)
                    k = pos_f - i0
                    px = pts[i0][0] + (pts[i1][0] - pts[i0][0]) * k
                    py = pts[i0][1] + (pts[i1][1] - pts[i0][1]) * k
                    glow(screen, int(px), int(py), max(10, int(18 * self.zoom)), primary, 0.55)
                    pygame.draw.circle(screen, (240, 252, 255), (int(px), int(py)),
                                       max(3, int(round(4.5 * self.zoom))))
            else:
                col = dim(primary, 0.34 if kind == "path" else 0.25)
                pygame.draw.lines(screen, col, False, pts, max(3, int(round(5.4 * self.zoom))))
                pygame.draw.aalines(screen, dim(primary, 0.38 if kind == "path" else 0.28), False, pts)
                if self.zoom >= .72 and math.dist(pts[0], pts[-1]) > 165 * self.zoom:
                    x0, y0 = pts[19]
                    x1, y1 = pts[21]
                    angle = math.atan2(y1 - y0, x1 - x0)
                    px, py = pts[20]
                    dx, dy = math.cos(angle) * 8, math.sin(angle) * 8
                    pygame.draw.lines(screen, dim(col, 0.85), False,
                                      [(px - dx - dy, py - dy + dx), (px, py), (px - dx + dy, py - dy - dx)], 2)
        # Draw traced routes last at crossings. White focus is distinct from availability.
        if self.hover is not None:
            for idx, pts in paths.items():
                link = links[idx]
                if self.hover in (link.get("from"),link.get("to")):
                    pygame.draw.lines(screen,(10,27,45),False,pts,11)
                    pygame.draw.lines(screen,(198,236,255),False,pts,4)
                    pygame.draw.aalines(screen,WHITE,False,pts)
        # 节点
        commit_order = sorted(self.map.commits, key=lambda c: (c==self.map.head, c==self.hover))
        if self.right_open:
            view.width=self._right_panel_rect.left-8-view.left
        if self.left_open:
            view.left=self._left_panel_rect.right+8
            view.width=(self._right_panel_rect.left-8 if self.right_open else self._view_rect().right)-view.left
        for cid in commit_order:
            c = self.map.commits[cid]
            kind = c.get("type", "battle")
            col = R.TYPE_COLOR.get(kind, (170, 190, 205))
            x, y = self._node_screen(cid)
            if not self._view_rect().inflate(80, 80).collidepoint((x, y)):
                continue
            state = self._state_of(cid)
            active = state in ("head", "cleared", "reachable")
            is_muted = (not active and cid != self.hover)
            if is_muted:
                luma = int(col[0] * 0.30 + col[1] * 0.59 + col[2] * 0.11)
                gray_base = (luma, min(255, int(luma * 1.06) + 8), min(255, int(luma * 1.18) + 18))
                node_col = dim(mix(col, gray_base, 0.68 if kind in ("boss", "guardian") else 0.80),
                               0.68 if kind in ("boss", "guardian") else 0.52)
            else:
                node_col = col
            rr = self._node_radius(cid)
            # 当持有 MERGE 时，给可跨分支合并的目标节点加上醒目的金色外环提示
            if int(getattr(self.map, "merge_left", 0) or 0) > 0 and self.map.can_merge(cid)[0]:
                pulse_m = 0.65 + 0.35 * math.sin(float(getattr(self, "t", 0.0) or 0.0) * 3.8)
                glow(screen, int(x), int(y), int(rr * 2.2), GOLD, 0.24 * pulse_m)
                pygame.draw.circle(screen, GOLD, (int(x), int(y)), int(rr + 8), 2)
            if active:
                glow(screen, int(x), int(y), int(rr * 2.4), node_col, .46 if state != "head" else .58)
            elif kind in ("boss", "guardian"):
                glow(screen, int(x), int(y), int(rr * 2.1), node_col, .24)
            if cid == self.hover or state == "reachable":
                glow(screen, int(x), int(y), int(rr*2.7), col, .55)
            art.node(screen,x,y,rr,node_col,kind,active,self.t,state=="head")
            if state == "head":
                pygame.draw.circle(screen, col, (int(x), int(y)), int(rr * 1.45),
                                   max(2, int(round(2 * self.zoom))))
                pygame.draw.arc(screen, th["amber"],
                                pygame.Rect(int(x - rr * 1.70), int(y - rr * 1.70),
                                            int(rr * 3.4), int(rr * 3.4)),
                                -0.95, 3.35, max(2, int(round(2.4 * self.zoom))))
            icon_s = route_art.glyph(kind, max(18, round(rr * 1.92)))
            if icon_s is not None:
                if is_muted:
                    muted_s = icon_s.copy()
                    tint = (138, 148, 162, 152) if kind in ("boss", "guardian") else (118, 130, 148, 118)
                    muted_s.fill(tint, special_flags=pygame.BLEND_RGBA_MULT)
                    screen.blit(muted_s, muted_s.get_rect(center=(x, y)))
                else:
                    screen.blit(icon_s, icon_s.get_rect(center=(x, y)))
            else:
                route_art.icon(screen, kind, x, y, rr * 1.04,
                                 dim(node_col, 1.0 if not is_muted else .72),
                                 max(2, int(round(2 * self.zoom))))
            if state == "cleared":
                bx, by = x + rr * .72, y + rr * .72
                br = max(6, int(8 * self.zoom))
                pygame.draw.circle(screen, (15, 50, 36), (int(bx), int(by)), br)
                pygame.draw.circle(screen, second, (int(bx), int(by)), br, 2)
                pygame.draw.lines(screen, (223, 255, 241), False,
                                  [(bx - br * .42, by), (bx - br * .1, by + br * .34),
                                   (bx + br * .48, by - br * .35)], 2)
            # 标签：关键节点 / 当前分支 / hover（未通关的事件/澄光/异变统一以信号显示，不提前剧透）
            revealed = (cid in self.map.cleared)
            info = node_preview_info(c, revealed=revealed)
            show = (state in ("head", "reachable") or cid == self.hover or cid == self.selected
                    or kind in ("shop", "boss", "guardian"))
            if not show:
                continue
            title = info.get("title") or str(cid)
            is_head = state == "head"
            size = 24 if is_head else (21 if kind in ("shop", "boss", "guardian") else 19)
            size = max(13, int(round(size * min(1.0, max(.62, self.zoom)))))
            col_txt = (245, 250, 255) if is_head else (mix(col, WHITE, .42) if state in ("reachable", "cleared") else (138, 152, 168))
            if not view.collidepoint(x,y):
                continue
            ly = y + rr * (2.35 if is_head or kind in ("boss","guardian") else 1.83) + 13
            if state == "reachable" and y < self._node_screen(self.map.head)[1] - rr and y-rr*1.7-size > view.top:
                ly = y-rr*1.65-size
            if ly + size + 10 > view.bottom:
                ly = y - rr*1.75 - size - (42 if is_head else 18)
            tw = text_w(title, size, bold=is_head)
            margin = tw/2 + 16
            x = max(view.left+margin, min(view.right-margin,x))
            if is_head:
                pr = pygame.Rect(int(x - tw / 2 - 11), int(ly - 4), int(tw + 22), size + 12)
                panel(screen, pr, fill=(9, 20, 31), line=dim(col, .62), radius=10, width=1, alpha=228)
            else:
                # 薄暗条保证可读性
                pr = pygame.Rect(int(x - tw / 2 - 7), int(ly - 3), int(tw + 14), size + 9)
                panel(screen, pr, fill=(4, 10, 18), line=None, radius=7, width=0, alpha=135)
            blit_text(screen, title, (x, ly), size, col_txt, bold=is_head, anchor="midtop", shadow=1)
            if is_head:
                x = max(view.left+58,min(view.right-58,self._node_screen(cid)[0]))
                badge = "当前 HEAD"
                bw = text_w(badge, 13, mono=False)
                by = max(view.top+4,y - rr * 1.72 - 30)
                pr = pygame.Rect(int(x - bw / 2 - 10), int(by), int(bw + 20), 22)
                panel(screen, pr, fill=(8, 22, 31), line=dim(col, .62), radius=11, width=1, alpha=235)
                blit_text(screen, badge, (x, by + 11), 13, col, anchor="center")
        # 节点移动轨迹动效（前进中 + 到达余韵）
        self._draw_travel_fx(screen)
        if self.hover is not None and self.hover in self.map.commits:
            self._tooltip(screen, self.hover)

    def _draw_travel_fx(self, screen):
        th = self._theme
        primary = th["primary"]
        gold = th["amber"]
        if self._trail_fade is not None:
            tf = self._trail_fade
            if tf["from"] in self._norm and tf["to"] in self._norm:
                pts = self._curve(tf["from"], tf["to"], tf["idx"])
                k = max(0.0, 1.0 - tf["t"] / max(0.01, tf["dur"]))
                if len(pts) >= 2 and k > 0.02:
                    pygame.draw.lines(screen, dim(primary, 0.55 * k), False, pts,
                                      max(2, int(5 * self.zoom * k)))
        tr = self._travel
        if tr is None or tr["from"] not in self._norm or tr["to"] not in self._norm:
            return
        pts = self._curve(tr["from"], tr["to"], tr["idx"])
        if len(pts) < 2:
            return
        p = max(0.0, min(1.0, tr["t"] / max(0.01, tr["dur"])))
        e = WFX.ease_in_out_cubic(p)
        pos_f = e * (len(pts) - 1)
        idx = int(pos_f)
        frac = pos_f - idx
        if idx >= len(pts) - 1:
            hx, hy = pts[-1]
            traced = list(pts)
        else:
            hx = pts[idx][0] + (pts[idx + 1][0] - pts[idx][0]) * frac
            hy = pts[idx][1] + (pts[idx + 1][1] - pts[idx][1]) * frac
            traced = list(pts[:idx + 1]) + [(hx, hy)]
        if len(traced) >= 2:
            # 双层辉光轨迹线
            pygame.draw.lines(screen, dim(primary, 0.42), False, traced,
                              max(6, int(11 * self.zoom)))
            pygame.draw.lines(screen, primary, False, traced,
                              max(3, int(4 * self.zoom)))
            pygame.draw.aalines(screen, (235, 252, 255), False, traced)
        # 尾迹光点
        for s in range(1, 7):
            back = max(0.0, pos_f - s * 1.15)
            bi = min(len(pts) - 2, int(back))
            bf = back - bi
            bx = pts[bi][0] + (pts[bi + 1][0] - pts[bi][0]) * bf
            by = pts[bi][1] + (pts[bi + 1][1] - pts[bi][1]) * bf
            rad = max(2, int(round((7 - s) * 0.9 * self.zoom)))
            col = mix(primary, gold, s / 7.0)
            pygame.draw.circle(screen, dim(col, 0.85 - s * 0.1), (int(bx), int(by)), rad)
        # 主光核（代表玩家移动中的指针）
        glow(screen, int(hx), int(hy), max(28, int(44 * self.zoom)), primary, 0.85)
        pygame.draw.circle(screen, (244, 253, 255), (int(hx), int(hy)),
                           max(6, int(round(9 * self.zoom))))
        pygame.draw.circle(screen, gold, (int(hx), int(hy)),
                           max(10, int(round(14 * self.zoom))), 2)
        # 临近目标时的扩散到达波纹
        if p > 0.70:
            ap = (p - 0.70) / 0.30
            tx, ty = pts[-1]
            rr = int((18 + 38 * WFX.ease_out_cubic(ap)) * self.zoom)
            pygame.draw.circle(screen, dim(gold, 1.0 - ap * 0.7), (int(tx), int(ty)), rr, 2)

    def _font_wrap(self, text, size, maxw, max_lines):
        return R.wrap_lines(text, get_font(size), maxw, max_lines)

    def _draw_left_panel(self, screen):
        th = self._theme
        primary = th["primary"]
        x, y, w, h = 52, 152, 470, 1130
        R.draw_panel(screen, pygame.Rect(x, y, w, h), primary, alpha=245, radius=30)
        blit_text(screen, "LEGEND  //  路线图例", (x + 34, y + 33), 13, primary,
                  bold=True, anchor="midleft")
        blit_text(screen, "图例与操作", (x + 34, y + 78), 33, (244, 249, 255),
                  bold=True, anchor="midleft")
        # 收起箭头
        cr = self._left_close_rect()
        panel(screen, cr, fill=(10, 20, 32), line=dim(primary, .5), radius=14, width=2, alpha=235)
        pygame.draw.lines(screen, primary, False,
                          [(cr.centerx + 7, cr.centery - 9), (cr.centerx - 7, cr.centery),
                           (cr.centerx + 7, cr.centery + 9)], 3)
        pygame.draw.line(screen, (42, 64, 82), (x + 32, y + 116), (x + w - 32, y + 116), 1)
        yy = y + 150
        descs = {"start": "本层路的出发点", "battle": "常规战斗，清场后写入提交",
                 "boss": "区段闸门，带增益与危险", "guardian": "本层终点，不可撤销",
                 "event": "天青事件：常规奇遇与抉择", "shop": "货架可扩容，支持进整备",
                 "reward": "翠绿事件：高概率正向补给", "punishment": "绯紫异变：高危但可逆转暴击"}
        for kind in ("start", "battle", "boss", "guardian", "event", "shop", "reward", "punishment"):
            col = R.TYPE_COLOR.get(kind, primary)
            pr = pygame.Rect(x + 28, yy, 60, 34)
            panel(screen, pr, fill=mix((10, 22, 35), col, .20), line=mix((24, 40, 55), col, .56),
                  radius=17, width=1, alpha=255)
            route_art.icon(screen, kind, x + 58, yy + 17, 19, col, 2)
            blit_text(screen, R.TYPE_CN.get(kind, kind), (x + 108, yy + 17), 22, (232, 241, 249),
                      bold=True, anchor="midleft")
            blit_text(screen, descs[kind], (x + 213, yy + 17), 15, (152, 174, 194), anchor="midleft")
            yy += 54
        yy += 16
        pygame.draw.line(screen, (42, 64, 82), (x + 32, yy), (x + w - 32, yy), 1)
        yy += 30
        blit_text(screen, "节点状态", (x + 34, yy), 15, primary, bold=True, anchor="midleft")
        yy += 34
        sx = x + 34
        states = [("HEAD", th["primary"], False), ("已通关", th["green"], False),
                  ("可达", th["amber"], False), ("视野内", (188, 205, 222), False),
                  ("未探索", (104, 120, 137), True)]
        for name, col, hollow in states:
            if hollow:
                pygame.draw.circle(screen, col, (sx + 6, yy), 6, 2)
            else:
                pygame.draw.circle(screen, col, (sx + 6, yy), 6)
            blit_text(screen, name, (sx + 21, yy), 17, (190, 203, 218), anchor="midleft")
            sx += 21 + int(text_w(name, 17)) + 12
        yy += 52
        pygame.draw.line(screen, (42, 64, 82), (x + 32, yy), (x + w - 32, yy), 1)
        yy += 30
        blit_text(screen, "操作", (x + 34, yy), 15, primary, bold=True, anchor="midleft")
        yy += 34
        tips = [("拖动", "平移地图，查看其余节点"), ("滚轮", "等比缩放，节点不丢失"),
                ("点击节点", "展开右侧事件详情"), ("Tab", "展开图例详情 · Esc 返回")]
        for key, text in tips:
            kw = max(64, int(text_w(key, 14)) + 22)
            pr = pygame.Rect(x + 34, yy - 13, kw, 27)
            panel(screen, pr, fill=(18, 31, 47), line=(103, 157, 189), radius=9, width=1, alpha=220)
            blit_text(screen, key, pr.center, 14, (218, 236, 247), anchor="center")
            blit_text(screen, text, (x + 34 + kw + 14, yy), 16, (158, 178, 198), anchor="midleft")
            yy += 42
        layer_tag = "RUNTIME LAYER" if str(self.map.data.get("layer", "runtime")) == "runtime" else "APPLICATION LAYER"
        blit_text(screen, layer_tag + "  ·  MAP ROUTE", (x + w / 2, y + h - 32), 11,
                  dim(primary, .62), mono=True, anchor="center")

    def _draw_right_panel(self, screen):
        th = self._theme
        primary, accent = th["primary"], th["secondary"]
        x, y, w, h = 1938, 152, 570, 1130
        cid = self.selected if self.selected in self.map.commits else self.map.head
        commit = self.map.commits.get(cid, {})
        info = node_preview_info(commit, revealed=(cid in self.map.cleared))
        kind = commit.get("type", "event")
        col = R.TYPE_COLOR.get(kind, primary)
        R.draw_panel(screen, pygame.Rect(x, y, w, h), primary, alpha=246, radius=30)
        art = route_art.vignette(kind)
        if art:
            screen.blit(art,(x+11,y+12))
        blit_text(screen, "NODE PREVIEW  //  " + str(kind).upper(), (x + 36, y + 33), 13,
                  primary, bold=True, anchor="midleft")
        # 收起箭头
        cr = self._right_close_rect()
        panel(screen, cr, fill=(10, 20, 32), line=dim(primary, .5), radius=14, width=2, alpha=235)
        pygame.draw.lines(screen, primary, False,
                          [(cr.centerx - 7, cr.centery - 9), (cr.centerx + 7, cr.centery),
                           (cr.centerx - 7, cr.centery + 9)], 3)
        cx, cy, rr = x + 84, y + 122, 36
        glow(screen, cx, cy, 90, col, .38)
        pygame.draw.circle(screen, (9, 20, 32), (cx, cy), rr)
        pygame.draw.circle(screen, dim(col, .86), (cx, cy), rr, 2)
        route_art.header(screen,x,y,w,col)
        route_art.icon(screen,kind,cx,cy,rr,col,2)
        title = info.get("title") or cid
        fs = 36
        while fs>16 and text_w(title,fs,bold=True)>w-166:
            fs -= 1
        blit_text(screen, title, (x + 144, y + 96), fs,
                  (247, 251, 255), bold=True, anchor="midleft")
        sub_short = str(info.get("tag") or R.TYPE_CN.get(kind, "节点"))
        blit_text(screen, sub_short, (x + 145, y + 140), 15,
                  dim(col, .90), anchor="midleft", mono=False)
        # badges（按实际节点类型动态展示，避免硬编码错误提示）
        bx = x + 38
        extra_badge = {
            "event": ("天青 · 常规信号", col),
            "reward": ("翠绿 · 澄光信号", col),
            "punishment": ("绯紫 · 高危可逆转", col),
            "shop": ("货架可扩 / 进整备", GOLD),
            "battle": ("常规战斗", col),
            "boss": ("区段首领", GOLD),
            "guardian": ("守卫决战", (255, 130, 120)),
        }.get(kind)
        badges = [(R.TYPE_CN.get(kind, "节点"), col),
                  (STATE_LABEL.get(self._state_of(cid), ""), th["amber"])]
        if extra_badge:
            badges.append(extra_badge)
        for text, bc in badges:
            tw = text_w(text, 15)
            pr = pygame.Rect(bx, y + 182, int(tw + 25), 29)
            panel(screen, pr, fill=mix((10, 24, 38), bc, .22), line=mix((24, 44, 60), bc, .60),
                  radius=14, width=1, alpha=255)
            blit_text(screen, text, (bx + 12, y + 196), 15, bc, bold=True, anchor="midleft")
            bx += pr.w + 10
        pygame.draw.line(screen, (46, 70, 90), (x + 36, y + 242), (x + w - 36, y + 242), 1)
        yy = y + 278
        blit_text(screen, "概况  /  OVERVIEW", (x + 38, yy), 14, primary, bold=True, anchor="midleft")
        yy += 38
        body = info.get("summary") or info.get("desc") or "这里显示该节点的概况。"
        for line in self._font_wrap(body, 21, w - 78, 5):
            blit_text(screen, line, (x + 38, yy), 21, (215, 227, 239), anchor="midleft")
            yy += 36
        # facts from node_preview_info
        yy += 18
        pygame.draw.line(screen, (46, 70, 90), (x + 36, yy), (x + w - 36, yy), 1)
        yy += 30
        blit_text(screen, "可读情报", (x + 38, yy), 15, primary, bold=True, anchor="midleft")
        yy += 32
        facts = info.get("facts") or []
        tile_w = (w - 76 - 16) / 2.0
        for i, (lab, val) in enumerate(facts[:2]):
            if lab == "关卡":
                lab = "所在层"
                val = "应用层" if self.map.data.get("layer") == "application" else "运行时层"
            tx = x + 38 + int(i * (tile_w + 16))
            pr = pygame.Rect(tx, yy, int(tile_w), 82)
            panel(screen, pr, fill=mix((10, 24, 38), col, .10), line=mix((24, 44, 60), col, .48),
                  radius=16, width=1, alpha=255)
            blit_text(screen, lab, (tx + 18, yy + 24), 14, (145, 170, 191), anchor="midleft")
            blit_text(screen, str(val), (tx + 18, yy + 54), 20, (231, 242, 251), bold=True, anchor="midleft")
        yy += 112 if facts else 0
        # 下一步
        # Preserve distinct destinations even when unrevealed events share a name.
        children = {link["to"] for link in self.map._links()
                    if link.get("from") == cid and link.get("to") in self.map.commits}
        if children:
            pygame.draw.line(screen, (46, 70, 90), (x + 36, yy), (x + w - 36, yy), 1)
            yy += 26
            blit_text(screen, "下一步  /  NEXT", (x + 38, yy), 14, primary, bold=True, anchor="midleft")
            yy += 24
            order = sorted(children, key=lambda k: (self._node_world(k)[1], k))
            for num, target in enumerate(order, 1):
                child = self.map.commits[target]
                child_kind = child.get("type", "event")
                name = node_preview_info(child, revealed=target in self.map.cleared)["title"]
                color = R.TYPE_COLOR.get(child_kind, primary)
                pr = pygame.Rect(x + 38, yy, w - 76, 37)
                panel(screen, pr, fill=mix((10, 23, 36), color, .13), line=None,
                      radius=9, width=0, alpha=235)
                blit_text(screen, "%02d" % num, (pr.x + 13, pr.centery), 14,
                          color, mono=True, anchor="midleft")
                route_art.icon(screen, child_kind, pr.x + 57, pr.centery, 13, color)
                size = 18
                while size > 12 and text_w(name, size) > pr.w - 96:
                    size -= 1
                blit_text(screen, name, (pr.x + 80, pr.centery), size,
                          (230, 240, 248), anchor="midleft")
                yy += 42
            yy += 10
        # 已通过 MERGE 合并连通的节点：直观展示本次抽中的合并效应与冲突
        outcome = self.map.merge_outcome(cid) if hasattr(self.map, "merge_outcome") else None
        if isinstance(outcome, dict):
            from memory_run.run.merge_effects import format_outcome_lines
            mlines = format_outcome_lines(outcome)
            if mlines:
                pygame.draw.line(screen, (46, 70, 90), (x + 36, yy), (x + w - 36, yy), 1)
                yy += 22
                for lab, txt, is_conf in mlines:
                    mcol = (242, 114, 128) if is_conf else GOLD
                    box = pygame.Rect(x + 36, yy, w - 72, 54)
                    panel(screen, box, fill=mix((14, 18, 26), mcol, 0.16),
                          line=dim(mcol, 0.72), radius=12, width=1, alpha=245)
                    blit_text(screen, lab, (box.x + 14, box.y + 15), 13, mcol,
                              bold=True, anchor="midleft")
                    blit_text(screen, txt[:34], (box.x + 14, box.y + 37), 14,
                              (236, 242, 248), anchor="midleft")
                    yy += 62
        # 动作按钮
        all_actions = self._preview_actions(cid)
        actions = [a for a in all_actions if a[0] != "enter"]
        bottom_reserved = 158
        cell_h, gap = 54, 12
        if actions:
            total_h = len(actions) * cell_h + (len(actions) - 1) * gap
            yy_btn = y + h - bottom_reserved - total_h + 20
            for i, (key, text, btn_col) in enumerate(actions):
                r = pygame.Rect(x + 40, yy_btn + i * (cell_h + gap), w - 80, cell_h)
                self._action_rects[key] = r
                hover = self.hover_action == key
                panel(screen, r, fill=mix((10, 22, 34), btn_col, .26 if hover else .14),
                      line=dim(btn_col, .95), radius=15, width=2, alpha=240)
                blit_text(screen, text, r.center, 18, WHITE if hover else btn_col, anchor="center")
        free_bottom = yy_btn-16 if actions else y+h-150
        if free_bottom - yy >= 140:
            from .expedition_art import overview
            height = min(294,free_bottom-yy-40)
            blit_text(screen,"分支全貌   /   GIT TREE",(x+38,free_bottom-height-22),
                      15,primary,bold=True,anchor="midleft")
            overview(screen,pygame.Rect(x+38,free_bottom-height,w-76,height),self,cid)
        # 主按钮：确认进入（若可达）
        cta = None
        for key, text, btn_col in all_actions:
            if key == "enter":
                cta = (text, btn_col)
                break
        cy_btn = y + h - 126
        pr = pygame.Rect(x + 38, cy_btn, w - 76, 68)
        if cta is not None:
            panel(screen, pr, fill=mix((10, 32, 43), primary, .34), line=dim(primary, .7),
                  radius=20, width=2, alpha=248)
            blit_text(screen, cta[0] + "  →", pr.center, 25, (245, 252, 255), bold=True, anchor="center")
            self._action_rects["enter"] = pr
        else:
            st = self._state_of(cid)
            if st == "head":
                status_txt, status_col = "当前位置（HEAD）", primary
            elif st == "cleared":
                status_txt, status_col = "已通关节点", th["green"]
            else:
                status_txt, status_col = "尚未抵达 · 需先沿路径前进", (166, 188, 206)
            panel(screen, pr, fill=(10, 24, 38), line=dim(status_col, .48), radius=20, width=1, alpha=220)
            blit_text(screen, status_txt, pr.center,
                      20, status_col, anchor="center")
        blit_text(screen, "点击节点查看  ·  Esc 收起右侧", (x + w / 2, y + h - 34), 15,
                  (152, 176, 196), anchor="center")

    def _draw_tabs(self, screen):
        th = self._theme
        primary = th["primary"]
        if not self.left_open:
            r = self._left_tab_rect()
            R.draw_panel(screen, r, primary, fill=(9, 18, 30), alpha=210, radius=27, width=2)
            pygame.draw.circle(screen, primary, (r.x + 26, r.y + 24), 8)
            pygame.draw.lines(screen, primary, False,
                              [(r.centerx - 7, r.centery - 2), (r.centerx + 8, r.centery + 16),
                               (r.centerx - 7, r.centery + 34)], 4)
        if not self.right_open:
            r = self._right_tab_rect()
            R.draw_panel(screen, r, primary, fill=(9, 18, 30), alpha=210, radius=27, width=2)
            pygame.draw.circle(screen, primary, (r.right - 26, r.y + 24), 8)
            pygame.draw.lines(screen, primary, False,
                              [(r.centerx + 7, r.centery - 2), (r.centerx - 8, r.centery + 16),
                               (r.centerx + 7, r.centery + 34)], 4)

    def _draw_panel_overlay(self, screen, rect, draw_fn, progress, pivot):
        """将左右浮层绘制到独立 Surface 并以 Windows 风格平滑缩放贴回主画布。"""
        if progress <= 0.005:
            return
        if progress >= 0.995:
            draw_fn(screen)
            return
        # 浮层本身绘制在屏幕坐标系，离屏截取对应区域再缩放合成
        buf = pygame.Surface((W, H), pygame.SRCALPHA)
        draw_fn(buf)
        sub = buf.subsurface(rect).copy()
        WFX.blit_window_zoom(screen, sub, rect, progress, pivot=pivot, min_scale=0.86)

    def draw(self, screen, t, dt=0.0):
        self._sync_head()
        # 地图专属丝滑惯性滑行 + 指数平滑缩放（无抖动、无突兀跳变）
        if dt > 0.0 and pygame.display.get_driver() != "dummy":
            dt_c = min(0.05, float(dt))
            if not self.dragging and (abs(self._pan_vx) > 4.0 or abs(self._pan_vy) > 4.0):
                self.pan_x += self._pan_vx * dt_c
                self.pan_y += self._pan_vy * dt_c
                damp = math.exp(-9.0 * dt_c)
                self._pan_vx *= damp
                self._pan_vy *= damp
                if abs(self._pan_vx) <= 4.0:
                    self._pan_vx = 0.0
                if abs(self._pan_vy) <= 4.0:
                    self._pan_vy = 0.0
            tz = float(getattr(self, "_target_zoom", self.zoom))
            if abs(tz - self.zoom) > 0.001:
                self.zoom += (tz - self.zoom) * (1.0 - math.exp(-14.0 * dt_c))
            else:
                self.zoom = tz
        self._clamp_pan()
        self.t = t
        if self.notice_t > 0:
            self.notice_t = max(0.0, self.notice_t - dt)
        if self._travel is not None:
            self._travel["t"] += max(0.0, float(dt))
            if self._travel["t"] >= self._travel["dur"]:
                self._finish_travel()
        if self._trail_fade is not None:
            self._trail_fade["t"] += max(0.0, float(dt))
            if self._trail_fade["t"] >= self._trail_fade["dur"]:
                self._trail_fade = None
        # 无头/静态渲染时瞬时到位，正常实时运行时平滑缩放展开/收起
        instant = bool(dt <= 0.0 or pygame.display.get_driver() == "dummy")
        self._left_anim = WFX.step_progress(self._left_anim, self.left_open, dt, instant=instant)
        self._right_anim = WFX.step_progress(self._right_anim, self.right_open, dt, instant=instant)
        self._action_rects = {}
        layer = str(self.map.data.get("layer") or "runtime")
        screen.blit(route_art.scenery('branches',layer=='application') or R.background(layer),(0,0))
        old_clip = screen.get_clip()
        screen.set_clip(self._view_rect())
        self._draw_map(screen)
        screen.set_clip(old_clip)
        R.draw_hud(screen, self.run, self.map, layer)
        route_art.route_bar(screen,self)
        if self._left_anim > 0.005:
            self._draw_panel_overlay(screen, self._left_panel_rect,
                                     self._draw_left_panel, self._left_anim, "midleft")
        if self._right_anim > 0.005:
            self._draw_panel_overlay(screen, self._right_panel_rect,
                                     self._draw_right_panel, self._right_anim, "midright")
        self._draw_tabs(screen)
        # 顶部正中：透明无框地图标题（光点 + 精致渐变底线）
        layer_cn = "运行时层" if layer == "runtime" else "应用层"
        title_txt = "%s  ·  %s" % (self.variant.get("name", "地图"), layer_cn)
        tw_t = int(text_w(title_txt, 22, bold=True))
        ty_c = 66
        glow(screen, W // 2 - tw_t // 2 - 18, ty_c, 22, self._theme["primary"], 0.45)
        pygame.draw.circle(screen, self._theme["primary"],
                           (W // 2 - tw_t // 2 - 18, ty_c), 5)
        blit_text(screen, title_txt, (W // 2 + 6, ty_c), 22, (238, 249, 255),
                  bold=True, anchor="center", shadow=1)
        # 极淡两端渐隐的装饰底线
        line_w = tw_t + 88
        line_s = pygame.Surface((line_w, 2), pygame.SRCALPHA)
        for lx in range(line_w):
            frac = 1.0 - abs((lx / float(max(1, line_w - 1))) * 2.0 - 1.0)
            a = int(115 * (frac ** 1.4))
            line_s.set_at((lx, 0), self._theme["primary"] + (a,))
            line_s.set_at((lx, 1), self._theme["primary"] + (a // 2,))
        screen.blit(line_s, (W // 2 - line_w // 2, ty_c + 20))
        self.prep_rect = self._calc_prep_rect()
        R.draw_prep_button(screen, self.prep_rect, self._theme)
        from .expedition_art import overview
        if not self.right_open:
            overview(screen, pygame.Rect(W-508,H-110,396,94),self,self.map.head)
        # 底部操作提示：透明无框轻语
        hint = "拖动平移（空白处 / 中键）  ·  滚轮缩放  ·  F 聚焦当前  ·  点击节点展开详情"
        blit_text(screen, hint, (W // 2, H - 34), 15, (164, 192, 214),
                  anchor="center", shadow=1)
        if self.notice_t > 0 and self.notice:
            blit_text(screen, self.notice, (W // 2, H - 72), 16, self._theme["amber"],
                      anchor="center", shadow=1)

    def __getattr__(self, name):
        # 兼容旧测试/调用对 legacy 私有方法的访问（在 super().__init__ 之前不会触发）
        return super().__getattribute__(name)

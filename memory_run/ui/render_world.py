# -*- coding: utf-8 -*-
from .render_deps import *
from . import enemy_art, new_boss_art
from . import deepseek_art
from . import claude_art
from . import final_boss_art
from . import final_boss_fx
from . import final_boss_ui
from . import application_ui
from . import refstorm_ui
from . import twin_cat_art
from . import objective_ui
from . import hardlink_ui
from . import new_bosses_ui
from . import mutator_ui
from memory_run.ui import theme as T
from memory_run.content.card_defs import (
    SWEEP_RADIUS, LOSSY_RADIUS, CORRODE_RADIUS,
    OVERDRIVE_RADIUS, BITCRUSH_RADIUS, AEGIS_BASH_RADIUS, STASIS_RADIUS,
    world_px,
)
from memory_run.battle import constants as BC

# 视觉缩放：命中框仍按 GIRL_BATTLE_HEIGHT=205（A 的契约），这里只缩小显示
CHAR_VISUAL_SCALE = 0.68

_AREA_RADII = {
    "SWEEP": world_px(SWEEP_RADIUS),
    "LOSSY": world_px(LOSSY_RADIUS),
    "CORRODE": world_px(CORRODE_RADIUS),
    "OVERDRIVE": world_px(OVERDRIVE_RADIUS),
    "BITCRUSH": world_px(BITCRUSH_RADIUS),
    "AEGIS_BASH": world_px(AEGIS_BASH_RADIUS),
    "STASIS_TRAP": world_px(STASIS_RADIUS),
}

class WorldMixin:
    def draw_world(self, surf, b, cam, mouse):
        ox, oy = cam
        motion = getattr(b.fx, "card_motion", None)
        if motion is not None:
            motion.draw(surf, cam)
        # 内存数据微粒：上升数据光丝 + 偶发亮点，提升战场空间质感
        for i in range(32):
            speed_y = 18 + (i % 6) * 7
            px = PLAY.x + ((i * 191 + b.time * (8 + i % 4)) % PLAY.w)
            py = PLAY.bottom - ((b.time * speed_y + i * 83) % PLAY.h)
            c = CYAN if (i % 3 == 0) else (PURPLE if (i % 3 == 1) else TEAL)
            seg_len = 6 + (i % 4) * 3
            col_dim = dim(c, 0.24 + (i % 5) * 0.06)
            pygame.draw.line(surf, col_dim,
                             (int(px + ox), int(py + oy)),
                             (int(px + ox), int(py + oy + seg_len)), 1)
            if i % 4 == 0:
                pygame.draw.circle(surf, dim(mix(c, WHITE, 0.4), 0.45),
                                   (int(px + ox), int(py + oy)), 1)
        # 卡牌地面效果（腐蚀）在引用边和节点之下
        self.draw_zones(surf, b, ox, oy, self.t)
        # 梁文峰技能预警 / 技能特效也压在引用边和节点之下
        final_boss_fx.draw_world(surf, b, ox, oy, self.t)
        twin_cat_art.draw_world(surf, b, ox, oy, self.t)
        new_bosses_ui.draw_world(surf, b, ox, oy, self.t)
        mutator_ui.draw_world(surf, b, ox, oy, self.t)
        # 引用边：弱引用先画，强引用压在上面
        edges = sorted([e for e in b.graph.edges if e.alive],
                       key=lambda e: 0 if e.kind != STRONG else 1)
        puzzle = (getattr(b,"special_trial",None) or {}).get("mode") == "BEACON_PUZZLE"
        for e in edges:
            if puzzle and e.dst.data.get("special_emitter"):
                continue
            if not e.src.alive or not e.dst.alive:
                continue
            if getattr(e, "split_chain", False):
                # SPLITTER 子代的真实父代边；由 _draw_split_chains 画可见链。
                continue
            if final_boss_ui.handles_edge(b, e):
                continue
            if twin_cat_art.draw_edge(surf, b, e, ox, oy, self.t):
                continue
            self.draw_edge(surf, b, e, ox, oy)
        self.draw_alias_bonds(surf, b, ox, oy)
        self._draw_split_chains(surf, b, ox, oy)
        final_boss_ui.draw_links(surf, b, ox, oy, self.t)
        # 悬垂 / 瞄准线
        self.draw_aim(surf, b, ox, oy, mouse)
        # 节点
        for n in b.graph.nodes:
            if not n.alive or n is b.player_node:
                continue
            if puzzle and n.data.get("special_emitter"):
                continue
            self.draw_node(surf, b, n, ox, oy, n is b.hover_node)
        twin_cat_art.draw_overlays(surf, b, ox, oy, self.t)
        final_boss_ui.draw_world_overlays(surf, b, ox, oy, self.t)
        # BIND 命中 Boss 时 A 只发通用断链/眩晕；在 Boss 身上补一条明确的抗性提示。
        self.draw_bind_boss_feedback(surf, b, ox, oy)
        # OVERDUE 挂在目标身上：倒计时环和目标狂暴都在节点之上。
        self.draw_overdue_targets(surf, b, ox, oy, self.t)
        # REFSTORM 与第二层新 Boss（验证码主宰 / Grok）的节点上层表现
        refstorm_ui.draw_world(surf, b, ox, oy, self.t)
        new_bosses_ui.draw_overlay(surf, b, ox, oy, self.t)
        # 限时/核心破坏目标：核心目标的四角框、血条、护盾与锁态。
        objective_ui.draw_world(surf, b, ox, oy, self.t)
        # SPLITTER 分裂残骸：灰色展示树，不进入 graph
        debris = list(getattr(b, "split_debris", []))
        for i, d in enumerate(debris):
            gx = float(d.get("x", 0.0)) + ox
            gy = float(d.get("y", 0.0)) + oy
            gen = int(d.get("gen", 0) or 0)
            gr = 9 + (2 - gen) * 5
            pts = [(gx, gy - gr), (gx + gr * 0.85, gy), (gx, gy + gr),
                   (gx - gr * 0.85, gy)]
            pygame.draw.polygon(surf, with_alpha((124, 124, 132),
                                                 60 + (i % 4) * 32), pts, 1)
        # 子弹；时停期间弹道被 A 冻结，补上青色的冻结指示。
        frozen = float(getattr(b, "timestop_t", 0.0) or 0.0) > 0.0
        refstorm_boss = refstorm_ui.boss_of(b)
        for p in b.projectiles:
            x, y = p.x + ox, p.y + oy
            is_necro = bool(getattr(p, "necro", False)) and not getattr(p, "praise", False)
            if is_necro:
                # 坏死弹专属高辨识视觉：深绯红故障光晕 + 尖刺菱形核心 + 内部红叉 ×（呼应内存坏死格）+ 像素故障尾迹
                necro_hot = (255, 58, 128)
                necro_dark = (42, 6, 22)
                necro_edge = (255, 118, 168)
                pr = max(10, int(p.r * 1.45))
                if not frozen:
                    tx1, ty1 = x - p.vx * 0.028, y - p.vy * 0.028
                    tx2, ty2 = x - p.vx * 0.062, y - p.vy * 0.062
                    pygame.draw.line(surf, (158, 20, 68),
                                     (int(tx2), int(ty2)), (int(tx1), int(ty1)),
                                     max(3, int(pr * 0.75)))
                    pygame.draw.line(surf, necro_hot,
                                     (int(tx1), int(ty1)), (int(x), int(y)),
                                     max(4, int(pr * 1.1)))
                    # 尾迹故障小方块
                    jx = math.sin(self.t * 28.0 + x * 0.1) * 5.0
                    jy = math.cos(self.t * 24.0 + y * 0.1) * 5.0
                    pygame.draw.rect(surf, necro_edge,
                                     (int(tx1 + jx) - 3, int(ty1 + jy) - 3, 6, 6))
                pulse = 1.0 + 0.18 * math.sin(self.t * 14.0 + x * 0.05)
                glow(surf, x, y, pr * 5.2 * pulse, necro_hot, 0.72)
                # 外层旋转警示圈
                rot = self.t * 4.2
                ring_r = int(pr * 1.42 * pulse)
                pygame.draw.circle(surf, with_alpha(necro_hot, 195), (int(x), int(y)), ring_r, 2)
                # 8 点尖刺菱形轮廓
                pts = []
                for k in range(8):
                    ang = rot + k * (math.pi / 4.0)
                    rr = pr * (1.28 if k % 2 == 0 else 0.74)
                    pts.append((int(x + math.cos(ang) * rr), int(y + math.sin(ang) * rr)))
                pygame.draw.polygon(surf, necro_dark, pts)
                pygame.draw.polygon(surf, necro_edge, pts, 2)
                # 核心醒目红色 × 标记（与内存坏死格强关联）
                xr = max(4, int(pr * 0.56))
                pygame.draw.line(surf, (255, 92, 132), (int(x - xr), int(y - xr)),
                                 (int(x + xr), int(y + xr)), 3)
                pygame.draw.line(surf, (255, 92, 132), (int(x + xr), int(y - xr)),
                                 (int(x - xr), int(y + xr)), 3)
                blit_text(surf, "坏死", (int(x), int(y - ring_r - 10)), 11,
                          (255, 136, 174), bold=True, anchor="center", shadow=1)
            else:
                if not frozen:
                    # 锥形高能弹道尾迹：比零散小点更具速度感与可读性
                    tx1 = x - p.vx * 0.022
                    ty1 = y - p.vy * 0.022
                    tx2 = x - p.vx * 0.044
                    ty2 = y - p.vy * 0.044
                    pygame.draw.line(surf, dim(p.color, 0.42),
                                     (int(tx2), int(ty2)), (int(tx1), int(ty1)),
                                     max(2, int(p.r * 0.7)))
                    pygame.draw.line(surf, mix(p.color, WHITE, 0.28),
                                     (int(tx1), int(ty1)), (int(x), int(y)),
                                     max(2, int(p.r * 1.15)))
                glow(surf, x, y, p.r * 4.8, p.color, 0.55)
                pygame.draw.circle(surf, mix(p.color, WHITE, 0.35), (int(x), int(y)),
                                   p.r)
                pygame.draw.circle(surf, WHITE, (int(x), int(y)), max(1, p.r // 2))
            if frozen:
                pygame.draw.circle(surf, with_alpha(CYAN, 210),
                                   (int(x), int(y)), int(p.r) + 5, 2)
                pygame.draw.line(surf, with_alpha((205, 244, 255), 190),
                                 (int(x), int(y) + int(p.r) + 8),
                                 (int(x), int(y) + int(p.r) + 15), 2)
            if refstorm_boss is not None:
                refstorm_ui.draw_bullet_overlay(
                    surf, b, p, x, y, self.t, boss=refstorm_boss)
            twin_cat_art.draw_bullet_overlay(surf, b, p, x, y, self.t)
        # 特效
        b.fx.draw_world(surf, (ox, oy))
        draw_rings(surf, b.fx, (ox, oy))
        draw_sparks(surf, b.fx, (ox, oy))
        enemy_fx = getattr(b.fx, "enemy_fx", None)
        if enemy_fx is not None:
            enemy_fx.draw_world(surf, b, ox, oy)
        draw_floaters(surf, b.fx, (ox, oy))
        # 玩家
        self.draw_player(surf, b, ox, oy)

    def draw_zones(self, surf, b, ox, oy, t):
        """持久区域：CORRODE 腐化力场 / STASIS 断点陷阱，以及目标身上的【悬垂】标记。"""
        for z in getattr(b, "area_zones", []):
            if z.get("kind") == "stasis":
                self._draw_zone(surf, z, ox, oy, t, "BREAKPOINT", 6.0,
                                z.get("color", PURPLE))
            else:
                self._draw_zone(surf, z, ox, oy, t, "CORRODE", 4.0,
                                z.get("color", PURPLE))
        for n in getattr(b.graph, "nodes", ()):
            if not n.alive or not n.hostile:
                continue
            dt_mark = float(n.data.get("dangling_t", 0.0) or 0.0)
            if dt_mark > 0.0:
                sx, sy = n.x + ox, n.y + oy
                r = max(12.0, float(self._node_vis_r(b, n))) + 9.0
                dashed_circle(surf, CYAN, sx, sy, r, 7, 5, 2, 185)
                blit_text(surf, "悬垂 Ø", (sx, sy - r - 6), 11, CYAN,
                          bold=True, anchor="midbottom", shadow=1)

    def draw_overdue_targets(self, surf, b, ox, oy, t):
        """OVERDUE：目标身上的 5 秒环/数字，以及仅目标的狂暴视觉。"""
        blasts = [z for z in getattr(b, "delayed_blasts", [])
                  if z.get("kind") == "overdue"]
        if not blasts:
            return
        rage_drawn = set()
        for z in blasts:
            target = z.get("target")
            alive = target is not None and getattr(target, "alive", False)
            if alive:
                x, y = target.x, target.y
                r = max(8.0, float(self._node_vis_r(b, target)))
            else:
                x, y = float(z.get("x", 0.0)), float(z.get("y", 0.0))
                r = 26.0
            sx, sy = x + ox, y + oy
            remain = max(0.0, float(z.get("t", 0.0)))
            frac = clamp(remain / 5.0, 0.0, 1.0)
            ring_r = r + 15
            glow(surf, sx, sy, ring_r * 2.1, GOLD, 0.04 + 0.04 * frac)
            rect = pygame.Rect(int(sx - ring_r), int(sy - ring_r),
                               int(ring_r * 2), int(ring_r * 2))
            pygame.draw.arc(surf, GOLD, rect, -math.pi / 2,
                            -math.pi / 2 + frac * math.tau, 3)
            pygame.draw.circle(surf, GOLD, (int(round(sx)),
                                             int(round(sy - ring_r))), 3)
            blit_text(surf, "OVERDUE %.1fs" % remain,
                      (sx, sy - ring_r - 8), 12, GOLD,
                      anchor="midbottom", mono=True, shadow=1)
            if (alive and target.data.get("enrage_t", 0) > 0
                    and id(target) not in rage_drawn):
                rage_drawn.add(id(target))
                pulse = 0.5 + 0.5 * math.sin(t * 7.0)
                glow(surf, sx, sy, r * 2.4, (255, 90, 55), 0.08 + 0.08 * pulse)
                dashed_circle(surf, (255, 96, 64), sx, sy, r + 11, 6, 5, 2,
                              int(110 + 90 * pulse))
                blit_text(surf, "RAGE +20% DMG / +40% SPD",
                          (sx, sy + r + 40), 10, (255, 132, 90),
                          anchor="midtop", mono=True, shadow=1)

    def _draw_zone(self, surf, z, ox, oy, t, label, max_t, col):
        radius = max(4, int(round(float(z.get("radius", 0)))))
        pad = 4
        c = radius + pad
        size = radius * 2 + pad * 2
        # 缓存静态底雾与虚线框，减少战斗中区域每帧分配
        zcache = getattr(self, "_zone_base_cache", None)
        if zcache is None:
            zcache = self._zone_base_cache = {}
        zkey = (radius, tuple(col[:3]))
        base = zcache.get(zkey)
        if base is None:
            base = pygame.Surface((size, size), pygame.SRCALPHA)
            pygame.draw.circle(base, with_alpha(col, 22), (c, c), radius)
            pygame.draw.circle(base, with_alpha(col, 34), (c, c), int(radius * 0.72))
            dashed_circle(base, col, c, c, radius - 2, 11, 7, 2, 185)
            if pygame.display.get_surface() is not None:
                try:
                    base = base.convert_alpha()
                except Exception:
                    pass
            if len(zcache) > 32:
                zcache.clear()
            zcache[zkey] = base
        cx = int(round(z["x"] + ox))
        cy = int(round(z["y"] + oy))
        lx = cx - c
        ly = cy - c
        surf.blit(base, (lx, ly))
        remain = max(0.0, float(z.get("t", 0.0)))
        frac = clamp(remain / max_t, 0.0, 1.0)
        arc_r = max(4, radius - 9)
        rect = pygame.Rect(cx - arc_r, cy - arc_r, arc_r * 2, arc_r * 2)
        pygame.draw.arc(surf, col, rect,
                        -math.pi / 2, -math.pi / 2 + frac * math.tau, 3)
        for k in range(2):
            a0 = (t * 0.65 + k * math.pi) % math.tau
            pygame.draw.arc(surf, mix(col, WHITE, 0.35), rect, a0, a0 + 0.65, 2)
        for i in range(9):
            ang = i * 2.399 + (t * 0.38 if i % 2 else -t * 0.30)
            dist = radius * (0.16 + 0.68 * ((i * 37) % 9) / 8.0)
            bx = cx + math.cos(ang) * dist
            by = cy + math.sin(ang) * dist
            br = max(2, (i % 3) + 1)
            pygame.draw.circle(surf, mix(col, WHITE, 0.20),
                               (int(bx), int(by)), br, 1)
        T.txt(surf, label, (cx, ly - 6), 9,
              col, anchor="midbottom", mono=True, alpha=205)

    def _pixel_dash(self, surf, color, pts, dash, gap, width):
        """沿折线画像素风虚线（平头，无发光）。"""
        on = True
        remain = float(dash)
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            seg = math.hypot(bx - ax, by - ay)
            if seg <= 0:
                continue
            ux, uy = (bx - ax) / seg, (by - ay) / seg
            pos = 0.0
            while pos < seg:
                step = min(remain, seg - pos)
                if on:
                    pygame.draw.line(surf, color,
                                     (ax + ux * pos, ay + uy * pos),
                                     (ax + ux * (pos + step),
                                      ay + uy * (pos + step)), width)
                pos += step
                remain -= step
                if remain <= 0:
                    on = not on
                    remain = float(dash) if on else float(gap)

    def draw_edge(self, surf, b, e, ox, oy):
        pts = [(x + ox, y + oy) for x, y in e.points(20)]
        gate_locked = bool(getattr(e, "gate_lock", False))
        col = GOLD if gate_locked else e.color
        bind = (e.src is b.player_node and e.dst.alive
                and bool(e.dst.data.get("bind_active")))
        if bind:
            col = GREEN
        functional = application_ui.edge_style(e)
        if functional is not None:
            col = functional[1]
        ref_layer = (e.kind == STRONG and getattr(e, "dst", None) is not None
                     and e.dst.data.get("boss") == "refstorm"
                     and e.src is not b.player_node)
        if ref_layer:
            col = refstorm_ui.LINK_COLOR
        weak = e.kind == WEAK
        hovered = e is getattr(b, "hover_edge", None)
        hardlink = e.kind == STRONG and functional is None
        if hardlink:
            # 正式硬链：双轨 + 导流箭头；终点箭头和锁/状态标记仍按下文补。
            hardlink_ui.draw_hardlink(
                surf, b, e, pts, col, ox=ox, oy=oy, hovered=hovered,
                held=(e.src is b.player_node and e.kind == STRONG),
                gate_locked=gate_locked, binding=bind, t_now=self.t)
        elif weak:
            if hovered:
                hardlink_ui.draw_hover_aura(surf, pts, col, width=2)
            # 弱引用：稀疏短虚线 + 更暗的色
            self._pixel_dash(surf, dim(col, 0.50), pts, 5, 7, 2)
        else:
            if hovered:
                hardlink_ui.draw_hover_aura(surf, pts, col, width=3)
            # 强引用：像素虚线 + 方块流动点，与像素小怪统一
            held = e.src is b.player_node and e.kind == STRONG
            self._pixel_dash(surf, dim(col, 0.80), pts, 11, 7,
                             4 if held else 3)
            speed = 0.34 if held else 0.22
            for k in range(2):
                phase = (b.time * speed + k / 2.0 + e.flow) % 1.0
                f = phase * (len(pts) - 1)
                i = min(int(f), len(pts) - 2)
                t = f - i
                px = pts[i][0] * (1 - t) + pts[i + 1][0] * t
                py = pts[i][1] * (1 - t) + pts[i + 1][1] * t
                pygame.draw.rect(surf, mix(col, WHITE, 0.55),
                                 (int(px) - 2, int(py) - 2, 5, 5))
        if not hardlink:
            # 旧弱引用/功能边箭头：实心小三角，不发光。
            ax, ay = pts[-1]
            bx, by = pts[-2]
            ang = math.atan2(ay - by, ax - bx)
            tipx = e.dst.x + ox - math.cos(ang) * (e.dst.r + 4)
            tipy = e.dst.y + oy - math.sin(ang) * (e.dst.r + 4)
            left = (tipx - math.cos(ang - 0.55) * 9,
                    tipy - math.sin(ang - 0.55) * 9)
            right = (tipx - math.cos(ang + 0.55) * 9,
                     tipy - math.sin(ang + 0.55) * 9)
            pygame.draw.polygon(surf, dim(col, 0.9),
                                [(tipx, tipy), left, right])
        if gate_locked:
            # 锁边用金色虚线，并在中段挂一把小锁，和普通强引用区分。
            mx, my = pts[len(pts) // 2]
            self._draw_chain_lock(surf, mx, my, col)
        if bind:
            mx, my = pts[len(pts) // 2]
            blit_text(surf, "BIND", (mx, my - 13), 11, GREEN,
                      anchor="midbottom", mono=True, shadow=1)
        if functional is not None:
            mx, my = pts[len(pts) // 2]
            blit_text(surf, functional[0], (mx, my - 13), 11, col,
                      anchor="midbottom", mono=True, shadow=1)

    def _draw_chain_lock(self, surf, x, y, col):
        """锁边中段的小锁图标；只用于 GATE 的手动/兜底锁边。"""
        cx, cy = int(round(x)), int(round(y))
        pygame.draw.rect(surf, (20, 16, 8),
                         (cx - 9, cy - 7, 18, 16), border_radius=3)
        pygame.draw.rect(surf, col, (cx - 9, cy - 7, 18, 16),
                         2, border_radius=3)
        pygame.draw.arc(surf, col, (cx - 6, cy - 14, 12, 14),
                        math.pi, math.tau, 2)
        pygame.draw.circle(surf, col, (cx, cy - 1), 2)
        pygame.draw.line(surf, col, (cx, cy + 1), (cx, cy + 5), 2)

    def draw_alias_bonds(self, surf, b, ox, oy):
        """直接复用 DANGLING 的 ALIAS 虚线 + ∞ 标记。"""
        for pool in b.aliases:
            members = [m for m in pool.members if m.alive]
            if len(members) < 2:
                continue
            pulse = 0.5 + 0.5 * math.sin(b.time * 4 + len(members))
            for m in members:
                glow(surf, m.x + ox, m.y + oy, m.r * 2.4, MAGENTA,
                     0.22 + 0.10 * pulse)
            for i in range(len(members)):
                for j in range(i + 1, len(members)):
                    a, c = members[i], members[j]
                    dashed_line(surf, MAGENTA,
                                (a.x + ox, a.y + oy),
                                (c.x + ox, c.y + oy), 4, 6, 1,
                                alpha=int(70 + 60 * pulse))
                    mx = (a.x + c.x) / 2 + ox
                    my = (a.y + c.y) / 2 + oy
                    blit_text(surf, "∞", (mx, my), 16, MAGENTA,
                              anchor="center", bold=True)

    def _draw_split_chains(self, surf, b, ox, oy):
        """SPLITTER 展示链：存活子代用蓝线连灰色父代；死亡子代链变灰。"""
        for n in b.graph.nodes:
            if not n.alive or n.kind != "SPLITTER":
                continue
            gen = int(n.data.get("split_gen", 0) or 0)
            if gen < 1:
                continue
            px = n.data.get("split_parent_x")
            py = n.data.get("split_parent_y")
            if px is None or py is None:
                continue
            self._split_chain(surf, (px + ox, py + oy),
                              (n.x + ox, n.y + oy), n.r, CYAN, 190)
        for d in getattr(b, "split_debris", []):
            px = d.get("parent_x")
            py = d.get("parent_y")
            if px is None or py is None:
                continue
            gen = int(d.get("gen", 0) or 0)
            self._split_chain(surf, (float(px) + ox, float(py) + oy),
                              (float(d.get("x", 0.0)) + ox,
                               float(d.get("y", 0.0)) + oy),
                              9 + (2 - gen) * 5, (124, 124, 132), 150)

    def _split_chain(self, surf, a, b, dest_r, col, alpha):
        dashed_line(surf, col, a, b, 8, 7, 2, alpha=alpha)
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy) or 1.0
        ux, uy = dx / d, dy / d
        tip = (b[0] - ux * (dest_r + 4), b[1] - uy * (dest_r + 4))
        left = (tip[0] - ux * 10 - uy * 5, tip[1] - uy * 10 + ux * 5)
        right = (tip[0] - ux * 10 + uy * 5, tip[1] - uy * 10 - ux * 5)
        pygame.draw.polygon(surf, with_alpha(col, alpha), [tip, left, right])
    def draw_aim(self, surf, b, ox, oy, mouse):
        if not b.aim:
            if b.edge_drag:
                mx, my = mouse
                pygame.draw.line(surf, with_alpha(CYAN, 130), b.edge_drag,
                                 (mx, my), 2)
            return
        card = b.aim["card"]
        col = card.color
        mx, my = mouse
        if card.d["target"] == "two" and b.aim.get("src"):
            src = b.aim["src"]
            a = (src.x + ox, src.y + oy)
            pygame.draw.line(surf, with_alpha(col, 160), a, (mx + ox, my + oy), 2)
            pygame.draw.circle(surf, col, (int(src.x + ox), int(src.y + oy)),
                               self._node_vis_r(b, src) + 8, 2)
        elif card.d["target"] == "edge" and b.edge_drag:
            path = list(b.slash) or [b.edge_drag]
            if not path or path[-1] != (mx, my):
                path.append((mx, my))
            pts = [(int(x + ox), int(y + oy)) for x, y in path]
            if len(pts) > 1:
                pygame.draw.lines(surf, with_alpha(col, 120), False, pts, 9)
                pygame.draw.lines(surf, with_alpha(col, 220), False, pts, 3)
            count = 2 if card.key == "SLICE" else 1
            for e in b.edges_on_path(path)[:count]:
                hardlink_ui.draw_target_overlay(surf, e, ox, oy)
        elif card.d["target"] == "area":
            radius = _AREA_RADII.get(card.key, world_px(150))
            pygame.draw.circle(surf, with_alpha(col, 70), (int(mx + ox), int(my + oy)),
                               radius, 2)
            # 圆心十字，帮助在 2K 下确认落点
            cx, cy = int(mx + ox), int(my + oy)
            pygame.draw.line(surf, with_alpha(col, 160), (cx - 8, cy), (cx + 8, cy), 2)
            pygame.draw.line(surf, with_alpha(col, 160), (cx, cy - 8), (cx, cy + 8), 2)
        elif card.d["target"] in ("node", "two"):
            n = b.node_at(mx, my)
            if n:
                pygame.draw.circle(surf, col, (int(n.x + ox), int(n.y + oy)),
                                   self._node_vis_r(b, n) + 8, 2)

    def draw_player(self, surf, b, ox, oy):
        """绘制 AI 娘自机；数据结构不是玩家。"""
        n = b.player_node
        girl = b.run.girl
        col = girl["color"]
        x, y = n.x + ox, n.y + oy
        R = 21
        # 脚下流派状态光环（超频金焰 / 断链青环 / 降质脉冲），不遮挡角色本体
        aura_col = None
        if int(getattr(b, "overclock_stacks", 0) or 0) > 0:
            aura_col = AMBER
        elif float(getattr(b, "cascade_echo_t", 0.0) or 0.0) > 0.0:
            aura_col = TEAL
        elif float(getattr(b, "bitcrush_t", 0.0) or 0.0) > 0.0:
            aura_col = GOLD
        if aura_col is not None:
            ar = 32 + int(3 * math.sin(self.t * 6.0))
            glow(surf, x, y + 6, ar * 1.9, aura_col, 0.22)
            for k in range(3):
                a0 = self.t * 2.6 + k * (math.tau / 3.0)
                arect = pygame.Rect(int(x - ar), int(y + 6 - ar * 0.45),
                                    ar * 2, max(6, int(ar * 0.90)))
                pygame.draw.arc(surf, mix(aura_col, WHITE, 0.35), arect, a0, a0 + 0.85, 2)
        # 轨迹（柔和流光尾迹）
        self.trail.append((n.x, n.y))
        if len(self.trail) > 22:
            self.trail.pop(0)
        for i in range(1, len(self.trail)):
            a = i / float(len(self.trail))
            p0 = self.trail[i - 1]
            p1 = self.trail[i]
            pygame.draw.line(surf, mix((6, 10, 16), col, a * 0.72),
                             (int(p0[0] + ox), int(p0[1] + oy)),
                             (int(p1[0] + ox), int(p1[1] + oy)),
                             max(1, int(a * 4)))
        # 目标指示
        mx, my = b.mouse
        dx, dy = mx - x, my - y
        d = math.hypot(dx, dy) or 1
        if d > 24:
            ex, ey = x + dx / d * 30, y + dy / d * 30
            pygame.draw.line(surf, with_alpha(col, 70), (x, y), (ex, ey), 1)
            pygame.draw.circle(surf, with_alpha(col, 120),
                               (int(mx), int(my)), 4, 1)
        # 朝向 / 移动状态（决定用哪套动作帧）
        vx = getattr(n, "vx", 0.0)
        vy = getattr(n, "vy", 0.0)
        moving = math.hypot(vx, vy) > 40
        if moving:
            ax, ay = abs(vx), abs(vy)
            if ax > ay * 2.0:
                facing = "left" if vx < 0 else "right"
            elif ay > ax * 2.0:
                facing = "up" if vy < 0 else "down"
            else:
                # 斜向：横向分量够大就走 8 方向（±26.6° 以外算轴向）
                facing = ("up" if vy < 0 else "down") + \
                         ("_left" if vx < 0 else "_right")
            self._player_facing = facing
        else:
            facing = getattr(self, "_player_facing", "down")
        # 姿势：死亡 / 受击 / 出牌优先，其余按朝向与移动推导。
        # DeepSeek 的出牌动作轮询现有 stats["cards"]（BATTLE_CARD_CAST /
        # BATTLE_CARD_RELEASED 会 +1），纯表现、不参与结算。
        shoot = None
        if girl["id"] == "deepseek":
            shoot = self._deepseek_shoot_action(b)
        pose = None
        pose_t = None
        once = None
        if b.state == "dead" or getattr(b, "hp", 1.0) <= 0:
            die_t0 = getattr(self, "_die_t0", None)
            if die_t0 is None:
                die_t0 = self.t
                self._die_t0 = die_t0
            pose, pose_t, once = "die", self.t - die_t0, True
        elif getattr(b, "hurt_flash", 0.0) > 0:
            pose = "hurt"
            pose_t = max(0.0, 1.0 - b.hurt_flash)
            once = True
        elif shoot is not None:
            pose = "shoot"
            pose_t = shoot
            once = True
        else:
            self._die_t0 = None
        # 本体：AI 娘（动作帧，无光圈）
        # 无敌帧不再画白圈，改成角色本体闪烁，避免残影圈
        alpha = 255
        if b.iframe > 0:
            alpha = 110 + int(105 * (0.5 + 0.5 * math.sin(self.t * 34)))
        visual_scale = GIRL_BATTLE_SCALE * CHAR_VISUAL_SCALE
        # 小蓝鲸：三态来自 deepseek_art.whale_state(b)（#191 字段就绪前默认思考）。
        if (girl["id"] == "deepseek"
                and not (b.state == "dead" or getattr(b, "hp", 1.0) <= 0)):
            self._draw_deepseek_whale(surf, b, x, y, visual_scale)
        rim = any(other.alive and other.kind not in ("PLAYER", "ROOT")
                  and (other.x-n.x)**2 + (other.y-n.y)**2 < (105 + other.r)**2
                  for other in b.graph.nodes)
        ds_view = {} if girl["id"] == "deepseek" else None
        self.claude_copy_rect = None
        if girl["id"] == "claude" and claude_art.available():
            self.claude_copy_rect = claude_art.draw_actor(
                surf, b, x, y + 2, visual_scale, self.t, facing, moving,
                alpha, pose=pose, pose_t=pose_t, rim=rim)
        else:
            draw_girl(surf, x, y + 2, visual_scale, col,
                      girl["hair"], 0, self.t,
                      gid=girl["id"], facing=facing, moving=moving,
                      alpha=alpha, pose=pose, pose_t=pose_t, once=once,
                      info=ds_view, rim=rim)
        if ds_view is not None:
            dead = b.state == "dead" or getattr(b, "hp", 1.0) <= 0
            ds_view["facing"] = facing
            ds_view["hurt"] = bool(getattr(b, "hurt_flash", 0.0) > 0 or dead)
            ds_view["dead"] = bool(dead)
            ds_fx = getattr(b.fx, "deepseek_fx", None)
            if ds_fx is not None:
                ds_fx.draw_over(surf, b, ox, oy, ds_view)
        # COMPRESS 结束：战斗逻辑会把工作内存还 3 点；这里补一个结算表现。
        compressing = getattr(b, "compress_t", 0.0) > 0
        if getattr(self, "_compress_active", False) and not compressing:
            b.fx.add_text(x, y - 86, "WORK +3", CYAN, 18, 1.2)
            b.fx.add_ring(x, y, 8, 72, CYAN, 0.45, 2)
        self._compress_active = compressing
        # 玩家身上的临时状态：护盾气泡 / 持续回血上升的十字
        if getattr(b, "player_shield", 0.0) > 0:
            sr = 78
            scy = int(y - 55)
            pygame.draw.circle(surf, with_alpha(BLUE, 70), (int(x), scy),
                               sr, 2)
            frac = clamp(getattr(b, "player_shield_t", 0.0) / 5.0, 0.0, 1.0)
            srect = pygame.Rect(int(x) - sr, scy - sr, sr * 2, sr * 2)
            pygame.draw.arc(surf, with_alpha(BLUE, 235), srect,
                            -math.pi / 2, -math.pi / 2 + frac * math.tau, 4)
        if getattr(b, "regen_t", 0.0) > 0:
            for k in range(4):
                ph = (self.t * 1.15 + k * 0.26) % 1.0
                gx = x + (-58, -34, 34, 58)[k]
                gy = y - 18 - ph * 70
                a = int(180 * (1.0 - ph))
                if a > 6:
                    q = 6
                    pygame.draw.line(surf, with_alpha(TEAL, a),
                                     (gx - q, gy), (gx + q, gy), 2)
                    pygame.draw.line(surf, with_alpha(TEAL, a),
                                     (gx, gy - q), (gx, gy + q), 2)
        # 头顶手牌球：左=上一张，中=当前选中，右=下一张
        order = b.hand_order()
        orbs = [order[2][1], order[0][1], order[1][1]]
        spots = [(-46, -82), (0, -107), (46, -82)]
        for i, (card, (dx, dy)) in enumerate(zip(orbs, spots)):
            oxp, oyp = x + dx, y + dy
            if card is None:
                pygame.draw.circle(surf, (26, 34, 44), (int(oxp), int(oyp)),
                                   9, 1)
                continue
            c = card.color
            if i == 1:
                glow(surf, oxp, oyp, 36, c, 0.50)
                pygame.draw.circle(surf, c, (int(oxp), int(oyp)), 9)
                pygame.draw.circle(surf, (8, 7, 6), (int(oxp), int(oyp)), 4)
                rr = pygame.Rect(int(oxp - 15), int(oyp - 15), 30, 30)
                for (cx2, cy2, sx, sy) in ((rr.x, rr.y, 1, 1),
                                           (rr.right, rr.y, -1, 1),
                                           (rr.x, rr.bottom, 1, -1),
                                           (rr.right, rr.bottom, -1, -1)):
                    pygame.draw.line(surf, GOLD, (cx2, cy2),
                                     (cx2 + sx * 7, cy2), 2)
                    pygame.draw.line(surf, GOLD, (cx2, cy2),
                                     (cx2, cy2 + sy * 7), 2)
            else:
                pygame.draw.circle(surf, (8, 7, 6), (int(oxp), int(oyp)), 9)
                pygame.draw.circle(surf, dim(c, 0.75), (int(oxp), int(oyp)),
                                   9, 2)
        # 角色旁选中牌回声：像素标签，躲弹幕时不用低头。
        # Claude 的这一步提示与副本选择由 claude_ui 统一按连招状态绘制。
        if girl["id"] != "claude":
            sel = b.hand.slots[b.selected]
            if sel is not None:
                label = f"{sel.name} {sel.d['en']}"
                tw = T.txt_w(label, 8)
                pill = pygame.Rect(int(x - tw / 2 - 12), int(y - 194),
                                   tw + 24, 28)
                pygame.draw.rect(surf, (8, 7, 6), pill)
                pygame.draw.rect(surf, sel.color, pill, 1)
                pygame.draw.rect(surf, sel.color, (pill.x, pill.y, 3, pill.h))
                T.txt(surf, label, (pill.x + 12, pill.y + 6), 8, sel.color)
        if b.alias_pool:
            blit_text(surf, "ALIASED", (x, y - 186), 10, MAGENTA,
                      anchor="midtop", mono=True)
        blit_text(surf, girl["name"], (x, y + 24), 10, dim(col, 0.9),
                  anchor="midtop", mono=True)

    def _deepseek_shoot_action(self, b):
        """返回出牌动作的已播秒数；未在播返回 None。只读战斗状态。"""
        stats = getattr(b, "stats", None) or {}
        try:
            cards = int(stats.get("cards", 0))
        except (TypeError, ValueError):
            cards = 0
        if getattr(self, "_ds_cards_battle", None) is not b:
            self._ds_cards_battle = b
            self._ds_cards_seen = cards
            self._ds_shoot_t0 = None
        if cards > getattr(self, "_ds_cards_seen", cards):
            self._ds_shoot_t0 = self.t
        self._ds_cards_seen = cards
        t0 = getattr(self, "_ds_shoot_t0", None)
        if t0 is None:
            return None
        elapsed = self.t - t0
        if 0.0 <= elapsed < deepseek_art.pose_seconds("shoot"):
            return elapsed
        self._ds_shoot_t0 = None
        return None

    def _draw_deepseek_whale(self, surf, b, x, y, scale):
        """DeepSeek 身旁的小蓝鲸；缺素材时静默跳过。"""
        state = deepseek_art.whale_state(b)
        wx = getattr(b, "deepseek_whale_x", None)
        wy = getattr(b, "deepseek_whale_y", None)
        if wx is not None and wy is not None:
            # A 在战斗层维护世界坐标；这里只把世界坐标转成屏幕坐标。
            ox = x - b.player_node.x
            oy = y - b.player_node.y
            anchor = (int(round(wx + ox)), int(round(wy + oy)))
        else:
            # 旧战斗对象/缺状态时的兜底；新流程不应走到这里。
            bob = math.sin(self.t * 2.4) * (2.0 * scale)
            side = 1 if x + 160 * scale <= W else -1
            anchor = (int(round(x + side * 118 * scale)),
                      int(round(y + 4 - 10 * scale + bob)))
        height = max(20, int(round(132 * scale)))
        ds_fx = getattr(b.fx, "deepseek_fx", None)
        if ds_fx is not None:
            ds_fx.draw_under(surf, b, anchor, height)
        deepseek_art.draw_whale(
            surf, anchor, state=state,
            height=height)

    def _node_vis_r(self, b, n):
        """节点状态环的视觉半径；新 Boss 按正式帧外接框，碰撞 n.r 不变。"""
        if n.kind in new_bosses_ui.NEW_BOSS_ART_KINDS:
            art = new_bosses_ui.art_bounds(b, n)
            if art is not None:
                return art[0]
        return new_boss_art.visual_radius(n)

    def draw_node(self, surf, b, n, ox, oy, hover=False):
        x, y = n.x + ox, n.y + oy
        art = (new_bosses_ui.art_bounds(b, n)
               if n.kind in new_bosses_ui.NEW_BOSS_ART_KINDS else None)
        vis_r = art[0] if art is not None else new_boss_art.visual_radius(n)
        half_h = art[2] if art is not None else n.r
        if n.kind == "REF_ANCHOR":
            refstorm_ui.draw_anchor(surf, b, n, x, y, hover, self.t)
            return
        if twin_cat_art.draw_node(surf, b, n, x, y, hover, self.t):
            self._draw_special_node_overlays(surf, b, n, x, y)
            return
        if final_boss_art.draw_node(surf, b, n, x, y, hover, self.t):
            self._draw_special_node_overlays(surf, b, n, x, y)
            return
        enemy_fx = getattr(b.fx, "enemy_fx", None)
        col = NODE_COLOR.get(n.kind, DIM)
        if n.kind in application_ui.APP_KINDS:
            col = application_ui.color_of(n.kind)
        if n.kind == "REFSTORM":
            col = (refstorm_ui.BOSS_PHASE2_COLOR
                   if n.data.get("ref_phase2") else refstorm_ui.BOSS_COLOR)
        if n.hijacked if hasattr(n, "hijacked") else False:
            col = GREEN
        if n.data.get("bind_active"):
            col = GREEN
        base_col = col
        if n.hit_flash > 0:
            col = mix(col, WHITE, 0.65 * min(1.0, n.hit_flash))
        refstorm_art = (n.kind == "REFSTORM" and refstorm_ui.uses_art(n))
        if hover and not refstorm_art:
            pygame.draw.circle(surf, with_alpha(col, 110), (int(x), int(y)),
                               int(round(vis_r + 9)), 1)
        if (n.kind not in enemy_art.LEGACY_V06_KINDS
                and n.kind not in enemy_art.V06_COMMON_KINDS):
            glow(surf, x, y, vis_r * 2.6, col, 0.22)
        if enemy_fx is not None:
            enemy_fx.draw_under_node(surf, b, n, x, y)
        if final_boss_art.draw_echo(surf, b, n, x, y):
            pass
        elif new_bosses_ui.draw_battle_body(surf, b, n, x, y):
            pass
        # 旧敌人/四个新普通走 v06；三个新精英走 v09 正式图集，缺图回退 v06。
        elif n.kind in enemy_art.LEGACY_V06_KINDS and enemy_art.draw_v06_legacy(
                surf, n, x, y):
            pass
        elif (n.kind == "RUNNER"
              and enemy_art.draw_v06_common(
                  surf, n, x, y, angle=self._runner_facing(n, b))):
            pass
        elif (n.kind in enemy_art.V06_COMMON_KINDS
              and enemy_art.draw_v06_common(surf, n, x, y)):
            pass
        elif (n.kind in enemy_art.V06_ELITE_KINDS
              and enemy_art.draw_v06_new_elite(surf, n, x, y, battle=b)):
            pass
        elif n.kind == "ROOT":
            self.shape_root(surf, n, x, y, col, hover)
        elif n.kind == "MINION":
            self.shape_alloc(surf, n, x, y, col, hover)
        elif n.kind == "PYLON":
            self.shape_pylon(surf, n, x, y, col, hover)
        elif n.kind == "CYCLER":
            self.shape_cycler(surf, n, x, y, col, hover)
        elif n.kind == "ALLOCATOR":
            self.shape_alloc(surf, n, x, y, col, hover)
        elif n.kind == "WARD":
            self.shape_ward(surf, n, x, y, col, hover)
        elif n.kind == "GC_CORE":
            self.shape_boss(surf, n, x, y, col, hover)
        elif n.kind == "QUANTIZER":
            self.shape_quant(surf, n, x, y, col, hover)
        elif n.kind == "RUNNER":
            self.shape_runner(surf, n, x, y, col, hover, b)
        elif n.kind == "BRUTE":
            self.shape_brute(surf, n, x, y, col, hover, b)
        elif n.kind == "MARKSMAN":
            self.shape_marksman(surf, n, x, y, col, hover, b, ox, oy)
        elif n.kind == "SHORT":
            self.shape_short(surf, n, x, y, col, hover, b)
        elif n.kind == "SPLITTER":
            self.shape_splitter(surf, n, x, y, col, hover, b)
        elif n.kind == "GATE":
            self.shape_gate(surf, n, x, y, col, hover, b)
        elif n.kind == "LOH":
            self.shape_loh(surf, n, x, y, col, hover, b)
        elif n.kind == "REFSTORM":
            refstorm_ui.draw_boss(surf, b, n, x, y, hover, self.t)
        elif n.kind in application_ui.APP_KINDS:
            application_ui.draw_node(surf, b, n, x, y, hover, self.t)
        else:
            pygame.draw.circle(surf, dim(col, 0.3), (int(x), int(y)), n.r)
            pygame.draw.circle(surf, col, (int(x), int(y)), n.r, 2)
        if enemy_fx is not None:
            enemy_fx.draw_over_node(surf, b, n, x, y)
        if n.kind in enemy_art.V06_KINDS:
            self._draw_v06_overlay(surf, b, n, x, y, base_col, ox, oy)
        if n.kind in ("SPLITTER", "GATE", "LOH"):
            mk = vis_r * 0.95
            mx, my = x + mk, y - mk
            pygame.draw.polygon(surf, GOLD, [(mx, my - 6), (mx + 6, my),
                                             (mx, my + 6), (mx - 6, my)], 1)
        # 状态环
        if n.born_anim > 0 and n.kind != "ROOT":
            k = 1.0 - n.born_anim / 0.45
            pygame.draw.circle(surf, with_alpha(col, int(170 * (1 - k))),
                               (int(x), int(y)), int(vis_r * (0.5 + k * 1.7)), 2)
            glow(surf, x, y, vis_r * 2.2, col, 0.25 * (1 - k))
        if n.kind != "ROOT" and not refstorm_art:
            self.draw_refcount(surf, n, b.graph.refcount(n),
                               radius=vis_r + 9, ox=ox, oy=oy)
        if n.hit_flash > 0 and not refstorm_art:
            pygame.draw.circle(surf, with_alpha(WHITE, int(170 * n.hit_flash)),
                               (int(x), int(y)), int(vis_r + 2), 2)
            glow(surf, x, y, vis_r * 3, WHITE, 0.20 * n.hit_flash)
        if n.data.get("destructor") and not n.data.get("cast_stripped"):
            dashed_circle(surf, RED, x, y, vis_r + 7, 5, 4, 2, 180)
        if n.data.get("cut_immune") and not n.data.get("cast_stripped"):
            pygame.draw.circle(surf, with_alpha(WHITE, 100), (int(x), int(y)),
                               int(vis_r + 11), 1)
        if n.data.get("shield_t", 0) > 0:
            pygame.draw.circle(surf, with_alpha(BLUE, 190), (int(x), int(y)),
                               int(vis_r + 10), 2)
            pygame.draw.arc(surf, WHITE, (x - vis_r - 12, y - vis_r - 12,
                                          (vis_r + 12) * 2, (vis_r + 12) * 2),
                            -math.pi / 2, -math.pi / 2 + 1.2, 2)
        if n.data.get("weak_mark"):
            dashed_circle(surf, with_alpha(PURPLE, 180), x, y, vis_r + 6,
                          4, 5, 1, 180)
            blit_text(surf, "WEAK", (x, y - vis_r - 20), 10, PURPLE,
                      anchor="midtop", mono=True)
        if (n.data.get("marked") and n.hostile
                and n.kind not in ("ROOT", "FINAL_MARK", "FINAL_CURSOR")):
            # 金环 + 脉冲光 + 带底色的牌签，确保 P1 被标记敌人一眼可见。
            pulse = 0.5 + 0.5 * math.sin(self.t * 4.0)
            rr = vis_r + 12 + 2 * pulse
            glow(surf, x, y, vis_r * 3.2, GOLD, 0.16 + 0.10 * pulse)
            pygame.draw.circle(surf, with_alpha(GOLD, 225),
                               (int(x), int(y)), int(rr), 3)
            label = "BOSS P1 标记"
            tw = T.txt_w(label, 12, mono=True)
            # 若该节点同时是「核心目标」，将 P1 标记上移避开核心血条，避免文字重叠
            is_core = False
            try:
                is_core = bool(b.is_core_node(n))
            except Exception:
                is_core = False
            tag_y = int(y - vis_r - (106 if is_core else 58))
            tag = pygame.Rect(int(x - tw / 2 - 18), tag_y,
                              int(tw + 36), 29)
            pygame.draw.rect(surf, (34, 23, 9), tag, border_radius=5)
            pygame.draw.rect(surf, GOLD, tag, 2, border_radius=5)
            py = tag.centery
            pygame.draw.polygon(surf, GOLD, [
                (tag.x + 13, py - 5), (tag.x + 18, py),
                (tag.x + 13, py + 5), (tag.x + 8, py)])
            T.txt(surf, label, (tag.centerx + 6, tag.centery), 12, GOLD,
                  anchor="center", mono=True)
        if n.stun > 0:
            pygame.draw.arc(surf, AMBER, (x - vis_r - 6, y - vis_r - 6,
                                          (vis_r + 6) * 2, (vis_r + 6) * 2),
                            0, math.tau * min(1, n.stun / 3), 2)
        if n.hostile and n.kind != "ROOT":
            atk = n.timers.get("atk", 99)
            if 0 < atk < 0.45:
                k = 1 - atk / 0.45
                base_r = (refstorm_ui.BOSS_ART_RADIUS
                          if refstorm_art else vis_r)
                rr = base_r + 10 + k * 8
                pygame.draw.arc(surf, with_alpha(col, int(110 + 120 * k)),
                                (x - rr, y - rr, rr * 2, rr * 2),
                                -math.pi / 2, -math.pi / 2 + math.tau * k, 2)
        if b.graph.between(b.player_node, n, STRONG):
            pygame.draw.circle(surf, with_alpha(CYAN, 120), (int(x), int(y)),
                               int(vis_r + 5), 1)
        # 血条
        if n.kind == "REFSTORM":
            refstorm_ui.draw_local_info(surf, b, n, x, y)
        elif n.kind != "ROOT":
            w = max(38, vis_r * 2)
            r = pygame.Rect(x - w / 2,
                            y - (half_h + 18 if art is not None else vis_r + 16),
                            w, 4)
            pygame.draw.rect(surf, (30, 20, 26), r, border_radius=2)
            f = clamp(n.hp / max(1, n.max_hp), 0, 1)
            if f > 0:
                pygame.draw.rect(surf, mix(RED, GREEN, f),
                                 (r.x, r.y, max(1, int(r.w * f)), r.h),
                                 border_radius=2)
            rc = b.graph.refcount(n)
            if rc > 8:
                blit_text(surf, f"rc{rc}", (x, y + vis_r + 9), 10,
                          DIM, mono=True, anchor="midtop")
        if n.kind not in ("ROOT", "MINION", "PLAYER", "REFSTORM"):
            name_y = y + (half_h + 8 if art is not None else vis_r + 22)
            blit_text(surf, n.name, (x, name_y), 10, dim(col, 0.9),
                      anchor="midtop", shadow=1)
        self._draw_special_node_overlays(surf, b, n, x, y)
        if n.kind in application_ui.APP_KINDS:
            application_ui.draw_overlays(surf, b, n, x, y, self.t)

    def _draw_special_node_overlays(self, surf, b, n, x, y):
        art = (new_bosses_ui.art_bounds(b, n)
               if n.kind in new_bosses_ui.NEW_BOSS_ART_KINDS else None)
        vis_r = art[0] if art is not None else new_boss_art.visual_radius(n)
        if n.data.get("bind_active"):
            bind_t = max(0.0, float(n.data.get("bind_t", 0.0) or 0.0))
            glow(surf, x, y, vis_r * 2.4, GREEN, 0.18)
            pygame.draw.circle(surf, with_alpha(GREEN, 205),
                               (int(x), int(y)), int(vis_r + 8), 2)
            blit_text(surf, "BIND %.1fs" % bind_t,
                      (x, y - vis_r - 30), 11, GREEN,
                      anchor="midbottom", mono=True, shadow=1)
        ts = float(getattr(b, "timestop_t", 0.0) or 0.0)
        if ts > 0.0 and n.hostile:
            if n.data.get("boss") and ts <= float(getattr(b, "timestop_boss_cutoff", 1.7)):
                dashed_circle(surf, MAGENTA, x, y, vis_r + 10,
                              6, 4, 2, alpha=180)
                blit_text(surf, "BOSS RESIST",
                          (x, y - vis_r - 34), 10, MAGENTA,
                          anchor="midbottom", mono=True, shadow=1)
            else:
                dashed_circle(surf, CYAN, x, y, vis_r + 9,
                              7, 5, 2, alpha=185)
                # 小“冻结”竖线，和普通受击/眩晕环区分。
                for dx in (-5, 5):
                    pygame.draw.line(
                        surf, with_alpha((205, 244, 255), 190),
                        (int(x + dx), int(y - vis_r - 4)),
                        (int(x + dx), int(y - vis_r + 3)), 2)

    def draw_bind_boss_feedback(self, surf, b, ox, oy):
        """BIND 命中 Boss 时，A 用 toast 表示“不转化”；这里补 Boss 身上的抗性视觉。"""
        fx = getattr(b, "fx", None)
        card = getattr(fx, "last_cast_card", None)
        if getattr(card, "key", None) != "BIND":
            return
        if getattr(b, "toast_t", 0.0) <= 0.0:
            return
        if "Boss 不转化" not in (getattr(b, "toast_msg", "") or ""):
            return
        ms = getattr(fx, "last_cast_ms", None)
        if ms is None:
            return
        age = (pygame.time.get_ticks() - int(ms)) / 1000.0
        if age < 0.0 or age > 2.0:
            return
        boss = next((n for n in b.graph.nodes
                     if n.alive and n.data.get("boss")), None)
        if boss is None:
            return
        art = (new_bosses_ui.art_bounds(b, boss)
               if boss.kind in new_bosses_ui.NEW_BOSS_ART_KINDS else None)
        vis_r = art[0] if art is not None else boss.r
        x, y = boss.x + ox, boss.y + oy
        r = max(10, int(vis_r + 12))
        rect = pygame.Rect(int(x - r), int(y - r), r * 2, r * 2)
        for start in (0.35, 2.20, 4.05):
            pygame.draw.arc(surf, with_alpha(MAGENTA, 220), rect,
                            start, start + 1.05, 3)
        blit_text(surf, "BIND RESIST", (x, y - vis_r - 38),
                  13, MAGENTA, anchor="midbottom", mono=True, shadow=1)
        blit_text(surf, "CHAIN BREAK", (x, y - vis_r - 22),
                  9, AMBER, anchor="midbottom", mono=True, shadow=1)

    # ------------------------------------------------------------ 形状

    def shape_root(self, surf, n, x, y, col, hov):
        """DANGLING shape_root：菱形作用域 + {}。"""
        r = n.r
        pts = [(x, y - r * 0.7), (x + r * 0.7, y),
               (x, y + r * 0.7), (x - r * 0.7, y)]
        pygame.draw.polygon(surf, (14, 18, 24), pts)
        pygame.draw.polygon(surf, col, pts, 1)
        blit_text(surf, "{}", (x, y), 9, col, anchor="center", mono=True)

    def shape_minion(self, surf, n, x, y, col, hov):
        r = n.r * 1.22
        glow(surf, x, y, r * 1.9, col, 0.16)
        pygame.draw.circle(surf, (20, 14, 18), (int(x), int(y)), int(r))
        pygame.draw.circle(surf, mix(col, WHITE, 0.25),
                           (int(x), int(y)), int(r), 3)
        pygame.draw.circle(surf, dim(col, 0.5), (int(x), int(y)),
                           max(2, int(r * 0.58)), 1)
        pygame.draw.circle(surf, col, (int(x), int(y)), max(2, int(r * 0.26)))
        pygame.draw.circle(surf, WHITE, (int(x), int(y)), max(1, int(r * 0.09)))

    def shape_sentinel(self, surf, n, x, y, col, hov):
        r = n.r * 1.15
        pts = hex_points(x, y, r, math.pi / 6 + math.sin(n.spin) * 0.04)
        glow(surf, x, y, r * 2.1, col, 0.18)
        pygame.draw.polygon(surf, (26, 20, 12), pts)
        pygame.draw.polygon(surf, mix(col, WHITE, 0.18), pts, 3)
        inner = hex_points(x, y, r * 0.58, -n.spin * 0.35)
        pygame.draw.polygon(surf, dim(col, 0.55), inner, 1)
        for i in range(3):
            a = math.pi / 2 + i * math.tau / 3 + n.spin * 0.5
            pygame.draw.line(surf, col, (x, y),
                             (x + math.cos(a) * r * 0.72,
                              y + math.sin(a) * r * 0.72), 2)
        pygame.draw.circle(surf, mix(col, WHITE, 0.4), (int(x), int(y)), 4)

    def shape_pylon(self, surf, n, x, y, col, hov):
        r = n.r * 1.18
        pts = [(x, y - r), (x + r * 0.9, y + r * 0.7),
               (x - r * 0.9, y + r * 0.7)]
        glow(surf, x, y, r * 1.8, col, 0.16)
        pygame.draw.polygon(surf, (26, 12, 22), pts)
        pygame.draw.polygon(surf, mix(col, WHITE, 0.18), pts, 3)
        pygame.draw.line(surf, dim(col, 0.8), (x, y - r * 0.4),
                         (x, y + r * 0.4), 3)
        pygame.draw.line(surf, dim(col, 0.45), (x - r * 0.5, y + r * 0.55),
                         (x + r * 0.5, y + r * 0.55), 1)

    def shape_cycler(self, surf, n, x, y, col, hov):
        r = n.r * 1.15
        glow(surf, x, y, r * 1.9, col, 0.16)
        pygame.draw.circle(surf, (18, 14, 26), (int(x), int(y)), int(r))
        pygame.draw.circle(surf, mix(col, WHITE, 0.15),
                           (int(x), int(y)), int(r), 3)
        a = n.spin * 1.7
        pygame.draw.circle(surf, col, (int(x + math.cos(a) * r * 0.45),
                                        int(y + math.sin(a) * r * 0.45)), 4)
        pygame.draw.circle(surf, dim(col, 0.8),
                           (int(x + math.cos(a + math.pi) * r * 0.45),
                            int(y + math.sin(a + math.pi) * r * 0.45)), 4)
        pygame.draw.arc(surf, dim(col, 0.55),
                        (x - r * 0.7, y - r * 0.7, r * 1.4, r * 1.4),
                        a, a + 2.4, 2)

    def shape_alloc(self, surf, n, x, y, col, hov):
        r = n.r * 1.16
        pts = [(x, y - r), (x + r, y), (x, y + r), (x - r, y)]
        glow(surf, x, y, r * 1.9, col, 0.16)
        pygame.draw.polygon(surf, (12, 22, 22), pts)
        pygame.draw.polygon(surf, mix(col, WHITE, 0.15), pts, 3)
        pygame.draw.line(surf, col, (x - r * 0.35, y),
                         (x + r * 0.35, y), 3)
        pygame.draw.line(surf, col, (x, y - r * 0.35),
                         (x, y + r * 0.35), 3)
        pygame.draw.circle(surf, dim(col, 0.6), (int(x), int(y)),
                           max(2, int(r * 0.12)), 1)

    def shape_ward(self, surf, n, x, y, col, hov):
        self.shape_pylon(surf, n, x, y, col, hov)
        r = n.r
        pygame.draw.arc(surf, with_alpha(col, 130),
                        (x - r * 0.8, y - r * 0.8, r * 1.6, r * 1.6),
                        -0.4, 2.2, 1)

    def shape_bomb(self, surf, n, x, y, col, hov):
        r = n.r * 1.18
        pulse = 0.5 + 0.5 * math.sin(n.spin * 5)
        pts = hex_points(x, y, r, math.pi / 6)
        glow(surf, x, y, r * 2.0, GOLD, 0.2 + 0.2 * pulse)
        pygame.draw.polygon(surf, (26, 22, 10), pts)
        pygame.draw.polygon(surf, mix(GOLD, WHITE, pulse * 0.4), pts, 3)
        pygame.draw.circle(surf, mix(GOLD, WHITE, pulse),
                           (int(x), int(y)), max(3, int(4 + pulse * 4)))
        for i in range(4):
            a = n.spin + i * math.tau / 4
            pygame.draw.line(surf, dim(GOLD, 0.7),
                             (x + math.cos(a) * r * 0.55,
                              y + math.sin(a) * r * 0.55),
                             (x + math.cos(a) * r * 0.9,
                              y + math.sin(a) * r * 0.9), 2)

    def shape_eraser(self, surf, n, x, y, col, hov):
        """DANGLING shape_eraser：抖动脏对象。"""
        r = n.r * 1.14
        jx = random.uniform(-1.4, 1.4)
        jy = random.uniform(-1.4, 1.4)
        glow(surf, x, y, r * 1.9, col, 0.16)
        pygame.draw.circle(surf, (20, 12, 14),
                           (int(x + jx), int(y + jy)), int(r))
        pygame.draw.circle(surf, dim(col, 0.65),
                           (int(x + jx), int(y + jy)), int(r), 1)
        for i in range(5):
            a0 = n.spin + i * 1.26
            pygame.draw.arc(surf, dim(col, 0.85),
                            (x - r + jx, y - r + jy, r * 2, r * 2),
                            a0, a0 + 0.75, 3)
        blit_text(surf, "??", (x + jx, y + jy), 16, col,
                  anchor="center", mono=True, bold=True)

    def shape_quant(self, surf, n, x, y, col, hov):
        self.shape_core(surf, n, x, y, col, hov, scale=0.8)

    def shape_boss(self, surf, n, x, y, col, hov):
        self.shape_core(surf, n, x, y, col, hov, scale=1.0)

    def shape_core(self, surf, n, x, y, col, hov, scale=1.0):
        """DANGLING shape_core：八边形双层环 + 8 根刻度。"""
        r = n.r * scale * 1.12
        rot = n.spin * 0.5
        pts = hex_points(x, y, r, rot, 8)
        pygame.draw.polygon(surf, (26, 12, 22), pts)
        pygame.draw.polygon(surf, mix(col, WHITE, 0.15), pts, 3)
        pts2 = hex_points(x, y, r * 0.62, -rot * 1.6, 8)
        pygame.draw.polygon(surf, dim(col, 0.8), pts2, 2)
        pygame.draw.circle(surf, mix(col, WHITE, 0.35),
                           (int(x), int(y)), int(r * 0.22))
        for i in range(8):
            a = rot + i * math.tau / 8
            pygame.draw.line(surf, dim(col, 0.6),
                             (x + math.cos(a) * r * 1.05,
                              y + math.sin(a) * r * 1.05),
                             (x + math.cos(a) * r * 1.18,
                              y + math.sin(a) * r * 1.18), 2)
        glow(surf, x, y, r * 2.7, col, 0.38)

    # ------------------------------------------------------------ UI

    def draw_refcount(self, surf, n, rc, radius=None, ox=0, oy=0):
        """直接复用 DANGLING 的 refcount 环。"""
        if n.stun > 0:
            return
        r = radius if radius is not None else n.r + 9
        if rc <= 0:
            seg = 14
            for i in range(seg):
                a0 = i * math.tau / seg
                a1 = a0 + math.tau / seg * 0.45
                pygame.draw.line(surf, with_alpha(RED, 190),
                                 (n.x + ox + math.cos(a0) * r,
                                  n.y + oy + math.sin(a0) * r),
                                 (n.x + ox + math.cos(a1) * r,
                                  n.y + oy + math.sin(a1) * r), 1)
            return
        show = min(rc, 8)
        for i in range(8):
            if i >= show:
                break
            a0 = -math.pi / 2 + i * math.tau / 8 + 0.07
            a1 = a0 + math.tau / 8 - 0.14
            pts = [(n.x + ox + math.cos(a0 + (a1 - a0) * k / 4) * r,
                    n.y + oy + math.sin(a0 + (a1 - a0) * k / 4) * r)
                   for k in range(5)]
            pygame.draw.lines(surf, CYAN, False, pts, 2)
        if rc > 8:
            blit_text(surf, f"{rc}", (n.x + ox + r + 8, n.y + oy - 6), 10, CYAN, mono=True)

    # ------------------------------------------------------------ v0.6 运行时敌人
    def _enemy_aim_point(self, n, b, key):
        """读取 A 存的瞄准/冲刺目标；旧状态没写时退回玩家当前位置。"""
        px, py = n.data.get(key + "_x"), n.data.get(key + "_y")
        if px is None or py is None:
            p = getattr(b, "player_node", None)
            if p is None:
                return n.x, n.y
            return p.x, p.y
        try:
            return float(px), float(py)
        except (TypeError, ValueError):
            return n.x, n.y

    def _runner_facing(self, n, b):
        """疾行体箭头朝向：冲刺时随速度，前摇/待机时随目标。"""
        vx = float(n.data.get("dash_vx", 0.0) or 0.0)
        vy = float(n.data.get("dash_vy", 0.0) or 0.0)
        if abs(vx) + abs(vy) > 0.01:
            return math.atan2(vy, vx)
        tx, ty = self._enemy_aim_point(n, b, "dash")
        return math.atan2(ty - n.y, tx - n.x)

    def _draw_v06_overlay(self, surf, b, n, x, y, col, ox, oy):
        """v06 图集上的专属叠层；全部只读战斗状态，不推进计时。"""
        if n.kind == "RUNNER":
            self._overlay_runner(surf, b, n, x, y, col, ox, oy)
        elif n.kind == "BRUTE":
            self._overlay_brute(surf, b, n, x, y, col, ox, oy)
        elif n.kind == "MARKSMAN":
            self._overlay_marksman(surf, b, n, x, y, col, ox, oy)
        elif n.kind == "SHORT":
            self._overlay_short(surf, b, n, x, y, col)
        elif n.kind == "SPLITTER":
            gen = int(n.data.get("split_gen", 0) or 0)
            blit_text(surf, "GEN%d" % gen, (x, y - new_boss_art.visual_radius(n) - 30), 10, col,
                      anchor="midtop", mono=True)
        elif n.kind == "GATE":
            locks = enemy_art.v06_gate_locks(n, b)
            pct = (0, 30, 80)[locks]
            lcol = GOLD if locks else GREEN
            blit_text(surf, "LOCK %d/2  %d%%" % (locks, pct),
                      (x, y - new_boss_art.visual_radius(n) - 30), 10, lcol,
                      anchor="midtop", mono=True)
        elif n.kind == "LOH":
            self._overlay_loh(surf, b, n, x, y, col, ox, oy)

    def _overlay_runner(self, surf, b, n, x, y, col, ox, oy):
        """疾行体：前摇方向虚线 + 冲刺暗残影 + 接触箭尖亮。"""
        r = n.r
        ux, uy = self._direction(n, b, "dash")
        if float(n.data.get("dash_windup", 0.0) or 0.0) > 0.0:
            x0, y0 = x + ux * r * 1.25, y + uy * r * 1.25
            for k in range(4):
                a0 = 0.12 + k * 0.20
                a1 = a0 + 0.10
                p0 = (x0 + ux * r * 5 * a0, y0 + uy * r * 5 * a0)
                p1 = (x0 + ux * r * 5 * a1, y0 + uy * r * 5 * a1)
                pygame.draw.line(surf, with_alpha(col, 145), p0, p1, 2)
            tip = (x0 + ux * r * 1.9, y0 + uy * r * 1.9)
            pygame.draw.circle(surf, with_alpha(col, 150),
                               (int(tip[0]), int(tip[1])), 3)
        if float(n.data.get("dash_t", 0.0) or 0.0) > 0.0:
            vx = float(n.data.get("dash_vx", 0.0) or 0.0)
            vy = float(n.data.get("dash_vy", 0.0) or 0.0)
            if abs(vx) + abs(vy) > 0.01:
                d = math.hypot(vx, vy) or 1.0
                ux, uy = vx / d, vy / d
            px, py = -uy, ux
            for k in (1, 2):
                back = r * (0.9 + k * 0.55)
                off = r * 0.32 * (1 if k == 1 else -1)
                a = (x - ux * back + px * off, y - uy * back + py * off)
                e = (x - ux * (back + r * 0.9) + px * off,
                     y - uy * (back + r * 0.9) + py * off)
                pygame.draw.line(surf, with_alpha(dim(col, 0.70),
                                                  100 - k * 28), a, e, 2)
        if (float(n.data.get("dash_t", 0.0) or 0.0) > 0.0
                and n.data.get("dash_hit")):
            tipx, tipy = x + ux * r * 1.2, y + uy * r * 1.2
            glow(surf, tipx, tipy, r * 0.8, WHITE, 0.75)
            pygame.draw.circle(surf, WHITE, (int(tipx), int(tipy)), 3)

    def _direction(self, n, b, key):
        tx, ty = self._enemy_aim_point(n, b, key)
        dx, dy = tx - n.x, ty - n.y
        d = math.hypot(dx, dy)
        if d < 0.001:
            p = getattr(b, "player_node", None)
            if p is not None:
                dx, dy = p.x - n.x, p.y - n.y
                d = math.hypot(dx, dy)
        if d < 0.001:
            return 0.0, 1.0
        return dx / d, dy / d

    def _overlay_brute(self, surf, b, n, x, y, col, ox, oy):
        """重装体：蓄力两条轨迹 + 实际冲刺距离 + 冲撞残影 + 撞墙眩晕。"""
        r = n.r
        ux, uy = self._direction(n, b, "charge")
        wind = float(n.data.get("charge_windup", 0.0) or 0.0)
        if wind > 0.0:
            speed = float(getattr(BC, "BRUTE_CHARGE_SPEED", 300.0))
            dur = float(getattr(BC, "BRUTE_CHARGE_DURATION", 0.55))
            length = max(r * 2.0, BC.wf(speed) * dur)
            ex, ey = x + ux * length, y + uy * length
            # 两条轨迹从宽肩内侧向前收拢，表示实际冲撞距离。
            sx, sy = -uy, ux
            for side in (-1, 1):
                a = (x + ux * r * 0.35 + sx * r * 0.58 * side,
                     y + uy * r * 0.35 + sy * r * 0.58 * side)
                z = (ex + sx * r * 0.18 * side, ey + sy * r * 0.18 * side)
                dashed_line(surf, RED, a, z, 9, 7, 2, alpha=145)
            pygame.draw.line(surf, with_alpha(RED, 150),
                             (ex - sx * r * 0.30, ey - sy * r * 0.30),
                             (ex + sx * r * 0.30, ey + sy * r * 0.30), 3)
            blit_text(surf, "CHARGE", (x, y - r - 30), 10, RED,
                      anchor="midtop", mono=True)
        if float(n.data.get("charge_t", 0.0) or 0.0) > 0.0:
            vx = float(n.data.get("charge_vx", 0.0) or 0.0)
            vy = float(n.data.get("charge_vy", 0.0) or 0.0)
            if abs(vx) + abs(vy) > 0.01:
                d = math.hypot(vx, vy) or 1.0
                ux, uy = vx / d, vy / d
            for k in (1, 2):
                back = r * (1.0 + k * 0.55)
                pygame.draw.line(surf, with_alpha(dim(col, 0.75),
                                                  115 - k * 30),
                                 (x - ux * back, y - uy * back),
                                 (x - ux * (back + r), y - uy * (back + r)), 3)
        stun = float(n.data.get("charge_stun", 0.0) or 0.0)
        if stun > 0.0:
            blit_text(surf, "STUN", (x, y - r - 30), 10, AMBER,
                      anchor="midtop", mono=True)
            for side in (-1, 1):
                a = self.t * 4.0 + side
                stx = x + side * r * 0.55
                sty = y - r * 0.82 + math.sin(a) * 4.0
                self._star(surf, stx, sty, 5, AMBER)

    def _overlay_marksman(self, surf, b, n, x, y, col, ox, oy):
        """狙击体：给 A 的 0.8s 瞄准只画有效射程内的终点与射线。"""
        aim_t = float(n.data.get("aim_t", 0.0) or 0.0)
        if aim_t <= 0.0:
            return
        tx, ty = self._enemy_aim_point(n, b, "aim")
        ax, ay = tx + ox, ty + oy
        limit = BC.ws(900)
        if math.hypot(tx - n.x, ty - n.y) > limit:
            return
        k = clamp(1.0 - aim_t / 0.8, 0.0, 1.0)
        pygame.draw.line(surf, with_alpha(RED, 40 + int(30 * k)),
                         (x, y), (ax, ay), 5)
        pygame.draw.line(surf, with_alpha(RED, 130 + int(80 * k)),
                         (x, y), (ax, ay), 2)
        pygame.draw.circle(surf, with_alpha(RED, 190),
                           (int(ax), int(ay)), 13, 2)
        pygame.draw.line(surf, with_alpha(RED, 170), (ax - 19, ay),
                         (ax + 19, ay), 1)
        pygame.draw.line(surf, with_alpha(RED, 170), (ax, ay - 19),
                         (ax, ay + 19), 1)
        blit_text(surf, "AIM", (x, y - n.r - 30), 10, RED,
                  anchor="midtop", mono=True)

    def _overlay_short(self, surf, b, n, x, y, col):
        """短路者：引信收紧、闪眼与倒计时。"""
        fuse = n.data.get("fuse")
        if fuse is None:
            return
        k = clamp(1.0 - max(0.0, float(fuse)) / 0.25, 0.0, 1.0)
        pygame.draw.circle(surf, with_alpha(RED, 200),
                           (int(x), int(y)), int(n.r + 7), 2)
        pygame.draw.arc(surf, RED,
                        (x - n.r - 10, y - n.r - 10,
                         (n.r + 10) * 2, (n.r + 10) * 2),
                        -math.pi / 2, -math.pi / 2 + math.tau * k, 3)
        blit_text(surf, "!", (x, y - n.r - 30), 14, RED,
                  anchor="midtop", mono=True)

    def _overlay_loh(self, surf, b, n, x, y, col, ox, oy):
        """大对象：PINNED、重弹方向线、全屏弹幕六灯预警。"""
        r = n.r
        blit_text(surf, "PINNED", (x, y - new_boss_art.visual_radius(n) - 30), 11, col,
                  anchor="midtop", mono=True)
        wind = float(n.data.get("heavy_windup", 0.0) or 0.0)
        if wind <= 0.0:
            return
        k = clamp(1.0 - wind / 0.9, 0.0, 1.0)
        mode = n.data.get("loh_mode")
        if mode == "burst":
            rad = r * 1.5 + k * r * 3.0
            pygame.draw.circle(surf, with_alpha(TEAL, 110),
                               (int(x), int(y)), int(rad), 2)
            for i in range(6):
                a = i * math.tau / 6.0 + self.t * 0.6
                lamp = new_boss_art.visual_radius(n) + 5
                lx = x + math.cos(a) * lamp
                ly = y + math.sin(a) * lamp
                pygame.draw.rect(surf, with_alpha(GOLD, 180 + int(75 * k)),
                                 (int(lx) - 3, int(ly) - 3, 6, 6))
        else:
            ux, uy = self._direction(n, b, "aim")
            ex, ey = x + ux * r * 8.0, y + uy * r * 8.0
            pygame.draw.line(surf, with_alpha(TEAL, 155), (x, y),
                             (ex, ey), 3)
            pygame.draw.circle(surf, with_alpha(TEAL, 220),
                               (int(ex), int(ey)), 7, 2)

    def _star(self, surf, x, y, r, color):
        """小型四角星，替代眩晕星点。"""
        pts = [(x, y - r), (x + r * 0.32, y - r * 0.32),
               (x + r, y), (x + r * 0.32, y + r * 0.32),
               (x, y + r), (x - r * 0.32, y + r * 0.32),
               (x - r, y), (x - r * 0.32, y - r * 0.32)]
        pygame.draw.polygon(surf, color, pts)

    def _aim_vec(self, n, b):
        p = getattr(b, "player_node", None)
        if p is None:
            return 0.0, 1.0, 0.0
        dx, dy = p.x - n.x, p.y - n.y
        d = math.hypot(dx, dy) or 1.0
        return dx / d, dy / d, d

    def shape_runner(self, surf, n, x, y, col, hov, b=None):
        """疾行体：箭头机体 + 突进前摇虚线 + 冲刺残影。"""
        r = n.r * 0.95
        ux, uy, _ = self._aim_vec(n, b)
        ang = math.atan2(uy, ux)
        pts = [(x + math.cos(ang) * r * 1.2, y + math.sin(ang) * r * 1.2),
               (x + math.cos(ang + 2.5) * r, y + math.sin(ang + 2.5) * r),
               (x + math.cos(ang - 2.5) * r, y + math.sin(ang - 2.5) * r)]
        pygame.draw.polygon(surf, dim(col, 0.22), pts)
        pygame.draw.polygon(surf, col, pts, 2)
        pygame.draw.circle(surf, mix(col, WHITE, 0.55), (int(x), int(y)), 3)
        wind = float(n.data.get("dash_windup", 0.0) or 0.0)
        if wind > 0:
            x0, y0 = x + ux * r * 1.25, y + uy * r * 1.25
            for k in range(4):
                a0 = 0.16 + k * 0.2
                pygame.draw.line(surf, with_alpha(col, 130),
                                 (x0 + ux * r * 5 * a0, y0 + uy * r * 5 * a0),
                                 (x0 + ux * r * 5 * (a0 + 0.1),
                                  y0 + uy * r * 5 * (a0 + 0.1)), 2)
        if float(n.data.get("dash_t", 0.0) or 0.0) > 0:
            for k in range(3):
                back = r * (0.9 + k * 0.55)
                pygame.draw.line(surf, with_alpha(col, 100 - k * 28),
                                 (x - ux * back, y - uy * back),
                                 (x - ux * (back + r * 0.9),
                                  y - uy * (back + r * 0.9)), 2)

    def shape_brute(self, surf, n, x, y, col, hov, b=None):
        """重甲：六边形装甲 + 冲撞直线预警 + 撞墙硬直。"""
        r = n.r * 1.05
        hexa = [(x + math.cos(math.pi / 6 + k * math.tau / 6) * r,
                 y + math.sin(math.pi / 6 + k * math.tau / 6) * r)
                for k in range(6)]
        pygame.draw.polygon(surf, dim(col, 0.22), hexa)
        pygame.draw.polygon(surf, col, hexa, 3)
        for dy in (-0.38, 0.38):
            pygame.draw.line(surf, dim(col, 0.8),
                             (x - r * 0.5, y + r * dy),
                             (x + r * 0.5, y + r * dy), 3)
        ux, uy, _ = self._aim_vec(n, b)
        if float(n.data.get("charge_windup", 0.0) or 0.0) > 0:
            length = r * 7
            pygame.draw.line(surf, with_alpha(RED, 150),
                             (x + ux * r, y + uy * r),
                             (x + ux * length, y + uy * length), 3)
            pygame.draw.circle(surf, with_alpha(RED, 190),
                               (int(x + ux * length), int(y + uy * length)),
                               9, 2)
        if float(n.data.get("charge_t", 0.0) or 0.0) > 0:
            for k in range(3):
                back = r * (1.0 + k * 0.55)
                pygame.draw.line(surf, with_alpha(col, 110 - k * 30),
                                 (x - ux * back, y - uy * back),
                                 (x - ux * (back + r), y - uy * (back + r)), 3)
        stun = float(n.data.get("charge_stun", 0.0) or 0.0)
        if stun > 0:
            pygame.draw.arc(surf, AMBER,
                            (x - r - 8, y - r - 8, (r + 8) * 2, (r + 8) * 2),
                            0, math.tau * min(1.0, stun / 1.2), 3)
            blit_text(surf, "STUN", (x, y - r - 22), 10, AMBER,
                      anchor="midtop", mono=True)

    def shape_marksman(self, surf, n, x, y, col, hov, b=None, ox=0, oy=0):
        """狙击结构：菱形准星 + 瞄准线 + 终点十字。"""
        r = n.r
        pts = [(x, y - r * 1.15), (x + r * 1.1, y),
               (x, y + r * 1.15), (x - r * 1.1, y)]
        pygame.draw.polygon(surf, dim(col, 0.2), pts)
        pygame.draw.polygon(surf, col, pts, 2)
        pygame.draw.circle(surf, dim(col, 0.9), (int(x), int(y)),
                           int(r * 0.42), 1)
        pygame.draw.line(surf, dim(col, 0.9), (x - r * 0.6, y), (x + r * 0.6, y), 1)
        pygame.draw.line(surf, dim(col, 0.9), (x, y - r * 0.6), (x, y + r * 0.6), 1)
        if float(n.data.get("aim_t", 0.0) or 0.0) > 0:
            ax = float(n.data.get("aim_x", n.x)) + ox
            ay = float(n.data.get("aim_y", n.y)) + oy
            pygame.draw.line(surf, with_alpha(RED, 120), (x, y), (ax, ay), 1)
            pygame.draw.circle(surf, with_alpha(RED, 190), (int(ax), int(ay)),
                               13, 2)
            pygame.draw.line(surf, with_alpha(RED, 170), (ax - 19, ay),
                             (ax + 19, ay), 1)
            pygame.draw.line(surf, with_alpha(RED, 170), (ax, ay - 19),
                             (ax, ay + 19), 1)

    def shape_short(self, surf, n, x, y, col, hov, b=None):
        """短路体：小圆 + 引信环，引信期间闪烁。"""
        r = n.r
        pygame.draw.circle(surf, dim(col, 0.22), (int(x), int(y)), int(r))
        pygame.draw.circle(surf, col, (int(x), int(y)), int(r), 2)
        for k in range(4):
            a = k * math.tau / 4 + math.pi / 4
            pygame.draw.line(surf, dim(col, 0.85),
                             (x + math.cos(a) * r * 0.35,
                              y + math.sin(a) * r * 0.35),
                             (x + math.cos(a) * r * 0.9,
                              y + math.sin(a) * r * 0.9), 1)
        fuse = n.data.get("fuse")
        if fuse is not None:
            k = 1.0 - max(0.0, float(fuse)) / 0.25
            pygame.draw.circle(surf, with_alpha(RED, 200), (int(x), int(y)),
                               int(r + 7), 2)
            pygame.draw.arc(surf, RED,
                            (x - r - 10, y - r - 10, (r + 10) * 2, (r + 10) * 2),
                            -math.pi / 2, -math.pi / 2 + math.tau * k, 3)
            blit_text(surf, "!", (x, y - r - 26), 14, RED, anchor="midtop",
                      mono=True)

    def shape_splitter(self, surf, n, x, y, col, hov, b=None):
        """精英分裂体：按 gen 层数递减的套叠菱形。"""
        gen = int(n.data.get("split_gen", 0) or 0)
        layers = max(1, 3 - gen)
        for i in range(layers):
            r = n.r * (1.0 - i * 0.26)
            pts = [(x, y - r), (x + r * 0.9, y), (x, y + r), (x - r * 0.9, y)]
            pygame.draw.polygon(surf, dim(col, 0.14 + i * 0.07), pts)
            pygame.draw.polygon(surf, dim(col, 0.95 - i * 0.22), pts, 2)
        pygame.draw.circle(surf, mix(col, WHITE, 0.6), (int(x), int(y)), 3)
        blit_text(surf, "GEN%d" % gen, (x, y + n.r + 21), 10, dim(col, 0.9),
                  anchor="midtop", mono=True)

    def shape_gate(self, surf, n, x, y, col, hov, b=None):
        """双锁：锁数 2/1/0 与减伤阶段视觉。"""
        r = n.r
        box = pygame.Rect(int(x - r), int(y - r), int(r * 2), int(r * 2))
        pygame.draw.rect(surf, dim(col, 0.15), box, border_radius=4)
        pygame.draw.rect(surf, col, box, 2, border_radius=4)
        locks = 2
        if b is not None and hasattr(b, "gate_lock_count"):
            try:
                locks = int(b.gate_lock_count(n))
            except Exception:
                locks = 2
        for i, lx in enumerate((x - r * 0.42, x + r * 0.42)):
            closed = i < locks
            c = col if closed else DIM2
            pygame.draw.rect(surf, c, (int(lx) - 6, int(y) - 9, 12, 18), 2)
            if closed:
                pygame.draw.arc(surf, c, (int(lx) - 9, int(y) - 15, 18, 16),
                                0, math.pi, 2)
        pct = (0, 30, 80)[max(0, min(2, locks))]
        blit_text(surf, "LOCK %d/2  %d%%" % (locks, pct), (x, y + r + 21), 10,
                  col if locks else GREEN, anchor="midtop", mono=True)

    def shape_loh(self, surf, n, x, y, col, hov, b=None):
        """巨大堆块：pinned 标识 + 重弹/弹幕预警。"""
        r = n.r
        box = pygame.Rect(int(x - r), int(y - r * 0.85),
                          int(r * 2), int(r * 1.7))
        pygame.draw.rect(surf, dim(col, 0.13), box, border_radius=10)
        pygame.draw.rect(surf, col, box, 3, border_radius=10)
        for k in range(3):
            pygame.draw.circle(surf, dim(col, 0.75),
                               (int(x - 10 + k * 10), int(y)), 5, 1)
        blit_text(surf, "PINNED", (x, y - r * 0.85 - 17), 11, col,
                  anchor="midtop", mono=True)
        wind = float(n.data.get("heavy_windup", 0.0) or 0.0)
        if wind > 0:
            k = 1.0 - min(1.0, wind / 0.9)
            if n.data.get("loh_mode") == "burst":
                rad = r * 1.5 + k * r * 3.0
                pygame.draw.circle(surf, with_alpha(TEAL, 110),
                                   (int(x), int(y)), int(rad), 2)
            else:
                ux, uy, _ = self._aim_vec(n, b)
                pygame.draw.line(surf, with_alpha(TEAL, 150), (x, y),
                                 (x + ux * r * 9, y + uy * r * 9), 3)

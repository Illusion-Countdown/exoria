# -*- coding: utf-8 -*-
from .render_deps import *
from memory_run.ui import theme as T
from .render_world import WorldMixin
from .render_hud import HudMixin
from .render_hand import HandMixin
from .claude_ui import ClaudeUIMixin


class BattleRenderer(WorldMixin, HudMixin, HandMixin, ClaudeUIMixin):
    def __init__(self):
        self.post = ScreenPost()
        self.post.build(W, H)
        self.pixel_overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        for yy in range(0, H, 3):
            pygame.draw.line(self.pixel_overlay, (0, 0, 0, 55),
                             (0, yy), (W, yy), 1)
        for xx in range(0, W, 4):
            pygame.draw.line(self.pixel_overlay, (0, 0, 0, 28),
                             (xx, 0), (xx, H), 1)
        self.bg = self._make_bg()
        self.world = pygame.Surface((W, H), pygame.SRCALPHA)
        self.hand_rects = []
        self.card_at = None
        self.t = 0.0
        self.last_quality = 100
        self.trail = []
        self.hand_last_selected = None
        self.hand_switch_t0 = -10.0
        self.hand_switch_dir = 1
        self.cam_offset = (0, 0)
        # 每场战斗第一帧：终端代码 → 战斗界面的转场
        self._bt_obj = None
        self._intro_t0 = None
        self._code_lines = []

    def _make_bg(self):
        """整张屏幕都是战场：没有左右栏，也没有顶栏底板。"""
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        for y in range(0, H, 4):
            k = y / max(1, H - 1)
            s.fill((int(5 + 4 * k), int(8 + 5 * k), int(12 + 7 * k)),
                   (0, y, W, 4))
        # 远处的冷色光，把视线压回中央
        glow(s, W // 2, int(H * 0.46), 520, (24, 64, 78), 0.055)
        glow(s, W // 2, int(H * 0.46), 260, (20, 48, 60), 0.05)
        # 全屏网格
        step = 48
        for x in range(0, W + 1, step):
            pygame.draw.line(s, (14, 22, 30), (x, 0), (x, H), 1)
        for y in range(0, H + 1, step):
            pygame.draw.line(s, (14, 22, 30), (0, y), (W, y), 1)
        # 斜向数据流，只保留很淡的一层
        for i in range(-8, 28):
            x = i * 84
            pygame.draw.line(s, (9, 17, 23), (x, 0), (x + 260, H), 1)
        return s

    # ------------------------------------------------------------ 相机

    def screen_to_world(self, pos):
        ox, oy = self.cam_offset
        return (pos[0] - ox, pos[1] - oy)

    def world_to_screen(self, pos):
        ox, oy = self.cam_offset
        return (pos[0] + ox, pos[1] + oy)

    # ------------------------------------------------------------ 主绘制

    def draw(self, screen, b, mouse, dt=0.0):
        self.t += dt
        self.hand_rects = []
        self.card_at = None
        q = b.quality()
        self.last_quality = q

        self.world.fill((0, 0, 0, 0))
        self.world.blit(self.bg, (0, 0))
        ox, oy = b.fx.offset()
        self.cam_offset = (ox, oy)
        self.world.set_clip(ARENA)
        self.draw_world(self.world, b, (ox, oy), b.mouse)
        self.world.set_clip(None)

        # 固定全战场视野，只做画质降级；UI 永远最后画，保持清晰
        surf = self.world
        band = b.quality_band()
        if band >= 1:
            # 四档画质：越差越糊、越脏、撕裂越明显（UI 不受影响）
            factor = {1: 0.88, 2: 0.62, 3: 0.40}[band]
            size = (max(1, int(W * factor)), max(1, int(H * factor)))
            if band >= 2:
                # 低画质用最近邻，像素块肉眼可见
                small = pygame.transform.scale(surf, size)
            else:
                small = pygame.transform.smoothscale(surf, size)
            surf = pygame.transform.scale(small, (W, H))
            ov = pygame.Surface((W, H), pygame.SRCALPHA)
            ov.fill((10, 28, 24, 16 if band == 1 else (46 if band == 2 else 88)))
            surf.blit(ov, (0, 0))
            if band >= 2:
                self._tear(surf, band)
                self._slice_shift(surf, band)
            if band >= 3:
                surf.blit(self.pixel_overlay, (0, 0))
                for _ in range(30):
                    rr = pygame.Rect(random.randint(0, W - 80),
                                     random.randint(0, H - 80),
                                     random.randint(18, 110), random.randint(2, 10))
                    pygame.draw.rect(surf, random.choice(
                        [(20, 40, 38), (8, 16, 20), (40, 30, 20)]), rr)
        screen.blit(surf, (0, 0))
        screen.set_clip(None)

        # 世界屏幕特效（扫描线 / 暗角 / 受击闪）
        self.post.draw(screen, b.fx)

        self.draw_special_overlay(screen, b)
        self.draw_ui(screen, b, mouse)
        self.draw_drag_ghost(screen, b, mouse)
        self._intro(screen, b)

    def draw_special_overlay(self, screen, b):
        """特殊牌的屏幕级状态：FULL_GC 清场提示与 TIMESTOP 冻结层。"""
        now = pygame.time.get_ticks()
        fx = getattr(b, "fx", None)
        ts = float(getattr(b, "timestop_t", 0.0) or 0.0)
        ms = getattr(fx, "full_gc_ms", None) if fx is not None else None
        if ms is not None and getattr(b, "state", "") == "playing":
            age = (now - int(ms)) / 1000.0
            if 0.0 <= age <= 1.45:
                alpha = 255 if age < 0.85 else int(
                    255 * max(0.0, (1.45 - age) / 0.60))
                # 与 TIMESTOP 同时存在时下移，避开中上方的时停文字。
                gy = 470 if ts > 0.0 else 292
                T.txt(screen, "FULL_GC", (W // 2, gy), 64, GREEN,
                      anchor="center", alpha=alpha, bloom=0.35)
                count = int(getattr(fx, "full_gc_count", 0) or 0)
                detail = ("LOW-REF GC ×%d" % count) if count else "CLEAN SWEEP"
                T.txt(screen, detail, (W // 2, gy + 70), 18, CYAN,
                      anchor="center", mono=True, alpha=alpha)
        if ts > 0.0:
            layer = pygame.Surface((W, H), pygame.SRCALPHA)
            layer.fill((80, 180, 255, 18))
            for yy in range(0, H, 6):
                pygame.draw.line(layer, (170, 236, 255, 30),
                                 (0, yy), (W, yy), 1)
            screen.blit(layer, (0, 0))
            T.txt(screen, "TIMESTOP %.1fs" % ts, (W // 2, 265), 50,
                  (185, 240, 255), anchor="center", bloom=0.4)
            boss_alive = any(
                n.alive and n.data.get("boss") for n in b.graph.nodes)
            if boss_alive and ts <= 1.5:
                sub = "BOSS RESIST · 1.5s"
                col = MAGENTA
            else:
                sub = "ALL HOSTILES FROZEN"
                col = CYAN
            T.txt(screen, sub, (W // 2, 330), 16, col,
                  anchor="center", mono=True)

    def _battle_code(self, b):
        room = b.room.get("code", "R00") if b.room else "R00"
        return [
            "> attach ui/runtime",
            "> spawn nodes ...... %02d" % len(b.graph.nodes),
            "> bind player ...... hp %d" % int(b.hp),
            "> load hand ........ %d" % b.hand.total(),
            "> enter room ....... %s" % room,
            "> ready",
        ]

    def _intro(self, screen, b):
        # 第一帧先正常出画面（截图工具只画一帧），从第二帧起才播加载转场
        if b is not self._bt_obj:
            self._bt_obj = b
            self._intro_t0 = None
            self._intro_frames = 0
            self._code_lines = self._battle_code(b)
            return
        self._intro_frames = getattr(self, "_intro_frames", 0) + 1
        if self._intro_t0 is None:
            if self._intro_frames < 2:
                return
            self._intro_t0 = self.t
        T.code_loading(screen, self.t - self._intro_t0, 1.10,
                       self._code_lines, hold=0.64)

    def draw_drag_ghost(self, screen, b, mouse):
        if not getattr(b, "drag_active", False) or not b.aim:
            return
        card = b.aim["card"]
        mx, my = mouse
        r = pygame.Rect(mx - 107, my - 150, 214, 124)
        s = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        T.card_face(s, pygame.Rect(0, 0, r.w, r.h), card, selected=True)
        s.set_alpha(220)
        screen.blit(s, r.topleft)
        T.txt(screen, "松开放下", (r.centerx, r.y - 16), 8, card.color,
              anchor="midtop", mono=True)

    def _slice_shift(self, surf, band):
        """横向条带错位：低画质时的压缩伪影。"""
        for _ in range(3 if band == 2 else 7):
            y = random.randint(0, H - 24)
            h = random.randint(4, 20)
            dx = random.randint(-26, 26)
            try:
                strip = surf.subsurface((0, y, W, h)).copy()
                surf.fill((6, 8, 8), (0, y, W, h))
                surf.blit(strip, (dx, y))
            except Exception:
                pass

    def _tear(self, surf, band):
        n = 7 if band == 2 else 16
        for _ in range(n):
            y = random.randint(0, H - 20)
            h = random.randint(2, 12)
            dx = random.randint(-30, 30)
            try:
                strip = surf.subsurface((0, y, W, h)).copy()
                surf.blit(strip, (dx, y))
            except Exception:
                pass

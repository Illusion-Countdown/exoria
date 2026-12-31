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
        for yy in range(0, H, 4):
            pygame.draw.line(self.pixel_overlay, (0, 0, 0, 56),
                             (0, yy), (W, yy), 1)
        for xx in range(0, W, 6):
            pygame.draw.line(self.pixel_overlay, (0, 0, 0, 26),
                             (xx, 0), (xx, H), 1)
        self.bg = self._make_bg()
        self._warm_board = None
        # 不透明离屏世界画布：仅低画质（band>=1）需要缩放时使用；满画质直绘 screen 零中转
        self.world = pygame.Surface((W, H))
        # 预分配三档低画质复用缓冲（零每帧 2K 内存分配 / 零 2K smoothscale）
        self._q_bufs = {}
        self._q_tints = {}
        for band, factor in ((1, 0.68), (2, 0.46), (3, 0.30)):
            sw, sh = max(1, int(W * factor)), max(1, int(H * factor))
            self._q_bufs[band] = pygame.Surface((sw, sh))
            if band == 3:
                # 极低画质直接把像素网格焙入小缓冲叠层，省去 2K 全屏 pixel_overlay 混合
                tint = pygame.Surface((sw, sh), pygame.SRCALPHA)
                tint.fill((10, 28, 24, 78))
                for yy in range(0, sh, 2):
                    pygame.draw.line(tint, (0, 0, 0, 52), (0, yy), (sw, yy), 1)
                for xx in range(0, sw, 3):
                    pygame.draw.line(tint, (0, 0, 0, 26), (xx, 0), (xx, sh), 1)
            else:
                tint = pygame.Surface((sw, sh))
                tint.fill((10, 28, 24))
                tint.set_alpha(18 if band == 1 else 46)
            self._q_tints[band] = tint
        # 预烘焙时停蓝幕，避免每帧分配 2K SRCALPHA 并画 240 条线
        self._timestop_layer = pygame.Surface((W, H), pygame.SRCALPHA)
        self._timestop_layer.fill((80, 180, 255, 18))
        for yy in range(0, H, 6):
            pygame.draw.line(self._timestop_layer, (170, 236, 255, 30),
                             (0, yy), (W, yy), 1)
        self._surfaces_converted = False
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

    def _ensure_converted(self):
        if self._surfaces_converted or pygame.display.get_surface() is None:
            return
        try:
            self.bg = self.bg.convert()
            self.world = self.world.convert()
            self.pixel_overlay = self.pixel_overlay.convert_alpha()
            self._timestop_layer = self._timestop_layer.convert_alpha()
            for k in list(self._q_bufs):
                self._q_bufs[k] = self._q_bufs[k].convert()
                if k == 3:
                    self._q_tints[k] = self._q_tints[k].convert_alpha()
                else:
                    t = self._q_tints[k].convert()
                    t.set_alpha(self._q_tints[k].get_alpha())
                    self._q_tints[k] = t
            self._surfaces_converted = True
        except Exception:
            pass

    def _make_bg(self):
        """整张屏幕都是战场：预烘焙高质感赛博内存底板（零每帧额外开销）。"""
        s = pygame.Surface((W, H))
        for y in range(0, H, 4):
            k = y / max(1, H - 1)
            s.fill((int(5 + 5 * k), int(9 + 6 * k), int(14 + 9 * k)),
                   (0, y, W, 4))
        # 中央战术聚光与边缘深海氛围
        glow(s, W // 2, int(H * 0.48), 640, (24, 72, 92), 0.14)
        glow(s, W // 2, int(H * 0.48), 300, (22, 58, 76), 0.12)
        glow(s, int(W * 0.18), int(H * 0.22), 340, (44, 24, 72), 0.08)
        glow(s, int(W * 0.82), int(H * 0.78), 340, (20, 62, 68), 0.08)
        # 双尺度内存网格：细格 + 主扇区线 + 十字锚点
        step = 48
        for x in range(0, W + 1, step):
            major = (x % (step * 4) == 0)
            pygame.draw.line(s, (19, 32, 44) if major else (12, 20, 28),
                             (x, 0), (x, H), 1)
        for y in range(0, H + 1, step):
            major = (y % (step * 4) == 0)
            pygame.draw.line(s, (19, 32, 44) if major else (12, 20, 28),
                             (0, y), (W, y), 1)
        for x in range(0, W + 1, step * 4):
            for y in range(0, H + 1, step * 4):
                pygame.draw.line(s, (34, 62, 78), (x - 4, y), (x + 4, y), 1)
                pygame.draw.line(s, (34, 62, 78), (x, y - 4), (x, y + 4), 1)
        # 斜向数据流基底纹
        for i in range(-8, 28):
            x = i * 96
            pygame.draw.line(s, (10, 19, 27), (x, 0), (x + 260, H), 1)
        from .memory_board import etch
        etch(s)
        # 战场有效区四隅柔和角标框，提升空间层次感
        ax, ay, ar, ab = PLAY.x, PLAY.y, PLAY.right, PLAY.bottom
        pygame.draw.rect(s, (22, 44, 58), PLAY, 1)
        arm = 28
        for cx, cy, dx, dy in ((ax, ay, 1, 1), (ar, ay, -1, 1),
                               (ax, ab, 1, -1), (ar, ab, -1, -1)):
            pygame.draw.line(s, (56, 138, 168), (cx, cy), (cx + dx * arm, cy), 2)
            pygame.draw.line(s, (56, 138, 168), (cx, cy), (cx, cy + dy * arm), 2)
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
        warm = getattr(b.run,"girl_id",None) == "claude"
        if self._warm_board != warm:
            from .flight_deck import engrave
            if self._warm_board is not None:
                self.bg = self._make_bg()
            engrave(self.bg, warm)
            self._warm_board = warm
        self._ensure_converted()
        self.t += dt
        self.hand_rects = []
        self.card_at = None
        q = b.quality()
        self.last_quality = q

        ox, oy = b.fx.offset()
        self.cam_offset = (ox, oy)
        # 满画质（band==0）直接绘制到 screen，省去一整次 2K 全屏 world→screen 拷贝；
        # 低画质（band>=1）绘制到 self.world 后在小缓冲上做降质/撕裂并一步放大到 screen。
        band = b.quality_band()
        if band == 0:
            screen.blit(self.bg, (0, 0))
            screen.set_clip(ARENA)
            self.draw_world(screen, b, (ox, oy), b.mouse)
            screen.set_clip(None)
        else:
            self.world.blit(self.bg, (0, 0))
            self.world.set_clip(ARENA)
            self.draw_world(self.world, b, (ox, oy), b.mouse)
            self.world.set_clip(None)
            small = self._q_bufs[band]
            sw, sh = small.get_size()
            pygame.transform.scale(self.world, (sw, sh), small)
            small.blit(self._q_tints[band], (0, 0))
            if band >= 2:
                self._tear(small, band)
                self._slice_shift(small, band)
            if band >= 3:
                for _ in range(16):
                    rr = pygame.Rect(random.randint(0, max(1, sw - 36)),
                                     random.randint(0, max(1, sh - 20)),
                                     random.randint(8, 40), random.randint(2, 6))
                    pygame.draw.rect(small, random.choice(
                        ((20, 44, 42), (8, 16, 20), (48, 32, 22))), rr)
            if screen.get_size() == (W, H) and screen.get_bitsize() == small.get_bitsize():
                pygame.transform.scale(small, (W, H), screen)
            else:
                screen.blit(pygame.transform.scale(small, (W, H)), (0, 0))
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
                T.txt(screen, "FULL_GC", (W // 2, gy), 36, GREEN,
                      anchor="center", alpha=alpha, bloom=0.35)
                count = int(getattr(fx, "full_gc_count", 0) or 0)
                detail = ("LOW-REF GC ×%d" % count) if count else "CLEAN SWEEP"
                T.txt(screen, detail, (W // 2, gy + 43), 18, CYAN,
                      anchor="center", mono=True, alpha=alpha)
        if ts > 0.0:
            screen.blit(self._timestop_layer, (0, 0))
            T.txt(screen, "TIMESTOP %.1fs" % ts, (W // 2, 265), 32,
                  (185, 240, 255), anchor="center", bloom=0.4)
            boss_alive = any(
                n.alive and n.data.get("boss") for n in b.graph.nodes)
            cutoff = float(getattr(b,"timestop_boss_cutoff",1.7))
            if boss_alive and ts <= cutoff:
                sub = "BOSS RESIST · ACTIVE"
                col = MAGENTA
            else:
                sub = f"BOSS FROZEN · {ts-cutoff:.1f}s" if boss_alive else "ALL HOSTILES FROZEN"
                col = CYAN
            T.txt(screen, sub, (W // 2, 306), 16, col,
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
        """横向条带错位：在小分辨率缓冲上直接切片，兼顾质感与性能。"""
        sw, sh = surf.get_size()
        scale_x = sw / float(W)
        max_dx = max(4, int(round(26 * scale_x)))
        max_h = max(3, int(round(18 * scale_x)))
        for _ in range(3 if band == 2 else 6):
            h = random.randint(2, max_h)
            y = random.randint(0, max(0, sh - h - 1))
            dx = random.randint(-max_dx, max_dx)
            try:
                strip = surf.subsurface((0, y, sw, h)).copy()
                surf.fill((6, 8, 8), (0, y, sw, h))
                surf.blit(strip, (dx, y))
            except Exception:
                pass

    def _tear(self, surf, band):
        sw, sh = surf.get_size()
        scale_x = sw / float(W)
        max_dx = max(4, int(round(30 * scale_x)))
        max_h = max(2, int(round(10 * scale_x)))
        n = 5 if band == 2 else 11
        for _ in range(n):
            h = random.randint(2, max_h)
            y = random.randint(0, max(0, sh - h - 1))
            dx = random.randint(-max_dx, max_dx)
            try:
                strip = surf.subsurface((0, y, sw, h)).copy()
                surf.blit(strip, (dx, y))
            except Exception:
                pass

# -*- coding: utf-8 -*-
"""守卫 Boss 出场演出（参考元气骑士：右侧滑入立绘 + 斜切警示横幅 + 简洁机制速览）。"""
import math
from pathlib import Path

import pygame

from memory_run.const import W, H, WHITE, GOLD, CYAN, MAGENTA, RED, blit_text, dim, mix, glow
from memory_run.platform import audio

_ROOT = Path(__file__).resolve().parents[2]

BOSS_PROFILES = {
    "twin_cat": {
        "tag": "LAYER 01 GUARDIAN  //  第一层守卫",
        "title": "极其猫 · Flash & Pro",
        "subtitle": "TWIN GEMINI  ·  双子星态巡检官",
        "accent": (118, 226, 255),
        "accent2": (246, 138, 214),
        "lines": (
            "双子协同：Flash 迅捷突袭，Pro 重压控场，留意画质压缩与引力安全区。",
            "破局要点：优先剪断星体强链触发 GC，避免同时吃满双子交叉弹幕。",
        ),
    },
    "final": {
        "tag": "LAYER 02 GUARDIAN  //  终审清算官",
        "title": "梁文峰",
        "subtitle": "FINAL AUDITOR  ·  三段终审",
        "accent": (255, 206, 98),
        "accent2": (255, 112, 92),
        "lines": (
            "三阶段终审：P1 标记追责 → P2 清扫扫射 → P3 内存压实，压迫层层递进。",
            "破局要点：善用 CUT 拆断强引用与高爆发卡抢断阶段，留好 REF 保底。",
        ),
    },
    "refstorm": {
        "tag": "LAYER 01 SECTOR BOSS  //  一区首领",
        "title": "引用风暴 · 溢出者",
        "subtitle": "REFSTORM OVERFLOW  ·  光纤溢出巨兽",
        "accent": (255, 122, 198),
        "accent2": (110, 224, 255),
        "lines": (
            "引用狂潮：持续外放强链并召唤寄生锚点，拖延越久减伤与弹幕越强。",
            "破局要点：剪断所有强引用锚点触发 4 秒溢出中断与 1.5× 易伤窗口。",
        ),
    },
    "gc_core": {
        "tag": "LAYER 01 SECTOR BOSS  //  二区首领",
        "title": "回收核心 · 清扫母体",
        "subtitle": "GC CORE  ·  内存群岛巨兽",
        "accent": (110, 232, 178),
        "accent2": (96, 204, 255),
        "lines": (
            "塔架护卫：场上只要还有强链塔架存活，母体即免疫一切直接伤害。",
            "破局要点：先用剪线或范围牌清空三座塔架，半血再召塔时重复破盾击杀。",
        ),
    },
    "captcha_vault": {
        "tag": "LAYER 02 SECTOR BOSS  //  应用层一区首领",
        "title": "九宫门禁 · 验证码主宰",
        "subtitle": "CAPTCHA VAULT  ·  人机核验哨兵",
        "accent": (93, 224, 255),
        "accent2": (112, 240, 168),
        "lines": (
            "特殊玩法：默认附带 75% 协议屏障，周期性展开绿框签收圈与猩红伪造链。",
            "破局要点：站入绿圈签收 1.5s 或剪断 2 条伪造红链立刻破盾进入 1.65× 易伤！",
        ),
    },
    "grok_rival": {
        "tag": "LAYER 02 SECTOR BOSS  //  应用层二区首领",
        "title": "毒舌刺头 · Grok",
        "subtitle": "X-OVERCLOCK  ·  敌意竞争原生 AI",
        "accent": (255, 92, 112),
        "accent2": (255, 196, 86),
        "lines": (
            "镜像对决：环绕浮游缓存卫星供能超频，并周期性向你发起 4.8s「算力赌约」。",
            "破局要点：赌约期间剪断 2 条浮游链触发过热宕机（1.6× 易伤 + 回满 WORK）！",
        ),
    },
}


def detect_boss_id(battle):
    """检测当前战斗是否包含需要出场演出的守卫/大 Boss。"""
    if battle is None:
        return None
    room = getattr(battle, "room", None) or {}
    rid = str(room.get("id") or "").lower()
    code = str(room.get("code") or "").lower()
    if getattr(battle, "final_boss", None) is not None:
        return "final"
    if rid == "final_boss" or room.get("final_boss") or room.get("boss") in ("final", "final_boss"):
        return "final"
    if "liang" in code or "final_boss" in code:
        return "final"
    if "twin_cat" in code or "guardian" in code:
        # 优先按真实节点类型确认
        for n in getattr(battle.graph, "nodes", ()):
            bk = str((getattr(n, "data", None) or {}).get("boss") or "")
            if bk in BOSS_PROFILES:
                return bk
            if bk == "final_boss":
                return "final"
        if "twin_cat" in code:
            return "twin_cat"
    for n in getattr(battle.graph, "nodes", ()):
        data = getattr(n, "data", None) or {}
        bk = str(data.get("boss") or "")
        if bk in ("twin_cat", "final", "refstorm", "captcha_vault", "grok_rival"):
            return bk
        if bk == "gc" or getattr(n, "kind", "") == "GC_CORE":
            return "gc_core"
        if bk == "final_boss" or data.get("final_boss") or getattr(n, "kind", "") == "RUNTIME_FINAL":
            return "final"
    return None


def _ease_out_quart(p):
    p = max(0.0, min(1.0, float(p)))
    inv = 1.0 - p
    return 1.0 - inv * inv * inv * inv


def _ease_in_cubic(p):
    p = max(0.0, min(1.0, float(p)))
    return p * p * p


class BossIntroOverlay:
    """元气骑士风格守卫出场 Cut-in：右→中滑入立绘、压迫感横幅与机制速览。"""

    DURATION = 2.65
    IN_END = 0.45
    OUT_START = 2.22

    def __init__(self):
        self.active = False
        self.boss_id = None
        self.t = 0.0
        self._art_cache = {}

    def start(self, boss_id):
        if boss_id not in BOSS_PROFILES:
            self.active = False
            self.boss_id = None
            return False
        self.boss_id = boss_id
        self.t = 0.0
        self.active = True
        audio.play("boss_intro", 0.95)
        return True

    def skip(self):
        self.active = False
        self.boss_id = None

    def update(self, dt):
        if not self.active:
            return
        self.t += max(0.0, float(dt))
        if self.t >= self.DURATION:
            self.active = False
            self.boss_id = None

    def _load_portraits(self, boss_id):
        if boss_id in self._art_cache:
            return self._art_cache[boss_id]
        out = []
        filename = {
            "twin_cat": "bosses/intro_twin_cat.png",
            "final": "bosses/intro_liang.png",
            "refstorm": "bosses/intro_refstorm.png",
            "captcha_vault": "enemies/new_bosses/captcha_boss_portrait.png",
            "grok_rival": "enemies/new_bosses/grok_boss_portrait.png",
        }.get(boss_id)
        if filename:
            try:
                source = pygame.image.load(str(_ROOT / "assets" / filename)).convert_alpha()
                size = source.get_rect().fit((0, 0, 1024, 1024)).size
                portrait = pygame.transform.smoothscale(source, size)
                if boss_id == "grok_rival":
                    # 沿斜向柔化半身立绘的下边界，避免横向硬切。
                    fade = pygame.Surface(size, pygame.SRCALPHA)
                    fade.fill((255, 255, 255, 255))
                    for y in range(200):
                        pygame.draw.line(fade, (255, 255, 255, max(0, 255 - y*3)),
                                         (0, size[1]-200+y), (size[0], size[1]-100+y))
                    portrait.blit(fade, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
                out.append(portrait)
                self._art_cache[boss_id] = out
                return out
            except (OSError, pygame.error):
                pass  # Older packages can still use combat frames.
        try:
            if boss_id == "twin_cat":
                for fname, target_h in (("pro.png", 960), ("flash.png", 920)):
                    p = _ROOT / "assets" / "enemies" / "v09" / "twin_cat" / fname
                    if p.exists():
                        raw = pygame.image.load(str(p)).convert_alpha()
                        tw = int(raw.get_width() * target_h / max(1, raw.get_height()))
                        out.append(pygame.transform.smoothscale(raw, (tw, target_h)))
            elif boss_id == "final":
                p = _ROOT / "assets" / "liang" / "fight.png"
                if p.exists():
                    sheet = pygame.image.load(str(p)).convert_alpha()
                    # 首格推眼镜压迫感立绘 (0, 0, 336, 336)
                    crop = sheet.subsurface(pygame.Rect(0, 0, 336, 336)).copy()
                    out.append(pygame.transform.smoothscale(crop, (860, 860)))
            elif boss_id == "refstorm":
                from . import refstorm_ui
                sheet = refstorm_ui._art_sheet()
                entry = refstorm_ui._art_meta().get("frames", {}).get("REFSTORM")
                if sheet is not None and entry:
                    raw = sheet.subsurface(entry["rect"])
                    size = raw.get_rect().fit((0, 0, 880, 880)).size
                    out.append(pygame.transform.smoothscale(raw, size))
            elif boss_id == "gc_core":
                from .new_boss_art import gc_frame
                core = gc_frame(True, 870)
                if core is None:
                    out.append(self._procedural_portrait(boss_id))
                else:
                    from .enemy_art import draw_preview
                    group = pygame.Surface((1060, 1060), pygame.SRCALPHA)
                    for point in ((200, 184), (985, 452), (332, 940)):
                        pygame.draw.line(group, (106, 238, 203, 175), (530, 530), point, 7)
                        pygame.draw.circle(group, (9, 26, 38, 226), point, 74)
                        pygame.draw.circle(group, (106, 238, 203, 200), point, 74, 3)
                        draw_preview(group, "PYLON", *point, 124)
                    group.blit(core, (95, 95))
                    out.append(group)
            elif boss_id in ("captcha_vault", "grok_rival"):
                out.append(self._procedural_portrait(boss_id))
        except Exception:
            out = []
        self._art_cache[boss_id] = out
        return out

    def _procedural_portrait(self, boss_id):
        """为无独立 PNG 立绘的区段 Boss 生成高质感矢量徽记立绘。"""
        sz = 640
        s = pygame.Surface((sz, sz), pygame.SRCALPHA)
        cx, cy = sz // 2, sz // 2
        prof = BOSS_PROFILES[boss_id]
        c1, c2 = prof["accent"], prof["accent2"]
        pygame.draw.circle(s, c1 + (28,), (cx, cy), 260)
        pygame.draw.circle(s, c1 + (180,), (cx, cy), 230, 5)
        pygame.draw.circle(s, c2 + (130,), (cx, cy), 196, 2)
        if boss_id == "captcha_vault":
            cell, gap = 74, 14
            tot = cell * 3 + gap * 2
            x0, y0 = cx - tot // 2, cy - tot // 2
            for gy in range(3):
                for gx in range(3):
                    lit = (gx, gy) in ((0, 0), (1, 1), (2, 2), (2, 0))
                    r = pygame.Rect(x0 + gx * (cell + gap), y0 + gy * (cell + gap), cell, cell)
                    pygame.draw.rect(s, (c2 if lit else c1) + (190 if lit else 45,), r, border_radius=8)
                    pygame.draw.rect(s, WHITE if lit else c1, r, 3, border_radius=8)
        elif boss_id == "grok_rival":
            # 锋利 X 徽记 + 环绕卫星
            pygame.draw.line(s, WHITE, (cx - 135, cy - 135), (cx + 135, cy + 135), 22)
            pygame.draw.line(s, c1, (cx + 135, cy - 135), (cx - 135, cy + 135), 22)
            for k in range(3):
                a = math.radians(-90 + k * 120)
                px, py = int(cx + math.cos(a) * 195), int(cy + math.sin(a) * 195)
                pygame.draw.circle(s, c2, (px, py), 24)
                pygame.draw.circle(s, WHITE, (px, py), 24, 3)
        else:
            # GC_CORE 六角核心 + 三塔
            pts = [(cx + math.cos(math.radians(i * 60)) * 120,
                    cy + math.sin(math.radians(i * 60)) * 120) for i in range(6)]
            pygame.draw.polygon(s, c1 + (90,), pts)
            pygame.draw.polygon(s, WHITE, pts, 4)
        return s

    def draw(self, screen):
        if not self.active or self.boss_id not in BOSS_PROFILES:
            return
        prof = BOSS_PROFILES[self.boss_id]
        c1 = prof["accent"]
        c2 = prof["accent2"]
        t = self.t

        if t < self.IN_END:
            enter_k = _ease_out_quart(t / self.IN_END)
            exit_k = 0.0
        elif t > self.OUT_START:
            enter_k = 1.0
            exit_k = _ease_in_cubic((t - self.OUT_START) / max(0.01, self.DURATION - self.OUT_START))
        else:
            enter_k = 1.0
            exit_k = 0.0
        vis = enter_k * (1.0 - exit_k)

        # 微震（出场瞬间压迫冲击）
        shake_x = shake_y = 0
        if 0.16 < t < 0.56:
            amp = (1.0 - (t - 0.16) / 0.40) * 12.0
            shake_x = int(math.sin(t * 78.0) * amp)
            shake_y = int(math.cos(t * 64.0) * amp * 0.65)

        # 1. 全屏影院暗幕
        dim_s = pygame.Surface((W, H), pygame.SRCALPHA)
        dim_s.fill((4, 6, 12, int(196 * vis)))
        screen.blit(dim_s, (0, 0))

        # 2. 元气骑士风格斜切能量横幅（从中间展开）
        band_h = int(660 * (0.20 + 0.80 * enter_k) * (1.0 - exit_k * 0.85))
        cy = H // 2 + shake_y
        top_y = cy - band_h // 2
        bot_y = cy + band_h // 2
        skew = 78
        band_poly = [
            (-40, top_y + skew),
            (W + 40, top_y - skew),
            (W + 40, bot_y - skew),
            (-40, bot_y + skew),
        ]
        band_s = pygame.Surface((W, H), pygame.SRCALPHA)
        pygame.draw.polygon(band_s, (10, 14, 26, int(238 * vis)), band_poly)
        # 内侧渐变光晕与高速斩击线
        for i in range(9):
            ly = top_y + int((i + 0.5) * band_h / 9.0)
            phase = ((t * 1400.0 + i * 310.0) % (W + 700)) - 350
            lw = 240 + (i % 3) * 150
            col = c1 if i % 2 == 0 else c2
            pygame.draw.line(band_s, col + (int(78 * vis),),
                             (int(phase), ly + 18), (int(phase + lw), ly - 18), 2 + (i % 2))
        # 上下锐利霓虹描边
        pygame.draw.line(band_s, c1 + (int(235 * vis),),
                         (-40, top_y + skew), (W + 40, top_y - skew), 5)
        pygame.draw.line(band_s, c2 + (int(235 * vis),),
                         (-40, bot_y + skew), (W + 40, bot_y - skew), 5)


        # 3. 守卫立绘从右侧高速滑向画面中右区域，并在停留期间缓慢前压
        portraits = self._load_portraits(self.boss_id)
        drift = max(0.0, (t - self.IN_END) * 28.0)
        slide_offset = (1.0 - enter_k) * 1180.0 + exit_k * 960.0
        base_cx = int(W * 0.68 - drift + slide_offset) + shake_x
        base_cy = int(H * 0.50) + shake_y
        from . import guardian_fx
        guardian_fx.draw(band_s, self.boss_id, base_cx, base_cy, t, vis, c1, c2)
        screen.blit(band_s, (0, 0))

        if len(portraits) >= 2:
            # 极其猫双子同框错位滑入
            pro_img, flash_img = portraits[0], portraits[1]
            p1 = pro_img.copy()
            p1.set_alpha(int(255 * vis))
            screen.blit(p1, (base_cx - p1.get_width() // 2 + 170,
                             base_cy - p1.get_height() // 2 - 26))
            p2 = flash_img.copy()
            p2.set_alpha(int(255 * vis))
            screen.blit(p2, (base_cx - p2.get_width() // 2 - 150,
                             base_cy - p2.get_height() // 2 + 34))
        elif len(portraits) == 1:
            img = portraits[0].copy()
            img.set_alpha(int(255 * vis))
            screen.blit(img, (base_cx - img.get_width() // 2,
                              base_cy - img.get_height() // 2 + 12))

        # 4. 左侧强冲击 Boss 标题与机制简报（从左侧切入）
        text_shift = int(-(1.0 - enter_k) * 520.0 - exit_k * 420.0) + shake_x
        tx = 156 + text_shift
        if vis > 0.08:
            # 警示条（手绘实心警戒三角图标，避免字体缺失 emoji 出现方框）
            tri_pts = [(tx + 10, cy - 196), (tx + 20, cy - 178), (tx, cy - 178)]
            pygame.draw.polygon(screen, c2, tri_pts)
            pygame.draw.line(screen, (10, 14, 24), (tx + 10, cy - 191), (tx + 10, cy - 183), 2)
            blit_text(screen, prof["tag"], (tx + 30, cy - 186), 20, c2,
                      bold=True, mono=True, anchor="midleft", shadow=2)
            # 巨大主标题
            blit_text(screen, prof["title"], (tx, cy - 102), 82, WHITE,
                      bold=True, anchor="midleft", shadow=3)
            # 副标题 + 渐变下划线
            blit_text(screen, prof["subtitle"], (tx + 4, cy - 26), 22, c1,
                      bold=True, mono=True, anchor="midleft", shadow=1)
            lw = 760
            bar_s = pygame.Surface((lw, 4), pygame.SRCALPHA)
            for lx in range(lw):
                frac = 1.0 - (lx / float(lw))
                col = mix(c1, c2, lx / float(lw))
                a = int(230 * (frac ** 0.7) * vis)
                pygame.draw.line(bar_s, col + (a,), (lx, 0), (lx, 3))
            screen.blit(bar_s, (tx, cy + 12))

            # 简洁 2 行机制介绍（高可读性，零方框堆叠）
            for i, line in enumerate(prof["lines"]):
                ly = cy + 68 + i * 52
                pygame.draw.rect(screen, c1 if i == 0 else c2, (tx, ly - 12, 5, 26), border_radius=2)
                blit_text(screen, line, (tx + 22, ly), 26, (236, 244, 252),
                          anchor="midleft", shadow=2)

            blit_text(screen, "点击或按 Space 跳过演出", (W - 76, H - 54), 22,
                      (182, 206, 224), anchor="midright", shadow=1)

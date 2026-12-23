# -*- coding: utf-8 -*-
"""整备界面：网格装箱、BENCH、画质档位、免费升级、修复与商店。

视觉：琥珀 CRT、[1]–[5] 编号区块、> 字幕条、扫描线。
动效（对齐参考视频的“逐条揭示”）：
- 进入页面时 [1]→[5] 依次浮现（每块间隔 70ms）；
- 拖动卡牌时落点按格依次点亮（每格 40ms），没有白色圆环；
- 放下多格卡牌时，整张卡作为一个整体被一道连续光带自上而下扫过，
  方格之间没有独立的分段闪光；
- 卡池、R-D 的高亮框在选项之间连续滑动。
"""
import math

import pygame

from memory_run.const import *
from memory_run.core.cards import CARD_DEFS, SHAPE_NAMES, RARITY_CN
from memory_run.run import plugin_runtime as pr
from memory_run.ui import layout as L
from memory_run.ui import theme as T
from memory_run.ui.render import draw_wrap
from memory_run.ui.render_common import wrap

# ---------------------------------------------------------------- 版式常量
# 括号里是 1920×1080 设计基准的数字，统一经 L.sx / L.sy 换算到 2K 逻辑坐标。
LX = L.sx(46)               # 左栏左边距（46）
LW = L.sx(566)              # 左栏宽度（46 → 612）
RX = L.sx(690)              # 右栏左边距（690）
RW = L.sx(870)              # 右栏宽度（690 → 1560）
GRID_TOP = L.sy(176)        # 网格上沿（176）
POOL_TOP = L.sy(114)        # 卡池第一行（114）
MSG_Y = L.sy(806)           # 底部署名字幕条（806）
BTN_Y = L.sy(836)           # 底部按钮行（836）

AMBER_LINE = (86, 62, 30)
GRID_LINE = (58, 44, 26)
PALE = (198, 212, 208)          # 放置扫描的浅色光

# 插件架：放在右栏与右边框之间的留白列（2K 逻辑坐标）。
PLUGIN_X = L.sx(1604)
PLUGIN_W = W - PLUGIN_X - L.sx(24)


class DeckEditor:
    def __init__(self, run):
        self.run = run
        self.start_label = "开始战斗"
        self.context_text = ""
        self._plugin_catalog = None
        self.plugin_rects = []
        self.backpack_rects = []
        self.held = None
        self.held_was_placed = False
        self.origin = None
        self.origin_anchor = None
        self.origin_rot = 0
        self.rot = 0
        self.msg = ""
        self.msg_t = 0.0
        self.grid_rect = pygame.Rect(LX, GRID_TOP, L.sx(380), L.sy(380))
        self.cell = L.ss(72)
        self.tray_rects = []
        self.buttons = {}
        self.reg_rects = {}
        self.rd_rects = []
        self.tray_scroll = 0
        self.sell_rect = pygame.Rect(RX, L.sy(700), RW, L.sy(96))
        # ---- 动画状态
        self._t_cur = 0.0
        self._prev_t = None
        self._dt = 1 / 60
        self._t_enter = None
        self._now = 0.0
        self._hover_key = None
        self._hover_t0 = 0.0
        self._place = None
        self._occ_anim = None
        self._occ_prev = None
        self._pool_state = {}
        self._pulse = {}
        self._hl = None
        self._rd_x = None
        self._drag_xy = None
        self._pool_lay = {}
        self._bench_y = L.sy(470)
        self._bench_card_y = L.sy(496)
        self._wp_y = L.sy(700)
        self._intro_t0 = None
        self._code_lines = self._make_code()
        self._layout()

    # ================================================================ 布局
    def _make_code(self):
        """进入整备页时先滚一遍的“加载日志”。"""
        run = self.run
        g = run.deck.grid
        n = len(run.deck.cards)
        return [
            "> load dangling://loadout",
            "> mount memory_grid %dx%d" % (g.w, g.h),
            "> read deck.bin .... %02d cards" % n,
            "> verify loadout ... ok",
            "> build loadout_hud",
            "> ready",
        ]

    def plugin_entries(self):
        """按插件架顺序返回解析后的插件（含复制/合成后的显示信息）。"""
        try:
            catalog = getattr(self.run, "plugin_catalog", None) or self._plugin_catalog
            if catalog is None:
                catalog = pr.load_plugin_catalog()
                self._plugin_catalog = catalog
            return pr.resolved_plugins(self.run, catalog)
        except Exception:
            # 插件目录异常不能把整备界面打崩；底部仍显示实际槽位数量。
            return []

    def plugin_backpack_entries(self):
        """按插件背包顺序返回显示条目；背包内插件不生效。"""
        try:
            catalog = getattr(self.run, "plugin_catalog", None) or self._plugin_catalog
            if catalog is None:
                catalog = pr.load_plugin_catalog()
                self._plugin_catalog = catalog
            return pr.resolved_backpack_plugins(self.run, catalog)
        except Exception:
            return []

    def _layout(self):
        g = self.run.deck.grid
        self.cell = int(min(L.ss(72), L.ss(540) / max(1, max(g.w, g.h))))
        self.grid_rect = pygame.Rect(LX, GRID_TOP, self.cell * g.w,
                                     self.cell * g.h)

    def _layout_right(self):
        """右栏：卡池 → BENCH → WORK POINT → SELL，按内容高度自适应。"""
        cards = self.run.deck.cards
        n = len(cards)
        bench = self.run.deck.vault[:12]
        brows = max(1, (len(bench) + 2) // 3)
        bench_h = L.sy(26) + brows * L.sy(32)
        span = L.sy(796) - POOL_TOP
        fixed = bench_h + L.sy(74) + L.sy(96)   # BENCH + WORK POINT + SELL
        chosen = None
        for cols, ch, gap in ((5, L.sy(78), L.sy(8)), (5, L.sy(72), L.sy(8)),
                              (5, L.sy(64), L.sy(6)), (5, L.sy(58), L.sy(6)),
                              (6, L.sy(56), L.sy(5)), (6, L.sy(52), L.sy(5))):
            rows = max(1, (n + cols - 1) // cols)
            pool_h = rows * (ch + gap) - gap
            if pool_h + fixed + 3 * L.sy(12) <= span:
                chosen = (cols, ch, gap, rows, pool_h)
                break
        if chosen is None:
            cols = 6
            ch, gap = L.sy(52), L.sy(5)
            rows = max(1, (n + cols - 1) // cols)
            chosen = (cols, ch, gap, rows, rows * (ch + gap) - gap)
        cols, ch, gap, rows, pool_h = chosen
        pool_bottom = POOL_TOP + pool_h
        self._pool_lay = {"x": RX, "y": POOL_TOP,
                          "cw": L.sx(166) if cols == 5 else L.sx(138),
                          "ch": ch, "gap": gap, "cols": cols,
                          "bottom": pool_bottom}
        gapt = max(L.sy(12), min(L.sy(120), (span - pool_h - fixed) / 3.0))
        self._bench_y = int(pool_bottom + gapt)
        self._bench_card_y = self._bench_y + L.sy(26)
        self._bench_bottom = self._bench_card_y + L.sy(4) + brows * L.sy(32)
        self._wp_y = int(self._bench_bottom + gapt)
        self.sell_rect = pygame.Rect(RX, int(self._wp_y + L.sy(74) + gapt),
                                     RW, L.sy(96))

    # ================================================================ 工具
    def say(self, s):
        self.msg = s
        self.msg_t = 2.6

    def _ease(self, p):
        p = 0.0 if p < 0 else (1.0 if p > 1 else p)
        return 1 - (1 - p) ** 3

    def _p(self, idx, base=0.0, step=0.07, dur=0.26):
        if self._t_enter is None:
            return 1.0
        return self._ease((self._t_cur - self._t_enter - base - idx * step) / dur)

    def _txt(self, screen, p, s, pos, size, color, **kw):
        """size 由调用处以 L.ss(1920 基准字号) 给出，这里只处理透明度/亮度。"""
        kw.setdefault("anchor", "topleft")
        a = int(kw.pop("alpha", 255) * max(0.0, min(1.0, p)))
        if p < 0.999:
            color = dim(color, 0.25 + 0.75 * p)
        blit_text(screen, s, (int(pos[0]), int(pos[1])), size, color, alpha=a,
                  **kw)

    def _px(self, screen, p, s, pos, size, color, **kw):
        """装饰性英文/数字：等宽小字。size 同样以 L.ss() 传入。"""
        kw.setdefault("anchor", "topleft")
        a = int(kw.pop("alpha", 255) * max(0.0, min(1.0, p)))
        if p < 0.999:
            color = dim(color, 0.25 + 0.75 * p)
        blit_text(screen, s, (int(pos[0]), int(pos[1])), max(8, int(size)),
                  color, mono=True, alpha=a, **kw)

    def _c(self, col, p):
        return col if p >= 0.999 else dim(col, 0.18 + 0.82 * p)

    def _badge(self, screen, num, x, y, p=1.0):
        plate = pygame.Rect(int(x), int(y), L.sx(20), L.sy(18))
        pygame.draw.rect(screen, self._c(AMBER, p), plate)
        blit_text(screen, num, plate.center, L.ss(11), (12, 10, 8),
                  anchor="center", bold=True, mono=True,
                  alpha=int(255 * max(0.0, min(1.0, p))))

    def _divider(self, screen, x0, y, x1, p=1.0, color=(74, 54, 26)):
        T.dotted(screen, (x0, y), (x1, y), self._c(color, p), L.sx(9),
                 L.sx(3), 1)

    def _grid_cell(self, pos):
        if not self.grid_rect.collidepoint(pos):
            return None
        c = int((pos[0] - self.grid_rect.x) // self.cell)
        r = int((pos[1] - self.grid_rect.y) // self.cell)
        if 0 <= r < self.run.deck.grid.h and 0 <= c < self.run.deck.grid.w:
            return (r, c)
        return None

    # ================================================================ 交互
    def _pick(self, card):
        g = self.run.deck.grid
        self.held_was_placed = bool(card.anchor)
        self.origin = "grid" if card.anchor else "vault"
        self.origin_anchor = card.anchor
        self.origin_rot = card.rot
        if card.anchor:
            g.remove(card)
        elif card in self.run.deck.vault:
            self.run.deck.vault.remove(card)
        self.held = card
        self.rot = card.rot
        self._pulse[card.uid] = self._t_cur
        self._hover_key = None
        self._drag_xy = None
        self.say(f"拿起 {card.name}：拖到网格松手放下；R 旋转")

    def click(self, pos, button):
        run = self.run
        g = run.deck.grid
        if button == 3:
            if self.held:
                self._drop()
            return
        if button != 1:
            return
        if self.held is not None:
            return
        for rect, pid, name in self.plugin_rects:
            if rect.collidepoint(pos):
                res = pr.store_plugin_in_backpack(run, pid)
                if res.get("ok"):
                    self.say("已存入背包：%s（%d/%d）" % (
                        name, len(run.plugin_backpack),
                        pr.PLUGIN_BACKPACK_CAPACITY))
                else:
                    self.say(res.get("reason") or "无法存入背包")
                return
        for rect, pid, name in self.backpack_rects:
            if rect.collidepoint(pos):
                try:
                    res = pr.restore_plugin_from_backpack(
                        run, pid, catalog=self._plugin_catalog)
                except Exception:
                    res = {"ok": False, "reason": "插件目录不可用"}
                if res.get("ok"):
                    msg = "已装回插件架：%s" % name
                    if res.get("synthesized"):
                        msg += "，触发套装合成"
                    self.say(msg)
                else:
                    self.say(res.get("reason") or "无法装回插件架")
                return
        for rect, card in self.tray_rects:
            if rect.collidepoint(pos) and card is not None:
                self._pick(card)
                return
        cell = self._grid_cell(pos)
        if cell is not None:
            card = g.at(cell[0], cell[1])
            if card is not None:
                self._pick(card)
            return
        for i, rect in enumerate(self.rd_rects):
            if rect.collidepoint(pos):
                run.set_rd(i)
                self.say(["高保真：100% 上限", "平衡：75% 上限",
                          "低码率：50% 上限"][i])
                return

    def _drop(self):
        card = self.held
        self.held = None
        self.origin = None
        if card is None:
            return
        self._hover_key = None
        if not self.run.deck.grid.auto_place(card):
            if card not in self.run.deck.vault:
                self.run.deck.vault.append(card)
        self.say("已放回")

    def _over_tray(self, pos):
        for rect, _card in self.tray_rects:
            if rect.collidepoint(pos):
                return True
        lay = self._pool_lay or {"x": RX, "y": POOL_TOP, "cw": L.sx(166),
                                 "ch": L.sy(78), "gap": L.sy(8), "cols": 5,
                                 "bottom": L.sy(452)}
        return pygame.Rect(lay["x"], lay["y"],
                           lay["cols"] * (lay["cw"] + lay["gap"]),
                           lay["bottom"] - lay["y"]).collidepoint(pos)

    def _place_record(self, card, n=None):
        cells = list(card.cells())
        rows = [c[0] for c in cells]
        cols = [c[1] for c in cells]
        self._place = {
            "rect": (min(rows), min(cols),
                     max(rows) - min(rows) + 1, max(cols) - min(cols) + 1),
            "t0": self._now,
            "n": n if n is not None else len(cells),
        }

    def release(self, pos):
        """鼠标松开：落点决定放置/回仓库/回原位。"""
        if self.held is None:
            return
        card = self.held
        self.held = None
        self._hover_key = None
        g = self.run.deck.grid
        if self.sell_rect.collidepoint(pos):
            price = self.run.sell_card(card)
            self.say(f"卖出 {card.name} +{price} 碎片")
            self._fx_sell = {"t0": self._now, "price": price,
                             "x0": self.sell_rect.centerx,
                             "y0": self.sell_rect.centery}
            self.origin = None
            return
        cell = self._grid_cell(pos)
        if cell is not None:
            r, c = cell
            target = g.at(r, c)
            if target is not None and target is not card and \
                    target.key == card.key and not target.up and not card.up:
                tr, tc = target.anchor
                trot = target.rot
                g.remove(target)
                if target in self.run.deck.cards:
                    self.run.deck.cards.remove(target)
                card.up = True
                if g.place(card, tr, tc, trot):
                    self.say(f"{card.name} ++ 升级完成")
                    self._place_record(card)
                    self.origin = None
                    return
            before = len(g.owner)
            if g.place(card, r, c, self.rot):
                self.say("已放置")
                self._place_record(card, max(1, len(g.owner) - before))
                self.origin = None
                return
            self.say("放不下：越界、重叠或坏死格")
        elif self._over_tray(pos):
            if card not in self.run.deck.vault:
                self.run.deck.vault.append(card)
            self.say("已放回仓库")
            self.origin = None
            return
        # 无效落点：网格牌回原位，仓库牌留在仓库
        if self.origin == "grid" and self.origin_anchor is not None:
            r, c = self.origin_anchor
            if g.place(card, r, c, self.origin_rot):
                self.say("放回原位")
                self.origin = None
                return
        if self.origin == "vault":
            if card not in self.run.deck.vault:
                self.run.deck.vault.append(card)
            self.say("已放回仓库")
        elif not g.auto_place(card):
            if card not in self.run.deck.vault:
                self.run.deck.vault.append(card)
            self.say("放不下，已进仓库")
        else:
            self.say("已自动放置")
        self.origin = None

    def key(self, key):
        if key == pygame.K_r and self.held:
            self.rot = 1 - self.rot
            self._hover_key = None
            self.say("旋转 90°")
        elif key == pygame.K_ESCAPE and self.held:
            self._drop()

    def auto_arrange(self):
        run = self.run
        g = run.deck.grid
        self.held = None
        self.origin = None
        for card in list(run.deck.cards):
            if card.anchor:
                g.remove(card)
        run.deck.vault = [c for c in run.deck.cards if not c.anchor]
        for card in sorted(list(run.deck.cards),
                           key=lambda c: -(c.d["shape"][0] * c.d["shape"][1])):
            if g.auto_place(card):
                if card in run.deck.vault:
                    run.deck.vault.remove(card)
        placed = [c for c in run.deck.cards if c.anchor]
        placed.sort(key=lambda c: c.d["shape"][0] * c.d["shape"][1])
        while g.free_count() < 1 and placed:
            card = placed.pop(0)
            g.remove(card)
            if card not in run.deck.vault:
                run.deck.vault.append(card)
        self.say("自动整理完成：至少留 1 格空闲")

    # ================================================================ 绘制
    def draw(self, screen, t=0.0):
        self._t_cur = t
        self._now = t
        if self._prev_t is None:
            self._dt = 1 / 60
        else:
            self._dt = max(0.001, min(0.08, t - self._prev_t))
        self._prev_t = t
        if self._t_enter is None:
            # 截图/测试只画一帧（t≈0）时直接给成片，不卡在入场动画第 0 帧
            self._t_enter = (t - 9.0) if t <= 0.001 else t
            self._intro_t0 = (t - 9.0) if t <= 0.001 else t
        if self.msg_t > 0:
            self.msg_t = max(0.0, self.msg_t - self._dt)

        self._layout()
        self._layout_right()
        self.tray_rects = []
        self.plugin_rects = []
        self.backpack_rects = []
        self.buttons = {}
        self.reg_rects = {}
        self.rd_rects = []

        g = self.run.deck.grid
        self._draw_bg(screen)
        self._draw_header(screen)
        self._draw_grid(screen, g)
        self._draw_pool(screen)
        self._draw_bench(screen)
        self._draw_work_point(screen)
        self._draw_sell(screen)
        self._draw_sell_fx(screen)
        self._draw_plugins(screen)
        self._draw_msg(screen)
        self._draw_held(screen)
        self._draw_frame(screen)
        # 战斗 → 整备：先出几行加载代码，再整体淡入界面（约 1.4s）
        if self._intro_t0 is not None:
            T.code_loading(screen, t - self._intro_t0, 1.40, self._code_lines,
                           hold=0.95)

    # ---------------------------------------------------------------- 底
    def _draw_bg(self, screen):
        screen.fill((10, 9, 7))
        for gx in range(0, W, L.sx(48)):
            pygame.draw.line(screen, (24, 19, 12), (gx, 0), (gx, H), 1)
        for gy in range(0, H, L.sy(48)):
            pygame.draw.line(screen, (24, 19, 12), (0, gy), (W, gy), 1)
        glow(screen, W // 2, H // 2, L.sx(680), (76, 50, 18), 0.09)

    # ---------------------------------------------------------------- 抬头
    def _draw_header(self, screen):
        run = self.run
        p = self._p(0)
        self._px(screen, p, "> LOADOUT", (LX, L.sy(26)), L.ss(9), T.UI_AMBER_M)
        self._txt(screen, p, "整备", (LX - L.sx(4), L.sy(46)), L.ss(30), AMBER,
                  bold=True)
        if self.context_text:
            sub = f"{self.context_text}  ·  碎片 {run.shards}"
        else:
            sub = (f"{run.zone_name}  ·  下一步 "
                   f"{run.room['code'] if run.room else '—'}  ·  碎片 {run.shards}")
        self._txt(screen, p, sub, (LX, L.sy(92)), L.ss(12), DIM)

    # ---------------------------------------------------------------- 网格
    def _draw_grid(self, screen, g):
        p = self._p(1)
        r = self.grid_rect
        self._badge(screen, "1", LX, L.sy(146), p)
        self._px(screen, p, "MEMORY GRID", (LX + L.sx(28), L.sy(148)),
                 L.ss(10), T.UI_AMBER_M)

        T.panel_block(screen, (r.x - L.sx(14), r.y - L.sy(14),
                               r.w + L.sx(28), r.h + L.sy(28)),
                      fill=(8, 7, 6, 210), line=self._c(GRID_LINE, p))

        for y in range(g.h):
            for x in range(g.w):
                cell = pygame.Rect(r.x + x * self.cell, r.y + y * self.cell,
                                   self.cell, self.cell)
                if (y, x) in g.dead:
                    pygame.draw.rect(screen, self._c((38, 12, 16), p), cell)
                    pygame.draw.rect(screen, self._c((104, 32, 42), p), cell, 1)
                    for i in range(3):
                        pygame.draw.circle(
                            screen, self._c((140, 44, 56), p),
                            (cell.centerx + L.sx(((i * 17) % 26) - 13),
                             cell.centery + L.sy(((i * 23) % 22) - 11)),
                            L.ss(2))
                else:
                    pygame.draw.rect(screen, self._c((16, 13, 10), p), cell)
                    pygame.draw.rect(screen, self._c((48, 36, 22), p), cell, 1)
                    for (ax, ay, dx, dy) in ((cell.x, cell.y, 1, 1),
                                             (cell.right, cell.bottom, -1, -1)):
                        pygame.draw.line(screen, self._c((70, 52, 26), p),
                                         (ax, ay),
                                         (ax + dx * L.sx(7), ay), 1)
                        pygame.draw.line(screen, self._c((70, 52, 26), p),
                                         (ax, ay),
                                         (ax, ay + dy * L.sy(7)), 1)

        # 已放入的卡（整块画，避免相邻卡共享边框而糊在一起）
        done = set()
        for card in g.all_cards():
            if card in done or not card.anchor:
                continue
            done.add(card)
            cells = card.cells()
            rows = [c[0] for c in cells]
            cols = [c[1] for c in cells]
            rr = pygame.Rect(r.x + min(cols) * self.cell,
                             r.y + min(rows) * self.cell,
                             (max(cols) - min(cols) + 1) * self.cell,
                             (max(rows) - min(rows) + 1) * self.cell)
            rr = rr.inflate(-L.ss(2), -L.ss(2))
            col = card.color
            surf = pygame.Surface(rr.size, pygame.SRCALPHA)
            surf.fill((*col, int(46 * max(0.15, p))))
            screen.blit(surf, rr.topleft)
            pygame.draw.rect(screen, self._c(GOLD if card.up else col, p),
                             rr, 2)
            self._txt(screen, p, card.name,
                      (rr.centerx, rr.centery - L.sy(10)), L.ss(17),
                      GOLD if card.up else WHITE, bold=True, anchor="center")
            self._px(screen, p, SHAPE_NAMES[card.d["shape"]],
                     (rr.centerx, rr.centery + L.sy(12)), L.ss(8),
                     dim(col, 0.95), anchor="center")
            if g.card_corroded(card):
                pygame.draw.line(screen, self._c(RED, p),
                                 (rr.x + L.sx(5), rr.y + L.sy(5)),
                                 (rr.right - L.sx(5), rr.bottom - L.sy(5)),
                                 L.ss(3))
                self._px(screen, p, "CORRODED",
                         (rr.centerx, rr.bottom + L.sy(3)), L.ss(8), RED,
                         anchor="midtop")

        self._draw_place_fx(screen)
        self._draw_preview(screen, g)
        self._draw_stats(screen, p)

    def _draw_preview(self, screen, g):
        """拖拽落点：格子按 40ms/格 依次点亮，不用圆环。"""
        card = self.held
        if card is None:
            return
        cell_pos = self._grid_cell(pygame.mouse.get_pos())
        if cell_pos is None:
            return
        r0, c0 = cell_pos
        key = (card.uid, r0, c0, self.rot)
        if self._hover_key != key:
            self._hover_key = key
            self._hover_t0 = self._t_cur
        w, h = card.shape
        ok = g.can_place(card, r0, c0, self.rot)
        col = GREEN if ok else RED
        r = self.grid_rect
        lit = 0
        for i, (rr_, cc_) in enumerate(card.cells(r0, c0)):
            if not (0 <= rr_ < g.h and 0 <= cc_ < g.w):
                continue
            k = (self._t_cur - self._hover_t0 - i * 0.04) / 0.14
            if k <= 0:
                continue
            k = min(1.0, k)
            cell = pygame.Rect(r.x + cc_ * self.cell, r.y + rr_ * self.cell,
                               self.cell, self.cell)
            s = pygame.Surface((cell.w - L.ss(6), cell.h - L.ss(6)),
                               pygame.SRCALPHA)
            s.fill((*col, int(110 * k)))
            screen.blit(s, (cell.x + L.ss(3), cell.y + L.ss(3)))
            pygame.draw.rect(screen, col, cell, 1)
            T.corners(screen, cell.inflate(-L.ss(6), -L.ss(6)), col, L.ss(8),
                      2)
            lit += 1
        foot = pygame.Rect(r.x + c0 * self.cell, r.y + r0 * self.cell,
                           w * self.cell, h * self.cell)
        T.dashed_rect(screen, foot, col, L.sx(8), L.sx(3))
        blit_text(screen, f"{card.name}  {w}×{h} · {min(lit, w * h)}/{w * h} 格",
                  (foot.x, foot.y - L.sy(18)), L.ss(11), col)

    def _draw_place_fx(self, screen):
        """放下后：一道连续光带整张卡自上而下扫过，方格之间不分段。"""
        fx = self._place
        if not fx:
            return
        age = self._t_cur - fx["t0"]
        dur = 0.44
        if age < 0 or age > dur + 0.55:
            self._place = None
            return
        r0, c0, hh, ww = fx["rect"]
        r = self.grid_rect
        rect = pygame.Rect(r.x + c0 * self.cell + 1, r.y + r0 * self.cell + 1,
                           ww * self.cell - 2, hh * self.cell - 2)
        k = max(0.0, min(1.0, age / dur))
        sweep = k * k * (3 - 2 * k)          # 匀速感更强的平滑扫描
        band_h = max(L.sy(26), int(rect.h * 0.55))
        by = rect.y - band_h + int((rect.h + band_h) * sweep)
        band = pygame.Surface((rect.w, band_h), pygame.SRCALPHA)
        for i in range(band_h):
            t = i / max(1, band_h - 1)
            f = math.sin(math.pi * t) ** 1.6
            band.fill((int(148 * f), int(168 * f), int(176 * f), 255),
                      (0, i, rect.w, 1))
        old_clip = screen.get_clip()
        screen.set_clip(rect)
        screen.blit(band, (rect.x, by), special_flags=pygame.BLEND_RGB_ADD)
        screen.set_clip(old_clip)
        # 扫过之后的余辉
        if age > dur:
            k2 = min(1.0, (age - dur) / 0.5)
            glow_s = pygame.Surface(rect.size, pygame.SRCALPHA)
            glow_s.fill((*PALE, int(46 * (1 - k2))))
            screen.blit(glow_s, rect.topleft)
        # +N 格
        k3 = min(1.0, age / 0.6)
        blit_text(screen, f"+{fx['n']} 格",
                  (rect.x + L.sx(4), rect.y - L.sy(20) - L.sy(12) * k3),
                  L.ss(12), PALE, alpha=int(235 * (1 - k3) ** 1.4))

    def _shown_occ(self):
        g = self.run.deck.grid
        occ = len(g.owner)
        if self._occ_prev is None:
            self._occ_prev = occ
            return float(occ)
        if occ != self._occ_prev:
            self._occ_anim = {"from": self._occ_shown(), "to": occ,
                              "t0": self._t_cur}
            self._occ_prev = occ
        return self._occ_shown()

    def _occ_shown(self):
        a = self._occ_anim
        if not a:
            return float(len(self.run.deck.grid.owner))
        k = self._ease((self._t_cur - a["t0"]) / 0.42)
        return a["from"] + (a["to"] - a["from"]) * k

    def _draw_stats(self, screen, p):
        g = self.run.deck.grid
        sy = self.grid_rect.bottom + L.sy(30)
        occ = self._shown_occ()
        dead = len(g.dead)
        free = g.free_count()
        total = g.w * g.h
        self._txt(screen, p, "占用", (LX, sy), L.ss(12), T.UI_AMBER_M)
        self._txt(screen, p, f"{int(round(occ)):02d}",
                  (LX + L.sx(32), sy - L.sy(5)), L.ss(17), WHITE, bold=True,
                  mono=True)
        self._txt(screen, p, f"/{total}", (LX + L.sx(62), sy), L.ss(11), DIM,
                  mono=True)
        self._txt(screen, p, "空闲", (LX + L.sx(112), sy), L.ss(12),
                  T.UI_AMBER_M)
        self._txt(screen, p, f"{free:02d}",
                  (LX + L.sx(144), sy - L.sy(5)), L.ss(17),
                  GREEN if free >= 3 else RED, bold=True, mono=True)
        if dead:
            self._txt(screen, p, "坏格", (LX + L.sx(190), sy), L.ss(12),
                      T.UI_AMBER_M)
            self._txt(screen, p, f"{dead:02d}",
                      (LX + L.sx(222), sy - L.sy(5)), L.ss(17), RED, bold=True,
                      mono=True)
        if free < 3:
            self._txt(screen, p, "空闲不足 3 格，开战会失败",
                      (LX, sy + L.sy(24)), L.ss(11), RED)
        q = self.run.deck.quality(0)
        qcol = GREEN if q >= 75 else (AMBER if q >= 50 else RED)
        qy = sy + (L.sy(42) if free < 3 else L.sy(24))
        T.seg_bar(screen, LX, qy, L.sx(240), q / 100.0, qcol, segs=12,
                  h=L.sy(8), gap=L.sx(3), empty=(40, 30, 16))
        self._txt(screen, p, f"画质 {int(q)}%",
                  (LX + L.sx(250), qy - L.sy(3)), L.ss(12), qcol, mono=True)

    # ---------------------------------------------------------------- 卡池
    def _pool_lit(self, card):
        """0=未放入（亮），1=已放入（暗）。用 0.22s 过渡。"""
        placed = bool(card.anchor)
        target = 1.0 if placed else 0.0
        st = self._pool_state.get(card.uid)
        if st is None:
            st = {"from": target, "to": target, "cur": target,
                  "t0": self._t_cur}
            self._pool_state[card.uid] = st
        elif abs(st["to"] - target) > 1e-6:
            st = {"from": st["cur"], "to": target, "cur": st["cur"],
                  "t0": self._t_cur}
            self._pool_state[card.uid] = st
        k = self._ease((self._t_cur - st["t0"]) / 0.22)
        st["cur"] = st["from"] + (st["to"] - st["from"]) * k
        return st["cur"]

    def _draw_pool(self, screen):
        p = self._p(2)
        lay = self._pool_lay
        x, y = lay["x"], lay["y"]
        cw, ch, gap = lay["cw"], lay["ch"], lay["gap"]
        cols = lay["cols"]
        compact = ch < L.sy(68)
        cards = sorted(list(self.run.deck.cards),
                       key=lambda c: (c.key, c.up, c.uid))
        placed = sum(1 for c in cards if c.anchor)

        self._badge(screen, "2", L.sx(664), L.sy(86), p)
        self._px(screen, p, "CARD POOL", (RX, L.sy(88)), L.ss(10),
                 T.UI_AMBER_M)
        self._px(screen, p, f"{placed}/{len(cards)} IN GRID",
                 (L.sx(1552), L.sy(89)), L.ss(9), T.UI_AMBER_L,
                 anchor="topright")
        self._divider(screen, RX, L.sy(104), L.sx(1552), p)

        for i, card in enumerate(cards):
            r = pygame.Rect(x + (i % cols) * (cw + gap),
                            y + (i // cols) * (ch + gap), cw, ch)
            self.tray_rects.append((r, card))
            d = self._pool_lit(card)
            col = card.color
            lit_col = mix(col, dim(col, 0.38), d)
            name_col = mix(WHITE, (122, 128, 138), d)
            pygame.draw.rect(screen,
                             self._c(mix((13, 11, 8), col,
                                         0.16 * (1 - 0.6 * d)), p), r)
            pygame.draw.rect(screen, self._c(lit_col, p), r, 1)
            pygame.draw.rect(screen, self._c(lit_col, p),
                             (r.x + 1, r.y + 1, r.w - 2, L.sy(3)))
            gw, gh = card.d["shape"]
            iy = r.y + (L.sy(34) if not compact else L.sy(28))
            for yy in range(gh):
                for xx in range(gw):
                    cell = pygame.Rect(r.x + L.sx(12) + xx * L.sx(9),
                                       iy + yy * L.sy(9), L.sx(8), L.sy(8))
                    pygame.draw.rect(screen, self._c(lit_col, p), cell, 1)
            self._txt(screen, p, card.name, (r.x + L.sx(12), r.y + L.sy(8)),
                      L.ss(16) if not compact else L.ss(14),
                      GOLD if card.up else name_col, bold=True)
            if not compact:
                self._px(screen, p, SHAPE_NAMES[card.d["shape"]],
                         (r.x + L.sx(14) + gw * L.sx(9), iy + 1), L.ss(9),
                         dim(col, 0.9))
            if card.up:
                self._px(screen, p, "++", (r.right - L.sx(8), r.y + L.sy(8)),
                         L.ss(10), GOLD, anchor="topright")
            t0 = self._pulse.get(card.uid)
            if t0 is not None:
                age = self._t_cur - t0
                if age < 0 or age > 0.32:
                    self._pulse.pop(card.uid, None)
                else:
                    k = max(0.0, min(1.0, age / 0.32))
                    g2 = r.inflate(int(L.ss(14) * k), int(L.ss(14) * k))
                    pygame.draw.rect(screen, dim(AMBER, 1 - k), g2, 1)

        # 卡池高亮框：拿到哪张就滑到哪张
        target = None
        if self.held is not None:
            for rr, cc in self.tray_rects:
                if cc is self.held:
                    target = rr
                    break
        if target is None:
            self._hl = None
        else:
            if self._hl is None:
                self._hl = [float(target.x), float(target.y),
                            float(target.w), float(target.h)]
            k = 1 - math.exp(-self._dt * 16)
            for j, tv in enumerate((target.x, target.y, target.w, target.h)):
                self._hl[j] += (tv - self._hl[j]) * k
            box = pygame.Rect(int(self._hl[0]), int(self._hl[1]),
                              int(self._hl[2]), int(self._hl[3])).inflate(
                                  L.ss(10), L.ss(10))
            pygame.draw.rect(screen, AMBER, box, 2)
            T.corners(screen, box, WHITE, L.ss(12), 2)

    # ---------------------------------------------------------------- BENCH
    def _draw_bench(self, screen):
        p = self._p(3)
        bench = list(self.run.deck.vault)
        by = self._bench_y
        self._badge(screen, "3", L.sx(664), by - L.sy(2), p)
        self._txt(screen, p, "BENCH", (RX, by), L.ss(16), AMBER)
        self._txt(screen, p, f"{len(bench)} 张未入网格",
                  (RX + L.sx(76), by + L.sy(3)), L.ss(12), (150, 166, 186))
        self._divider(screen, RX, by + L.sy(22), L.sx(1552), p)

        shown = bench[:12]
        cy = self._bench_card_y + L.sy(4)
        if not shown:
            box = pygame.Rect(RX, cy, RW, L.sy(28))
            T.dashed_rect(screen, box, self._c(GRID_LINE, p), L.sx(7),
                          L.sx(3))
            self._txt(screen, p, "所有卡都在卡组里。",
                      (box.x + L.sx(12), box.y + L.sy(6)), L.ss(12),
                      (140, 156, 176))
            return
        for i, card in enumerate(shown):
            col = CARD_DEFS[card.key]["color"]
            r = pygame.Rect(RX + (i % 3) * L.sx(196),
                            cy + (i // 3) * L.sy(32), L.sx(188), L.sy(28))
            pygame.draw.rect(screen, self._c(dim(col, 0.12), p), r)
            pygame.draw.rect(screen, self._c(dim(col, 0.8), p), r, 1)
            self._txt(screen, p, card.name, (r.x + L.sx(8), r.y + L.sy(6)),
                      L.ss(12), WHITE)
            self._px(screen, p, SHAPE_NAMES[card.d["shape"]],
                     (r.right - L.sx(8), r.y + L.sy(8)), L.ss(8),
                     dim(col, 0.85), anchor="topright")

    # ---------------------------------------------------------------- 画质档位
    def _draw_work_point(self, screen):
        p = self._p(4)
        y = self._wp_y
        self._badge(screen, "4", L.sx(664), y - L.sy(2), p)
        self._px(screen, p, "WORK POINT", (RX, y), L.ss(10), T.UI_AMBER_M)
        labels = [("高保真", "100%", GREEN), ("平衡", "75%", AMBER),
                  ("低码率", "50%", RED)]
        self.rd_rects = []
        for i, (nm, cap, col) in enumerate(labels):
            r = pygame.Rect(RX + i * L.sx(150), y + L.sy(22), L.sx(138),
                            L.sy(52))
            on = self.run.rd_choice == i
            pygame.draw.rect(screen, self._c(dim(col, 0.10 if on else 0.05), p),
                             r)
            pygame.draw.rect(screen, self._c(dim(col, 0.55), p), r, 1)
            self._txt(screen, p, nm, (r.x + L.sx(10), r.y + L.sy(7)),
                      L.ss(14), WHITE)
            self._txt(screen, p, cap, (r.right - L.sx(10), r.y + L.sy(8)),
                      L.ss(14), col, mono=True, anchor="topright")
            self.rd_rects.append(r)

        if not self.rd_rects:
            return
        idx = max(0, min(len(self.rd_rects) - 1, self.run.rd_choice))
        tx = self.rd_rects[idx].x
        if self._rd_x is None:
            self._rd_x = float(tx)
        else:
            self._rd_x += (tx - self._rd_x) * (1 - math.exp(-self._dt * 12))
            if abs(tx - self._rd_x) < 0.4:
                self._rd_x = float(tx)
        box = pygame.Rect(int(self._rd_x), y + L.sy(22), L.sx(138), L.sy(52))
        pygame.draw.rect(screen, self._c(AMBER, p), box, 2)
        T.corners(screen, box, WHITE, L.ss(10), 2)

    # ---------------------------------------------------------------- SELL
    def _draw_sell(self, screen):
        p = self._p(5)
        r = self.sell_rect
        self._badge(screen, "5", r.x - L.sx(26), r.y - L.sy(2), p)
        hov = self.held is not None and r.collidepoint(pygame.mouse.get_pos())
        fill = (54, 30, 16) if hov else (26, 18, 20)
        pygame.draw.rect(screen, self._c(fill, p), r)
        pygame.draw.rect(screen, self._c(WHITE if hov else GOLD, p), r,
                         L.ss(3) if hov else L.ss(2))
        T.corners(screen, r.inflate(-L.ss(8), -L.ss(8)), self._c(AMBER, p),
                  L.ss(14), 2)
        glow(screen, r.centerx, r.centery, L.sx(210), GOLD,
             0.13 if hov else 0.06)
        # 斜线底纹：不写字也能看出这是“丢弃区”
        hatch = pygame.Surface((r.w - L.ss(6), r.h - L.ss(6)),
                               pygame.SRCALPHA)
        for hx in range(-r.h, r.w, L.sx(18)):
            pygame.draw.line(hatch, (*AMBER, 16), (hx, r.h), (hx + r.h, 0), 1)
        screen.blit(hatch, (r.x + L.ss(3), r.y + L.ss(3)))
        self._txt(screen, p, "SELL / 卖卡", (r.x + L.sx(20), r.y + L.sy(14)),
                  L.ss(17), GOLD, bold=True)
        if self.held:
            price = self.run.card_sell_price(self.held)
            self._txt(screen, p, f"+{price} 碎片",
                      (r.right - L.sx(24), r.centery), L.ss(24), WHITE,
                      bold=True, anchor="midright")

    def _draw_sell_fx(self, screen):
        """卖卡：数字累加后飞向顶部 SHARDS。"""
        fs = getattr(self, "_fx_sell", None)
        if not fs:
            return
        age = self._t_cur - fs["t0"]
        if age < 0 or age > 0.7:
            self._fx_sell = None
            return
        k = min(1.0, age / 0.55)
        shown = int(fs["price"] * min(1.0, k * 1.6))
        x0 = fs.get("x0", L.sx(1200))
        y0 = fs.get("y0", L.sy(740))
        x = x0 + (L.sx(1490) - x0) * (1 - (1 - k) ** 2)
        y = y0 + (L.sy(44) - y0) * (1 - (1 - k) ** 2)
        blit_text(screen, f"+{shown} 碎片", (x, y), L.ss(22), (255, 236, 180),
                  anchor="center", bold=True, alpha=int(255 * (1 - k ** 3)))
        glow(screen, x, y, L.sx(34), GOLD, 0.35 * (1 - k))

    # ---------------------------------------------------------------- 插件架
    def _draw_plugins(self, screen):
        """右侧留白列：插件架 + 2 格插件背包。"""
        p = self._p(2)
        entries = self.plugin_entries()
        bag_entries = self.plugin_backpack_entries()
        capacity = max(1, int(getattr(self.run, "plugin_capacity", 4) or 4))
        used = len(self.run.plugins)
        x, w = PLUGIN_X, PLUGIN_W
        top = POOL_TOP
        bottom = MSG_Y - L.sy(24)

        # 背包区固定在列底，插件架按剩余高度自适应；6 格时卡片会相应缩矮。
        bag_cap = pr.PLUGIN_BACKPACK_CAPACITY
        bag_ids = list(getattr(self.run, "plugin_backpack", []) or [])
        bag_used = len(bag_ids)
        bag_card_h = L.sy(126)
        bag_cards_top = bottom - bag_card_h
        bag_divider_y = bag_cards_top - L.sy(10)
        bag_title_y = bag_divider_y - L.sy(16)
        rack_bottom = bag_title_y - L.sy(16)

        self._badge(screen, "6", x - L.sx(26), L.sy(86), p)
        self._txt(screen, p, "插件架", (x, L.sy(88)), L.ss(16), AMBER, bold=True)
        count_col = GOLD if used >= capacity else (AMBER if used else DIM)
        self._txt(screen, p, f"{used}/{capacity}", (x + w, L.sy(88)),
                  L.ss(15), count_col, bold=True, mono=True, anchor="topright")
        self._divider(screen, x, L.sy(104), x + w, p)

        rows = max(capacity, used, 1)
        gap = L.sy(10)
        avail = rack_bottom - top
        row_h = int(min(L.sy(134), (avail - gap * (rows - 1)) / float(rows)))
        y = top
        for i in range(rows):
            rect = pygame.Rect(x, y, w, row_h)
            if i < used:
                item = entries[i] if i < len(entries) else None
                self._draw_plugin_card(screen, rect, i, item, p)
                pid = str((item or {}).get("id") or self.run.plugins[i])
                name = str((item or {}).get("name") or pid)
                self.plugin_rects.append((rect, pid, name))
            else:
                self._draw_plugin_empty(screen, rect, i, p)
            y += row_h + gap
        if y + L.sy(18) <= bag_title_y - L.sy(8):
            if used == 0:
                tip = "尚未安装插件 · 可在商店或事件中获得"
            elif used >= capacity:
                tip = "插件架已满 · 点击插件卡可存入背包"
            else:
                tip = "点击插件卡可存入背包 · 背包内不生效"
            self._txt(screen, p, tip, (x, y + L.sy(2)), L.ss(10),
                      (140, 126, 102))

        # 插件背包（固定 2 格，和插件架同列，位于整备页右下）
        self._badge(screen, "7", x - L.sx(26), bag_title_y - L.sy(2), p)
        self._txt(screen, p, "插件背包", (x, bag_title_y), L.ss(16),
                  AMBER, bold=True)
        bag_col = GOLD if bag_used >= bag_cap else (AMBER if bag_used else DIM)
        self._txt(screen, p, f"{bag_used}/{bag_cap}", (x + w, bag_title_y),
                  L.ss(15), bag_col, bold=True, mono=True, anchor="topright")
        self._divider(screen, x, bag_divider_y, x + w, p)

        bag_gap = L.sx(10)
        bag_w = (w - bag_gap) // 2
        for i in range(bag_cap):
            rect = pygame.Rect(x + i * (bag_w + bag_gap), bag_cards_top,
                               bag_w, bag_card_h)
            if i < bag_used:
                item = bag_entries[i] if i < len(bag_entries) else None
                pid = str((item or {}).get("id") or bag_ids[i])
                name = str((item or {}).get("name") or pid)
                self._draw_plugin_backpack_card(screen, rect, i, item, p)
                self.backpack_rects.append((rect, pid, name))
            else:
                self._draw_plugin_backpack_empty(screen, rect, i, p,
                                                 can_store=used > 0)

    @staticmethod
    def _plugin_color(item):
        pdef = (item or {}).get("def") or {}
        rarity = int(pdef.get("rarity", 0) or 0)
        return GOLD if rarity >= 2 else (CYAN if rarity == 1 else GREEN)

    def _draw_plugin_empty(self, screen, rect, idx, p):
        pygame.draw.rect(screen, self._c((10, 9, 7), p), rect)
        T.dashed_rect(screen, rect, self._c(GRID_LINE, p),
                      L.sx(7), L.sx(3))
        self._txt(screen, p, f"空插件位 {idx + 1:02d}",
                  (rect.centerx, rect.centery), L.ss(12),
                  (122, 104, 78), anchor="center")

    def _draw_plugin_backpack_empty(self, screen, rect, idx, p,
                                    can_store=True):
        pygame.draw.rect(screen, self._c((10, 9, 7), p), rect)
        T.dashed_rect(screen, rect, self._c(GRID_LINE, p),
                      L.sx(7), L.sx(3))
        self._txt(screen, p, f"空背包位 {idx + 1:02d}",
                  (rect.centerx, rect.centery - L.sy(10)), L.ss(11),
                  (122, 104, 78), anchor="center")
        hint = "点击插件卡存入" if can_store else "暂无插件可存入"
        self._txt(screen, p, hint,
                  (rect.centerx, rect.bottom - L.sy(22)), L.ss(9),
                  (100, 86, 66), anchor="midbottom")

    def _draw_plugin_backpack_card(self, screen, rect, idx, item, p):
        item = item or {}
        pdef = item.get("def") or {}
        col = self._plugin_color(item) if not item.get("missing") else RED
        name = str(item.get("name") or pdef.get("name") or item.get("id")
                   or "未知插件")
        desc = str(item.get("desc") or pdef.get("desc") or "")
        if item.get("missing"):
            desc = "插件目录中找不到该条目（%s）" % (item.get("id") or "?")
        elif item.get("copy") and not item.get("copy_active"):
            desc = (desc + "（背包中不生效）").strip()

        hover = rect.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(screen, self._c(dim(col, 0.12), p), rect)
        pygame.draw.rect(screen,
                         self._c(dim(col, 1.0 if hover else 0.82), p),
                         rect, 1)
        pygame.draw.rect(screen, self._c(col, p),
                         (rect.x + 1, rect.y + 1, rect.w - 2, L.sy(3)))
        T.corners(screen, rect.inflate(-L.ss(6), -L.ss(6)),
                  self._c(dim(col, 0.9), p), L.ss(9), 2)
        self._px(screen, p, f"{idx + 1:02d}",
                 (rect.x + L.sx(10), rect.y + L.sy(9)), L.ss(8),
                 T.UI_AMBER_M)
        self._txt(screen, p, name, (rect.x + L.sx(30), rect.y + L.sy(5)),
                  L.ss(13), GOLD if col == GOLD else WHITE, bold=True)
        if desc:
            size = L.ss(10)
            line_h = L.sy(15)
            top = rect.y + L.sy(30)
            max_lines = max(1, int((rect.bottom - L.sy(28) - top)
                                   / float(line_h)) + 1)
            max_lines = min(4, max_lines)
            lines = wrap(desc, size, rect.w - L.sx(20))
            if len(lines) > max_lines:
                lines = lines[:max_lines]
                lines[-1] = lines[-1] + "…"
            for n, line in enumerate(lines):
                self._txt(screen, p, line,
                          (rect.x + L.sx(10), top + n * line_h),
                          size, (228, 222, 210))
        T.dotted(screen, (rect.x + L.sx(10), rect.bottom - L.sy(26)),
                 (rect.right - L.sx(10), rect.bottom - L.sy(26)),
                 self._c((68, 52, 28), p), L.sx(7), L.sx(3), 1)
        self._txt(screen, p, "点击装回插件架",
                  (rect.x + L.sx(10), rect.bottom - L.sy(20)), L.ss(9),
                  (156, 128, 86))

    def _draw_plugin_card(self, screen, rect, idx, item, p):
        item = item or {}
        pdef = item.get("def") or {}
        col = self._plugin_color(item) if not item.get("missing") else RED
        name = str(item.get("name") or pdef.get("name") or item.get("id") or "未知插件")
        en = str(pdef.get("en") or "")
        desc = str(item.get("desc") or pdef.get("desc") or "")
        if item.get("missing"):
            desc = "插件目录中找不到该条目（%s）" % (item.get("id") or "?")
        elif item.get("copy_active"):
            src = item.get("copy_source") or ""
            if src:
                desc = (desc + " 当前复制自：" + str(src)).strip()

        hover = rect.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(screen, self._c(dim(col, 0.10), p), rect)
        pygame.draw.rect(screen, self._c(dim(col, 1.0 if hover else 0.82), p),
                         rect, 1)
        pygame.draw.rect(screen, self._c(col, p),
                         (rect.x + 1, rect.y + 1, rect.w - 2, L.sy(3)))
        T.corners(screen, rect.inflate(-L.ss(6), -L.ss(6)),
                  self._c(dim(col, 0.9), p), L.ss(9), 2)
        self._px(screen, p, f"{idx + 1:02d}",
                 (rect.x + L.sx(12), rect.y + L.sy(12)), L.ss(9),
                 T.UI_AMBER_M)
        self._txt(screen, p, name, (rect.x + L.sx(38), rect.y + L.sy(8)),
                  L.ss(16), GOLD if col == GOLD else WHITE, bold=True)
        if en:
            self._px(screen, p, en, (rect.right - L.sx(10), rect.y + L.sy(14)),
                     L.ss(8), dim(col, 0.9), anchor="topright")
        if desc:
            size = L.ss(11)
            line_h = L.sy(15)
            top = rect.y + L.sy(32)
            max_lines = max(1, int((rect.bottom - L.sy(8) - top - size)
                                   / float(line_h)) + 1)
            max_lines = min(5, max_lines)
            lines = wrap(desc, size, rect.w - L.sx(24))
            if len(lines) > max_lines:
                lines = lines[:max_lines]
                lines[-1] = lines[-1] + "…"
            for n, line in enumerate(lines):
                self._txt(screen, p, line,
                          (rect.x + L.sx(12), top + n * line_h),
                          size, (228, 222, 210))

    # ---------------------------------------------------------------- 字幕条
    def _draw_msg(self, screen):
        self._divider(screen, LX, MSG_Y - L.sy(6), L.sx(1552), 1.0)
        self._px(screen, 1.0, ">", (LX, MSG_Y), L.ss(11), AMBER)
        if self.msg_t > 0 and self.msg:
            self._txt(screen, 1.0, self.msg, (LX + L.sx(20), MSG_Y - L.sy(1)),
                      L.ss(13), WHITE)
        else:
            self._txt(screen, 1.0,
                      "拖卡进网格 · 拖到 SELL 卖 · R 旋转 · 点击插件存包/装回 · ESC 返回",
                      (LX + L.sx(20), MSG_Y - L.sy(1)), L.ss(12),
                      (128, 142, 160))

    # ---------------------------------------------------------------- 手中卡
    def _draw_held(self, screen):
        card = self.held
        if card is None:
            self._drag_xy = None
            return
        mx, my = pygame.mouse.get_pos()
        if self._drag_xy is None:
            self._drag_xy = [float(mx), float(my)]
        k = 1 - math.exp(-self._dt * 22)
        self._drag_xy[0] += (mx - self._drag_xy[0]) * k
        self._drag_xy[1] += (my - self._drag_xy[1]) * k
        w, h = card.shape
        if self._grid_cell((mx, my)) is not None:
            return
        x = int(self._drag_xy[0]) + L.sx(20)
        y = int(self._drag_xy[1]) + L.sy(16)
        label = card.name
        tw = text_w(label, L.ss(14), bold=True)
        chip = pygame.Rect(x, y, max(L.sx(126), tw + L.sx(54)), L.sy(32))
        if chip.right > W - L.sx(30):
            chip.right = int(self._drag_xy[0]) - L.sx(20)
        if chip.bottom > H - L.sy(40):
            chip.bottom = int(self._drag_xy[1]) - L.sy(20)
        pygame.draw.rect(screen, (10, 9, 7), chip)
        pygame.draw.rect(screen, card.color, chip, 2)
        pygame.draw.rect(screen, card.color,
                         (chip.x + L.sx(2), chip.y + L.sy(2), L.sx(3),
                          chip.h - L.sy(4)))
        T.corners(screen, chip.inflate(L.ss(6), L.ss(6)), WHITE, L.ss(8), 2)
        blit_text(screen, label, (chip.x + L.sx(12), chip.y + L.sy(7)),
                  L.ss(14), WHITE, bold=True)
        T.txt_px(screen, f"{w}×{h}",
                 (chip.right - L.sx(8), chip.y + L.sy(10)), L.ss(6),
                 card.color, anchor="topright")
        cell = self.cell
        foot = pygame.Rect(int(self._drag_xy[0] - w * cell / 2),
                           int(self._drag_xy[1] - h * cell / 2),
                           w * cell, h * cell)
        T.dashed_rect(screen, foot, dim(card.color, 0.9), L.sx(8), L.sx(3))

    # ---------------------------------------------------------------- 外框
    def _draw_frame(self, screen):
        pygame.draw.rect(screen, AMBER_LINE,
                         (L.sx(20), L.sy(20), W - L.sx(40), H - L.sy(40)), 1)
        T.corners(screen, (L.sx(20), L.sy(20), W - L.sx(40), H - L.sy(40)),
                  AMBER, L.ss(26), 2)
        pygame.draw.line(screen, (70, 52, 26), (L.sx(660), L.sy(32)),
                         (L.sx(660), MSG_Y - L.sy(12)), 1)
        if getattr(self, "_scan", None) is None:
            sc = pygame.Surface((W, H), pygame.SRCALPHA)
            for yy in range(0, H, L.sy(3)):
                pygame.draw.line(sc, (0, 0, 0, 34), (0, yy), (W, yy))
            self._scan = sc
        screen.blit(self._scan, (0, 0))
        self._draw_buttons(screen)

    def _draw_buttons(self, screen):
        specs = [
            ("start", (LX, BTN_Y, L.sx(230), L.sy(36)),
             self.start_label or "开始战斗", CYAN),
            ("auto", (LX + L.sx(246), BTN_Y, L.sx(150), L.sy(36)), "自动整理",
             DIM),
            ("repair", (LX + L.sx(412), BTN_Y, L.sx(150), L.sy(36)),
             "修 1 格 (2)", GREEN),
            ("shop", (LX + L.sx(578), BTN_Y, L.sx(150), L.sy(36)), "商店",
             GOLD),
            ("back", (LX + L.sx(744), BTN_Y, L.sx(120), L.sy(36)), "返回",
             DIM),
        ]
        for key, rect, label, col in specs:
            r = pygame.Rect(*rect)
            pygame.draw.rect(screen, (14, 12, 9), r)
            pygame.draw.rect(screen, dim(col, 0.85), r, 1)
            pygame.draw.line(screen, col, (r.x, r.y),
                             (r.x + L.sx(5), r.y), L.ss(2))
            blit_text(screen, label, r.center, L.ss(14), WHITE,
                      anchor="center")
            self.buttons[key] = r


def draw_option_cards(screen, options, y=260, w=350, h=330, gap=36,
                      start_x=None):
    """奖励三选一的终端风卡面（2K）。"""
    rects = []
    if start_x is None:
        start_x = (W - (len(options) * w + (len(options) - 1) * gap)) // 2
    for i, key in enumerate(options):
        r = pygame.Rect(start_x + i * (w + gap), y, w, h)
        d = CARD_DEFS[key]
        col = d["color"]
        pygame.draw.rect(screen, (9, 8, 6), r)
        pygame.draw.rect(screen, dim(col, 0.85), r, 1)
        pygame.draw.rect(screen, col, (r.x + 1, r.y + 1, r.w - 2, L.ss(4)))
        T.corners(screen, r, col, L.ss(14), 2)
        T.txt_px(screen, "> CARD %02d" % (i + 1),
                 (r.x + L.sx(14), r.y + L.sy(12)), L.ss(9), T.UI_AMBER_M)
        T.txt_px(screen, "%s · W%d" % (key, d["work"]),
                 (r.right - L.sx(14), r.y + L.sy(12)), L.ss(8),
                 dim(col, 0.9), anchor="topright")
        T.dotted(screen, (r.x + L.sx(14), r.y + L.sy(32)),
                 (r.right - L.sx(14), r.y + L.sy(32)), T.UI_AMBER_X, 7, 3)
        # 大形状
        gw, gh = d["shape"]
        # 2×3 等新形状占一行更高；限制高度避免压到下面的中文牌名。
        max_cell = L.ss(48) if gh <= 2 else L.ss(34)
        cell = min(max_cell, L.ss(220) / max(gw, gh))
        ox = r.centerx - gw * cell / 2
        oy = r.y + L.sy(64)
        for yy in range(gh):
            for xx in range(gw):
                cr = pygame.Rect(ox + xx * cell, oy + yy * cell,
                                 cell - 4, cell - 4)
                pygame.draw.rect(screen, dim(col, 0.28), cr)
                pygame.draw.rect(screen, col, cr, 1)
        blit_text(screen, d["cn"], (r.centerx, r.y + L.sy(176)), L.ss(28),
                  WHITE, bold=True, anchor="midtop")
        blit_text(screen, d["en"], (r.centerx, r.y + L.sy(212)), L.ss(10),
                  dim(col, 0.9), mono=True, anchor="midtop")
        T.dotted(screen, (r.x + L.sx(18), r.y + L.sy(234)),
                 (r.right - L.sx(18), r.y + L.sy(234)), T.UI_AMBER_X, 7, 3)
        draw_wrap(screen, d["desc"], (r.x + L.sx(18), r.y + L.sy(246)),
                  L.ss(13), WHITE, r.w - L.sx(36), L.ss(19))
        T.txt_px(screen, "工作 %d · ×%d · %s · %s" % (
                     d["work"], d.get("uses", 2),
                     RARITY_CN[min(len(RARITY_CN) - 1,
                                   max(0, int(d.get("rarity", 0))))],
                     SHAPE_NAMES[d["shape"]]),
                 (r.x + L.sx(18), r.bottom - L.sy(34)), L.ss(8),
                 T.UI_AMBER_M)
        T.txt_px(screen, "[%d]" % (i + 1), (r.right - L.sx(16),
                                            r.bottom - L.sy(34)), L.ss(9),
                 col, anchor="topright")
        rects.append(r)
    return rects

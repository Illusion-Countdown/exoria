# -*- coding: utf-8 -*-
"""仓库页面（正式远征整备）：内存网格 / 插件栏 / 仓库 / Chibi 角色预览。"""
import math
import os

import pygame

from memory_run.const import W, H, WHITE, dim, mix, blit_text, text_w, glow, get_font, panel
from memory_run.core.cards import CARD_DEFS, RARITY_CN
from memory_run.content.card_defs import card_effective_work, card_effective_desc
from memory_run.run import plugin_runtime as pr
from memory_run.run.mapstate import REWIND_LIMIT, JUMP_LIMIT
from memory_run.ui import redesign as R
from memory_run.ui.tooltip import draw_tooltip, card_tooltip_data, plugin_tooltip_data


def _theme(run, map_state):
    layer = "runtime"
    if map_state is not None and isinstance(map_state.data, dict):
        layer = map_state.data.get("layer") or "runtime"
    return layer, R.theme_for(layer)


def _wrap(text, font, maxw, max_lines=2):
    lines, cur = [], ""
    for ch in str(text):
        if not cur or font.size(cur + ch)[0] <= maxw:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and len("".join(lines)) < len(str(text)):
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def _rarity_cn(value):
    try:
        return RARITY_CN[int(value)]
    except Exception:
        return ""


class WarehouseScene:
    def __init__(self, run, map_state=None, girl_id="deepseek"):
        self.run = run
        self.map_state = map_state
        self.girl_id = str(girl_id or "deepseek")
        self.start_label = "返回地图"
        self.context_text = ""
        self.held = None
        self._origin = None
        self.selected_uid = None
        self.buttons = {}
        self._grid_cards = {}
        self._vault_slots = []
        self._grid_origin = (90, 296)
        self._grid_cell = 92
        self._grid_gap = 8
        # 重新均衡的三栏布局：左栏放大内存网格与插件栏，中栏专注仓库管理，右栏整合自机/属性/右下确认操作坞
        self._memory_rect = pygame.Rect(52, 148, 776, 728)
        self._plugin_rect = pygame.Rect(52, 898, 776, 468)
        self._warehouse_rect = pygame.Rect(852, 148, 1104, 1218)
        self._char_rect = pygame.Rect(1980, 148, 528, 1218)
        self._plugin_catalog = None
        self._msg = ""
        self._pet_cache = {}
        self._pet_scaled_cache = {}
        self._beam_cache = None
        self.mouse = None
        self._grid_card_rects = []
        self._plugin_slots = []
        self._last_tooltip = None
        self._last_tooltip_rect = None
        self.last_merge_ok = False
        self.last_sell_ok = False
        self._sell_rect = pygame.Rect(1420, 178, 300, 62)
        self.vault_page = 0
        self._vault_prev_rect = None
        self._vault_next_rect = None

    def mouse_move(self, pos):
        self.mouse = pos

    def _cur_mouse(self):
        return self.mouse if self.mouse is not None else (W // 2, H // 2)

    def _held_anchor_cell(self, pos, card):
        """以鼠标为卡牌中心，反算最贴合的网格左上角锚点 (rr, cc)。"""
        if card is None or pos is None:
            return None
        g = self.run.deck.grid
        cw, ch = card.shape
        step = self._grid_cell + self._grid_gap
        pw = cw * self._grid_cell + (cw - 1) * self._grid_gap
        ph = ch * self._grid_cell + (ch - 1) * self._grid_gap
        gx, gy = self._grid_origin
        gr = self._grid_rect().inflate(self._grid_cell // 2, self._grid_cell // 2)
        if not gr.collidepoint(pos):
            return None
        top_left_x = pos[0] - pw / 2.0
        top_left_y = pos[1] - ph / 2.0
        cc = int(round((top_left_x - gx) / float(max(1, step))))
        rr = int(round((top_left_y - gy) / float(max(1, step))))
        return (rr, cc)

    # ------------------------------------------------------------ 兼容旧编辑器接口
    def plugin_entries(self):
        try:
            cat = getattr(self.run, "plugin_catalog", None) or self._plugin_catalog
            if cat is None:
                cat = pr.load_plugin_catalog()
                self._plugin_catalog = cat
            return pr.resolved_plugins(self.run, cat)
        except Exception:
            return []

    def say(self, s):
        self._msg = str(s or "")

    def key(self, keycode):
        if self.held is not None:
            if keycode == pygame.K_ESCAPE:
                self._return_held()
                self.held = None
                self._origin = None
                self.say("已取消拖拽")
                return
            if keycode == pygame.K_r:
                try:
                    self.held.rot = (int(self.held.rot) + 1) % 2
                    sw, sh = self.held.shape
                    self.say("已旋转 90°（当前朝向 %d×%d）" % (sw, sh))
                except Exception:
                    pass

    def _return_held(self):
        card = self.held
        if card is None:
            return
        g = self.run.deck.grid
        if self._origin == "grid":
            if not g.auto_place(card):
                if card not in self.run.deck.vault:
                    self.run.deck.vault.append(card)
        else:
            if card not in self.run.deck.vault:
                self.run.deck.vault.append(card)

    def auto_arrange(self):
        g = self.run.deck.grid
        for card in list(self.run.deck.vault):
            if g.auto_place(card):
                self.run.deck.vault.remove(card)

    def _pick_grid_card(self, pos):
        g = self.run.deck.grid
        for card in g.all_cards():
            r, c = card.anchor
            cw, ch = card.shape
            rx = self._grid_origin[0] + c * (self._grid_cell + self._grid_gap)
            ry = self._grid_origin[1] + r * (self._grid_cell + self._grid_gap)
            ww = cw * self._grid_cell + (cw - 1) * self._grid_gap
            hh = ch * self._grid_cell + (ch - 1) * self._grid_gap
            if pygame.Rect(rx, ry, ww, hh).collidepoint(pos):
                return card
        return None

    def _pick_vault(self, pos):
        for r, card in self._vault_slots:
            if r.collidepoint(pos):
                return card
        return None

    def scroll_vault(self, delta):
        """切换仓库分页（每页 9 张），避免超过 9 张牌时后续卡牌不可见。"""
        vault = list(self.run.deck.vault)
        pages = max(1, (len(vault) + 8) // 9)
        nxt = max(0, min(pages - 1, int(self.vault_page) + int(delta)))
        if nxt != self.vault_page:
            self.vault_page = nxt
            return True
        return False

    def click(self, pos, button=1):
        self.mouse = pos
        self.last_sell_ok = False
        if self.held is not None:
            if button == 3:
                self._return_held()
                self.held = None
                self._origin = None
            return
        if button == 3:
            return
        if self._vault_prev_rect is not None and self._vault_prev_rect.collidepoint(pos):
            self.scroll_vault(-1)
            return
        if self._vault_next_rect is not None and self._vault_next_rect.collidepoint(pos):
            self.scroll_vault(1)
            return
        if self._sell_rect.collidepoint(pos):
            self.sell_selected()
            return
        card = self._pick_grid_card(pos)
        if card is not None:
            self.run.deck.grid.remove(card)
            self.held = card
            self._origin = "grid"
            self.selected_uid = card.uid
            self.say("拖拽 %s：按 R 旋转 90°，拖到网格放入或拖到右上角回收换碎片" % card.name)
            return
        card = self._pick_vault(pos)
        if card is not None:
            if card in self.run.deck.vault:
                self.run.deck.vault.remove(card)
            self.held = card
            self._origin = "vault"
            self.selected_uid = card.uid
            self.say("拖拽 %s：按 R 旋转 90°，拖到网格放入或拖到右上角回收换碎片" % card.name)

    def sell_selected(self):
        """点击回收区时，出售当前选中的仓库卡牌（保底留 1 张牌）。"""
        self.last_sell_ok = False
        if len(self.run.deck.cards) <= 1:
            self.say("至少保留 1 张卡牌，无法继续回收")
            return False
        target = None
        for c in list(self.run.deck.vault):
            if c.uid == self.selected_uid:
                target = c
                break
        if target is None and self.run.deck.vault:
            target = self.run.deck.vault[0]
        if target is None:
            self.say("把任意卡牌拖到此处松手即可回收换碎片")
            return False
        name = target.name
        got = self.run.sell_card(target)
        if got <= 0:
            self.say("至少保留 1 张卡牌，无法继续回收")
            return False
        self.last_sell_ok = True
        self.selected_uid = self.run.deck.vault[0].uid if self.run.deck.vault else None
        self.say("已回收「%s」，获得 +%d 碎片！" % (name, got))
        return True

    def _effective_work(self, card):
        return max(0, int(card_effective_work(card))
                   - int(getattr(card, "work_discount", 0) or 0))

    def _can_merge(self, a, b):
        return (
            a is not None and b is not None and a is not b
            and a.key == b.key and (not a.up) and (not b.up)
            and getattr(a, "special_def", None) is None
            and getattr(b, "special_def", None) is None
        )

    def mergeable_pairs(self, preferred_key=None):
        """返回可二合一升级的 (keep, consume) 对列表；优先保留已在内存网格里的那张。"""
        buckets = {}
        for card in self.run.deck.cards:
            if not card.up and getattr(card, "special_def", None) is None:
                buckets.setdefault(card.key, []).append(card)
        keys = []
        if preferred_key and len(buckets.get(preferred_key, ())) >= 2:
            keys.append(preferred_key)
        for k, group in buckets.items():
            if len(group) >= 2 and k not in keys:
                keys.append(k)
        out = []
        for k in keys:
            group = sorted(buckets[k], key=lambda c: (0 if c.anchor is not None else 1))
            out.append((group[0], group[1]))
        return out

    def merge_one(self, preferred_key=None):
        """一键将一对同名未升级卡牌二合一为 ++。"""
        self.last_merge_ok = False
        if preferred_key is None and self.selected_uid is not None:
            for c in self.run.deck.cards:
                if c.uid == self.selected_uid and not c.up:
                    preferred_key = c.key
                    break
        pairs = self.mergeable_pairs(preferred_key=preferred_key)
        if not pairs:
            self.say("暂无可合成的同名未升级卡牌")
            return False
        keep, consume = pairs[0]
        if not self.run.deck.merge_pair(keep, consume):
            return False
        self.last_merge_ok = True
        if self.selected_uid == consume.uid:
            self.selected_uid = keep.uid
        name = (CARD_DEFS.get(keep.key) or {}).get("cn") or keep.key
        self.say("二合一成功：%s++！" % name)
        return True

    def release(self, pos):
        self.mouse = pos
        self.last_merge_ok = False
        self.last_sell_ok = False
        card = self.held
        if card is None:
            return
        g = self.run.deck.grid
        # 0. 拖到「回收换碎片」区域松手：出售该卡牌（保底保留 1 张牌）
        if self._sell_rect.collidepoint(pos):
            if len(self.run.deck.cards) <= 1:
                self._return_held()
                self.held = None
                self._origin = None
                self.say("至少保留 1 张卡牌，无法卖光牌组")
                return
            name = card.name
            got = self.run.sell_card(card)
            if got > 0:
                self.last_sell_ok = True
                self.say("已回收「%s」，获得 +%d 碎片！" % (name, got))
                self.held = None
                self._origin = None
                return
        # 1. 拖到同名未升级卡牌上松手：直接免费二合一为 ++（网格与仓库均可互拖）
        target = self._pick_grid_card(pos) or self._pick_vault(pos)
        if self._can_merge(target, card):
            if self.run.deck.merge_pair(target, card):
                self.last_merge_ok = True
                if self.selected_uid == card.uid:
                    self.selected_uid = target.uid
                name = (CARD_DEFS.get(target.key) or {}).get("cn") or target.key
                self.say("二合一成功：%s++！" % name)
                self.held = None
                self._origin = None
                return
        # 2. 按鼠标中心对齐锚点放入内存网格，严格优先遵循玩家 R 旋转后的朝向
        placed = False
        anchor = self._held_anchor_cell(pos, card)
        if anchor is not None:
            rr, cc = anchor
            cur_rot = int(getattr(card, "rot", 0)) % 2
            if g.place(card, rr, cc, cur_rot):
                placed = True
            else:
                # 若鼠标正好落在目标格子内且玩家按的角度越界，尝试微调 1 格或自动回退
                for dr, dc in ((0, -1), (-1, 0), (0, 1), (1, 0)):
                    if g.place(card, rr + dr, cc + dc, cur_rot):
                        placed = True
                        break
        if placed:
            if card in self.run.deck.vault:
                self.run.deck.vault.remove(card)
            self.held = None
            self._origin = None
            self.say("已装配「%s」" % card.name)
            return
        if self._warehouse_rect.collidepoint(pos):
            if card in self.run.deck.cards and card.anchor is not None:
                g.remove(card)
            if card not in self.run.deck.vault:
                self.run.deck.vault.append(card)
            self.held = None
            self._origin = None
            return
        self._return_held()
        self.held = None
        self._origin = None

    # ------------------------------------------------------------ 绘制
    def _grid_rect(self):
        g = self.run.deck.grid
        ww = g.w * self._grid_cell + (g.w - 1) * self._grid_gap
        hh = g.h * self._grid_cell + (g.h - 1) * self._grid_gap
        return pygame.Rect(self._grid_origin[0], self._grid_origin[1], ww, hh)

    def _card_tile(self, screen, rect, card, small=False):
        d = CARD_DEFS.get(card.key, {})
        col = tuple(d.get("color", (140, 190, 210))[:3])
        is_up = bool(getattr(card, "up", False))
        merge_hint = self._can_merge(card, self.held)
        idle_merge = (not is_up) and (self.held is None) and (card.key in getattr(self, "_mergeable_keys", ()))
        name = (d.get("cn") or card.key) + ("++" if is_up else "")
        en = (d.get("en") or card.key) + ("++" if is_up else "")
        work = self._effective_work(card)
        gold = (255, 214, 112)
        fill = mix((8, 17, 27), gold if merge_hint else col, .26 if (is_up or merge_hint) else .18)
        line = gold if (is_up or merge_hint or idle_merge) else mix((30, 50, 60), col, .62)
        panel(screen, rect, fill=fill, line=line, radius=10,
              width=3 if (is_up or merge_hint) else 2, alpha=255)
        pygame.draw.line(screen, gold if (is_up or merge_hint) else col,
                         (rect.x + 3, rect.y + 3), (rect.right - 3, rect.y + 3), 3)
        cx = rect.centerx
        if rect.w >= rect.h * 1.4:
            blit_text(screen, en, (rect.x + 14, rect.y + 20), 10, dim(gold if is_up else col, .92), mono=True, anchor="midleft")
            blit_text(screen, name, (rect.x + 14, rect.y + 43), 21 if is_up else 23,
                      gold if is_up else (240, 249, 252), bold=True, anchor="midleft")
            badge = "松手合++" if merge_hint else ("可合++" if idle_merge else ("W%d" % work))
            blit_text(screen, badge,
                      (rect.right - 12, rect.bottom - 14), 10, gold if (merge_hint or idle_merge) else col,
                      bold=True, mono=True, anchor="midright")
            return
        if len(name) >= 4:
            nm_size = 15 if rect.w >= 70 else 12
        elif len(name) == 3:
            nm_size = 18 if rect.w >= 70 else 14
        else:
            nm_size = 21 if rect.w >= 70 else 16
        blit_text(screen, en, (cx, rect.y + max(17, rect.h * .17)), 9 if rect.h < 100 else 10,
                  dim(gold if is_up else col, .88), mono=True, anchor="center")
        blit_text(screen, name, (cx, (rect.y + rect.bottom) / 2 - 1), nm_size,
                  gold if is_up else (242, 249, 252), bold=True, anchor="center")
        if rect.h >= 110:
            badge = "合++" if merge_hint else ("可合++" if idle_merge else ("W%d" % work))
            blit_text(screen, badge,
                      (cx, rect.bottom - 17), 10, gold if (merge_hint or idle_merge) else col, bold=True,
                      mono=True, anchor="center")

    def _draw_memory(self, screen, theme):
        primary = theme["primary"]
        run = self.run
        g = run.deck.grid
        x, y, w, h = self._memory_rect
        R.draw_panel(screen, self._memory_rect, primary, alpha=228, radius=30)
        blit_text(screen, "MEMORY  //  战斗牌组", (x + 36, y + 32), 13, primary, bold=True, anchor="midleft")
        blit_text(screen, "内存网格", (x + 36, y + 76), 33, (243, 249, 254), bold=True, anchor="midleft")
        blit_text(screen, "放进网格、且所在格未坏死的牌，才会进入战斗牌堆。", (x + 36, y + 114), 15,
                  (158, 179, 197), anchor="midleft")
        total = g.w * g.h
        occ = len(g.owner)
        blit_text(screen, "%d / %d" % (occ, total), (x + w - 34, y + 76), 30, primary, bold=True,
                  mono=True, anchor="midright")
        gap = self._grid_gap
        area_w = 528
        area_h = 526
        cell = min(94, (area_w - gap * (g.w - 1)) // g.w,
                   (area_h - gap * (g.h - 1)) // g.h)
        cell = max(36, int(cell))
        self._grid_cell = cell
        gx = x + 36
        gy = y + 152
        self._grid_origin = (gx, gy)
        # 空位/坏死位
        for rr in range(g.h):
            for cc in range(g.w):
                rx = gx + cc * (cell + gap)
                ry = gy + rr * (cell + gap)
                box = pygame.Rect(rx, ry, cell, cell)
                if (rr, cc) in g.dead:
                    panel(screen, box, fill=(32, 18, 21), line=(144, 65, 60), radius=12, width=2, alpha=255)
                    for k in range(1, 4):
                        pygame.draw.line(screen, (112, 43, 45),
                                         (rx + 8 + k * 6, ry + 8), (rx + cell - 8, ry + cell - 8 - k * 5), 1)
                    pygame.draw.line(screen, (255, 125, 106), (rx + cell * .30, ry + cell * .30),
                                     (rx + cell * .70, ry + cell * .70), 2)
                    pygame.draw.line(screen, (255, 125, 106), (rx + cell * .70, ry + cell * .30),
                                     (rx + cell * .30, ry + cell * .70), 2)
                    if cell >= 60:
                        blit_text(screen, "坏死", (box.centerx, box.bottom - 13), 12, (255, 153, 135),
                                  bold=True, anchor="center")
                elif g.at(rr, cc) is None:
                    panel(screen, box, fill=(8, 21, 32), line=(37, 67, 85), radius=12, width=1, alpha=255)
                    cx, cy = box.center
                    pygame.draw.line(screen, (51, 92, 108), (cx - 6, cy), (cx + 6, cy), 2)
                    pygame.draw.line(screen, (51, 92, 108), (cx, cy - 6), (cx, cy + 6), 2)
        # 实时可合成键集合（即使未拖拽也能高亮提示哪些卡可免费合 ++）
        self._mergeable_keys = {a.key for a, _b in self.mergeable_pairs()}
        # 已放卡牌
        self._grid_card_rects = []
        for card in g.all_cards():
            rr, cc = card.anchor
            cw, ch = card.shape
            rx = gx + cc * (cell + gap)
            ry = gy + rr * (cell + gap)
            ww = cw * cell + (cw - 1) * gap
            hh = ch * cell + (ch - 1) * gap
            cr = pygame.Rect(rx, ry, ww, hh)
            self._grid_card_rects.append((cr, card))
            self._card_tile(screen, cr, card)
        # 右侧实时内存账目（宽裕排版，补齐预计画质与可用 WORK 上限）
        sx = x + 590
        blit_text(screen, "当前占用", (sx, gy + 4), 13, (133, 164, 181), bold=True, anchor="midleft")
        blit_text(screen, str(occ), (sx, gy + 44), 38, primary, bold=True, mono=True, anchor="midleft")
        blit_text(screen, "/ %d 格" % total, (sx + 58, gy + 51), 16, (185, 205, 219), anchor="midleft")
        bar_w = x + w - 26 - sx
        bar = pygame.Rect(sx, gy + 78, bar_w, 9)
        pygame.draw.rect(screen, (21, 42, 57), bar, border_radius=5)
        filled = int(bar_w * (occ / float(max(1, total))))
        if filled > 0:
            pygame.draw.rect(screen, primary, (bar.x, bar.y, filled, bar.h), border_radius=5)
        yy = gy + 124
        placed = len(g.all_cards())
        vault_n = len(run.deck.vault)
        free_work = max(8, g.free_count()) + int(getattr(run, "max_work_bonus", 0) or 0)
        est_qual = int(round(run.quality(0.0)))
        q_col = theme["green"] if est_qual >= 75 else ((255, 205, 112) if est_qual >= 50 else (255, 128, 108))
        for label, value, col in (("坏死格", str(len(g.dead)), (255, 128, 108)),
                                  ("空闲格", str(g.free_count()), (184, 205, 220)),
                                  ("可用WORK", str(free_work), primary),
                                  ("预计画质", "%d%%" % est_qual, q_col),
                                  ("已装配", "%d张" % placed, theme["green"]),
                                  ("仓库", "%d张" % vault_n, (196, 171, 255))):
            pygame.draw.circle(screen, col, (sx + 5, yy), 5)
            blit_text(screen, label, (sx + 18, yy), 14, (154, 178, 197), anchor="midleft")
            blit_text(screen, value, (x + w - 26, yy), 14, col, bold=True, mono=True, anchor="midright")
            yy += 42
        pygame.draw.line(screen, (48, 82, 103), (sx, yy + 6), (x + w - 26, yy + 6), 1)
        blit_text(screen, "网格上限", (sx, yy + 30), 13, (128, 154, 172), anchor="midleft")
        blit_text(screen, "%d×%d → 7×7" % (g.w, g.h), (sx, yy + 56), 17, (201, 223, 235), mono=True, anchor="midleft")
        blit_text(screen, "坏死格不可放牌", (sx, yy + 86), 12, (138, 159, 176), anchor="midleft")

    def _draw_plugins(self, screen, theme):
        primary = theme["primary"]
        x, y, w, h = self._plugin_rect
        r = self.run
        R.draw_panel(screen, self._plugin_rect, primary, alpha=228, radius=30)
        blit_text(screen, "PLUGIN RACK  //  已装插件", (x + 36, y + 30), 13, primary, bold=True, anchor="midleft")
        blit_text(screen, "插件栏", (x + 36, y + 72), 31, (242, 249, 254), bold=True, anchor="midleft")
        cap = max(1, int(getattr(r, "plugin_capacity", 4) or 4))
        used = len(r.plugins)
        blit_text(screen, "%d / %d" % (used, cap), (x + w - 34, y + 72), 29,
                  (255, 205, 112) if used >= cap else primary, bold=True, mono=True, anchor="midright")
        blit_text(screen, "已装插件自动生效 · 满额时先选旧插件替换，不退款", (x + 36, y + 108), 14,
                  (151, 176, 194), anchor="midleft")
        entries = self.plugin_entries()
        self._plugin_slots = []
        rows = max(2, int(math.ceil(cap / 2.0)))
        gap = 12
        gx, gy = x + 32, y + 132
        tw = (w - 64 - 16) // 2
        th = int(min(116, (h - 132 - 24 - gap * (rows - 1)) // max(1, rows)))
        for i in range(cap):
            ex = gx + (i % 2) * (tw + 16)
            ey = gy + (i // 2) * (th + gap)
            tr = pygame.Rect(ex, ey, tw, th)
            if i >= used or i >= len(entries):
                panel(screen, tr, fill=(9, 18, 29), line=(34, 56, 73), radius=16, width=1, alpha=210)
                blit_text(screen, "空插件位", tr.center, 14, (103, 128, 148), anchor="center")
                continue
            item = entries[i]
            self._plugin_slots.append((tr, item))
            pdef = item.get("def") or {}
            rarity = int(pdef.get("rarity", 0) or 0)
            col = (255, 205, 112) if rarity >= 2 else ((93, 224, 255) if rarity == 1 else (112, 238, 164))
            panel(screen, tr, fill=mix((9, 21, 33), col, .11), line=mix((26, 46, 62), col, .52),
                  radius=16, width=2, alpha=250)
            pygame.draw.line(screen, col, (ex + 3, ey + 12), (ex + 3, ey + th - 12), 3)
            cx, cy = ex + 35, ey + max(28, th * .30)
            rr = min(16, th * .16)
            pts = []
            for k in range(6):
                ang = math.radians(30 + k * 60)
                pts.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr))
            pygame.draw.polygon(screen, mix((12, 31, 43), col, .25), pts)
            pygame.draw.lines(screen, col, True, pts, 1)
            pygame.draw.circle(screen, col, (int(cx), int(cy)), max(2, int(rr * .24)))
            blit_text(screen, item.get("name") or item.get("id"), (ex + 62, ey + max(24, th * .24)), 20 if th >= 90 else 16,
                      (241, 248, 252), bold=True, anchor="midleft")
            if th >= 88:
                pdesc = str(pdef.get("en") or pdef.get("id") or "")
                blit_text(screen, pdesc, (ex + 62, ey + 49), 10, dim(col, .9), mono=True, anchor="midleft")
                desc = str(item.get("desc") or pdef.get("desc") or "")
                for j, line in enumerate(_wrap(desc, get_font(12), tw - 30, 1)):
                    blit_text(screen, line, (ex + 15, ey + th - 21), 12, (164, 184, 201), anchor="midleft")
            blit_text(screen, "R%d" % rarity, (ex + tw - 14, ey + max(22, th * .22)), 11, col, bold=True,
                      mono=True, anchor="midright")

    def _draw_warehouse(self, screen, theme):
        primary = theme["primary"]
        x, y, w, h = self._warehouse_rect
        r = self.run
        R.draw_panel(screen, self._warehouse_rect, primary, alpha=228, radius=30)
        blit_text(screen, "STORAGE  //  未入内存网格的卡牌", (x + 38, y + 34), 13, primary, bold=True, anchor="midleft")
        blit_text(screen, "仓库", (x + 38, y + 78), 35, (244, 250, 254), bold=True, anchor="midleft")
        blit_text(screen, "拖入左侧内存网格，才会编入下一场战斗的牌堆。", (x + 38, y + 118), 15,
                  (156, 180, 198), anchor="midleft")
        vault = list(r.deck.vault)
        blit_text(screen, "·  %d 张待编入" % len(vault), (x + 124, y + 81), 18, (196, 173, 255),
                  bold=True, anchor="midleft")
        # 仓库右上角「回收换碎片」拖放/点击区（与标题/翻页清晰分区）
        self._sell_rect = pygame.Rect(x + w - 372, y + 48, 336, 66)
        m = self._cur_mouse()
        sell_hov = self._sell_rect.collidepoint(m)
        can_sell = len(r.deck.cards) > 1
        gold = (255, 214, 112)
        s_col = gold if (can_sell and (sell_hov or self.held is not None)) else ((166, 146, 98) if can_sell else (88, 96, 108))
        panel(screen, self._sell_rect,
              fill=mix((14, 18, 26), gold, 0.24 if (sell_hov and can_sell) else (0.12 if self.held else 0.06)),
              line=s_col, radius=14, width=3 if (sell_hov and can_sell) else 2, alpha=245)
        if self.held is not None:
            if can_sell:
                price = r.card_sell_price(self.held)
                blit_text(screen, "松手回收  +◆%d 碎片" % price,
                          self._sell_rect.center, 18, gold, bold=True, anchor="center")
            else:
                blit_text(screen, "至少保留 1 张牌", self._sell_rect.center, 16,
                          (200, 120, 120), bold=True, anchor="center")
        else:
            blit_text(screen, "拖卡至此回收 / 点击卖选中卡",
                      (self._sell_rect.centerx, self._sell_rect.centery - 9),
                      14, gold if can_sell else (120, 130, 142), bold=True, anchor="center")
            blit_text(screen, "基础◆1 · 进阶◆2 · 稀有◆3 · ++再+1",
                      (self._sell_rect.centerx, self._sell_rect.centery + 13),
                      11, (186, 178, 152) if can_sell else (96, 104, 114), anchor="center")
        gx, gy, gap = x + 36, y + 148, 16
        tw = (w - 72 - gap * 2) // 3
        th = 212
        self._vault_slots = []
        self._vault_prev_rect = None
        self._vault_next_rect = None
        per_page = 9
        pages = max(1, (len(vault) + per_page - 1) // per_page)
        self.vault_page = max(0, min(pages - 1, int(self.vault_page)))
        if pages > 1:
            p_prev = pygame.Rect(x + w - 600, y + 60, 68, 42)
            p_next = pygame.Rect(x + w - 460, y + 60, 68, 42)
            self._vault_prev_rect = p_prev
            self._vault_next_rect = p_next
            can_prev = self.vault_page > 0
            can_next = self.vault_page + 1 < pages
            panel(screen, p_prev, fill=(10, 20, 32), line=primary if can_prev else (52, 68, 82),
                  radius=10, width=2 if can_prev else 1, alpha=230)
            pcol_l = (240, 248, 255) if can_prev else (96, 114, 128)
            pygame.draw.polygon(screen, pcol_l, [
                (p_prev.centerx - 7, p_prev.centery),
                (p_prev.centerx + 5, p_prev.centery - 7),
                (p_prev.centerx + 5, p_prev.centery + 7),
            ])
            blit_text(screen, "%d/%d" % (self.vault_page + 1, pages),
                      (x + w - 496, y + 81), 14, primary, mono=True, bold=True, anchor="center")
            panel(screen, p_next, fill=(10, 20, 32), line=primary if can_next else (52, 68, 82),
                  radius=10, width=2 if can_next else 1, alpha=230)
            pcol_r = (240, 248, 255) if can_next else (96, 114, 128)
            pygame.draw.polygon(screen, pcol_r, [
                (p_next.centerx + 7, p_next.centery),
                (p_next.centerx - 5, p_next.centery - 7),
                (p_next.centerx - 5, p_next.centery + 7),
            ])
        if not vault:
            blit_text(screen, "仓库为空：当前所有卡牌都已放入内存网格。", (x + w / 2, y + 430), 24,
                      (143, 170, 187), anchor="center")
        start = self.vault_page * per_page
        shown_vault = vault[start:start + per_page]
        # 当前选中（优先保留当前选中，否则取本页第一张）
        current = None
        for c in vault:
            if c.uid == self.selected_uid:
                current = c
                break
        if current is None and shown_vault:
            current = shown_vault[0]
            self.selected_uid = current.uid
        for i, card in enumerate(shown_vault):
            ex = gx + (i % 3) * (tw + gap)
            ey = gy + (i // 3) * (th + gap)
            tr = pygame.Rect(ex, ey, tw, th)
            self._vault_slots.append((tr, card))
            self._vault_tile(screen, tr, card, start + i, card is current)
        # 详情
        dx, dy, dw, dh = x + 36, y + h - 302, w - 72, 266
        if current is not None:
            d = CARD_DEFS.get(current.key, {})
            col = tuple(d.get("color", (170, 190, 220))[:3])
            panel(screen, pygame.Rect(dx, dy, dw, dh), fill=mix((10, 19, 35), col, .08),
                  line=mix((34, 48, 68), col, .55), radius=24, width=2, alpha=255)
            pygame.draw.line(screen, col, (dx + 3, dy + 20), (dx + 3, dy + dh - 20), 4)
            shape = current.shape
            bx, by, cs, cg = dx + 42, dy + 48, 54, 7
            for rr in range(shape[1]):
                for cc in range(shape[0]):
                    box = pygame.Rect(bx + cc * (cs + cg), by + rr * (cs + cg), cs, cs)
                    panel(screen, box, fill=mix((12, 24, 43), col, .34), line=mix((60, 70, 110), col, .75),
                          radius=9, width=2, alpha=255)
            tx = dx + 166
            is_up = bool(getattr(current, "up", False))
            gold = (255, 214, 112)
            cur_name = (d.get("cn") or current.key) + ("++" if is_up else "")
            cur_en = (d.get("en") or current.key) + ("++" if is_up else "")
            blit_text(screen, "当前选中 · 已升级 ++" if is_up else "当前选中", (tx, dy + 45), 14,
                      gold if is_up else col, bold=True, anchor="midleft")
            blit_text(screen, cur_name, (tx, dy + 86), 34, gold if is_up else (244, 250, 255),
                      bold=True, anchor="midleft")
            blit_text(screen, cur_en, (tx + max(96, int(text_w(cur_name, 34)) + 18), dy + 93), 14,
                      dim(gold if is_up else col, .88), mono=True, anchor="midleft")
            tagx = tx
            for text in (_rarity_cn(d.get("rarity", 0)), "%d×%d" % shape,
                         "Work %d" % self._effective_work(current)):
                twd = text_w(text, 14)
                pr = pygame.Rect(tagx, dy + 121, int(twd + 24), 30)
                panel(screen, pr, fill=mix((10, 24, 38), col, .20), line=mix((24, 44, 60), col, .56),
                      radius=15, width=1, alpha=255)
                blit_text(screen, text, (tagx + 12, dy + 136), 14, col, bold=True, anchor="midleft")
                tagx += pr.w + 10
            desc = str(card_effective_desc(current) or "")
            blit_text(screen, desc, (tx, dy + 170), 20, (207, 223, 236), anchor="midleft")
            can_cur_merge = (not is_up) and bool(self.mergeable_pairs(preferred_key=current.key))
            sub_hint = ("发现同名卡牌！可直接拖到一起或点下方「合成 ++」免费升级。"
                        if can_cur_merge
                        else "拖到左侧内存网格，或拖到同名未升级卡牌上松手免费二合一 ++。")
            blit_text(screen, sub_hint, (tx, dy + 207), 16,
                      gold if can_cur_merge else (144, 166, 184), anchor="midleft")
        else:
            panel(screen, pygame.Rect(dx, dy, dw, dh), fill=(10, 20, 35), line=(36, 58, 76), radius=24, width=1, alpha=230)
            blit_text(screen, "暂无可选仓库卡牌", (dx + dw / 2, dy + dh / 2), 22, (140, 160, 178), anchor="center")

    def _vault_tile(self, screen, rect, card, idx, selected):
        d = CARD_DEFS.get(card.key, {})
        col = tuple(d.get("color", (150, 190, 210))[:3])
        is_up = bool(getattr(card, "up", False))
        merge_hint = self._can_merge(card, self.held)
        idle_merge = (not is_up) and (self.held is None) and (card.key in getattr(self, "_mergeable_keys", ()))
        gold = (255, 214, 112)
        accent = gold if (is_up or merge_hint) else col
        fill = mix((9, 20, 32), accent, .16 if (is_up or merge_hint) else .10)
        if selected or merge_hint:
            for k in range(2):
                pygame.draw.rect(screen, mix((25, 20, 46), accent, .46),
                                 rect.inflate(5 + k * 2, 5 + k * 2), 1, border_radius=20)
        panel(screen, rect, fill=fill, line=accent if (selected or is_up or merge_hint) else (gold if idle_merge else mix((37, 54, 70), col, .48)),
              radius=18, width=3 if (selected or merge_hint) else 2, alpha=255)
        pygame.draw.line(screen, accent, (rect.x + 3, rect.y + 3), (rect.right - 3, rect.y + 3), 3)
        tag_txt = "松手合成 ++" if merge_hint else ("可合成 ++" if idle_merge else ("CARD  %02d" % (idx + 1)))
        blit_text(screen, tag_txt,
                  (rect.x + 20, rect.y + 26), 11, gold if (merge_hint or idle_merge) else dim(accent, .86),
                  bold=True, mono=True, anchor="midleft")
        sw, sh = card.shape
        cs, cg = 14, 4
        ox = rect.right - 22 - (sw * cs + (sw - 1) * cg)
        oy = rect.y + 20
        for rr in range(sh):
            for cc in range(sw):
                bx, by = ox + cc * (cs + cg), oy + rr * (cs + cg)
                panel(screen, pygame.Rect(bx, by, cs, cs), fill=mix((10, 22, 35), accent, .35),
                      line=accent, radius=3, width=1, alpha=255)
        v_name = (d.get("cn") or card.key) + ("++" if is_up else "")
        v_en = (d.get("en") or card.key) + ("++" if is_up else "")
        blit_text(screen, v_name, (rect.x + 20, rect.y + 65), 31 if is_up else 33,
                  gold if is_up else (244, 250, 253), bold=True, anchor="midleft")
        blit_text(screen, v_en, (rect.x + 21, rect.y + 104), 12, dim(accent, .88),
                  mono=True, anchor="midleft")
        pygame.draw.line(screen, mix((30, 46, 60), col, .35), (rect.x + 20, rect.y + 124),
                         (rect.right - 20, rect.y + 124), 1)
        rarity = _rarity_cn(d.get("rarity", 0))
        rw = int(text_w(rarity, 13) + 22)
        panel(screen, pygame.Rect(rect.x + 18, rect.bottom - 43, rw, 28),
              fill=mix((10, 24, 38), col, .22), line=mix((24, 44, 60), col, .60), radius=14, width=1, alpha=255)
        blit_text(screen, rarity, (rect.x + 18 + rw / 2, rect.bottom - 29), 13, col, bold=True, anchor="center")
        blit_text(screen, "Work %d  ·  %d×%d" % (self._effective_work(card), sw, sh),
                  (rect.right - 18, rect.bottom - 27), 13, dim(accent, .86), mono=True, anchor="midright")
        if selected:
            pr = pygame.Rect(rect.right - 78, rect.y + 14, 62, 28)
            panel(screen, pr, fill=(255, 215, 132), line=None, radius=14, width=0, alpha=255)
            blit_text(screen, "已选", pr.center, 12, (32, 25, 12), bold=True, anchor="center")

    def _pet_surface(self):
        key = self.girl_id.lower()
        if key in self._pet_cache:
            return self._pet_cache[key]
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        surf = None
        if key in ("deepseek", "dsh"):
            path = os.path.join(root, "assets", "deepseek", "frames", "idle.png")
            if os.path.exists(path):
                try:
                    raw = pygame.image.load(path).convert_alpha()
                    surf = raw.subsurface(pygame.Rect(0, 0, 512, 512)).copy()
                except Exception:
                    surf = None
        if surf is None:
            for cand in (os.path.join(root, "memory_run", "assets", "pets", "%s.png" % key),
                         os.path.join(root, "assets", key, "portrait.png")):
                if os.path.exists(cand):
                    try:
                        surf = pygame.image.load(cand).convert_alpha()
                        break
                    except Exception:
                        pass
        if surf is None:
            surf = pygame.Surface((240, 320), pygame.SRCALPHA)
            pygame.draw.circle(surf, (90, 130, 190), (120, 150), 80)
        self._pet_cache[key] = surf
        return surf

    def _draw_character(self, screen, theme, layer):
        primary, second = theme["primary"], theme["secondary"]
        x, y, w, h = self._char_rect
        R.draw_panel(screen, self._char_rect, primary, alpha=230, radius=30)
        blit_text(screen, "UNIT  //  PILOT & ACTION DOCK", (x + 28, y + 30), 12, primary, bold=True, anchor="midleft")
        blit_text(screen, "自机与操作", (x + 28, y + 70), 30, (244, 250, 255), bold=True, anchor="midleft")
        pygame.draw.circle(screen, theme["green"], (x + w - 92, y + 68), 6)
        blit_text(screen, "LIVE", (x + w - 76, y + 68), 12, theme["green"], bold=True, mono=True, anchor="midleft")
        cx, foot_y = x + w // 2, y + 486
        # 紧凑全息舞台（不占满整个右栏，给系统属性和右下角主操作坞留出充足空间）
        pygame.draw.ellipse(screen, dim(primary, .24), pygame.Rect(cx - 154, foot_y - 24, 308, 66), 2)
        pygame.draw.ellipse(screen, dim(second, .22), pygame.Rect(cx - 116, foot_y - 14, 232, 42), 2)
        pet = self._pet_surface()
        if self.girl_id.lower() in ("deepseek", "dsh"):
            target_w, target_h = 370, 370
        else:
            target_w = 276
            target_h = int(pet.get_height() * target_w / max(1, pet.get_width()))
        pkey = (self.girl_id.lower(), target_w, target_h)
        person = self._pet_scaled_cache.get(pkey)
        if person is None:
            person = pygame.transform.smoothscale(pet, (target_w, target_h))
            self._pet_scaled_cache[pkey] = person
        px = cx - target_w // 2
        py = foot_y - target_h + 14
        glow(screen, cx, foot_y - 130, 180, primary, 0.14)
        screen.blit(person, (px, py))
        blit_text(screen, self.girl_id.upper(), (cx, foot_y + 52), 24, (239, 248, 255), bold=True,
                  mono=True, anchor="center")

        # 中段：完整实时进程基础属性面板
        r = self.run
        sbox = pygame.Rect(x + 26, y + 574, w - 52, 314)
        panel(screen, sbox, fill=(8, 17, 29), line=mix((32, 56, 76), primary, 0.45),
              radius=18, width=1, alpha=238)
        blit_text(screen, "SYSTEM STATS  //  实时基础属性",
                  (sbox.x + 18, sbox.y + 22), 11, primary, mono=True, bold=True, anchor="midleft")
        free_work = max(8, r.deck.grid.free_count()) + int(getattr(r, "max_work_bonus", 0) or 0)
        wp = 11.0 + float(getattr(r, "write_power_bonus", 0.0) or 0.0)
        wp_pct = float(getattr(r, "write_damage_pct", 0.0) or 0.0)
        wp_eff = wp * (1.0 + wp_pct / 100.0)
        hand_lim = min(5, 3 + min(2, int(getattr(r, "backpack_capacity", 0) or 0) // 2)
                       + int(getattr(r, "hand_limit_bonus", 0) or 0))
        est_qual = int(round(r.quality(0.0)))
        rows = [
            ("生命 HP", "%.0f / %d" % (r.hp, int(r.max_hp)), theme["green"]),
            ("内存网格", "%d×%d（空闲 %d）" % (r.deck.grid.w, r.deck.grid.h, r.deck.grid.free_count()), primary),
            ("工作内存", "上限 %d  ·  %.1fs/点" % (free_work, float(r.work_regen)), primary),
            ("预计画质", "%d%%" % est_qual, theme["green"] if est_qual >= 75 else (255, 205, 112)),
            ("WRITE 伤害", "%.0f（基础 %.0f）" % (wp_eff, wp), (255, 214, 112)),
            ("移速 / 手牌", "%.0f  ·  上限 %d 张" % (float(r.speed), hand_lim), (196, 173, 255)),
            ("可用碎片", "◆ %d" % int(r.shards), (137, 214, 182)),
        ]
        for idx_r, (k_txt, v_txt, v_col) in enumerate(rows):
            ry = sbox.y + 54 + idx_r * 37
            blit_text(screen, k_txt, (sbox.x + 18, ry), 14, (152, 178, 198), anchor="midleft")
            blit_text(screen, v_txt, (sbox.right - 18, ry), 14, v_col, bold=True, mono=True, anchor="midright")
        return

    def _draw_buttons(self, screen, theme):
        primary, second = theme["primary"], theme["secondary"]
        x, y, w, h = self._char_rect
        m = self._cur_mouse()
        # 右下角行动坞（符合视线终点 Z-pattern：上方两枚维护功能键，底部通栏主确认键）
        pad = 26
        gap = 14
        bw = (w - pad * 2 - gap) // 2
        row1_y = y + 914
        repair = pygame.Rect(x + pad, row1_y, bw, 108)
        merge_btn = pygame.Rect(x + pad + bw + gap, row1_y, bw, 108)
        back = pygame.Rect(x + pad, row1_y + 124, w - pad * 2, 116)

        dead_n = len(self.run.deck.grid.dead)
        can_rep = dead_n > 0 and self.run.shards >= 2
        rhov = repair.collidepoint(m)
        r_col = (114, 214, 172) if can_rep else (72, 98, 112)
        R.draw_panel(screen, repair, r_col,
                     fill=mix((10, 22, 30), r_col, 0.22 if (rhov and can_rep) else 0.08),
                     alpha=235, radius=18, width=2 if (rhov and can_rep) else 1)
        blit_text(screen, "修复坏死格", (repair.centerx, repair.y + 34), 19,
                  (237, 249, 243) if can_rep else (136, 156, 168), bold=True, anchor="center")
        blit_text(screen, "◆2/格 · 坏死 %d" % dead_n,
                  (repair.centerx, repair.y + 72), 13,
                  (137, 206, 178) if can_rep else (106, 126, 138), anchor="center")

        pairs = self.mergeable_pairs()
        gold = (255, 214, 112)
        mhov = merge_btn.collidepoint(m)
        m_col = gold if pairs else (72, 98, 112)
        R.draw_panel(screen, merge_btn, m_col,
                     fill=mix((12, 22, 34), gold, .24 if (mhov and pairs) else (.14 if pairs else .03)),
                     alpha=240 if pairs else 195, radius=18, width=2 if pairs else 1)
        blit_text(screen, "免费合成 ++", (merge_btn.centerx, merge_btn.y + 34), 19,
                  gold if pairs else (130, 152, 168), bold=True, anchor="center")
        if pairs:
            sample = (CARD_DEFS.get(pairs[0][0].key) or {}).get("cn") or pairs[0][0].key
            m_sub = "可合 %d 对（%s）" % (len(pairs), sample)
        else:
            m_sub = "需 2 张同名基础牌"
        blit_text(screen, m_sub, (merge_btn.centerx, merge_btn.y + 72), 13,
                  (245, 224, 164) if pairs else (106, 126, 138), anchor="center")

        bhov = back.collidepoint(m)
        glow(screen, back.centerx, back.centery, 220, primary, 0.22 if bhov else 0.12)
        R.draw_panel(screen, back, primary,
                     fill=mix((9, 22, 36), primary, 0.26 if bhov else 0.14),
                     alpha=248, radius=22, width=3 if bhov else 2)
        cta = self.start_label or "返回地图"
        blit_text(screen, "确认整备 · %s" % cta, (back.centerx, back.centery - 12), 25,
                  (244, 251, 255), bold=True, anchor="center")
        blit_text(screen, "快捷键 ESC / 自动保存配置", (back.centerx, back.centery + 22), 13,
                  dim(primary, 0.92), mono=True, anchor="center")
        self.buttons = {"start": back, "back": back, "repair": repair, "merge": merge_btn}

    def draw(self, screen, t=0.0, mouse=None):
        if mouse is not None:
            self.mouse = mouse
        self._last_tooltip = None
        self._last_tooltip_rect = None
        self.last_merge_ok = False
        layer, theme = _theme(self.run, self.map_state)
        screen.blit(R.background(layer), (0, 0))
        R.draw_hud(screen, self.run, self.map_state, layer)
        # 顶部页面标签
        pr = pygame.Rect(W // 2 - 102, 42, 204, 60)
        R.draw_panel(screen, pr, theme["primary"], fill=(9, 18, 30), alpha=212, radius=20, width=2)
        pygame.draw.rect(screen, theme["primary"], (pr.x + 32, 61, 25, 23), 2, border_radius=3)
        pygame.draw.line(screen, theme["primary"], (pr.x + 32, 69), (pr.x + 57, 69), 2)
        pygame.draw.rect(screen, theme["primary"], (pr.x + 40, 72, 4, 8))
        blit_text(screen, "整备", (pr.x + 72, 72), 23, (239, 248, 253), bold=True, anchor="midleft")
        blit_text(screen, "LOADOUT", (pr.right - 20, 74), 11, theme["primary"], mono=True, anchor="midright")
        self._draw_memory(screen, theme)
        self._draw_plugins(screen, theme)
        self._draw_warehouse(screen, theme)
        self._draw_character(screen, theme, layer)
        self._draw_buttons(screen, theme)
        # 悬停在卡牌/插件上：在鼠标旁显示完整作用说明。
        tip = None
        tip_data = None
        m = self.mouse
        if m is not None and self.held is None:
            for tr, item in reversed(self._plugin_slots):
                if tr.collidepoint(m):
                    tip_data = plugin_tooltip_data(item)
                    if tip_data:
                        tip = m
                    break
            if tip_data is None:
                for cr, card in self._grid_card_rects:
                    if cr.collidepoint(m):
                        tip_data = card_tooltip_data(card)
                        if tip_data:
                            tip = m
                        break
            if tip_data is None:
                for tr, card in self._vault_slots:
                    if tr.collidepoint(m):
                        tip_data = card_tooltip_data(card)
                        if tip_data:
                            tip = m
                        break
        # 底部提示（有操作反馈消息时优先高亮展示）
        hint = self._msg or (
            "拖动卡牌编入/移出内存网格  ·  同名未升级牌互拖或点「合成 ++」免费二合一  ·  按 R 旋转"
        )
        tw = text_w(hint, 15)
        cx = 720 + 1198 // 2
        pr = pygame.Rect(cx - tw // 2 - 22, H - 57, tw + 44, 38)
        panel(screen, pr, fill=(6, 14, 25), line=dim(theme["primary"], .22), radius=19, width=1, alpha=195)
        blit_text(screen, hint, (cx, H - 38), 15,
                  (255, 224, 136) if "成功" in hint else (157, 183, 203), anchor="center")
        if self.held is not None:
            mx, my = self._cur_mouse()
            g = self.run.deck.grid
            cw, ch = self.held.shape
            step = self._grid_cell + self._grid_gap
            gx, gy = self._grid_origin
            # 1) 内存网格落点实时高亮预览（严格与松手落点一致）
            anchor = self._held_anchor_cell((mx, my), self.held)
            if anchor is not None:
                rr, cc = anchor
                cur_rot = int(getattr(self.held, "rot", 0)) % 2
                merge_t = self._pick_grid_card((mx, my))
                if self._can_merge(merge_t, self.held):
                    tr, tc = merge_t.anchor
                    tw_, th_ = merge_t.shape
                    mrect = pygame.Rect(
                        gx + tc * step, gy + tr * step,
                        tw_ * self._grid_cell + (tw_ - 1) * self._grid_gap,
                        th_ * self._grid_cell + (th_ - 1) * self._grid_gap,
                    )
                    panel(screen, mrect, fill=(90, 74, 22), line=(255, 220, 118),
                          radius=12, width=3, alpha=170)
                    blit_text(screen, "松手合成 ++", mrect.center, 18,
                              (255, 238, 170), bold=True, anchor="center")
                else:
                    saved_rot = self.held.rot
                    ok = g.can_place(self.held, rr, cc, cur_rot)
                    self.held.rot = saved_rot
                    pcol = (84, 236, 178) if ok else (238, 92, 98)
                    for dy in range(ch):
                        for dx in range(cw):
                            r_, c_ = rr + dy, cc + dx
                            if 0 <= r_ < g.h and 0 <= c_ < g.w:
                                box = pygame.Rect(gx + c_ * step, gy + r_ * step,
                                                  self._grid_cell, self._grid_cell)
                                panel(screen, box, fill=pcol, line=pcol,
                                      radius=12, width=3, alpha=88 if ok else 96)
            # 2) 随逻辑鼠标精确居中的实尺寸卡牌虚影（按 R 旋转立刻变化形状）
            d = CARD_DEFS.get(self.held.key, {})
            col = tuple(d.get("color", (160, 200, 220))[:3])
            is_up = bool(getattr(self.held, "up", False))
            h_name = (d.get("cn") or self.held.key) + ("++" if is_up else "")
            pw = max(78, cw * self._grid_cell + (cw - 1) * self._grid_gap)
            ph = max(64, ch * self._grid_cell + (ch - 1) * self._grid_gap)
            pr = pygame.Rect(int(mx - pw / 2.0), int(my - ph / 2.0), int(pw), int(ph))
            panel(screen, pr, fill=mix((10, 20, 35), col, .30), line=col, radius=12, width=3, alpha=225)
            blit_text(screen, h_name, (pr.centerx, pr.centery - 9), 18,
                      (255, 214, 112) if is_up else (245, 250, 255),
                      bold=True, anchor="center")
            blit_text(screen, "%d×%d · R旋转" % (cw, ch), (pr.centerx, pr.centery + 15), 11,
                      dim(col, 0.95), mono=True, anchor="center")
        if tip is not None and tip_data is not None:
            self._last_tooltip = tip_data
            self._last_tooltip_rect = draw_tooltip(screen, tip, tip_data)

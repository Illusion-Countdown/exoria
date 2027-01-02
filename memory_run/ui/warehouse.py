# -*- coding: utf-8 -*-
"""整备与仓库页面：左侧内存网格（紧邻修格/合成）+ 插件栏 / 中间 4 格竖卡仓库 + 随身道具坞（REF/MERGE/REVERT） / 右侧自机精简面板 + 边缘拖拽红光回收。"""
import math
import os

import pygame
from . import item_art, expedition_art as art

from memory_run.const import W, H, WHITE, dim, mix, blit_text, text_w, glow, get_font, panel
from memory_run.core.cards import CARD_DEFS, RARITY_CN, Deck
from memory_run.content.card_defs import card_effective_work, card_effective_desc
from memory_run.run import plugin_runtime as pr
from memory_run.run.mapstate import MERGE_LIMIT, REVERT_LIMIT
from memory_run.run.runstate import REF_MAX
from memory_run.ui import item_cards
from memory_run.ui import redesign as R
from memory_run.ui.tooltip import (
    draw_tooltip, card_tooltip_data, plugin_tooltip_data, resource_tooltip_data,
)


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


_SOFT_ZONE_CACHE = {}


def _soft_zone(screen, rect, accent, alpha=148, top_accent=True):
    """去框化的半透明轻玻璃分区：缓存成单张透明 Surface，避免每帧分配大图与逐像素 set_at。"""
    key = (int(rect.w), int(rect.h), tuple(accent[:3]), int(alpha), bool(top_accent))
    s = _SOFT_ZONE_CACHE.get(key)
    if s is None:
        if len(_SOFT_ZONE_CACHE) >= 48:
            _SOFT_ZONE_CACHE.clear()
        s = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
        pygame.draw.rect(s, (7, 14, 24, alpha), s.get_rect(), border_radius=22)
        pygame.draw.rect(s, dim(accent, 0.28) + (96,), s.get_rect(), 1, border_radius=22)
        if top_accent:
            lw = max(40, rect.w - 84)
            for lx in range(lw):
                frac = 1.0 - abs((lx / float(max(1, lw - 1))) * 2.0 - 1.0)
                a = int(165 * (frac ** 1.35))
                s.set_at((42 + lx, 1), accent + (a,))
                s.set_at((42 + lx, 2), accent + (a // 2,))
        if pygame.display.get_surface() is not None:
            try:
                s = s.convert_alpha()
            except Exception:
                pass
        _SOFT_ZONE_CACHE[key] = s
    screen.blit(s, rect.topleft)


class WarehouseScene:
    def __init__(self, run, map_state=None, girl_id="deepseek"):
        self.run = run
        self.map_state = map_state
        self.girl_id = str(girl_id or "deepseek")
        self.start_label = "返回地图"
        self.context_text = ""
        self.held = None
        self.held_item = None
        self.held_plugin = None
        self._origin = None
        self.selected_uid = None
        self.buttons = {}
        self._grid_cards = {}
        self._vault_slots = []
        self._item_slots = []
        self._vault_plugin_slots = []
        self._grid_origin = (90, 242)
        self._grid_cell = 88
        self._grid_gap = 8
        # 三栏去框化平衡布局：
        # 左栏：内存网格 + 紧邻下方的「修复坏死格 / 免费合成 ++」 + 插件栏
        # 中栏：4 格上限统一竖卡仓库 + 底部随身道具坞（REF / MERGE / REVERT）
        # 右栏：自机舞台 + 精简核心战力指标 + 底部主确认按钮
        self._memory_rect = pygame.Rect(52, 128, 822, 744)
        self._plugin_rect = pygame.Rect(52, 892, 822, 376)
        self._warehouse_rect = pygame.Rect(898, 128, 1054, 886)
        self._item_bay_rect = pygame.Rect(898, 1034, 1054, 328)
        self._char_rect = pygame.Rect(1976, 128, 532, 1234)
        self._plugin_catalog = None
        self._msg = ""
        self._pet_cache = {}
        self._pet_scaled_cache = {}
        self.mouse = None
        self._grid_card_rects = []
        self._plugin_slots = []
        self._last_tooltip = None
        self._last_tooltip_rect = None
        self.last_merge_ok = False
        self.last_sell_ok = False
        self.repair_mode = False
        self.last_repair_ok = False
        self._dead_cell_rects = []
        self._auto_rect = pygame.Rect(0, 0, 0, 0)
        # 边缘拖拽红光回收热区（默认底部边缘，同时支持左右边缘拖出回收）
        self._sell_rect = pygame.Rect(680, H - 138, 1200, 138)
        self.vault_page = 0
        self._vault_prev_rect = None
        self._vault_next_rect = None
        self._t = 0.0

    def mouse_move(self, pos):
        self.mouse = pos

    def _cur_mouse(self):
        return self.mouse if self.mouse is not None else (W // 2, H // 2)

    def _in_edge_sell_zone(self, pos):
        """崩铁货币战争风格：拖拽卡牌靠近屏幕底边或右侧/左侧边缘即可触发红光回收。"""
        if pos is None:
            return False
        mx, my = int(pos[0]), int(pos[1])
        return (my >= H - 138) or (mx >= W - 122) or (mx <= 56) or self._sell_rect.collidepoint(pos)

    def _edge_sell_strength(self, pos):
        """根据指针与边缘的接近程度返回 [0.0, 1.0] 的渐变红光强度。"""
        if pos is None or self.held is None:
            return 0.0
        mx, my = float(pos[0]), float(pos[1])
        sb = max(0.0, min(1.0, (my - (H - 250.0)) / 135.0))
        sr = max(0.0, min(1.0, (mx - (W - 220.0)) / 120.0))
        sl = max(0.0, min(1.0, (140.0 - mx) / 96.0))
        return max(sb, sr, sl)

    def _held_anchor_cell(self, pos, card):
        """以鼠标为卡牌中心，反算最贴合的网格左上角锚点 (rr, cc)。"""
        if card is None or pos is None:
            return None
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
    def _catalog(self):
        cat = getattr(self.run, "plugin_catalog", None) or self._plugin_catalog
        if cat is None:
            cat = pr.load_plugin_catalog()
            self._plugin_catalog = cat
        return cat or {}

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
        if self.repair_mode and keycode == pygame.K_ESCAPE:
            self.repair_mode = False
            self.say("已退出指定修格模式")
            return
        if self.held_plugin is not None:
            if keycode == pygame.K_ESCAPE:
                self._return_held_plugin()
                self.say("已取消拖拽插件")
            return
        if self.held_item is not None:
            if keycode == pygame.K_ESCAPE:
                self.held_item = None
                self.say("已取消拖拽道具")
            return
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
        elif card not in self.run.deck.vault:
            card.rot = self._source_rot
            self.run.deck.vault.insert(self._source_index, card)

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
        vault = list(self.run.deck.vault)
        per = max(4, int(self.run.deck.vault_limit()))
        pages = max(1, (len(vault) + per - 1) // per)
        nxt = max(0, min(pages - 1, int(self.vault_page) + int(delta)))
        if nxt != self.vault_page:
            self.vault_page = nxt
            return True
        return False

    _ITEM_META = {
        "ref": {"title": "REF", "full": "REF 免死锚点", "en": "STRONG REF",
                "color": (255, 206, 108), "sell": 2, "cap": REF_MAX},
        "merge": {"title": "MERGE", "full": "MERGE 分支合并", "en": "GIT MERGE",
                  "color": (96, 224, 255), "sell": 2, "cap": MERGE_LIMIT},
        "revert": {"title": "REVERT", "full": "REVERT 节点回退", "en": "GIT REVERT",
                   "color": (178, 146, 255), "sell": 1, "cap": REVERT_LIMIT},
    }

    def _item_counts(self):
        refs = int(getattr(self.run, "refs", 0) or 0)
        m_left = int(getattr(self.map_state, "merge_left", 0) or 0) if self.map_state else 0
        r_left = int(getattr(self.map_state, "revert_left", 0) or 0) if self.map_state else 0
        return {"ref": refs, "merge": m_left, "revert": r_left}

    def _sell_tactical_item(self, kind):
        """回收 1 个随身道具换取碎片。"""
        meta = self._ITEM_META.get(kind)
        if not meta:
            return 0
        if kind == "ref":
            if int(getattr(self.run, "refs", 0) or 0) <= 0:
                return 0
            self.run.refs = max(0, int(self.run.refs) - 1)
        elif kind == "merge":
            if self.map_state is None or int(getattr(self.map_state, "merge_left", 0) or 0) <= 0:
                return 0
            self.map_state.merge_left = max(0, int(self.map_state.merge_left) - 1)
        elif kind == "revert":
            if self.map_state is None or int(getattr(self.map_state, "revert_left", 0) or 0) <= 0:
                return 0
            self.map_state.revert_left = max(0, int(self.map_state.revert_left) - 1)
        else:
            return 0
        got = int(meta["sell"])
        self.run.shards = int(getattr(self.run, "shards", 0) or 0) + got
        return got

    def _catalog_by_id(self):
        cat = self._catalog()
        if isinstance(cat, dict):
            if "by_id" in cat and isinstance(cat["by_id"], dict):
                return cat["by_id"]
            if "plugins" in cat and isinstance(cat["plugins"], list):
                return {p["id"]: p for p in cat["plugins"] if isinstance(p, dict) and p.get("id")}
            return cat
        if hasattr(cat, "by_id") and isinstance(cat.by_id, dict):
            return cat.by_id
        if isinstance(getattr(cat, "plugins", None), dict):
            return cat.plugins
        if hasattr(cat, "plugins") and isinstance(cat.plugins, (list, tuple)):
            return {p["id"]: p for p in cat.plugins if isinstance(p, dict) and p.get("id")}
        return {}

    def _plugin_sell_price(self, pid):
        pdef = self._catalog_by_id().get(pid) or {}
        rarity = int(pdef.get("rarity", 0) or 0)
        return 3 + rarity * 2

    def _return_held_plugin(self):
        hp = self.held_plugin
        if hp is None:
            return
        pid = hp["id"]
        if hp["origin"] == "rack":
            idx = min(len(self.run.plugins), max(0, int(hp.get("index", len(self.run.plugins)))))
            if pid not in self.run.plugins:
                self.run.plugins.insert(idx, pid)
        else:
            pv = getattr(self.run, "plugin_vault", None)
            if pv is None:
                self.run.plugin_vault = []
                pv = self.run.plugin_vault
            pv.insert(hp["index"], pid)
        self.held_plugin = None

    def _pick_plugin_rack(self, pos):
        for idx, (tr, item) in enumerate(self._plugin_slots):
            if tr.collidepoint(pos):
                return idx, item
        return None, None

    def _pick_plugin_vault(self, pos):
        for idx, (tr, item) in enumerate(self._vault_plugin_slots):
            if tr.collidepoint(pos):
                return idx, item
        return None, None

    def _pick_item(self, pos):
        for ir, kind, _count, _cap in self._item_slots:
            if ir.collidepoint(pos):
                return kind
        return None

    def _pick_dead_cell(self, pos):
        for rect, rc in getattr(self, "_dead_cell_rects", ()):
            if rect.collidepoint(pos):
                return rc
        return None

    def toggle_repair_mode(self):
        """切换「点击指定坏死格精准修复」模式。"""
        if self.repair_mode:
            self.repair_mode = False
            self.say("已退出点选修格模式")
            return False
        if not self.run.deck.grid.dead:
            self.say("当前没有坏死格需要修复")
            return False
        if int(getattr(self.run, "shards", 0) or 0) < 2:
            self.say("碎片不足：修复 1 个坏死格需要 ◆2 碎片")
            return False
        self.repair_mode = True
        self.say("点选修格模式已开启：直接点击左侧网格中任意红色坏死格即可精准修复（◆2/格）")
        return True

    def click(self, pos, button=1):
        self.mouse = pos
        self.last_sell_ok = False
        self.last_repair_ok = False
        if self.repair_mode:
            if button == 3:
                self.repair_mode = False
                self.say("已退出点选修格模式")
                return
            rc = self._pick_dead_cell(pos)
            if rc is not None:
                ok = self.run.repair_dead_cell(rc, cost_per=2)
                if ok:
                    self.last_repair_ok = True
                    rem = len(self.run.deck.grid.dead)
                    if rem <= 0 or int(self.run.shards) < 2:
                        self.repair_mode = False
                        self.say("已精准修复坏死格 (%d,%d)！（剩余坏死格 %d）" % (rc[0] + 1, rc[1] + 1, rem))
                    else:
                        self.say("已精准修复坏死格 (%d,%d)！可继续点击其他坏死格或按 ESC 退出" % (rc[0] + 1, rc[1] + 1))
                else:
                    self.repair_mode = False
                    self.say("碎片不足或该格已修复")
                return
            # 点到网格外取消修格模式，方便顺手切回拖拽
            self.repair_mode = False
            self.say("已退出点选修格模式")
            return
        if self.held_plugin is not None:
            if button == 3:
                self._return_held_plugin()
            return
        if self.held_item is not None:
            if button == 3:
                self.held_item = None
            return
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
        card = self._pick_grid_card(pos)
        if card is not None:
            self.run.deck.grid.remove(card)
            self.held = card
            self._origin = "grid"
            self.selected_uid = card.uid
            self.say("拖拽 %s：按 R 旋转 90°，拖至屏幕边缘松手可回收换碎片" % card.name)
            return
        card = self._pick_vault(pos)
        if card is not None:
            if card in self.run.deck.vault:
                self._source_index = self.run.deck.vault.index(card)
                self._source_rot = card.rot
                self.run.deck.vault.remove(card)
            if hasattr(self.run, "new_card_uids") and isinstance(self.run.new_card_uids, set):
                self.run.new_card_uids.discard(card.uid)
            self.held = card
            self._origin = "vault"
            self.selected_uid = card.uid
            self.say("拖拽 %s：按 R 旋转 90°，拖入网格或拖至屏幕边缘松手回收" % card.name)
            return
        p_idx, p_item = self._pick_plugin_rack(pos)
        if p_item is not None:
            pid = p_item.get("id")
            if pid in self.run.plugins:
                real_idx = self.run.plugins.index(pid)
                self.run.plugins.pop(real_idx)
                pdef = p_item.get("def") or {}
                rarity = int(pdef.get("rarity", 0) or 0)
                col = (255, 205, 112) if rarity >= 2 else ((93, 224, 255) if rarity == 1 else (112, 238, 164))
                sell = self._plugin_sell_price(pid)
                self.held_plugin = {
                    "id": pid, "origin": "rack", "index": real_idx,
                    "name": p_item.get("name") or pid, "color": col, "sell": sell,
                }
                self.say("拖拽插件「%s」：拖入右侧仓库暂存，或拖至屏幕边缘回收 +◆%d 碎片" % (self.held_plugin["name"], sell))
            return
        vp_idx, vp_item = self._pick_plugin_vault(pos)
        if vp_item is not None:
            pv = getattr(self.run, "plugin_vault", None) or []
            pid = vp_item.get("id")
            if pid in pv:
                pv.remove(pid)
                pdef = vp_item.get("def") or {}
                rarity = int(pdef.get("rarity", 0) or 0)
                col = (255, 205, 112) if rarity >= 2 else ((93, 224, 255) if rarity == 1 else (112, 238, 164))
                sell = self._plugin_sell_price(pid)
                self.held_plugin = {
                    "id": pid, "origin": "vault", "index": vp_idx,
                    "name": vp_item.get("name") or pid, "color": col, "sell": sell,
                }
                self.say("拖拽暂存插件「%s」：拖入左侧插件栏装入生效，或拖至边缘回收 +◆%d 碎片" % (self.held_plugin["name"], sell))
            return
        item_kind = self._pick_item(pos)
        if item_kind is not None:
            meta = self._ITEM_META[item_kind]
            self.held_item = dict(meta, kind=item_kind)
            self.say("拖拽「%s」：拖至屏幕边缘红光区松手可回收 +◆%d 碎片" % (meta["full"], meta["sell"]))

    def sell_selected(self):
        """出售当前选中的仓库卡牌（保底留 1 张牌）。"""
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
            self.say("把任意卡牌拖到屏幕边缘红光区松手即可回收换碎片")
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
        self.repair_mode = False
        self.last_repair_ok = False
        self._dead_cell_rects = []
        self._auto_rect = pygame.Rect(0, 0, 0, 0)
        if self.held_plugin is not None:
            hp = self.held_plugin
            pid = hp["id"]
            if self._in_edge_sell_zone(pos):
                got = int(hp["sell"])
                self.run.shards = int(getattr(self.run, "shards", 0) or 0) + got
                self.held_plugin = None
                self.last_sell_ok = True
                try:
                    from memory_run.platform import audio
                    from memory_run.ui import ui_feel
                    audio.play("sell")
                    ui_feel.FX.impact(pos, (255, 108, 118), 1.05, "+◆%d 碎片" % got)
                except Exception:
                    pass
                self.say("已回收插件「%s」，获得 +%d 碎片！" % (hp["name"], got))
                return
            if self._plugin_rect.collidepoint(pos):
                res = pr.install_plugin(self.run, pid)
                if res.get("ok"):
                    self.held_plugin = None
                    if hasattr(self.run, "new_plugin_ids") and isinstance(self.run.new_plugin_ids, set):
                        self.run.new_plugin_ids.discard(pid)
                    try:
                        from memory_run.platform import audio
                        audio.play("merge_up" if res.get("synthesized") else "place")
                    except Exception:
                        pass
                    if res.get("synthesized"):
                        self.say("三件套集齐！已自动合成为终极插件「守护进程」！")
                    else:
                        self.say("已装入插件「%s」" % hp["name"])
                    return
                self._return_held_plugin()
                self.say(res.get("reason") or "插件栏已满，请先拖出旧插件再装入")
                return
            if self._warehouse_rect.collidepoint(pos) or self._item_bay_rect.collidepoint(pos):
                pv = getattr(self.run, "plugin_vault", None)
                if pv is None:
                    self.run.plugin_vault = []
                    pv = self.run.plugin_vault
                pv.append(pid)
                self.held_plugin = None
                try:
                    from memory_run.platform import audio
                    audio.play("place")
                except Exception:
                    pass
                self.say("已将插件「%s」暂存至下方道具与插件仓" % hp["name"])
                return
            self._return_held_plugin()
            return
        if self.held_item is not None:
            it = self.held_item
            self.held_item = None
            if self._in_edge_sell_zone(pos):
                got = self._sell_tactical_item(it["kind"])
                if got > 0:
                    self.last_sell_ok = True
                    try:
                        from memory_run.platform import audio
                        from memory_run.ui import ui_feel
                        audio.play("sell")
                        ui_feel.FX.impact(pos, (255, 108, 118), 1.0, "+◆%d 碎片" % got)
                    except Exception:
                        pass
                    self.say("已回收「%s」，获得 +%d 碎片！" % (it["full"], got))
            return
        card = self.held
        if card is None:
            return
        g = self.run.deck.grid
        # 0. 拖到屏幕边缘红光回收带松手：出售该卡牌（保底保留 1 张牌）
        if self._in_edge_sell_zone(pos):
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
        # 1. 拖到同名未升级卡牌上松手：直接免费二合一为 ++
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
        # 2. 放入内存网格
        placed = False
        anchor = self._held_anchor_cell(pos, card)
        if anchor is not None:
            rr, cc = anchor
            cur_rot = int(getattr(card, "rot", 0)) % 2
            if g.place(card, rr, cc, cur_rot):
                placed = True
            else:
                for dr, dc in ((0, -1), (-1, 0), (0, 1), (1, 0)):
                    if g.place(card, rr + dr, cc + dc, cur_rot):
                        placed = True
                        break
        if placed:
            if card in self.run.deck.vault:
                self.run.deck.vault.remove(card)
            try:
                from memory_run.ui import ui_feel
                from memory_run.platform import audio
                audio.play("place")
                ui_feel.FX.click_ripple(pos, card.color, 0.85)
            except Exception:
                pass
            self.held = None
            self._origin = None
            self.say("已装配「%s」" % card.name)
            return
        # 3. 放入仓库（严格执行仓库上限 4 张；从仓库自身拖起可放回）
        if self._warehouse_rect.collidepoint(pos):
            limit = int(self.run.deck.vault_limit())
            if self._origin == "grid" and len(self.run.deck.vault) >= limit:
                self._return_held()
                self.held = None
                self._origin = None
                self.say("仓库已满（%d/%d）：请先拖至边缘回收或合成 ++" % (limit, limit))
                return
            if card in self.run.deck.cards and card.anchor is not None:
                g.remove(card)
            if card not in self.run.deck.vault:
                self.run.deck.vault.append(card)
            self.held = None
            self._origin = None
            return
        self._return_held()
        self.held = None
        self.held_item = None
        self._origin = None

    # ------------------------------------------------------------ 绘制
    def _grid_rect(self):
        g = self.run.deck.grid
        ww = g.w * self._grid_cell + (g.w - 1) * self._grid_gap
        hh = g.h * self._grid_cell + (g.h - 1) * self._grid_gap
        return pygame.Rect(self._grid_origin[0], self._grid_origin[1], ww, hh)

    def _card_tile(self, screen, rect, card):
        merge_hint = self._can_merge(card, self.held)
        idle_merge = (not card.up) and (self.held is None) and (card.key in getattr(self, "_mergeable_keys", ()))
        draw_grid_tile(screen, rect, card, merge_hint, idle_merge)

    def _draw_memory(self, screen, theme):
        primary = theme["primary"]
        run = self.run
        g = run.deck.grid
        x, y, w, h = self._memory_rect
        _soft_zone(screen, self._memory_rect, primary, alpha=146)
        blit_text(screen, "MEMORY  //  战斗牌组", (x + 32, y + 26), 12, primary,
                  bold=True, mono=True, anchor="midleft")
        blit_text(screen, "内存网格", (x + 32, y + 64), 31, (244, 250, 255),
                  bold=True, anchor="midleft")
        blit_text(screen, "放入网格且未坏死的牌会编入牌堆 · 按 R 旋转 90°",
                  (x + 178, y + 69), 14, (158, 184, 204), anchor="midleft")
        total = g.w * g.h
        occ = len(g.owner)
        blit_text(screen, "%d / %d" % (occ, total), (x + w - 32, y + 64), 28, primary,
                  bold=True, mono=True, anchor="midright")

        gap = self._grid_gap
        area_w = 528
        area_h = 468
        cell = min(90, (area_w - gap * (g.w - 1)) // g.w,
                   (area_h - gap * (g.h - 1)) // g.h)
        cell = max(36, int(cell))
        self._grid_cell = cell
        gx = x + 32
        gy = y + 114
        self._grid_origin = (gx, gy)

        self._dead_cell_rects = []
        m_cur = self._cur_mouse()
        for rr in range(g.h):
            for cc in range(g.w):
                rx = gx + cc * (cell + gap)
                ry = gy + rr * (cell + gap)
                box = pygame.Rect(rx, ry, cell, cell)
                if (rr, cc) in g.dead:
                    self._dead_cell_rects.append((box, (rr, cc)))
                    if self.repair_mode:
                        hov_d = m_cur is not None and box.collidepoint(m_cur)
                        pulse = 0.65 + 0.35 * math.sin(self._t * 7.0)
                        hl_col = (110, 246, 186) if hov_d else (int(90 + 60 * pulse), int(218 + 30 * pulse), int(164 + 30 * pulse))
                        panel(screen, box, fill=(22, 54, 42) if hov_d else (38, 22, 28),
                              line=hl_col, radius=11, width=3 if hov_d else 2, alpha=248)
                        pygame.draw.circle(screen, hl_col, box.center, max(8, cell // 4), 2)
                        blit_text(screen, "点击修" if hov_d else "选格修",
                                  (box.centerx, box.bottom - 13), 11, hl_col, bold=True, anchor="center")
                    else:
                        panel(screen, box, fill=(44, 15, 22), line=(214, 72, 92), radius=11, width=2, alpha=245)
                        pygame.draw.line(screen, (255, 112, 128), (rx + cell * .28, ry + cell * .28),
                                         (rx + cell * .72, ry + cell * .72), 3)
                        pygame.draw.line(screen, (255, 112, 128), (rx + cell * .72, ry + cell * .28),
                                         (rx + cell * .28, ry + cell * .72), 3)
                        if cell >= 58:
                            blit_text(screen, "坏死", (box.centerx, box.bottom - 12), 11, (255, 156, 146),
                                      bold=True, anchor="center")
                elif g.at(rr, cc) is None:
                    panel(screen, box, fill=(9, 20, 32), line=(42, 74, 94), radius=11, width=1, alpha=215)
                    cx, cy = box.center
                    pygame.draw.line(screen, (52, 92, 110), (cx - 5, cy), (cx + 5, cy), 1)
                    pygame.draw.line(screen, (52, 92, 110), (cx, cy - 5), (cx, cy + 5), 1)

        self._mergeable_keys = {a.key for a, _b in self.mergeable_pairs()}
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

        # 右侧清爽内存指标（无冗余）
        sx = x + 592
        bar_w = x + w - 32 - sx
        blit_text(screen, "当前占用", (sx, gy + 8), 13, (140, 170, 190), bold=True, anchor="midleft")
        blit_text(screen, "%d" % occ, (sx, gy + 44), 36, primary, bold=True, mono=True, anchor="midleft")
        blit_text(screen, "/ %d 格" % total, (sx + 54, gy + 50), 15, (186, 208, 224), anchor="midleft")
        bar = pygame.Rect(sx, gy + 74, bar_w, 7)
        pygame.draw.rect(screen, (20, 42, 58), bar, border_radius=4)
        filled = int(bar_w * (occ / float(max(1, total))))
        if filled > 0:
            pygame.draw.rect(screen, primary, (bar.x, bar.y, filled, bar.h), border_radius=4)

        placed = len(g.all_cards())
        free_work = max(8, g.free_count()) + int(getattr(run, "max_work_bonus", 0) or 0)
        est_qual = int(round(run.quality(0.0)))
        q_col = theme["green"] if est_qual >= 75 else ((255, 205, 112) if est_qual >= 50 else (255, 128, 108))
        yy = gy + 114
        for label, value, col in (
            ("空闲 / 坏死", "%d / %d" % (g.free_count(), len(g.dead)), (255, 134, 116) if g.dead else (188, 212, 228)),
            ("工作内存上限", "%d 点" % free_work, primary),
            ("预计画质", "%d%%" % est_qual, q_col),
            ("已编入牌数", "%d 张" % placed, theme["green"]),
            ("网格成长", "%d×%d → 7×7" % (g.w, g.h), (192, 214, 232)),
        ):
            pygame.draw.circle(screen, col, (sx + 5, yy), 4)
            blit_text(screen, label, (sx + 18, yy), 14, (156, 182, 202), anchor="midleft")
            blit_text(screen, value, (x + w - 32, yy), 15, col, bold=True, mono=True, anchor="midright")
            yy += 46

        # 紧贴内存网格正下方的维护操作条：「指定修复坏死格」与「免费合成 ++」就手直达
        act_y = y + h - 104
        act_h = 76
        gap_b = 18
        bw = (w - 64 - gap_b) // 2
        repair = pygame.Rect(x + 32, act_y, bw, act_h)
        merge_btn = pygame.Rect(x + 32 + bw + gap_b, act_y, bw, act_h)
        m = self._cur_mouse()

        dead_n = len(g.dead)
        can_rep = dead_n > 0 and run.shards >= 2
        rhov = repair.collidepoint(m)
        r_col = (114, 246, 188) if self.repair_mode else ((114, 224, 178) if can_rep else (90, 116, 132))
        panel(screen, repair,
              fill=mix((10, 22, 32), r_col, 0.34 if self.repair_mode else (0.24 if (rhov and can_rep) else (0.10 if can_rep else 0.03))),
              line=r_col if (can_rep or self.repair_mode) else dim(r_col, 0.48), radius=16,
              width=3 if self.repair_mode else (2 if (rhov and can_rep) else 1), alpha=236)
        blit_text(screen, "点选坏死格中…" if self.repair_mode else "指定修复坏死格",
                  (repair.x + 24, repair.centery - 11), 19,
                  (240, 255, 246) if (can_rep or self.repair_mode) else (138, 160, 174), bold=True, anchor="midleft")
        blit_text(screen, "点击红格修 / 再点取消" if self.repair_mode else ("◆2/格 · 当前坏死 %d" % dead_n),
                  (repair.x + 24, repair.centery + 15), 13,
                  (164, 246, 206) if (can_rep or self.repair_mode) else (106, 128, 142), anchor="midleft")
        blit_text(screen, "REPAIR", (repair.right - 20, repair.centery), 12,
                  dim(r_col, 0.85), mono=True, bold=True, anchor="midright")

        pairs = self.mergeable_pairs()
        gold = (255, 214, 112)
        mhov = merge_btn.collidepoint(m)
        m_col = gold if pairs else (90, 116, 132)
        panel(screen, merge_btn,
              fill=mix((12, 22, 34), gold, 0.24 if (mhov and pairs) else (0.12 if pairs else 0.03)),
              line=gold if pairs else dim(m_col, 0.48), radius=16,
              width=2 if pairs else 1, alpha=232)
        blit_text(screen, "免费合成 ++", (merge_btn.x + 24, merge_btn.centery - 11), 19,
                  gold if pairs else (138, 160, 174), bold=True, anchor="midleft")
        if pairs:
            sample = (CARD_DEFS.get(pairs[0][0].key) or {}).get("cn") or pairs[0][0].key
            m_sub = "可合 %d 对（%s）" % (len(pairs), sample)
        else:
            m_sub = "集齐 2 张同名基础牌可免费合 ++"
        blit_text(screen, m_sub, (merge_btn.x + 24, merge_btn.centery + 15), 13,
                  (248, 226, 168) if pairs else (106, 128, 142), anchor="midleft")
        blit_text(screen, "MERGE++", (merge_btn.right - 20, merge_btn.centery), 12,
                  dim(m_col, 0.85), mono=True, bold=True, anchor="midright")

        self._repair_rect = repair
        self._merge_rect = merge_btn

    def _draw_plugins(self, screen, theme):
        primary = theme["primary"]
        x, y, w, h = self._plugin_rect
        r = self.run
        _soft_zone(screen, self._plugin_rect, primary, alpha=146)
        blit_text(screen, "PLUGIN RACK  //  已装扩展插件", (x + 32, y + 26), 12, primary,
                  bold=True, mono=True, anchor="midleft")
        blit_text(screen, "插件栏", (x + 32, y + 64), 30, (242, 249, 254), bold=True, anchor="midleft")
        cap = max(1, int(getattr(r, "plugin_capacity", 3) or 3))
        used = len(r.plugins)
        blit_text(screen, "%d / %d" % (used, cap), (x + w - 32, y + 64), 28,
                  (255, 205, 112) if used >= cap else primary, bold=True, mono=True, anchor="midright")
        blit_text(screen, "拖出可暂存仓库或拖至边缘回收", (x + 148, y + 68), 14,
                  (152, 178, 198), anchor="midleft")

        entries = self.plugin_entries()
        self._plugin_slots = []
        cols = 3 if cap == 3 else (2 if cap <= 4 else 3)
        rows = max(1, int(math.ceil(cap / float(cols))))
        gap = 14
        gx, gy = x + 32, y + 108
        tw = (w - 64 - gap * (cols - 1)) // cols
        th = int(min(156, (h - 108 - 28 - gap * (rows - 1)) // max(1, rows)))
        for i in range(cap):
            ex = gx + (i % cols) * (tw + gap)
            ey = gy + (i // cols) * (th + gap)
            tr = pygame.Rect(ex, ey, tw, th)
            if i >= used or i >= len(entries):
                panel(screen, tr, fill=(8, 17, 28), line=(38, 62, 80), radius=16, width=1, alpha=165)
                blit_text(screen, "空插件位 %d" % (i + 1), tr.center, 14, (108, 134, 154), anchor="center")
                continue
            item = entries[i]
            self._plugin_slots.append((tr, item))
            pdef = item.get("def") or {}
            rarity = int(pdef.get("rarity", 0) or 0)
            col = (255, 205, 112) if rarity >= 2 else ((93, 224, 255) if rarity == 1 else (112, 238, 164))
            panel(screen, tr, fill=mix((9, 21, 33), col, .12), line=mix((26, 46, 62), col, .58),
                  radius=16, width=2, alpha=238)
            pygame.draw.line(screen, col, (ex + 3, ey + 14), (ex + 3, ey + th - 14), 3)
            from .showcase import chip
            compact = cols == 3 and rows == 2
            icon_y = ey + (23 if compact else 34)
            if not chip(screen, item.get("id"), ex+32, icon_y, 34 if compact else 47):
                pygame.draw.circle(screen,col,(ex+32,icon_y),12,2)
            blit_text(screen, item.get("name") or item.get("id"), (ex + 56, ey + (16 if compact else 28)), 18,
                      (242, 249, 254), bold=True, anchor="midleft")
            pdesc = str(pdef.get("en") or pdef.get("id") or "")
            blit_text(screen, pdesc[:18], (ex + 56, ey + (34 if compact else 50)), 10, dim(col, .88), mono=True, anchor="midleft")
            desc = str(item.get("desc") or pdef.get("desc") or "")
            dy_t = ey + (52 if compact else 68)
            step = 16 if compact else 17
            for line in _wrap(desc, get_font(12), tw - 28, max(1, (tr.bottom - dy_t + 7) // step)):
                blit_text(screen, line, (ex + 16, dy_t), 12, (168, 190, 208), anchor="midleft")
                dy_t += step

    def _draw_warehouse(self, screen, theme):
        primary = theme["primary"]
        x, y, w, h = self._warehouse_rect
        r = self.run
        _soft_zone(screen, self._warehouse_rect, primary, alpha=146)
        vault = list(r.deck.vault)
        limit = int(r.deck.vault_limit())
        full = len(vault) >= limit

        blit_text(screen, "STORAGE  //  备用卡牌仓库（上限 %d 张）" % limit,
                  (x + 34, y + 26), 12, primary, bold=True, mono=True, anchor="midleft")
        blit_text(screen, "卡牌仓库", (x + 34, y + 66), 32, (244, 250, 255),
                  bold=True, anchor="midleft")
        vcol = (255, 146, 128) if full else (196, 173, 255)
        blit_text(screen, "%d / %d" % (len(vault), limit), (x + 190, y + 66), 28,
                  vcol, bold=True, mono=True, anchor="midleft")
        blit_text(screen, "拖卡至屏幕边缘即可红光回收换碎片 · 拖入左侧网格出战",
                  (x + w - 34, y + 68), 14, (162, 186, 206), anchor="midright")

        # 4 个统一 5:7 竖卡槽位（直观呈现 4 格容量上限）
        self._vault_slots = []
        self._vault_prev_rect = None
        self._vault_next_rect = None
        per_page = max(4, limit)
        pages = max(1, (len(vault) + per_page - 1) // per_page)
        self.vault_page = max(0, min(pages - 1, int(self.vault_page)))
        start = self.vault_page * per_page
        shown_vault = vault[start:start + per_page]

        current = None
        for c in vault:
            if c.uid == self.selected_uid:
                current = c
                break
        if current is None and shown_vault:
            current = shown_vault[0]
            self.selected_uid = current.uid

        gap = 20
        slot_w = (w - 68 - gap * 3) // 4
        slot_h = 340
        gx, gy = x + 34, y + 114
        m = self._cur_mouse()
        for i in range(4):
            sx = gx + i * (slot_w + gap)
            sr = pygame.Rect(sx, gy, slot_w, slot_h)
            if i >= len(shown_vault):
                # 极简空槽轮廓
                s = pygame.Surface((sr.w, sr.h), pygame.SRCALPHA)
                pygame.draw.rect(s, (8, 17, 28, 118), s.get_rect(), border_radius=18)
                pygame.draw.rect(s, (56, 86, 108, 120), s.get_rect(), 1, border_radius=18)
                screen.blit(s, sr.topleft)
                for ax,k in ((sr.left+16,1),(sr.right-16,-1)):
                    for ay,l in ((sr.top+16,1),(sr.bottom-16,-1)):
                        pygame.draw.lines(screen,dim(primary,.41),False,[(ax,ay+l*20),(ax,ay),(ax+k*20,ay)],2)
                pygame.draw.circle(screen,dim(primary,.25),(sr.centerx,sr.centery-70),26,2)
                for dx,dy in ((12,0),(0,12)):
                    pygame.draw.line(screen,dim(primary,.56),(sr.centerx-dx,sr.centery-70-dy),(sr.centerx+dx,sr.centery-70+dy),2)
                blit_text(screen, "空槽 %02d" % (i + 1), (sr.centerx, sr.centery - 10), 17,
                          (102, 128, 148), bold=True, anchor="center")
                blit_text(screen, "可从网格拖入暂存", (sr.centerx, sr.centery + 18), 12,
                          (82, 106, 126), anchor="center")
                continue
            card = shown_vault[i]
            self._vault_slots.append((sr, card))
            hov = (m is not None and sr.collidepoint(m) and self.held is None)
            from memory_run.ui import ui_feel
            lift = ui_feel.FX.spring(("vault", i), hov, speed=18.0)
            draw_r = sr.move(0, -int(round(12 * lift))) if lift > 0.01 else sr
            merge_hint = self._can_merge(card, self.held)
            idle_merge = (not card.up) and (self.held is None) and (card.key in getattr(self, "_mergeable_keys", ()))
            item_cards.draw_unified_card(
                screen, draw_r, card.key,
                upgraded=bool(card.up),
                work_discount=int(getattr(card, "work_discount", 0) or 0),
                selected=(card is current),
                hover=(hov or merge_hint),
            )
            if card.uid in (getattr(self.run, "new_card_uids", None) or ()):
                nb = pygame.Rect(draw_r.right - 60, draw_r.y + 8, 52, 22)
                panel(screen, nb, fill=(58, 42, 12), line=(255, 214, 108), radius=10, width=1, alpha=245)
                blit_text(screen, "NEW", nb.center, 11, (255, 228, 132), bold=True, mono=True, anchor="center")
            if merge_hint or idle_merge:
                badge_r = pygame.Rect(draw_r.centerx - 56, draw_r.y + 8, 112, 24)
                panel(screen, badge_r, fill=(52, 42, 14), line=(255, 214, 112),
                      radius=12, width=1, alpha=245)
                blit_text(screen, "松手合++" if merge_hint else "可免费合++",
                          badge_r.center, 12, (255, 226, 138), bold=True, anchor="center")
            elif card is current:
                pygame.draw.circle(screen, primary, (draw_r.centerx, draw_r.bottom + 12), 4)

        # 下方简洁无框卡牌详情条（不再套厚重子方框）
        dy = gy + slot_h + 36
        pygame.draw.line(screen, (42, 68, 88), (x + 34, dy), (x + w - 34, dy), 1)
        dy += 24
        self._bus_slots = art.bus(screen,pygame.Rect(x+34,y+h-166,w-68,150),[c for _,c in self._grid_card_rects],primary)
        if current is not None:
            d = CARD_DEFS.get(current.key, {})
            col = tuple(d.get("color", (170, 190, 220))[:3])
            is_up = bool(getattr(current, "up", False))
            gold = (255, 214, 112)
            cur_name = (d.get("cn") or current.key) + ("++" if is_up else "")
            shape = current.shape
            # 形状示意块
            bx, by, cs, cg = x + 46, dy + 16, 44, 6
            for rr in range(shape[1]):
                for cc in range(shape[0]):
                    box = pygame.Rect(bx + cc * (cs + cg), by + rr * (cs + cg), cs, cs)
                    panel(screen, box, fill=mix((12, 24, 43), col, .36), line=col,
                          radius=8, width=2, alpha=240)
            tx = x + 178
            blit_text(screen, cur_name, (tx, dy + 28), 30, gold if is_up else (244, 250, 255),
                      bold=True, anchor="midleft")
            meta = "%s  ·  %d×%d  ·  Work %d  ·  回收 +◆%d" % (
                _rarity_cn(d.get("rarity", 0)), shape[0], shape[1],
                self._effective_work(current), r.card_sell_price(current),
            )
            blit_text(screen, meta, (tx + int(text_w(cur_name, 30, bold=True)) + 24, dy + 31),
                      15, gold if is_up else col, bold=True, anchor="midleft")
            desc = str(card_effective_desc(current) or "")
            for j,row in enumerate(_wrap(desc,get_font(18),x+w-36-tx,2)):
                blit_text(screen,row,(tx,dy+70+j*25),18,(216,232,244),anchor="midleft")
            can_cur_merge = (not is_up) and bool(self.mergeable_pairs(preferred_key=current.key))
            sub_hint = ("发现同名基础牌！互拖或点击左侧「免费合成 ++」即可升级。"
                        if can_cur_merge
                        else "按 R 旋转形状 · 拖到屏幕边缘红光处松手可回收换碎片。")
            blit_text(screen, sub_hint, (tx, dy + 118), 15,
                      gold if can_cur_merge else (146, 174, 196), anchor="midleft")
        else:
            blit_text(screen, "当前所有卡牌均已装配在左侧内存网格中。",
                      (x + w // 2, dy + 72), 20, (148, 176, 196), anchor="center")

    def _draw_item_bay(self, screen, theme):
        """仓库随身道具坞：REF / MERGE / REVERT 按持有个数逐件展示为独立实体道具，支持拖至边缘回收卖碎片。"""
        primary = theme["primary"]
        x, y, w, h = self._item_bay_rect
        _soft_zone(screen, self._item_bay_rect, primary, alpha=146)
        counts = self._item_counts()
        total = counts["ref"] + counts["merge"] + counts["revert"]
        blit_text(screen, "TACTICAL ITEMS  //  随身系统道具（按件计数 · 可拖至边缘回收）",
                  (x + 34, y + 26), 14, primary, bold=True, mono=True, anchor="midleft")
        blit_text(screen, "远征道具仓", (x + 34, y + 64), 26, (244, 250, 255),
                  bold=True, anchor="midleft")
        stored = len(getattr(self.run, "plugin_vault", []) or [])
        count_label = "%d 件" % total
        if stored:
            count_label += "  ·  暂存插件 %d" % stored
        blit_text(screen, count_label, (x + 186, y + 66), 22,
                  primary if total > 0 else (126, 148, 166), bold=True, mono=True, anchor="midleft")
        summary = "REF %d/%d  ·  MERGE %d/%d  ·  REVERT %d/%d" % (
            counts["ref"], REF_MAX, counts["merge"], MERGE_LIMIT, counts["revert"], REVERT_LIMIT)
        blit_text(screen, summary, (x + w - 34, y + 64), 15, (168, 194, 214),
                  mono=True, anchor="midright")

        # 展开为逐件独立实体列表：随身道具（REF/MERGE/REVERT）+ 暂存插件
        items = []
        skip_kind = self.held_item["kind"] if self.held_item is not None else None
        for kind in ("ref", "merge", "revert"):
            n = counts[kind]
            if skip_kind == kind and n > 0:
                n -= 1
                skip_kind = None
            for _ in range(n):
                items.append(("item", kind))
        pv = list(getattr(self.run, "plugin_vault", []) or [])
        cat_by_id = self._catalog_by_id()
        for pid in pv:
            pdef = cat_by_id.get(pid) or {}
            items.append(("plugin", {"id": pid, "name": pdef.get("name") or pid,
                                     "desc": pdef.get("desc") or "", "def": pdef}))

        self._item_slots = []
        self._vault_plugin_slots = []
        iy = y + 98
        ch = h - 122
        m = self._cur_mouse()
        if not items:
            empty_r = pygame.Rect(x + 34, iy, w - 68, ch)
            panel(screen, empty_r, fill=(8, 15, 24), line=(38, 56, 74), radius=16, width=1, alpha=170)
            blit_text(screen, "当前未持有随身道具或暂存插件（可拖入插件暂存，或拖至边缘回收）",
                      empty_r.center, 18, (142, 168, 188), anchor="center")
            return

        # 自适应网格：每件道具或暂存插件占一个独立卡片位
        n_items = len(items)
        gap = 14 if n_items <= 6 else 10
        max_w = 176
        cw = min(max_w, (w - 68 - gap * max(0, n_items - 1)) // max(1, n_items))
        total_w = cw * n_items + gap * max(0, n_items - 1)
        start_x = x + 34 + max(0, (w - 68 - total_w) // 2)
        from memory_run.ui import ui_feel
        idle_drag = (self.held is None and self.held_item is None and self.held_plugin is None)
        for idx, (entry_type, payload) in enumerate(items):
            ir = pygame.Rect(start_x + idx * (cw + gap), iy, cw, ch)
            hov = (m is not None and ir.collidepoint(m) and idle_drag)
            lift = ui_feel.FX.spring(("item_bay", idx, entry_type), hov, speed=18.0)
            draw_r = ir.move(0, -int(round(8 * lift))) if lift > 0.01 else ir
            if entry_type == "plugin":
                pitem = payload
                pid = pitem["id"]
                pdef = pitem.get("def") or {}
                rarity = int(pdef.get("rarity", 0) or 0)
                col = (255, 205, 112) if rarity >= 2 else ((93, 224, 255) if rarity == 1 else (112, 238, 164))
                sell = self._plugin_sell_price(pid)
                self._vault_plugin_slots.append((ir, pitem))
                fill = mix((10, 20, 32), col, 0.24 if hov else 0.13)
                line = col if hov else dim(col, 0.78)
                panel(screen, draw_r, fill=fill, line=line, radius=16, width=2 if hov else 1, alpha=238)
                pygame.draw.rect(screen, col, (draw_r.x + 12, draw_r.y + 2, draw_r.w - 24, 4), border_radius=2)
                icx, icy = draw_r.centerx, draw_r.y + int(draw_r.h * 0.34)
                from .showcase import chip
                if not chip(screen, pid, icx, icy, min(74, cw - 8)):
                    blit_text(screen, "插件", (icx, icy), 12, WHITE, bold=True, anchor="center")
                size = 17 if cw >= 115 else 14
                lines = _wrap(pitem["name"], get_font(size, bold=True), cw - 6, 3)
                for j, line_text in enumerate(lines):
                    cy = draw_r.y + round(draw_r.h * .65 + (j - (len(lines) - 1) / 2) * (size + 4))
                    blit_text(screen, line_text, (draw_r.centerx, cy), size,
                              (245, 250, 255), bold=True, anchor="center")
                blit_text(screen, "回收 +◆%d" % sell, (draw_r.centerx, draw_r.bottom - 22),
                          14 if cw >= 115 else 12, (255, 214, 128) if hov else dim(col, 0.90),
                          bold=True, anchor="center")
                if pid in (getattr(self.run, "new_plugin_ids", None) or ()):
                    nb = pygame.Rect(draw_r.right - 56, draw_r.y + 8, 48, 20)
                    panel(screen, nb, fill=(58, 42, 12), line=(255, 214, 108), radius=9, width=1, alpha=245)
                    blit_text(screen, "NEW", nb.center, 10, (255, 228, 132), bold=True, mono=True, anchor="center")
                continue
            kind = payload
            meta = self._ITEM_META[kind]
            col = meta["color"]
            self._item_slots.append((ir, kind, counts[kind], meta["cap"]))
            fill = mix((10, 20, 32), col, 0.24 if hov else 0.13)
            line = col if hov else dim(col, 0.78)
            panel(screen, draw_r, fill=fill, line=line, radius=16, width=2 if hov else 1, alpha=238)
            # 顶部极细色条
            pygame.draw.rect(screen, col, (draw_r.x + 12, draw_r.y + 2, draw_r.w - 24, 4), border_radius=2)
            # 中央徽记圆台
            icx, icy = draw_r.centerx, draw_r.y + int(draw_r.h * 0.34)
            rad = min(28, max(20, cw // 5))
            glow(screen, icx, icy, rad + 18, col, 0.36 if hov else 0.24)
            if not item_art.draw(screen, kind, icx, icy, rad * 2):
                pygame.draw.circle(screen, mix((12, 24, 36), col, 0.28), (icx, icy), rad)
                pygame.draw.circle(screen, col, (icx, icy), rad, 2)
                if kind == "ref":
                    s = rad * 0.50
                    pts = [(icx, icy - s), (icx + s * 0.85, icy - s * 0.45), (icx + s * 0.7, icy + s * 0.45),
                           (icx, icy + s), (icx - s * 0.7, icy + s * 0.45), (icx - s * 0.85, icy - s * 0.45)]
                    pygame.draw.lines(screen, col, True, pts, 3)
                    pygame.draw.circle(screen, col, (icx, icy), 3)
                elif kind == "merge":
                    s = rad * 0.42
                    pygame.draw.line(screen, col, (icx - s, icy - s * 0.8), (icx + s * 0.2, icy), 3)
                    pygame.draw.line(screen, col, (icx - s, icy + s * 0.8), (icx + s * 0.2, icy), 3)
                    pygame.draw.line(screen, col, (icx + s * 0.2, icy), (icx + s, icy), 3)
                    pygame.draw.circle(screen, col, (int(icx - s), int(icy - s * 0.8)), 3)
                    pygame.draw.circle(screen, col, (int(icx - s), int(icy + s * 0.8)), 3)
                    pygame.draw.circle(screen, col, (int(icx + s), int(icy)), 3)
                else:
                    s = int(rad * 0.48)
                    pygame.draw.arc(screen, col, pygame.Rect(icx - s, icy - s, s * 2, s * 2),
                                    math.radians(130), math.radians(420), 3)
                    pygame.draw.polygon(screen, col, [(icx + s - 1, icy - s + 2), (icx + s + 4, icy + 3),
                                                      (icx + 2, icy - 1)])
            blit_text(screen, meta["title"], (draw_r.centerx, draw_r.y + int(draw_r.h * 0.67)),
                      19 if cw >= 115 else 15, (245, 250, 255), bold=True, mono=True, anchor="center")
            blit_text(screen, "回收 +◆%d" % meta["sell"],
                      (draw_r.centerx, draw_r.bottom - 22),
                      14 if cw >= 115 else 12, (255, 214, 128) if hov else dim(col, 0.90),
                      bold=True, anchor="center")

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
        _soft_zone(screen, self._char_rect, primary, alpha=146)
        blit_text(screen, "PILOT  //  出战自机", (x + 28, y + 26), 12, primary,
                  bold=True, mono=True, anchor="midleft")
        blit_text(screen, self.girl_id.upper(), (x + 28, y + 66), 30, (244, 250, 255),
                  bold=True, mono=True, anchor="midleft")
        role_txt = str(self.run.girl.get("role", "协议执行者")) if isinstance(getattr(self.run, "girl", None), dict) else "协议执行者"
        blit_text(screen, role_txt, (x + 28, y + 98), 13, (156, 186, 208), anchor="midleft")
        pygame.draw.circle(screen, theme["green"], (x + w - 82, y + 64), 5)
        blit_text(screen, "READY", (x + w - 68, y + 64), 12, theme["green"],
                  bold=True, mono=True, anchor="midleft")

        if not art.pilot(screen, pygame.Rect(x + 24, y + 92, w - 48, 408), self.girl_id.lower(), primary):
            self._draw_fallback(screen, theme)

        self._draw_stats(screen, theme)

    def _draw_fallback(self, screen, theme):
        x, y, w, h = self._char_rect
        primary, second = theme["primary"], theme["secondary"]
        # 全息角色立绘舞台（无正式立绘时回退）
        cx, foot_y = x + w // 2, y + 462
        pygame.draw.ellipse(screen, dim(primary, .26), pygame.Rect(cx - 150, foot_y - 22, 300, 56), 2)
        pygame.draw.ellipse(screen, dim(second, .22), pygame.Rect(cx - 108, foot_y - 12, 216, 36), 1)
        pet = self._pet_surface()
        if self.girl_id.lower() in ("deepseek", "dsh"):
            target_w, target_h = 308, 308
        else:
            target_w = 236
            target_h = int(pet.get_height() * target_w / max(1, pet.get_width()))
        pkey = (self.girl_id.lower(), target_w, target_h)
        person = self._pet_scaled_cache.get(pkey)
        if person is None:
            person = pygame.transform.smoothscale(pet, (target_w, target_h))
            self._pet_scaled_cache[pkey] = person
        glow(screen, cx, foot_y - 122, 165, primary, 0.16)
        screen.blit(person, (cx - target_w // 2, foot_y - target_h + 14))

    def _draw_stats(self, screen, theme):
        x, y, w, h = self._char_rect
        primary, second = theme["primary"], theme["secondary"]
        # 完整角色战斗面板（全部基础词条统一展示：实际等级 Lv.X/15 + 实际生效数值）
        r = self.run
        stats = r.combat_panel() if hasattr(r, "combat_panel") else {
            "atk": 18.0, "base_atk": 18.0, "atk_bonus": 0.0, "atk_scale": 1.0,
            "crit_rate": 0.14, "crit_rate_overflow": 0.0, "crit_dmg": 1.65,
            "protocol_amp": 1.0, "total_power_mult": 1.0,
            "speed": float(r.speed), "work_cap": 8, "work_regen": float(r.work_regen),
            "card_uses": 2, "hand_limit": 3, "up_cards": 0,
            "levels": {}, "max_level": 15,
        }
        lvs = stats.get("levels") or {}
        max_lv = int(stats.get("max_level", 15) or 15)
        sy = y + 514
        pygame.draw.line(screen, (40, 68, 88), (x + 28, sy), (x + w - 28, sy), 1)
        sy += 20
        blit_text(screen, "COMBAT PANEL  //  面板等级与数值", (x + 28, sy), 12, primary,
                  bold=True, mono=True, anchor="midleft")
        blit_text(screen, "综合战力 ×%.2f" % stats["total_power_mult"], (x + w - 28, sy), 13,
                  (255, 218, 120), bold=True, mono=True, anchor="midright")
        sy += 30
        # 1) 生命上限等级 + 可视化进度条
        hp_lv = int(lvs.get("max_hp", 1))
        hp_ratio = max(0.0, min(1.0, float(r.hp) / max(1.0, float(r.max_hp))))
        hp_col = theme["green"] if hp_ratio > 0.45 else ((255, 205, 112) if hp_ratio > 0.25 else (255, 112, 112))
        blit_text(screen, "生命上限  Lv.%d/%d" % (hp_lv, max_lv), (x + 28, sy), 14, (162, 188, 208), anchor="midleft")
        blit_text(screen, "%.0f / %d" % (r.hp, int(r.max_hp)), (x + w - 28, sy), 22,
                  hp_col, bold=True, mono=True, anchor="midright")
        hbar = pygame.Rect(x + 28, sy + 18, w - 56, 10)
        pygame.draw.rect(screen, (16, 32, 46), hbar, border_radius=5)
        if hp_ratio > 0:
            pygame.draw.rect(screen, hp_col, (hbar.x, hbar.y, max(8, int(hbar.w * hp_ratio)), hbar.h),
                             border_radius=5)

        # 2) 2×4 八维角色战斗面板（每格同时显示实际等级 Lv.X/15 与实际生效数值）
        cr_pct = int(round(stats["crit_rate"] * 100))
        cd_pct = int(round(stats["crit_dmg"] * 100))
        cr_sub = ("溢出+%d%%转暴伤" % int(round(stats["crit_rate_overflow"] * 100))
                  if stats["crit_rate_overflow"] > 0.005 else "每级 +5%")
        cells = [
            ("算力攻击", "Lv.%d/%d" % (int(lvs.get("atk", 1)), max_lv),
             "%.0f" % stats["atk"], "基础%.0f +%.0f" % (stats["base_atk"], stats["atk_bonus"]), (255, 214, 112)),
            ("暴击率", "Lv.%d/%d" % (int(lvs.get("crit_rate", 1)), max_lv),
             "%d%%" % cr_pct, cr_sub, (255, 146, 108)),
            ("暴击伤害", "Lv.%d/%d" % (int(lvs.get("crit_dmg", 1)), max_lv),
             "%d%%" % cd_pct, "每级 +15%", (255, 206, 88)),
            ("洗回次数", "Lv.%d/%d" % (int(lvs.get("card_uses", 1)), max_lv),
             "%d次/场" % int(stats.get("card_uses", 2)), "每级每牌+1轮", (126, 232, 255)),
            ("内存回复", "Lv.%d/%d" % (int(lvs.get("work_regen", 1)), max_lv),
             "%.1fs/点" % float(stats["work_regen"]), "每级提速+12%", primary),
            ("算力上限", "Lv.%d/%d" % (int(lvs.get("work_cap", 1)), max_lv),
             "%d 格" % int(stats["work_cap"]), "每级 +2 WORK", (102, 224, 212)),
            ("移动速度", "Lv.%d/%d" % (int(lvs.get("speed", 1)), max_lv),
             "%.0f" % float(stats["speed"]), "每级 +12", (196, 173, 255)),
            ("协议增幅", "手牌 %d 槽" % int(stats["hand_limit"]),
             "×%.2f" % float(stats["protocol_amp"]), "++强化牌 %d 张" % int(stats["up_cards"]), (132, 236, 172)),
        ]
        gx0 = x + 28
        gy0 = sy + 42
        col_gap = 14
        row_gap = 12
        cw = (w - 56 - col_gap) // 2
        ch = 96
        for idx_s, (title, lv_txt, val, sub, col) in enumerate(cells):
            rr = idx_s // 2
            cc = idx_s % 2
            bx = gx0 + cc * (cw + col_gap)
            by = gy0 + rr * (ch + row_gap)
            box = pygame.Rect(bx, by, cw, ch)
            bsurf = pygame.Surface((cw, ch), pygame.SRCALPHA)
            pygame.draw.rect(bsurf, (11, 22, 34, 178), bsurf.get_rect(), border_radius=13)
            pygame.draw.rect(bsurf, dim(col, 0.45) + (115,), bsurf.get_rect(), 1, border_radius=13)
            pygame.draw.rect(bsurf, col + (225,), (0, 12, 4, ch - 24), border_radius=2)
            screen.blit(bsurf, box.topleft)
            blit_text(screen, title, (bx + 14, by + 19), 13, (172, 198, 216), anchor="midleft")
            blit_text(screen, lv_txt, (bx + cw - 12, by + 19), 12, mix(col, WHITE, 0.35),
                      bold=True, mono=True, anchor="midright")
            blit_text(screen, val, (bx + 14, by + 51), 24, col, bold=True, mono=True, anchor="midleft")
            blit_text(screen, sub, (bx + 14, by + 79), 11, (124, 152, 174), anchor="midleft")

        # 底部提示：展示探索/命运加成或操作说明
        note_y = gy0 + 4 * (ch + row_gap) + 4
        anom_b = int(round(float(stats.get("anomaly_crit_bonus", 0.0) or 0.0) * 100))
        rare_b = int(stats.get("event_rarity_bonus", 0) or 0)
        if anom_b > 0 or rare_b > 0:
            extra_parts = []
            if rare_b > 0:
                extra_parts.append("稀有事件档位 +%d" % rare_b)
            if anom_b > 0:
                extra_parts.append("紫事件逆转 +%d%%" % anom_b)
            footer_txt = "探索加成：" + "  ·  ".join(extra_parts)
            footer_col = (242, 186, 255)
        else:
            footer_txt = "基础属性统一 Lv.15 上限 · 每级固定成长 · 悬停卡牌看倍率"
            footer_col = (132, 162, 184)
        blit_text(screen, footer_txt, (x + w // 2, min(y + h - 18, note_y)), 12, footer_col, anchor="center")

        # 左下角返回入口（与地图左下角「整备」按钮同位，呈栈式弹出/弹掉关系）+ 右上角快捷 × 关闭钮
        m = self._cur_mouse()
        back = pygame.Rect(52, 1286, 316, 76)
        bhov = back.collidepoint(m)
        bs = pygame.Surface((back.w, back.h), pygame.SRCALPHA)
        bg_c = mix((9, 20, 32), primary, 0.24 if bhov else 0.10)
        pygame.draw.rect(bs, bg_c + (210 if bhov else 168,), bs.get_rect(), border_radius=18)
        pygame.draw.rect(bs, primary + (220 if bhov else 135,), bs.get_rect(), 2 if bhov else 1, border_radius=18)
        screen.blit(bs, back.topleft)
        cta = self.start_label or "返回地图"
        blit_text(screen, "←  %s" % cta, (back.centerx, back.centery - 9), 22,
                  (245, 252, 255), bold=True, anchor="center")
        blit_text(screen, "ESC 弹回原界面 · 自动保存", (back.centerx, back.centery + 18), 13,
                  dim(primary, 0.90), mono=True, anchor="center")

        self.buttons = {
            "start": back, "back": back,
            "repair": self._repair_rect, "merge": self._merge_rect,
        }

    def _draw_edge_sell_glow(self, screen):
        """崩坏：星穹铁道货币战争风格 —— 拖拽卡牌、插件或随身道具靠近屏幕边缘时浮现柔和红光渐变回收带（底光层）。"""
        if self.held is None and self.held_item is None and self.held_plugin is None:
            return
        m = self._cur_mouse()
        strength = self._edge_sell_strength(m)
        in_zone = self._in_edge_sell_zone(m)
        can_sell = True if (self.held_item is not None or self.held_plugin is not None) else (len(self.run.deck.cards) > 1)
        base_col = (242, 74, 88) if can_sell else (128, 128, 138)

        pulse = 0.5 + 0.5 * math.sin(self._t * 6.0)
        alpha_max = int(58 + 152 * max(strength, 0.22 if not in_zone else 1.0) + (24 * pulse if in_zone else 0))
        alpha_max = max(0, min(232, alpha_max))

        bh = 152
        bot_s = pygame.Surface((W, bh), pygame.SRCALPHA)
        for yy in range(bh):
            k = (yy / float(bh - 1)) ** 1.60
            a = int(alpha_max * k)
            pygame.draw.line(bot_s, base_col + (a,), (0, yy), (W, yy))
        screen.blit(bot_s, (0, H - bh))

        if strength > 0.15 and m[0] > W - 360:
            rw = 148
            rs = pygame.Surface((rw, H), pygame.SRCALPHA)
            for xx in range(rw):
                k = (xx / float(rw - 1)) ** 1.70
                a = int(alpha_max * 0.92 * k)
                pygame.draw.line(rs, base_col + (a,), (xx, 0), (xx, H))
            screen.blit(rs, (W - rw, 0))

    def _draw_edge_sell_label(self, screen):
        """边缘红光回收文字提示（绘制在拖拽虚影之上，并避开鼠标正下方，绝不被卡牌/插件/道具盖住）。"""
        if self.held is None and self.held_item is None and self.held_plugin is None:
            return
        m = self._cur_mouse()
        in_zone = self._in_edge_sell_zone(m)
        ly = (H - 138) if (in_zone and abs(m[0] - W // 2) < 340 and m[1] > H - 180) else (H - 52)
        if self.held_plugin is not None:
            hp = self.held_plugin
            txt = ("松手立刻回收插件「%s」  →  +◆%d 碎片" % (hp["name"], hp["sell"])
                   if in_zone
                   else "拖至屏幕边缘松手回收「%s」（+◆%d 碎片）或拖入仓库/插件栏" % (hp["name"], hp["sell"]))
            tcol = (255, 244, 224) if in_zone else (255, 204, 208)
            blit_text(screen, txt, (W // 2, ly), 24 if in_zone else 18,
                      tcol, bold=True, anchor="center", shadow=2)
            return
        if self.held_item is not None:
            it = self.held_item
            txt = ("松手立刻回收「%s」  →  +◆%d 碎片" % (it["full"], it["sell"])
                   if in_zone
                   else "拖到屏幕边缘松手回收「%s」（+◆%d 碎片）" % (it["full"], it["sell"]))
            tcol = (255, 244, 224) if in_zone else (255, 204, 208)
            blit_text(screen, txt, (W // 2, ly), 24 if in_zone else 18,
                      tcol, bold=True, anchor="center", shadow=2)
            return
        can_sell = len(self.run.deck.cards) > 1
        if can_sell:
            price = self.run.card_sell_price(self.held)
            txt = ("松手立刻回收「%s」  →  +◆%d 碎片" % (self.held.name, price)
                   if in_zone
                   else "拖到屏幕边缘松手回收「%s」（+◆%d 碎片）" % (self.held.name, price))
            tcol = (255, 244, 224) if in_zone else (255, 204, 208)
            blit_text(screen, txt, (W // 2, ly), 24 if in_zone else 18,
                      tcol, bold=True, anchor="center", shadow=2)
        else:
            blit_text(screen, "至少保留 1 张卡牌，无法继续回收",
                      (W // 2, ly), 19, (226, 206, 206), bold=True, anchor="center", shadow=2)

    def draw(self, screen, t=0.0, mouse=None):
        self._t = float(t or 0.0)
        if mouse is not None:
            self.mouse = mouse
        self._last_tooltip = None
        self._last_tooltip_rect = None
        self.last_merge_ok = False
        layer, theme = _theme(self.run, self.map_state)
        screen.blit(R.background(layer), (0, 0))
        R.draw_hud(screen, self.run, self.map_state, layer)

        # 顶部正中：透明无框页面标题（与地图画面完全统一）
        ty_c = 66
        title_txt = "整备  ·  LOADOUT"
        tw_t = int(text_w(title_txt, 22, bold=True))
        glow(screen, W // 2 - tw_t // 2 - 18, ty_c, 22, theme["primary"], 0.45)
        pygame.draw.circle(screen, theme["primary"], (W // 2 - tw_t // 2 - 18, ty_c), 5)
        blit_text(screen, title_txt, (W // 2 + 6, ty_c), 22, (238, 249, 255),
                  bold=True, anchor="center", shadow=1)
        line_w = tw_t + 84
        line_s = pygame.Surface((line_w, 2), pygame.SRCALPHA)
        for lx in range(line_w):
            frac = 1.0 - abs((lx / float(max(1, line_w - 1))) * 2.0 - 1.0)
            a = int(115 * (frac ** 1.4))
            line_s.set_at((lx, 0), theme["primary"] + (a,))
        screen.blit(line_s, (W // 2 - line_w // 2, ty_c + 20))

        self._draw_memory(screen, theme)
        self._draw_plugins(screen, theme)
        self._draw_warehouse(screen, theme)
        self._draw_item_bay(screen, theme)
        self._draw_character(screen, theme, layer)

        # 底部操作轻语（透明无框；拖拽时让位于边缘红光回收带）
        if self.held is None and self.held_item is None and self.held_plugin is None:
            hint = self._msg or "拖卡编入内存网格 · 插件可拖至仓库暂存 · 拖卡/插件/道具至屏幕边缘红光区回收"
            blit_text(screen, hint, (W // 2, H - 30), 16,
                      (255, 224, 136) if ("成功" in hint or "回收" in hint) else (164, 192, 214),
                      anchor="center", shadow=1)
        else:
            self._draw_edge_sell_glow(screen)

        # 悬停在插件 / 暂存插件 / 网格卡 / 仓库卡 / 随身道具上：显示悬浮说明
        tip = None
        tip_data = None
        m = self.mouse
        if m is not None and self.held is None and self.held_item is None and self.held_plugin is None:
            for tr, item in reversed(self._plugin_slots):
                if tr.collidepoint(m):
                    tip_data = plugin_tooltip_data(item)
                    if tip_data:
                        tip = m
                    break
            if tip_data is None:
                for tr, item in reversed(self._vault_plugin_slots):
                    if tr.collidepoint(m):
                        tip_data = plugin_tooltip_data(item)
                        if tip_data:
                            tip = m
                        break
            if tip_data is None:
                for ir, kind, count, cap in self._item_slots:
                    if ir.collidepoint(m):
                        tip_data = resource_tooltip_data(kind, count, cap)
                        if tip_data:
                            tip = m
                        break
            if tip_data is None:
                for cr, card in self._grid_card_rects + self._bus_slots:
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

        if self.held is not None:
            mx, my = self._cur_mouse()
            g = self.run.deck.grid
            cw, ch = self.held.shape
            step = self._grid_cell + self._grid_gap
            gx, gy = self._grid_origin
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
                          radius=12, width=3, alpha=176)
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
                                      radius=11, width=3, alpha=88 if ok else 96)
            d = CARD_DEFS.get(self.held.key, {})
            col = tuple(d.get("color", (160, 200, 220))[:3])
            is_up = bool(getattr(self.held, "up", False))
            h_name = (d.get("cn") or self.held.key) + ("++" if is_up else "")
            pw = max(78, cw * self._grid_cell + (cw - 1) * self._grid_gap)
            ph = max(64, ch * self._grid_cell + (ch - 1) * self._grid_gap)
            in_sell = self._in_edge_sell_zone((mx, my))
            edge_col = (255, 112, 120) if in_sell else col
            pr = pygame.Rect(int(mx - pw / 2.0), int(my - ph / 2.0), int(pw), int(ph))
            panel(screen, pr, fill=mix((10, 20, 35), edge_col, .34), line=edge_col,
                  radius=12, width=3, alpha=232)
            blit_text(screen, h_name, (pr.centerx, pr.centery - 9), 18,
                      (255, 214, 112) if is_up else (245, 250, 255),
                      bold=True, anchor="center")
            blit_text(screen, "松手回收" if in_sell else ("%d×%d · R旋转" % (cw, ch)),
                      (pr.centerx, pr.centery + 15), 11,
                      (255, 196, 196) if in_sell else dim(col, 0.95), mono=True, anchor="center")
            self._draw_edge_sell_label(screen)
        elif self.held_item is not None:
            mx, my = self._cur_mouse()
            it = self.held_item
            in_sell = self._in_edge_sell_zone((mx, my))
            edge_col = (255, 112, 120) if in_sell else it["color"]
            pr = pygame.Rect(int(mx - 88), int(my - 54), 176, 108)
            panel(screen, pr, fill=mix((10, 20, 35), edge_col, .34), line=edge_col,
                  radius=14, width=3, alpha=236)
            blit_text(screen, it["full"], (pr.centerx, pr.centery - 12), 18,
                      (248, 252, 255), bold=True, anchor="center")
            blit_text(screen, "松手回收 +◆%d" % it["sell"] if in_sell else "拖至边缘回收 +◆%d" % it["sell"],
                      (pr.centerx, pr.centery + 18), 14,
                      (255, 204, 196) if in_sell else it["color"], bold=True, anchor="center")
            self._draw_edge_sell_label(screen)
        elif self.held_plugin is not None:
            mx, my = self._cur_mouse()
            hp = self.held_plugin
            in_sell = self._in_edge_sell_zone((mx, my))
            edge_col = (255, 112, 120) if in_sell else hp["color"]
            pr = pygame.Rect(int(mx - 96), int(my - 54), 192, 108)
            panel(screen, pr, fill=mix((10, 20, 35), edge_col, .34), line=edge_col,
                  radius=14, width=3, alpha=236)
            blit_text(screen, hp["name"], (pr.centerx, pr.centery - 12), 18,
                      (248, 252, 255), bold=True, anchor="center")
            blit_text(screen, "松手回收 +◆%d" % hp["sell"] if in_sell else "拖至仓库暂存 / 边缘回收",
                      (pr.centerx, pr.centery + 18), 13,
                      (255, 204, 196) if in_sell else hp["color"], bold=True, anchor="center")
            self._draw_edge_sell_label(screen)

        if tip is not None and tip_data is not None:
            self._last_tooltip = tip_data
            self._last_tooltip_rect = draw_tooltip(screen, tip, tip_data)


def draw_grid_tile(screen, rect, card, merge_hint=False, idle_merge=False):
    d = CARD_DEFS.get(card.key, {})
    col = tuple(d.get("color", (140, 190, 210))[:3])
    is_up = bool(getattr(card, "up", False))
    name = (d.get("cn") or card.key) + ("++" if is_up else "")
    en = (d.get("en") or card.key) + ("++" if is_up else "")
    work = max(0, int(card_effective_work(card))-int(getattr(card,"work_discount",0) or 0))
    gold = (255, 214, 112)
    fill = mix((8, 17, 27), gold if merge_hint else col, .26 if (is_up or merge_hint) else .18)
    line = gold if (is_up or merge_hint or idle_merge) else mix((30, 50, 60), col, .64)
    panel(screen, rect, fill=fill, line=line, radius=10,
          width=3 if (is_up or merge_hint) else 2, alpha=252)
    stamp = art.chip(card.key,rect.inflate(-6,-6).size)
    if stamp:
        screen.blit(stamp,(rect.x+3,rect.y+3))
    pygame.draw.line(screen, gold if (is_up or merge_hint) else col,
                     (rect.x + 3, rect.y + 3), (rect.right - 3, rect.y + 3), 3)
    cx = rect.centerx
    if rect.h < 65 or rect.w < 65:
        short = name.removesuffix("++")
        size = min(15,max(10,(rect.w-5)//max(1,len(short))))
        blit_text(screen,short,rect.center,size,gold if is_up else (242,249,252),bold=True,anchor="center",shadow=1)
        if is_up:
            blit_text(screen,"++",(rect.right-4,rect.bottom-3),12,gold,bold=True,anchor="bottomright",shadow=1)
        return
    if rect.w >= rect.h * 1.4:
        blit_text(screen, en, (rect.x + 12, rect.y + 18), 10, dim(gold if is_up else col, .92),
                  mono=True, anchor="midleft")
        blit_text(screen, name, (rect.x + 12, rect.y + 40), 20 if is_up else 22,
                  gold if is_up else (240, 249, 252), bold=True, anchor="midleft")
        badge = "松手合++" if merge_hint else ("可合++" if idle_merge else ("W%d" % work))
        blit_text(screen, badge, (rect.right - 12, rect.bottom - 14), 10,
                  gold if (merge_hint or idle_merge) else col, bold=True, mono=True, anchor="midright")
        return
    if len(name) >= 4:
        nm_size = 15 if rect.w >= 68 else 12
    elif len(name) == 3:
        nm_size = 17 if rect.w >= 68 else 14
    else:
        nm_size = 20 if rect.w >= 68 else 16
    en_size = 9 if rect.h < 100 else 10
    if text_w(en, en_size, mono=True) > rect.w - 6:
        en = en.split()[0].removesuffix("++")
    while en and text_w(en, en_size, mono=True) > rect.w - 6:
        en = en[:-1]
    if is_up and text_w(name, nm_size, bold=True) > rect.w - 6:
        name = name.removesuffix("++")
        en = "++"
    while nm_size > 10 and text_w(name, nm_size, bold=True) > rect.w - 6:
        nm_size -= 1
    blit_text(screen, en, (cx, rect.y + max(16, rect.h * .17)), en_size,
              dim(gold if is_up else col, .88), mono=True, anchor="center")
    blit_text(screen, name, (cx, (rect.y + rect.bottom) / 2 - 1), nm_size,
              gold if is_up else (242, 249, 252), bold=True, anchor="center")
    if rect.h >= 106:
        badge = "合++" if merge_hint else ("可合++" if idle_merge else ("W%d" % work))
        blit_text(screen, badge, (cx, rect.bottom - 16), 10,
                  gold if (merge_hint or idle_merge) else col, bold=True, mono=True, anchor="center")


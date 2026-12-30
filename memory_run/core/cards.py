# -*- coding: utf-8 -*-
"""卡牌、网格装箱、BENCH、手牌与画质公式。

一张卡是一个实体：形状、占用格数、一次使用。网格里所有卡就是你的内存。
"""
import math
import random

from memory_run.const import (
    CYAN, MAGENTA, PURPLE, AMBER, GREEN, RED, GOLD, TEAL, BLUE, WHITE, DIM,
    clamp,
)

# ---------------------------------------------------------------- 卡牌定义
from memory_run.content.card_defs import (
    CARD_DEFS, SHAPE_NAMES, RARITY_CN, card_effective_uses,
)



class Card:
    """网格里的一张实体卡。"""

    _uid = [0]

    def __init__(self, key, up=False, special_def=None):
        Card._uid[0] += 1
        self.uid = Card._uid[0]
        self.key = key
        self.up = up
        self.special_def = special_def
        self.anchor = None          # (row, col)
        self.rot = 0                # 0/1，1 = 旋转 90°
        self.work_discount = 0      # 永久减费层数（奖励「单卡减费 / 双卡减费」）

    @property
    def d(self):
        return self.special_def if self.special_def is not None \
            else CARD_DEFS[self.key]

    @property
    def is_token(self):
        return self.special_def is not None

    @property
    def name(self):
        return self.d["cn"] + ("++" if self.up else "")

    @property
    def shape(self):
        w, h = self.d["shape"]
        return (h, w) if self.rot else (w, h)

    @property
    def color(self):
        return self.d["color"]

    def cells(self, row=None, col=None):
        r = self.anchor[0] if row is None else row
        c = self.anchor[1] if col is None else col
        w, h = self.shape
        return [(r + y, c + x) for y in range(h) for x in range(w)]

    def __repr__(self):
        return f"<Card {self.key}{'++' if self.up else ''}#{self.uid}>"


class Grid:
    """5×4 起步的内存网格（20 格，可扩容至 7×7），坏死格永久占位。"""

    def __init__(self, w=5, h=4):
        self.w = w
        self.h = h
        self.dead = set()          # (row, col)
        self.owner = {}            # (row, col) -> Card

    def resize(self, w, h):
        self.w, self.h = w, h
        self.dead = {(r, c) for (r, c) in self.dead if r < h and c < w}

    def can_place(self, card, r, c, rot):
        card.rot = rot
        w, h = card.shape
        if r < 0 or c < 0 or r + h > self.h or c + w > self.w:
            return False
        for rr in range(r, r + h):
            for cc in range(c, c + w):
                if (rr, cc) in self.dead:
                    return False
                if (rr, cc) in self.owner:
                    return False
        return True

    def place(self, card, r, c, rot=0):
        if not self.can_place(card, r, c, rot):
            return False
        for cell in card.cells(r, c):
            self.owner[cell] = card
        card.anchor = (r, c)
        card.rot = rot
        return True

    def remove(self, card):
        if not card.anchor:
            return
        for cell in list(card.cells()):
            if self.owner.get(cell) is card:
                del self.owner[cell]
        card.anchor = None

    def at(self, r, c):
        return self.owner.get((r, c))

    def auto_place(self, card):
        for rot in (0, 1):
            for r in range(self.h):
                for c in range(self.w):
                    if self.can_place(card, r, c, rot):
                        return self.place(card, r, c, rot)
        return False

    def free_cells(self):
        return [(r, c) for r in range(self.h) for c in range(self.w)
                if (r, c) not in self.owner and (r, c) not in self.dead]

    def free_count(self):
        # 严格按网格边界内的「占格 ∪ 坏死格」并集计算，绝不重复扣减，也绝不返回负数。
        used = {
            rc for rc in (set(self.owner.keys()) | set(self.dead))
            if 0 <= rc[0] < self.h and 0 <= rc[1] < self.w
        }
        return max(0, self.w * self.h - len(used))

    def card_corroded(self, card):
        return any(cell in self.dead for cell in card.cells())

    def all_cards(self):
        seen = []
        for card in self.owner.values():
            if card not in seen:
                seen.append(card)
        return seen

    def card_at_pixel(self, mx, my, rect):
        """把屏幕像素转成网格坐标（给整备界面用）。"""
        if not rect.collidepoint(mx, my):
            return None
        c = int((mx - rect.x) / (rect.w / self.w))
        r = int((my - rect.y) / (rect.h / self.h))
        if 0 <= r < self.h and 0 <= c < self.w:
            return (r, c)
        return None


def card_max_uses(card):
    """单场战斗可使用次数；统一 ++ 升级牌走 CARD_UPGRADES 覆盖。"""
    return card_effective_uses(card)


def memory_grid_size(base_w, base_h, target_area):
    """在基础网格内取可放 2×3 卡牌的最大子矩形；同面积优先宽不小于高。"""
    target = max(1, min(int(base_w) * int(base_h), int(target_area)))
    best = None
    for w in range(1, int(base_w) + 1):
        for h in range(1, int(base_h) + 1):
            area = w * h
            if area > target or area < 6:
                continue
            if not ((w >= 3 and h >= 2) or (w >= 2 and h >= 3)):
                continue
            key = (area, 1 if w >= h else 0, w)
            if best is None or key > best[0]:
                best = (key, (w, h))
    return best[1] if best is not None else (int(base_w), int(base_h))


class Deck:
    """网格 + 仓库（放不进网格的卡，默认上限 4 张）。"""

    VAULT_LIMIT = 4

    def __init__(self):
        self.grid = Grid(5, 4)
        self.cards = []
        self.vault = []
        self.rd_cap = 100

    def vault_limit(self):
        return int(self.VAULT_LIMIT)

    def vault_free_slots(self):
        return max(0, self.vault_limit() - len(self.vault))

    def vault_full(self):
        return len(self.vault) >= self.vault_limit()

    def can_fit_on_grid(self, key):
        if key not in CARD_DEFS:
            return False
        probe = Card(key)
        for rot in (0, 1):
            for r in range(self.grid.h):
                for c in range(self.grid.w):
                    if self.grid.can_place(probe, r, c, rot):
                        return True
        return False

    def can_accept_card(self, key):
        """网格能放下或仓库未满 4 张即可接纳新牌。"""
        return self.can_fit_on_grid(key) or (not self.vault_full())

    # ------------------------------------------------------------ 起始
    def start(self, keys=()):
        """按玩家选择的卡牌建初始牌组；允许重复，也允许空牌组。"""
        for key in keys:
            self.add(key)

    def add(self, key, up=False, auto=True):
        if key not in CARD_DEFS:
            raise KeyError(key)
        card = Card(key, up)
        self.cards.append(card)
        if auto:
            if not self.grid.auto_place(card):
                self.vault.append(card)
        else:
            self.vault.append(card)
        return card

    def remove_card(self, card):
        self.grid.remove(card)
        if card in self.cards:
            self.cards.remove(card)
        if card in self.vault:
            self.vault.remove(card)

    # ------------------------------------------------------------ 查询
    def cards_of(self, key):
        return [c for c in self.cards if c.key == key]

    def placed_of(self, key):
        return [c for c in self.cards if c.key == key and c.anchor]

    def damaged_cards(self):
        return [c for c in self.cards if c.anchor and self.grid.card_corroded(c)]

    def type_counts(self):
        d = {}
        for c in self.cards:
            d[c.key] = d.get(c.key, 0) + 1
        return d

    def quality(self, work_used=0.0, extra_free=0, work_cap=None):
        """画质计算公式（0..rd_cap）：
        - 普通占格（卡片）最多带来温和负载（最高 -26%），正常塞满卡组不会莫名低画质暴毙；
        - 坏死格腐蚀带来显著画质压力（最高 -48%），鼓励使用修格净化/战中修格器；
        - 工作内存占用按实际可用上限（保底 >= 8）而非剩余空格数折算（满耗最高 -32%），
          杜绝「网格剩 1-2 空位时出两张牌画质瞬间归零扣死」的机制冲突。
        """
        extra = max(0, int(extra_free or 0))
        w_used = max(0.0, float(work_used or 0.0))
        w, h = self.grid.w, self.grid.h
        total = max(1, w * h + extra)
        occ_cells = {
            rc for rc in self.grid.owner
            if 0 <= rc[0] < h and 0 <= rc[1] < w
        }
        dead_cells = {
            rc for rc in self.grid.dead
            if 0 <= rc[0] < h and 0 <= rc[1] < w
        }
        # 已被坏死格腐蚀的卡格按坏死格计压，不双重扣减
        pure_occ = len(occ_cells - dead_cells)
        dead_cnt = len(dead_cells)
        free_slots = max(0, total - pure_occ - dead_cnt)
        eff_cap = max(
            8.0,
            float(work_cap) if work_cap is not None else float(max(8, free_slots)),
        )
        occ_pen = 26.0 * (pure_occ / float(total))
        dead_pen = 48.0 * (dead_cnt / float(total))
        work_pen = 32.0 * min(1.5, w_used / eff_cap)
        base = 100.0 - occ_pen - dead_pen - work_pen
        return max(0.0, min(float(self.rd_cap), base))

    def quality_band(self, q=None):
        q = self.quality() if q is None else q
        if q >= 75:
            return 0
        if q >= 50:
            return 1
        if q >= 25:
            return 2
        return 3

    def quality_bonus(self, q=None):
        q = self.quality() if q is None else q
        return (0.0, 0.08, 0.18, 0.30)[self.quality_band(q)]

    def merge_pair(self, keep, consume):
        """将两张同名未升级卡牌二合一为 ++ 卡牌（支持网格/仓库/拖拽跨区合并）。"""
        if keep is None or consume is None or keep is consume:
            return False
        if keep.key != consume.key or keep.up or consume.up:
            return False
        if keep not in self.cards or consume not in self.cards:
            return False
        if getattr(keep, "special_def", None) is not None or getattr(consume, "special_def", None) is not None:
            return False
        keep.work_discount = max(
            int(getattr(keep, "work_discount", 0) or 0),
            int(getattr(consume, "work_discount", 0) or 0),
        )
        self.grid.remove(consume)
        if consume in self.vault:
            self.vault.remove(consume)
        self.cards.remove(consume)
        keep.up = True
        return True

    def upgrade_cards(self, a, b):
        """拖动同名基础卡互相覆盖 = 免费升级，不消耗碎片。"""
        if a is None or b is None or a is b:
            return False
        if a.key != b.key or a.up or b.up:
            return False
        if not (a.anchor and b.anchor):
            return False
        return self.merge_pair(a, b)

    # ------------------------------------------------------------ 战斗牌堆
    def room_pile(self, rng):
        """整个卡组：网格里所有可用的卡。"""
        pile = []
        for card in self.cards:
            if card.anchor and not self.grid.card_corroded(card):
                pile.append(card)
        rng.shuffle(pile)
        return pile


class Hand:
    """手牌槽；基础上限 3，战斗层插件可调整本场上限。"""

    LIMIT = 3

    def __init__(self, limit=None):
        self.limit = max(1, int(limit if limit is not None else self.LIMIT))
        self.slots = [None] * self.limit
        self.msg = ""

    def total(self):
        return sum(1 for x in self.slots if x)

    def add(self, card):
        for i, c in enumerate(self.slots):
            if c is None:
                self.slots[i] = card
                self.msg = f"抽到 {card.name} → 槽 {i + 1}"
                return i
        self.msg = f"手牌已满：{card.name} 留在牌堆"
        return None

    def take_slot(self, i):
        card = self.slots[i]
        if card is None:
            return None
        self.slots[i] = None
        return card

    def free_slots(self):
        return sum(1 for c in self.slots if c is None)

    def discard_all(self):
        out = [c for c in self.slots if c]
        self.slots = [None] * len(self.slots)
        return out

    def find_card(self, card):
        for i, c in enumerate(self.slots):
            if c is card:
                return ("slot", i)
        return None

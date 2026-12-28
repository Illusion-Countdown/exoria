# -*- coding: utf-8 -*-
"""Claude「未完待续」战斗结算（A #242 / B #243）。

本文件把 D 试玩包里 A 提供的 Claude 顺序/副本逻辑接入现有 Battle，
让 B 侧的画面、连招提示与副本 UI 能直接读取真实的战斗状态：

- ``word`` / ``pos``：当前 3～4 步顺序及下一步索引；
- ``recorded``：金色位置记下的基础牌；
- ``echo`` / ``reading``：待施放副本及副本是否处于选中状态；
- ``completed`` / ``played``：完成组数与副本施放次数；
- ``anim_start`` / ``anim_kind`` / ``anim_flip``：给 B 侧动作表现用的意图。

不改变其他角色。右键 WRITE 命中按一次普攻推进连招；旧裂纹机制已被
「未完待续」替换。最终右键定值：23 伤害 / 1.0 秒，射程 ws(420)。
"""
from itertools import product
from random import Random

import pygame

from memory_run import events
from memory_run.battle.constants import ws
from memory_run.core.cards import Card
from memory_run.battle.battle import Battle


class ClaudeBattle(Battle):
    """Claude 子类：连招、副本与其表现时机。"""

    # 单次更重、射程更远；23 基础伤害保留弱标记 24 HP 一击阈值，0.75s 间隔对齐全游戏 DPS 曲线。
    WRITE_INTERVAL = 0.75
    WRITE_POWER = 23.0
    WRITE_RANGE = ws(420)

    def __init__(self, run, fx, bus):
        # shuffle_room() 在 super().__init__() 内就会调用 aim_selected()，
        # 所以这两个表现状态要先于父类初始化存在。
        self.reading = False
        self.echo = None
        super().__init__(run, fx, bus)
        self.write_range = self.WRITE_RANGE
        # 旧裂纹/易伤不再属于 Claude；清掉旧房间可能残留的状态。
        for node in self.graph.nodes:
            node.data.pop("fracture", None)
            node.data.pop("vuln_t", None)
        self.ink = Random(run.seed + 5938)
        self.interval = self.WRITE_INTERVAL
        self.power = self.WRITE_POWER
        self.word = ""
        self.pos = 0
        self.recorded = None
        self.completed = 0
        self.played = 0
        self.hits = 0
        self.copy_start = -99.0
        self.anim_start = -99.0
        self.anim_kind = "idle"
        self.anim_flip = False
        self.anim_cancel = -99.0
        self.claude_gait = 0.0
        self.claude_last_pos = None
        self.claude_idle_flip = False
        self.claude_fx_cancel = -99.0
        self.roll()

    # ------------------------------------------------------------ 顺序生成

    def usable(self, card):
        if not card or card.d["category"] != "basic":
            return False
        if card.key == "ECC":
            has_pollution = (
                float(getattr(self, "quality_penalty", 0.0) or 0.0) > 0.01
                or float(getattr(self, "twin_praise_penalty", 0.0) or 0.0) > 0.01
                or float(getattr(self, "bitcrush_q_pen", 0.0) or 0.0) > 0.01
            )
            return bool(self.deck.grid.dead) or has_pollution
        if card.anchor and self.deck.grid.card_corroded(card):
            return False
        if card.d["target"] in ("edge", "area") and card.key in (
                "CUT", "SLICE", "SWEEP"):
            return any(
                e.alive and e.dst.alive and not e.dst.data.get("pinned")
                for e in self.graph.edges)
        return True

    def roll(self):
        cap = self.work_cap() if hasattr(self, "work_cap") else self.deck.grid.free_count()
        count = sum(
            self.usable(c)
            and self.card_work(c) + self.work_used <= cap
            for c in self.hand.slots)
        length = 3 if (self.completed == 0 or count <= 1
                       or self.ink.random() < 0.30) else 4
        choices = ["".join(row) for row in product("PC", repeat=length)]
        valid = [
            w for w in choices
            if 1 <= w.count("C") <= 2 and w.count("P") >= 2
            and "PPP" not in w and w != self.word
        ]
        self.word = self.ink.choice(valid)
        self.pos = 0
        self.recorded = None

    @property
    def active(self):
        if self.recorded is not None:
            return True
        if not self.word or self.pos >= len(self.word):
            return False
        # 普攻不依赖手牌；即使手牌为空，下一步是 P 仍可继续。
        if self.word[self.pos] == "P":
            return True
        if self.pos == self.word.rindex("C"):
            return any(self.usable(c) for c in self.hand.slots)
        # 普通出牌位接受任意牌（包括特殊牌）。
        return any(c is not None for c in self.hand.slots)

    def fracture_hit(self, n):
        """续写替换旧裂纹：Claude 的 WRITE 不再叠裂纹/易伤。"""
        return

    def tick_fracture(self, dt):
        return

    def advance(self, card=None):
        if card is None:
            self.hits += 1
        if card is None and not self.active:
            return
        if not self.word or self.pos >= len(self.word):
            return
        need = "C" if card else "P"
        if self.word[self.pos] != need:
            return
        if card and self.pos == self.word.rindex("C"):
            if card.d["category"] != "basic":
                return
            self.recorded = Card(card.key, card.up)
        self.pos += 1
        if self.pos != len(self.word):
            return
        self.copy_start = self.time
        self.echo = self.recorded
        self.completed += 1
        self.roll()
        self.reading = False
        self.aim_selected()
        if not any(self.hand.slots):
            self.choose_echo()

    # ------------------------------------------------------------ 输入

    def on_key(self, key, mods=0):
        if self.state == "playing" and key == pygame.K_q:
            self.choose_echo()
            return
        super().on_key(key, mods)

    def card_in(self, where, idx):
        if where == "echo":
            return self.echo
        return super().card_in(where, idx)

    def _aim_echo(self):
        if self.echo is None:
            return None
        self.reading = True
        self.aim = {"card": self.echo, "where": ("echo", 0),
                    "stage": 0, "src": None}
        return self.echo

    def choose_echo(self):
        if self.state != "playing" or not self.echo:
            return
        self.edge_drag = self.two_drag = None
        self.slash = []
        self.drag_active = False
        if self.reading and not any(self.hand.slots):
            return
        self.reading = not self.reading
        self.aim_selected()

    def aim_selected(self):
        if self.reading and self.echo is not None:
            return self._aim_echo()
        return super().aim_selected()

    def cycle_card(self, delta):
        if not self.echo:
            return super().cycle_card(delta)
        if self.state != "playing":
            return
        options = [i for i, c in enumerate(self.hand.slots) if c] + [3]
        cur = 3 if self.reading else self.selected
        pick = options[((options.index(cur) if cur in options else -1)
                        + delta) % len(options)]
        if pick == 3:
            if not self.reading:
                self.choose_echo()
        else:
            self.select_slot(pick)

    def select_slot(self, i):
        if self.state == "playing" and 0 <= i < len(self.hand.slots) \
                and self.hand.slots[i]:
            self.reading = False
        super().select_slot(i)

    def preview_card(self, where, idx):
        if where == "echo":
            if self.state != "playing" or not self.echo:
                return
            self.drag_active = True
            self._aim_echo()
            return
        self.reading = False
        super().preview_card(where, idx)

    def select_where(self, where, idx, immediate=True):
        if where == "echo":
            if self.state != "playing" or not self.echo:
                return
            self.drag_active = False
            self._aim_echo()
            if immediate and self.echo.d["target"] in ("self", "dead"):
                self.use_card(self.echo, ("echo", 0))
            return
        self.reading = False
        super().select_where(where, idx, immediate)

    def release_without_target(self, card, where):
        if where and where[0] == "echo":
            self.nope("没有有效目标，副本保留")
            return False
        ok = super().release_without_target(card, where)
        if self.echo and not any(self.hand.slots) and not self.reading:
            self.choose_echo()
        return ok

    # ------------------------------------------------------------ 结算

    def use_card(self, card, where, target=None):
        if self.player_is_stunned():
            self.nope("眩晕中：无法出牌")
            return False
        if not where or where[0] != "echo":
            ok = super().use_card(card, where, target)
            if ok:
                self.gesture("shoot")
                self.advance(card)
                if self.echo and not any(self.hand.slots) and not self.reading:
                    self.choose_echo()
            return ok
        if self.state != "playing" or self.echo is not card:
            return False
        old = self.work_used
        # 续写副本享 -1 工作内存减免（最低 0），让连招收益在整场战斗中真正流畅可用。
        echo_cost = max(0, self.card_work(card) - 1)
        if echo_cost > 0:
            free = self.work_cap() if hasattr(self, "work_cap") else (
                max(8, self.deck.grid.free_count()) + int(getattr(self.run, "max_work_bonus", 0) or 0))
            if self.work_used + echo_cost > free + 0.001:
                self.nope("工作内存不足：修坏死格、删卡或等它恢复")
                return False
            self.work_used += echo_cost
        self.plugin_begin_card_effect(card)
        try:
            applied = self.apply_card(card, target)
        finally:
            self.plugin_end_card_effect()
        if not applied:
            self.work_used = old
            self.nope("目标无效，副本保留")
            return False
        self.gesture("reprise")
        self.played += 1
        self.echo = None
        self.reading = False
        self.edge_drag = None
        self.normalize_selection()
        self.aim_selected()
        self.stats["cards"] += 1
        self.run.stats["cards"] += 1
        self.bus.emit(events.BATTLE_CARD_CAST, card=card,
                      work=echo_cost, player=self.player_node)
        self.plugin_hook("BATTLE_CARD_CAST", {
            "card_key": card.key, "target_uid": getattr(target, "uid", None),
        })
        return True

    # ------------------------------------------------------------ 表现意图

    def gesture(self, key):
        """让 B 侧知道当前动作；纯表现，不影响结算。"""
        self.anim_start = self.time
        self.anim_kind = key
        self.anim_flip = bool(self.mouse and self.mouse[0]
                              > self.player_node.x)

    def write_attack(self):
        # 只有射程+瞄准锥内找到目标时才播放 write 动作；超出距离直接
        # 无动作、无音效、无冷却（基类也会做同样的目标门禁）。
        if self.player_is_stunned():
            self.nope("眩晕中：无法攻击")
            return False
        if self.write_cd <= 0 and self.write_target() is not None:
            self.gesture("write")
        hit = super().write_attack()
        if hit:
            # 普攻按“命中”计一次；超距/空挥由基类直接返回 False。
            self.advance(None)
        return hit

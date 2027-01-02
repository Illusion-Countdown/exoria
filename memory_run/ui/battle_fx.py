# -*- coding: utf-8 -*-
"""战斗事件 → 屏幕表现。

Battle 只发事实，不 import UI；这里把事实翻译成原来的 FX 调用。
所有坐标/颜色都在事件 payload 里，监听器不改战斗状态。
"""
from memory_run import events
from memory_run.battle.constants import NODE_COLOR, ws
from memory_run.const import *
from memory_run.ui import refstorm_ui
from memory_run.ui import hardlink_ui
import math
import pygame


class BattleFx:
    def __init__(self, bus, fx, girl_id=None):
        self.fx = fx
        self.girl_id = girl_id
        # DeepSeek 就绪/追击位置：B 在 #182 接表现时可直接读取。
        self.deepseek_ready = False
        self.deepseek_last_strike = None
        self.deepseek_last_strike_info = None
        self._last_damage = None
        self._last_cut_count = 0
        self._full_gc_kills = 0
        handlers = (
            (events.BATTLE_DECK_ONLINE, self._deck_online),
            (events.BATTLE_DRAW, self._draw),
            (events.BATTLE_CARD_CAST, self._card_cast),
            (events.BATTLE_CARD_RELEASED, self._card_released),
            (events.BATTLE_CARD_DISCARD, self._card_discard),
            (events.BATTLE_NOTICE, self._notice),
            (events.BATTLE_CUT_RESULT, self._cut_result),
            (events.BATTLE_EDGE_CUT, self._edge_cut),
            (events.BATTLE_EDGE_BARRIER, self._edge_barrier),
            (events.BATTLE_LINK, self._link),
            (events.BATTLE_WEAK, self._weak),
            (events.BATTLE_WEAKEN_EDGE, self._weaken_edge),
            (events.BATTLE_SWEEP, self._sweep),
            (events.BATTLE_ALIAS, self._alias),
            (events.BATTLE_CAST, self._cast),
            (events.BATTLE_REFLECT, self._reflect),
            (events.BATTLE_STEAL, self._steal),
            (events.BATTLE_COMPRESS, self._compress),
            (events.BATTLE_ECC, self._ecc),
            (events.BATTLE_DOWNSAMPLE, self._downsample),
            (events.BATTLE_DELAY_SET, self._delay_set),
            (events.BATTLE_LOSSY, self._lossy),
            (events.BATTLE_EXPLODE, self._explode),
            (events.BATTLE_DAMAGE, self._damage),
            (events.BATTLE_NODE_KILLED, self._node_killed),
            (events.BATTLE_ALIAS_POOL_KILLED, self._alias_pool_killed),
            (events.BATTLE_SCORE, self._score),
            (events.BATTLE_LEAK, self._leak),
            (events.BATTLE_GC_SHOCKWAVE, self._gc_shockwave),
            (events.BATTLE_SHOCK_HIT, self._shock_hit),
            (events.BATTLE_GC_ERASED, self._gc_erased),
            (events.BATTLE_CASCADE, self._cascade),
            (events.BATTLE_ALIAS_EXPIRED, self._alias_expired),
            (events.BATTLE_WARD, self._ward),
            (events.BATTLE_REINFORCEMENT, self._reinforcement),
            (events.BATTLE_MINION_SPAWN, self._minion_spawn),
            (events.BATTLE_MELEE_TELEGRAPH, self._melee_telegraph),
            (events.BATTLE_MELEE_WINDUP, self._melee_windup),
            (events.BATTLE_MELEE_HIT, self._melee_hit),
            (events.BATTLE_ENEMY_SHOT, self._enemy_shot),
            (events.BATTLE_CYCLER_LINK, self._cycler_link),
            (events.BATTLE_BOSS_EXPOSED, self._boss_exposed),
            (events.BATTLE_BOSS_RING, self._boss_ring),
            (events.BATTLE_BOSS_PHASE, self._boss_phase),
            (events.BATTLE_AUDIT, self._audit),
            (events.BATTLE_BAD_ACCESS, self._bad_access),
            (events.BATTLE_PLAYER_HURT, self._player_hurt),
            (events.BATTLE_PLAYER_DIED, self._player_died),
            (events.BATTLE_REDUNDANCY, self._redundancy),
            (events.BATTLE_DASH, self._dash),
            (events.BATTLE_WRITE, self._write),
            (events.BATTLE_WRITE_HIT, self._write_hit),
            (events.BATTLE_DEAD_CODE, self._dead_code),
            (events.BATTLE_SLASH_TRAIL, self._slash_trail),
            (events.BATTLE_TARGET_PICK, self._target_pick),
            (events.BATTLE_ROOM_CLEAR, self._room_clear),
            (events.BATTLE_DEEPSEEK_READY, self._deepseek_ready),
            (events.BATTLE_DEEPSEEK_STRIKE, self._deepseek_strike),
            (events.BATTLE_FINAL_PHASE_ENTERED, self._final_event),
            (events.BATTLE_FINAL_MARKS_SPAWNED, self._final_event),
            (events.BATTLE_FINAL_CURSOR_SPAWNED, self._final_event),
            (events.BATTLE_FINAL_ECHO_SPAWNED, self._final_event),
            (events.BATTLE_FINAL_ECHO_CLEARED, self._final_event),
            (events.BATTLE_FINAL_P1_CLEARED, self._final_event),
            (events.BATTLE_FINAL_P1_STATE_ENTERED, self._final_event),
            (events.BATTLE_FINAL_PHASE_CHANGED, self._final_event),
            (events.BATTLE_FINAL_BOSS_DEFEATED, self._final_event),
            (events.BATTLE_FINAL_MARK_DESTROYED, self._final_event),
            (events.BATTLE_FINAL_BOSS_STUNNED, self._final_event),
            (events.BATTLE_FINAL_ADDRESS_LINK, self._final_event),
            (events.BATTLE_FINAL_SKILL, self._final_event),
            (events.BATTLE_FINAL_WEAKENED, self._final_event),
        )
        for name, handler in handlers:
            bus.subscribe(name, handler)

    def _enemy_fx(self):
        manager = getattr(self.fx, "enemy_fx", None)
        if manager is None or not getattr(manager, "available", False):
            return None
        return manager


    def _final_event(self, p):
        """梁文峰三阶段的即时反馈；地面预警由 final_boss_fx.draw_world 画。"""
        # EventBus 不把事件名放进 payload；用独有的 payload 结构分派。
        node = p.get("node") if isinstance(p, dict) else None
        if isinstance(p, dict) and p.get("skill"):
            skill = str(p.get("skill"))
            if node is not None:
                self.fx.add_text(node.x, node.y - node.r - 34,
                                 skill.replace("_", " ").upper(),
                                 CYAN if p.get("phase") == "sweep" else MAGENTA,
                                 13, 0.85)
                self.fx.add_ring(node.x, node.y, 12, node.r * 2.4,
                                 CYAN if p.get("phase") == "sweep" else MAGENTA,
                                 0.42, 3)
                if skill in ("jmp_dash", "address_rush"):
                    dx = node.data.get("final_target_x")
                    dy = node.data.get("final_target_y")
                    if dx is not None and dy is not None and \
                            (abs(dx - node.x) > 20 or abs(dy - node.y) > 20):
                        self.fx.add_spark((node.x, node.y), (dx, dy),
                                          GOLD, 0.32, 3)
            if skill in ("stack_quake", "jmp_dash", "row_scan",
                         "address_rush", "radial_barrage", "boundary_check"):
                self.fx.add_shake(7.0, 5.0)
                self.fx.add_flash(0.10, MAGENTA, 5.0)
            return None
        if isinstance(p, dict) and p.get("role") and node is not None:
            self.fx.add_text(node.x, node.y - 30, "MARK DESTROYED",
                             AMBER, 13, 0.7)
            self.fx.add_ring(node.x, node.y, 8, 58, AMBER, 0.35, 2)
            return None
        if isinstance(p, dict) and p.get("duration") and node is not None:
            self.fx.add_text(node.x, node.y - node.r - 34, "STUNNED",
                             AMBER, 14, 0.9)
            self.fx.add_ring(node.x, node.y, 12, node.r * 2.3,
                             AMBER, 0.45, 3)
            self.fx.add_flash(0.06, WHITE, 4.0)
            return None
        if isinstance(p, dict) and node is not None:
            if p.get("edge") is not None:
                e = p["edge"]
                if getattr(e, "alive", False):
                    self.fx.add_spark((e.src.x, e.src.y),
                                      (e.dst.x, e.dst.y), GOLD, 0.3, 3)
                return None
            if node.kind == "RUNTIME_FINAL" and node.hp <= 0:
                self.fx.add_flash(0.35, WHITE, 2.5)
                self.fx.add_glitch(0.3)
                self.fx.add_shake(10.0, 4.0)
                self.fx.add_text(node.x, node.y - node.r - 34, "DEFEATED",
                                 GREEN, 18, 1.0)
                return None
            if node.data.get("final_weak"):
                self.fx.add_text(node.x, node.y - node.r - 34, "WEAKENED",
                                 MAGENTA, 14, 0.9)
                self.fx.add_ring(node.x, node.y, 10, node.r * 2.2,
                                 MAGENTA, 0.4, 3)
                return None
            self.fx.add_ring(node.x, node.y, 6, node.r * 1.8,
                             CYAN, 0.30, 2)
            return None
        if isinstance(p, dict) and ("phase" in p or "from_phase" in p
                                    or "to_phase" in p):
            phase = p.get("phase")
            if phase:
                color = {"mark": CYAN, "sweep": AMBER,
                         "compact": MAGENTA}.get(str(phase), CYAN)
                self.fx.add_flash(0.12, color, 3.0)
                self.fx.add_shake(4.0, 5.0)
            else:
                self.fx.add_flash(0.18, WHITE, 3.0)
                self.fx.add_shake(6.0, 4.0)
            return None
        return None

    def _deck_online(self, p):
        n = p["player"]
        self._online_ms = pygame.time.get_ticks()
        # 开场三张牌会同时各飘一条名字，叠在一起看不清：开场只留 DECK ONLINE
        self.fx.floaters = []
        self.fx.add_text(n.x, n.y - 150, "DECK ONLINE", CYAN, 18, 1.0)

    def _draw(self, p):
        n, card = p["player"], p["card"]
        # 开场三张牌同时入手，名字会和 DECK ONLINE 叠在一起：开场只留后者
        if pygame.time.get_ticks() - getattr(self, "_online_ms", -99999) < 900:
            return
        self.fx.add_text(n.x, n.y - 54, card.name, card.color, 14, 0.8)

    def _card_cast(self, p):
        card, n, work = p["card"], p["player"], p["work"]
        # 左上角“上一次使用”的牌面：纯表现，不改战斗状态
        if hasattr(getattr(self.fx, 'marks', None), 'emit'):
            self.fx.marks.emit((n.x, n.y), self.girl_id == 'claude', card.color)
        self.fx.last_cast_card = card
        self.fx.last_cast_ms = pygame.time.get_ticks()
        self.fx.add_flash(0.04, card.color, 10)
        self.fx.add_shake(2.2, 10)
        if work:
            self.fx.add_text(n.x + 26, n.y - 18, f"-{work} WORK",
                             AMBER, 11, 0.7)
        self.fx.add_ring(n.x, n.y, 8, 68, card.color, 0.30, 3)
        self.fx.add_parts(n.x, n.y, mix(card.color, WHITE, 0.35), 9, 210, 0.30, 2.2)
        motion = getattr(self.fx, "card_motion", None)
        radius = {"COMPRESS": 129, "TIMESTOP": 208, "FULL_GC": 284,
                  "SHIELD": 124, "HEAL": 108, "REGEN": 112,
                  "RECHARGE": 120}.get(card.key)
        if radius and hasattr(motion, "cast"):
            motion.cast(card.key, (n.x,n.y), radius, card.up)
        if hasattr(motion, "cast"):
            motion.from_target(card.key, p.get("target"), n, card.up)
        self._card_specific(card, n)

    def _card_specific(self, card, n):
        """新基础牌的专属表现：不读战斗状态、不改结算，只画事件事实。"""
        key = getattr(card, "key", "")
        if key == "HEAL":
            self.fx.add_flash(0.07, GREEN, 8)
            self.fx.add_ring(n.x, n.y, 8, 86, GREEN, 0.62, 3)
            self.fx.add_parts(n.x, n.y, GREEN, 14, 150, 0.55, 2.0)
            self.fx.add_text(n.x, n.y - 78, "+42 HP" if getattr(card, "up", False) else "+28 HP", GREEN, 18, 1.0)
        elif key == "SHIELD":
            self.fx.add_flash(0.07, BLUE, 8)
            self.fx.add_ring(n.x, n.y, 12, 96, BLUE, 0.70, 3)
            self.fx.add_parts(n.x, n.y, BLUE, 12, 120, 0.55, 2.0)
            self.fx.add_text(n.x, n.y - 78, "AEGIS +48" if getattr(card, "up", False) else "AEGIS +32", BLUE, 18, 1.0)
        elif key == "REGEN":
            self.fx.add_ring(n.x, n.y, 8, 92, TEAL, 0.65, 3)
            self.fx.add_parts(n.x, n.y, TEAL, 12, 120, 0.65, 1.8)
            self.fx.add_text(n.x, n.y - 78, "REGEN 11/s" if getattr(card, "up", False) else "REGEN 9/s", TEAL, 18, 1.0)
        elif key == "STRIKE":
            tgt = None
            last = self._last_damage
            if last is not None and pygame.time.get_ticks() - last["ms"] < 140:
                tgt = last["node"]
            if tgt is not None and getattr(tgt, "alive", False):
                self.fx.add_spark((n.x, n.y), (tgt.x, tgt.y), AMBER, 0.28, 4)
                self.fx.add_ring(tgt.x, tgt.y, tgt.r + 3, tgt.r + 30,
                                 AMBER, 0.38, 2)
                self.fx.add_text(tgt.x, tgt.y - tgt.r - 18,
                                 "STRIKE %d" % int(round(last["dmg"])),
                                 AMBER, 16, 0.9)
            else:
                self.fx.add_ring(n.x, n.y, 8, 76, AMBER, 0.5, 2)
                self.fx.add_text(n.x, n.y - 64, "STRIKE", AMBER, 16, 0.9)
        elif key == "CORRODE":
            self.fx.add_flash(0.05, PURPLE, 8)
            self.fx.add_ring(n.x, n.y, 8, 86, PURPLE, 0.60, 2)
            self.fx.add_parts(n.x, n.y, PURPLE, 14, 130, 0.7, 2.0)
            self.fx.add_text(n.x, n.y - 68, "CORRODE FIELD", PURPLE, 16, 1.0)
        elif key == "SLICE":
            self.fx.add_ring(n.x, n.y, 8, 74, CYAN, 0.4, 2)
            count = self._last_cut_count
            self.fx.add_text(n.x, n.y - 62,
                             "SLICE x%d" % count if count else "SLICE",
                             CYAN, 16, 0.9)
        elif key == "COMPRESS":
            self.fx.add_ring(n.x, n.y, 6, 100, RED, 0.5, 2)
            self.fx.add_parts(n.x, n.y, RED, 12, 130, 0.5, 2.0)
        elif key == "RECHARGE":
            self.fx.add_flash(0.08, TEAL, 6)
            self.fx.add_ring(n.x, n.y, 10, 120, TEAL, 0.60, 3)
            self.fx.add_parts(n.x, n.y, TEAL, 16, 150, 0.60, 2.0)
            self.fx.add_text(n.x, n.y - 78, "RECHARGE ×5" if card.up else "RECHARGE ×4", TEAL, 18, 1.0)
        elif key == "BIND":
            self.fx.add_flash(0.09, PURPLE, 5)
            self.fx.add_ring(n.x, n.y, 8, 92, PURPLE, 0.55, 3)
            self.fx.add_parts(n.x, n.y, PURPLE, 12, 140, 0.55, 2.0)
            self.fx.add_text(n.x, n.y - 78, "BIND", PURPLE, 18, 1.0)
        elif key == "OVERDUE":
            self.fx.add_flash(0.05, GOLD, 8)
            self.fx.add_ring(n.x, n.y, 8, 96, GOLD, 0.55, 2)
            self.fx.add_text(n.x, n.y - 78, "OVERDUE", GOLD, 18, 1.0)
        elif key == "FULL_GC":
            kills = self._full_gc_kills
            self._full_gc_kills = 0
            self.fx.full_gc_ms = pygame.time.get_ticks()
            self.fx.full_gc_count = kills
            self.fx.add_flash(0.16, GREEN, 4.5)
            self.fx.add_glitch(0.35)
            self.fx.add_shake(10.0, 4.0)
            self.fx.add_ring(n.x, n.y, 16, 260, GREEN, 0.55, 4)
            label = "FULL_GC ×%d" % kills if kills else "FULL_GC"
            self.fx.add_text(n.x, n.y - 130, label, GREEN, 22, 1.25)
        elif key == "TIMESTOP":
            self.fx.add_flash(0.14, (190, 240, 255), 4.0)
            self.fx.add_glitch(0.30)
            self.fx.add_shake(3.0, 7.0)
            self.fx.add_ring(n.x, n.y, 8, 190, CYAN, 0.65, 3)
            self.fx.add_parts(n.x, n.y, (190, 240, 255), 18, 190, 0.65, 1.8)
            self.fx.add_text(n.x, n.y - 78, "TIMESTOP", (190, 240, 255),
                             20, 1.1)
        elif key == "MARK_NULL":
            self.fx.add_ring(n.x, n.y, 6, 76, CYAN, 0.40, 2)
            self.fx.add_text(n.x, n.y - 68, "NULL MARK Ø", CYAN, 16, 0.9)
        elif key == "CASCADE_ECHO":
            self.fx.add_flash(0.06, TEAL, 7)
            self.fx.add_ring(n.x, n.y, 10, 120, TEAL, 0.58, 3)
            self.fx.add_text(n.x, n.y - 74, "GC RESONANCE", TEAL, 17, 1.0)
        elif key == "MULTICAST":
            self.fx.add_flash(0.06, AMBER, 7)
            self.fx.add_ring(n.x, n.y, 8, 105, AMBER, 0.50, 3)
            self.fx.add_text(n.x, n.y - 74, "FORK WRITE ×3", AMBER, 17, 1.0)
        elif key == "OVERDRIVE":
            self.fx.add_text(n.x, n.y - 84, "OVERDRIVE!", RED, 20, 1.05)
        elif key == "BITCRUSH":
            self.fx.add_glitch(0.24)
            self.fx.add_ring(n.x, n.y, 8, 110, GOLD, 0.45, 3)
            self.fx.add_text(n.x, n.y - 72, "BITCRUSH", GOLD, 17, 0.95)
        elif key == "DEFRAG":
            self.fx.add_flash(0.09, GREEN, 6)
            self.fx.add_ring(n.x, n.y, 12, 160, GREEN, 0.55, 3)
            self.fx.add_text(n.x, n.y - 76, "DEFRAG PULSE", GREEN, 18, 1.0)
        elif key == "AEGIS_BASH":
            self.fx.add_flash(0.08, BLUE, 6)
            self.fx.add_shake(6.0, 6.0)
            self.fx.add_ring(n.x, n.y, 10, 150, BLUE, 0.50, 3)
            self.fx.add_text(n.x, n.y - 76, "AEGIS BASH", BLUE, 18, 1.0)
        elif key == "STASIS_TRAP":
            self.fx.add_ring(n.x, n.y, 8, 96, PURPLE, 0.50, 2)
            self.fx.add_text(n.x, n.y - 70, "BREAKPOINT", PURPLE, 16, 0.95)

    def _card_released(self, p):
        n, card = p["player"], p["card"]
        self.fx.add_text(n.x, n.y - 34, f"{card.name} · 无目标释放",
                         card.color, 12, 0.8)

    def _notice(self, p):
        n = p["player"]
        self.fx.add_text(n.x, n.y - 34, p["msg"], AMBER, 15, 0.8)

    def _cut_result(self, p):
        n = p["player"]
        self._last_cut_count = int(p.get("count", 0) or 0)
        self.fx.add_text(n.x, n.y - 40, f"CUT x{p['count']}", CYAN, 16, 0.8)

    def _edge_cut(self, p):
        e, dst = p["edge"], p["dst"]
        motion = getattr(self.fx, "card_motion", None)
        if hasattr(motion, "cut") and hasattr(e,"points"):
            motion.cut(e)
        else:
            self.fx.add_spark((e.src.x, e.src.y), (dst.x, dst.y), CYAN, 0.3, 3)
        hardlink_ui.cut_feedback(self.fx, e)
        self.fx.add_parts(dst.x, dst.y, CYAN, 6, 120, 0.35, 1.8)
        self.fx.add_flash(0.025, CYAN, 12)
        self.fx.add_shake(1.8, 8)
        if (getattr(e.src, "data", {}).get("ref_anchor")
                and dst.data.get("boss") == "refstorm"):
            self.fx.add_text(e.src.x, e.src.y - e.src.r - 14,
                             "引用锚切断", refstorm_ui.ANCHOR_COLOR,
                             12, 0.9)
            self.fx.add_ring(e.src.x, e.src.y, e.src.r, e.src.r + 28,
                             refstorm_ui.ANCHOR_COLOR, 0.35, 2)

    def _edge_barrier(self, p):
        dst = p["dst"]
        self.fx.add_ring(dst.x, dst.y, dst.r * 0.7, dst.r * 2.2,
                         BLUE, 0.4, 3)
        self.fx.add_text(dst.x, dst.y - dst.r - 12, "BARRIER",
                         BLUE, 14, 1.0)

    def _link(self, p):
        a, b, angle = p["a"], p["b"], p["angle"]
        self.fx.add_dir_parts(a.x, a.y, angle, CYAN, 9, 210, 0.42, 2.0, 0.5)
        self.fx.add_ring(b.x, b.y, 5, 36, CYAN, 0.35, 2)
        self.fx.add_flash(0.03, CYAN, 12)
        self.fx.add_shake(1.0, 10)

    def _weak(self, p):
        a, b, angle = p["a"], p["b"], p["angle"]
        label = p["label"]
        self.fx.add_dir_parts(a.x, a.y, angle, PURPLE, 8, 200, 0.4, 2.0, 0.5)
        self.fx.add_ring(b.x, b.y, 6, 34, PURPLE, 0.35, 2)
        if label == "STRONG→WEAK":
            self.fx.add_text(b.x, b.y - b.r - 14, label, PURPLE, 13, 0.8)
        else:
            self.fx.add_text(b.x, b.y - b.r - 14, label, PURPLE, 12, 0.75)
        self.fx.add_shake(1.6, 8)

    def _weaken_edge(self, p):
        e = p["edge"]
        self.fx.add_spark((e.src.x, e.src.y), (e.dst.x, e.dst.y),
                          PURPLE, 0.3, 3)
        self.fx.add_text(e.dst.x, e.dst.y - e.dst.r - 10, "WEAKEN",
                         PURPLE, 14, 0.9)

    def _sweep(self, p):
        x, y = p["point"]
        radius = p.get("radius", 170)
        motion = getattr(self.fx, "card_motion", None)
        if hasattr(motion, "cast"):
            motion.cast("SWEEP", (x,y), radius, p.get("upgraded",False))
        self.fx.add_ring(x, y, 10, radius, GREEN, 0.45, 3)
        self.fx.add_text(x, y - 20, f"SWEEP x{p['count']}", GREEN, 18, 1.0)

    def _alias(self, p):
        a, b, mid = p["a"], p["b"], p["mid"]
        self.fx.add_ring(a.x, a.y, 6, 48, MAGENTA, 0.45, 3)
        self.fx.add_ring(b.x, b.y, 6, 48, MAGENTA, 0.45, 3)
        self.fx.add_ring(mid[0], mid[1], 10, 90, MAGENTA, 0.55, 3)
        self.fx.add_parts(mid[0], mid[1], MAGENTA, 22, 240, 0.6, 2.6)
        self.fx.add_text(mid[0], mid[1] - 26, "ALIAS", MAGENTA, 18, 1.0)
        self.fx.add_flash(0.12, MAGENTA, 5)
        self.fx.add_shake(6, 5)

    def _cast(self, p):
        n, color = p["node"], p["color"]
        self.fx.add_ring(n.x, n.y, n.r * 0.5, n.r * 2.4, color, 0.5, 3)
        self.fx.add_flash(0.05, color, 9)
        self.fx.add_shake(2.2, 8)
        self.fx.add_parts(n.x, n.y, color, 14, 170, 0.5, 2.0)
        label = "CAST<void>" if p["void"] else "CAST<int>"
        self.fx.add_text(n.x, n.y - n.r - 16, label, color, 15, 1.1)

    def _reflect(self, p):
        self.fx.add_spark(p["start"], p["end"], GOLD, 0.4, 3)

    def _steal(self, p):
        e, dst = p["edge"], p["dst"]
        self.fx.add_spark((e.src.x, e.src.y), (dst.x, dst.y),
                          GREEN, 0.35, 3)
        self.fx.add_text(dst.x, dst.y - dst.r - 12, "STOLEN",
                         GREEN, 15, 1.1)

    def _compress(self, p):
        n = p["player"]
        self.fx.add_flash(0.15, RED, 5)
        self.fx.add_glitch(0.35)
        self.fx.add_text(n.x, n.y - 42, "COMPRESS +30%", RED, 18, 1.2)

    def _ecc(self, p):
        n, count = p["player"], p["count"]
        for _ in range(count):
            self.fx.add_parts(n.x, n.y, GREEN, 12, 160, 0.6, 2.0)
        self.fx.add_ring(n.x, n.y, 8, 80, GREEN, 0.5, 3)

    def _downsample(self, p):
        x, y = p["point"]
        self.fx.add_flash(0.15, CYAN, 5)
        self.fx.add_ring(x, y, 10, 260, CYAN, 0.6, 3)

    def _delay_set(self, p):
        n, delay = p["player"], p["delay"]
        self.fx.add_text(n.x, n.y - 40, f"DELAY {delay:.0f}s",
                         AMBER, 15, 0.9)

    def _lossy(self, p):
        motion = getattr(self.fx, "card_motion", None)
        if hasattr(motion,"cast") and "point" in p:
            motion.cast("LOSSY",p["point"],p["radius"],p["upgraded"])
        self.fx.add_shake(14, 3)

    def _explode(self, p):
        x, y, rad, color = p["x"], p["y"], p["radius"], p["color"]
        if p["dud"]:
            self.fx.add_ring(x, y, 10, rad, GREEN, 0.4, 3)
            return
        motion = getattr(self.fx, "card_motion", None)
        if p.get("source") in ("OVERDRIVE","BITCRUSH","AEGIS_BASH") and hasattr(motion, "cast"):
            motion.cast(p["source"], (x,y), rad, p.get("upgraded",False))
        self.fx.add_ring(x, y, 10, rad, color, 0.55, 5)
        self.fx.add_parts(x, y, color, 28, 280, 0.7, 2.6)
        self.fx.add_flash(0.25, color, 3)
        self.fx.add_shake(8, 4)

    def _damage(self, p):
        n, dmg, color, mode = p["node"], p["dmg"], p["color"], p["mode"]
        self._last_damage = {"node": n, "dmg": dmg, "mode": mode,
                             "ms": pygame.time.get_ticks()}
        if mode == "immune":
            self.fx.add_text(n.x, n.y - n.r - 14, "IMMUNE", DIM, 14, 0.7)
            return
        if p.get("shielded") or mode == "shielded":
            self.fx.add_text(n.x, n.y - n.r - 14, "SHIELD", AMBER, 14, 0.6)
        dmg_i = int(round(dmg))
        is_crit = bool(p.get("crit", False))
        if is_crit:
            crit_col = (255, 224, 92) if dmg_i < 600 else (255, 196, 64)
            slash_r = max(18.0, n.r + (28.0 if dmg_i >= 600 else 16.0))
            # 十字金芒暴击斩痕
            self.fx.add_spark((n.x - slash_r, n.y - slash_r * 0.72),
                              (n.x + slash_r, n.y + slash_r * 0.72), crit_col, 0.24, 3)
            self.fx.add_spark((n.x + slash_r * 0.85, n.y - slash_r * 0.85),
                              (n.x - slash_r * 0.85, n.y + slash_r * 0.85), (255, 118, 84), 0.20, 2)
            if dmg_i >= 600:
                self.fx.add_text(n.x, n.y - n.r - 12, f"CRIT -{dmg_i}!!", crit_col, 34, 1.05, vy=-64, shake=4.2)
                self.fx.add_ring(n.x, n.y, max(8.0, n.r), n.r + 68, crit_col, 0.36, 4)
                self.fx.add_ring(n.x, n.y, max(6.0, n.r * 0.6), n.r + 42, (255, 118, 84), 0.28, 2)
                self.fx.add_shake(6.2, 6.5)
            elif dmg_i >= 200:
                self.fx.add_text(n.x, n.y - n.r - 8, f"CRIT -{dmg_i}!", crit_col, 26, 0.88, vy=-56, shake=2.6)
                self.fx.add_ring(n.x, n.y, max(6.0, n.r * 0.8), n.r + 44, crit_col, 0.28, 3)
                self.fx.add_shake(3.4, 7.5)
            else:
                self.fx.add_text(n.x, n.y - n.r - 6, f"CRIT -{dmg_i}", crit_col, 20, 0.75, vy=-48, shake=1.4)
                self.fx.add_ring(n.x, n.y, max(6.0, n.r * 0.7), n.r + 28, crit_col, 0.22, 2)
            if mode != "alias":
                self.fx.add_parts(n.x, n.y, crit_col,
                                  16 if dmg_i >= 600 else (12 if dmg_i >= 200 else 8),
                                  210 if dmg_i >= 600 else 155, 0.36,
                                  2.5 if dmg_i >= 600 else 2.0)
        else:
            if dmg_i >= 600:
                self.fx.add_text(n.x, n.y - n.r - 8, f"-{dmg_i}!!", GOLD, 28, 0.92, vy=-56, shake=3.0)
                self.fx.add_ring(n.x, n.y, max(8.0, n.r), n.r + 52, GOLD, 0.32, 3)
                self.fx.add_shake(4.5, 7.0)
            elif dmg_i >= 200:
                self.fx.add_text(n.x, n.y - n.r - 4, f"-{dmg_i}!", mix(color, GOLD, 0.50), 21, 0.76, vy=-48, shake=1.3)
            else:
                self.fx.add_text(n.x, n.y - n.r, f"-{dmg_i}", color, 15, 0.6)
            if mode != "alias":
                self.fx.add_parts(n.x, n.y, GOLD if dmg_i >= 600 else color,
                                  10 if dmg_i >= 600 else 5,
                                  165 if dmg_i >= 600 else 110, 0.32,
                                  2.2 if dmg_i >= 600 else 1.6)

    def _node_killed(self, p):
        n = p["node"]
        source = p.get("source")
        if source == "full_gc":
            self._full_gc_kills += 1
        if source == "bind":
            self.fx.add_text(n.x, n.y - n.r - 18, "BIND EXPIRED",
                             GREEN, 13, 1.0)
            self.fx.add_ring(n.x, n.y, max(4.0, n.r + 4), n.r + 38,
                             GREEN, 0.40, 2)
        manager = self._enemy_fx()
        if manager is not None and manager.handles_kill(n, p.get("source")):
            # D 的 enemy_break / short_blast / splitter_break 接管主体特效；
            # 保留利落震屏，避免再叠一层通用碎片和闪屏。
            self.fx.add_shake(2.8, 9)
            return
        color = NODE_COLOR.get(n.kind, WHITE)
        self.fx.add_parts(n.x, n.y, color, 14, 210, 0.45, 2.2)
        self.fx.add_ring(n.x, n.y, max(6, n.r * 0.6), max(54, n.r + 68), WHITE, 0.24, 3)
        self.fx.add_ring(n.x, n.y, 6, 48, color, 0.35, 2)
        self.fx.add_flash(0.03, color, 12)
        self.fx.add_shake(3.0, 9)
        if n.data.get("boss"):
            self.fx.add_flash(0.28, WHITE, 3)
            self.fx.add_shake(16, 2.5)
        if n.data.get("boss") == "refstorm":
            self.fx.add_text(n.x, n.y - n.r - 24, "REFSTORM PURGED",
                             refstorm_ui.BOSS_COLOR, 16, 1.3)

    def _alias_pool_killed(self, p):
        self.fx.add_flash(0.35, MAGENTA, 3)
        self.fx.add_glitch(0.5)

    def _score(self, p):
        n, score = p["node"], p["score"]
        self.fx.add_text(n.x + 18, n.y, f"+{score}", GREEN, 13, 0.7)

    def _leak(self, p):
        n = p["node"]
        self.fx.add_ring(n.x, n.y, 6, 48, (255, 62, 132), 0.38, 3)
        self.fx.add_text(n.x, n.y - 24, "坏死格 +1（硬打泄漏）", (255, 108, 148), 15, 1.35)

    def _gc_shockwave(self, p):
        n, radius, color = p["node"], p["radius"], p["color"]
        self.fx.add_ring(n.x, n.y, max(6.0, n.r * 0.5), radius, color, 0.55, 4)
        self.fx.add_ring(n.x, n.y, max(4.0, n.r * 0.35), radius * 0.72,
                         color, 0.40, 2)
        if p["big"]:
            self.fx.add_flash(0.06, color, 5)
            self.fx.add_shake(7, 4)

    def _shock_hit(self, p):
        n, color = p["player"], p["color"]
        if p["corrupt"]:
            self.fx.add_ring(n.x, n.y, 8, 56, (255, 62, 132), 0.40, 3)
            self.fx.add_text(n.x, n.y - 52, "大级联冲击 · 坏死格 +1", (255, 104, 148), 16, 1.35)
        self.fx.add_text(n.x, n.y - 34, f"SHOCK -{int(p['dmg'])}",
                         color, 15, 0.7)

    def _gc_erased(self, p):
        n = p["node"]
        self.fx.add_parts(n.x, n.y, CYAN, 14, 200, 0.5, 2.2)
        self.fx.add_ring(n.x, n.y, n.r * 0.5, n.r + 64, CYAN, 0.26, 3)
        self.fx.add_text(n.x, n.y - n.r - 14, "GC", CYAN, 16, 0.8)
        self.fx.add_flash(0.035, CYAN, 12)
        self.fx.add_shake(4, 7)

    def _cascade(self, p):
        tier, n = p["tier"], p["player"]
        if tier == 3:
            self.fx.add_text(n.x, n.y - 44, "CASCADE x3  工作内存 +1",
                             GREEN, 18, 1.2)
        elif tier == 5:
            self.fx.add_text(n.x, n.y - 44, "CASCADE x5  抽 1 张",
                             GREEN, 19, 1.3)
        else:
            self.fx.add_flash(0.3, GREEN, 4)
            self.fx.add_glitch(0.8)
            self.fx.add_text(n.x, n.y - 50, "CASCADE x8  额外 GC",
                             GREEN, 22, 1.5)

    def _alias_expired(self, p):
        n = p["player"]
        self.fx.add_text(n.x, n.y - 30, "ALIAS EXPIRED", MAGENTA, 13, 0.8)

    def _ward(self, p):
        if self._enemy_fx() is not None:
            return
        t = p["target"]
        self.fx.add_ring(t.x, t.y, t.r + 4, t.r + 26, BLUE, 0.4, 2)
        self.fx.add_text(t.x, t.y - t.r - 12, "WARD", BLUE, 10, 0.5)

    def _reinforcement(self, p):
        if self._enemy_fx() is not None:
            return
        self.fx.add_shake(2.0, 8)
        self.fx.add_ring(p["x"], p["y"], 6, 50, AMBER, 0.45, 2)

    def _minion_spawn(self, p):
        if self._enemy_fx() is not None:
            return
        x, y = p["x"], p["y"]
        self.fx.add_ring(x, y, 4, 34, TEAL, 0.4, 2)
        self.fx.add_text(x, y - 24, "ALLOC", TEAL, 12, 0.8)

    def _melee_telegraph(self, p):
        n = p["node"]
        self.fx.add_ring(n.x, n.y, n.r * 0.6, n.r * 3.2, GOLD, 0.35, 3)
        self.fx.add_text(n.x, n.y - n.r - 14, "CUT!", GOLD, 16, 0.7)

    def _melee_windup(self, p):
        n = p["node"]
        self.fx.add_text(n.x, n.y - n.r - 12, "WINDUP", RED, 12, 0.5)

    def _melee_hit(self, p):
        n, player = p["node"], p["player"]
        self.fx.add_spark((n.x, n.y), (player.x, player.y), RED, 0.28, 4)
        self.fx.add_flash(0.05, RED, 8)
        self.fx.add_shake(5, 6)

    def _enemy_shot(self, p):
        """MARKSMAN 出手时的短促光束和落点灼痕；其余敌人由各自动画处理。"""
        if self._enemy_fx() is not None:
            return
        n = p.get("node")
        if n is None or n.kind != "MARKSMAN":
            return
        ax = float(n.data.get("aim_x", n.x))
        ay = float(n.data.get("aim_y", n.y))
        if math.hypot(ax - n.x, ay - n.y) > ws(900):
            return
        self.fx.add_spark((n.x, n.y), (ax, ay), CYAN, 0.18, 4)
        self.fx.add_ring(ax, ay, 2, 18, RED, 0.18, 2)
        self.fx.add_parts(ax, ay, RED, 6, 120, 0.22, 1.8)

    def _cycler_link(self, p):
        if self._enemy_fx() is not None:
            return
        n, other = p["node"], p["other"]
        self.fx.add_spark((n.x, n.y), (other.x, other.y), PURPLE, 0.3, 2)

    def _boss_exposed(self, p):
        n = p["node"]
        if n.data.get("boss") == "refstorm":
            self.fx.add_flash(0.22, refstorm_ui.EXPOSED_COLOR, 4)
            self.fx.add_shake(12, 3.5)
            self.fx.add_ring(n.x, n.y, 20, 220,
                             refstorm_ui.EXPOSED_COLOR, 0.7, 5)
            return
        self.fx.add_flash(0.22, MAGENTA, 4)
        self.fx.add_shake(12, 3.5)
        self.fx.add_ring(n.x, n.y, 20, 220, MAGENTA, 0.7, 5)
        self.fx.add_text(n.x, n.y - 70, "CORE EXPOSED", MAGENTA, 24, 1.6)

    def _boss_ring(self, p):
        n = p["node"]
        if n.data.get("boss") == "refstorm":
            self.fx.add_ring(n.x, n.y, 20, 150,
                             refstorm_ui.STORM_COLOR, 0.55, 4)
            return
        self.fx.add_ring(n.x, n.y, 20, 120, MAGENTA, 0.5, 4)

    def _boss_phase(self, p):
        n = p["node"]
        if n.data.get("boss") != "refstorm":
            return
        self.fx.add_flash(0.20, refstorm_ui.BOSS_PHASE2_COLOR, 4)
        self.fx.add_shake(10, 3.0)
        self.fx.add_ring(n.x, n.y, 20, 210,
                         refstorm_ui.BOSS_PHASE2_COLOR, 0.65, 5)
        self.fx.add_text(n.x, n.y - 70, "二阶段 · 溢出加剧",
                         refstorm_ui.BOSS_PHASE2_COLOR, 22, 1.6)

    def _audit(self, p):
        n = p["node"]
        if p["corrupted"]:
            self.fx.add_glitch(0.4)
        self.fx.add_text(n.x, n.y - n.r - 16, "AUDIT", AMBER, 15, 0.9)

    def _bad_access(self, p):
        n = p["player"]
        self.fx.add_flash(0.11, (255, 58, 128), 6)
        self.fx.add_ring(n.x, n.y, 8, 64, (255, 58, 128), 0.42, 3)
        self.fx.add_text(n.x, n.y - 46, "坏死弹命中 · 坏死格 +1", (255, 104, 148), 16, 1.4)

    def _player_hurt(self, p):
        n, dmg, mode = p["player"], p["dmg"], p["mode"]
        if mode == "alias":
            self.fx.add_text(n.x, n.y - 30, f"-{int(dmg)}", RED, 17, 0.7)
            return
        self.fx.add_flash(0.10, RED, 6)
        self.fx.add_shake(5, 6)
        self.fx.add_text(n.x, n.y - 34, f"-{int(dmg)}", RED, 17, 0.8)
        if p["linked"]:
            share = p["share"]
            self.fx.add_text(n.x, n.y - 52,
                             f"HOLD -{int(share * 100)}%", CYAN, 11, 0.6)

    def _player_died(self, p):
        n, reason = p["player"], p["reason"]
        self.fx.add_flash(0.55, (255, 40, 50), 2.2)
        self.fx.add_glitch(1.2)
        self.fx.add_shake(20, 2.2)
        text = "SEGFAULT" if reason == "hp" else "RENDER CRASH"
        self.fx.add_text(n.x, n.y - 60, text, RED, 34, 2.0)

    def _redundancy(self, p):
        self.fx.add_flash(0.2, GREEN, 4)

    def _dash(self, p):
        n, start, end = p["player"], p["start"], p["end"]
        self.fx.add_spark(start, end, CYAN, 0.3, 4)
        self.fx.add_ring(end[0], end[1], 8, 40, CYAN, 0.3, 2)

    def _write(self, p):
        start, end = p["start"], p["end"]
        if self.girl_id == "claude":
            # 超距离/空挥没有目标：不设置笔尖落点、不画金色粒子。
            if p.get("target") is None:
                return
            self.fx.pen_aim = end
            # Claude 的笔尖闪光/攻击线由 claude_art 负责；这里只补金色粒子。
            mid = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
            self.fx.add_parts(mid[0], mid[1], (255, 179, 65), 4, 90, 0.25, 1.5)
            return
        # DeepSeek / 其他角色的笔尖落点；DeepSeek 自己也有专用弹道。
        self.fx.pen_aim = end
        # DeepSeek 的右键普攻由 D #206 的专用枪口/弹道/命中素材接管。
        if getattr(self.fx, "deepseek_fx", None) is not None:
            return
        self.fx.add_spark(start, end, CYAN, 0.18, 3)
        mid = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
        self.fx.add_parts(mid[0], mid[1], CYAN, 4, 90, 0.25, 1.5)

    def _write_hit(self, p):
        if p["hit"]:
            col = (255, 179, 65) if self.girl_id == "claude" else CYAN
            if p.get("end") is not None and hasattr(getattr(self.fx, 'marks', None), 'emit'):
                self.fx.marks.emit(p["end"], self.girl_id == "claude")
            self.fx.add_shake(2.4, 11)
            tgt = p.get("target") or p.get("node")
            if tgt is not None and hasattr(tgt, "x"):
                self.fx.add_ring(tgt.x, tgt.y, 4, getattr(tgt, "r", 20) + 26, col, 0.16, 2)
                self.fx.add_parts(tgt.x, tgt.y, col, 5, 200, 0.22, 2.0)

    def _card_discard(self, p):
        self._last_discard = p
        n = p.get("player")
        card, drawn = p.get("card"), p.get("drawn")
        if n is None or card is None:
            return
        col = getattr(card, "color", AMBER)
        returned = bool(p.get("returned"))
        uses_left = int(p.get("uses_left", 0) or 0)
        self.fx.add_flash(0.04, col, 10)
        self.fx.add_ring(n.x, n.y, 8, 62, col, 0.36, 2)
        self.fx.add_text(n.x, n.y - 250, "DISCARD " + card.name, col, 14, 0.9)
        if drawn is not None:
            self.fx.add_text(n.x, n.y - 226, "REDRAW " + drawn.name,
                             GOLD, 14, 0.9)
        else:
            self.fx.add_text(n.x, n.y - 226, "PILE EMPTY · NO REDRAW",
                             AMBER, 13, 1.0)
        if returned:
            self.fx.add_text(n.x, n.y - 202,
                             "RETURN TO PILE · %d LEFT" % uses_left,
                             AMBER, 12, 0.9)
        else:
            self.fx.add_text(n.x, n.y - 202, "FINAL USE · USED",
                             RED, 13, 1.0)

    def _dead_code(self, p):
        self.fx.add_flash(0.2, CYAN, 5)

    def _slash_trail(self, p):
        x, y = p["pos"]
        self.fx.add_parts(x, y, CYAN, 1, 40, 0.18, 1.2)

    def _target_pick(self, p):
        n, color = p["node"], p["color"]
        self.fx.add_ring(n.x, n.y, 5, 28, color, 0.25, 2)

    def _room_clear(self, p):
        n = p["player"]
        self.fx.add_flash(0.35, GREEN, 2.4)
        self.fx.add_glitch(0.25)
        self.fx.add_text(n.x, n.y - 70, "ROOM CLEARED", GREEN, 30, 2.0)

    def _deepseek_ready(self, p):
        self.deepseek_ready = True

    def _deepseek_strike(self, p):
        self.deepseek_ready = False
        self.deepseek_last_strike = p.get("t")
        self.deepseek_last_strike_info = p

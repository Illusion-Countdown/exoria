# -*- coding: utf-8 -*-
"""战斗事件 → 音频 cue。

只做事件名到音效的映射；战斗逻辑不 import 这个模块。
"""
from memory_run import events
from . import audio


class BattleAudio:
    def __init__(self, bus):
        handlers = (
            (events.BATTLE_CARD_CAST, self._select),
            (events.BATTLE_CARD_RELEASED, self._select),
            (events.BATTLE_CARD_DISCARD, self._discard),
            (events.BATTLE_EDGE_CUT, self._cut),
            (events.BATTLE_EDGE_BARRIER, self._weak),
            (events.BATTLE_LINK, self._link),
            (events.BATTLE_WEAK, self._weak),
            (events.BATTLE_WEAKEN_EDGE, self._weak),
            (events.BATTLE_ALIAS, self._alias),
            (events.BATTLE_CAST, self._cast),
            (events.BATTLE_STEAL, self._hijack),
            (events.BATTLE_COMPRESS, self._glitch),
            (events.BATTLE_ECC, self._clear),
            (events.BATTLE_DOWNSAMPLE, self._glitch),
            (events.BATTLE_LOSSY, self._boom),
            (events.BATTLE_EXPLODE, self._explode),
            (events.BATTLE_ALIAS_POOL_KILLED, self._death),
            (events.BATTLE_GC_ERASED, self._gc),
            (events.BATTLE_CASCADE, self._cascade),
            (events.BATTLE_MINION_SPAWN, self._minion),
            (events.BATTLE_MELEE_TELEGRAPH, self._weak),
            (events.BATTLE_MELEE_WINDUP, self._ui),
            (events.BATTLE_MELEE_HIT, self._hurt),
            (events.BATTLE_ENEMY_SHOT, self._enemy_shot),
            (events.BATTLE_BOSS_EXPOSED, self._boss_exposed),
            (events.BATTLE_PLAYER_HURT, self._hurt),
            (events.BATTLE_PLAYER_DIED, self._death),
            (events.BATTLE_REDUNDANCY, self._ref_revive),
            (events.BATTLE_DASH, self._dash),
            (events.BATTLE_WRITE_HIT, self._write),
            (events.BATTLE_NECRO_BOMB, self._boom),
            (events.BATTLE_DEAD_CODE, self._cast),
            (events.BATTLE_ROOM_CLEAR, self._clear),
            (events.BATTLE_NODE_KILLED, self._node_killed),
            # --- 第一波机制：护盾 / Boss 阶段 / 全屏弹幕 / 核心暴露 ---
            (events.BATTLE_WARD, self._shield_up),
            (events.BATTLE_SHIELD_ABSORB, self._shield_hit),
            (events.BATTLE_SHIELD_BREAK, self._shield_break),
            (events.BATTLE_BOSS_PHASE, self._boss_phase),
            (events.BATTLE_PYLON_DOWN, self._pylon_down),
            (events.BATTLE_BOSS_RING, self._ring_fire),
            (events.BATTLE_DAMAGE, self._damage),
            # --- 最终 BOSS：三阶段表现与技能预警 ---
            (events.BATTLE_FINAL_PHASE_ENTERED, self._final_phase_entered),
            (events.BATTLE_FINAL_MARKS_SPAWNED, self._final_marks_spawned),
            (events.BATTLE_FINAL_CURSOR_SPAWNED, self._final_cursor_spawned),
            (events.BATTLE_FINAL_ECHO_SPAWNED, self._final_echo_spawned),
            (events.BATTLE_FINAL_ECHO_CLEARED, self._final_echo_cleared),
            (events.BATTLE_FINAL_P1_CLEARED, self._final_p1_cleared),
            (events.BATTLE_FINAL_BOSS_DEFEATED, self._final_boss_defeated),
            (events.BATTLE_FINAL_MARK_DESTROYED, self._final_mark_destroyed),
            (events.BATTLE_FINAL_BOSS_STUNNED, self._final_boss_stunned),
            (events.BATTLE_FINAL_ADDRESS_LINK, self._final_address_link),
            (events.BATTLE_FINAL_SKILL, self._final_skill),
            (events.BATTLE_FINAL_WEAKENED, self._final_weakened),
        )
        for name, handler in handlers:
            bus.subscribe(name, handler)

    def _select(self, p):
        key = getattr(p.get("card"), "key", "")
        if key == "HEAL":
            audio.play("heal")
        elif key == "SHIELD":
            audio.play("shield_up", 0.85)
        elif key == "REGEN":
            audio.play("regen")
        elif key == "STRIKE":
            audio.play("strike")
        elif key == "CORRODE":
            audio.play("corrode")
        elif key == "SLICE":
            audio.play("slice")
        elif key == "RECHARGE":
            audio.play("recharge")
        elif key == "BIND":
            audio.play("bind")
        elif key == "OVERDUE":
            audio.play("overdue")
        elif key == "FULL_GC":
            audio.play("full_gc")
        elif key == "TIMESTOP":
            audio.play("timestop")
        else:
            audio.play("select")

    def _node_killed(self, p):
        if p.get("source") == "bind":
            audio.play("bind_expire", 0.8)

    def _cut(self, p):
        audio.play("cut")

    def _alias(self, p):
        audio.play("alias")

    def _link(self, p):
        audio.play("link")

    def _weak(self, p):
        audio.play("weak")

    def _cast(self, p):
        audio.play("cast")

    def _hijack(self, p):
        audio.play("hijack")

    def _glitch(self, p):
        audio.play("glitch")

    def _clear(self, p):
        audio.play("clear")

    def _boom(self, p):
        audio.play("boom")

    def _death(self, p):
        audio.play("death")

    def _ref_revive(self, p):
        audio.play("ref_revive", 0.95)

    def _gc(self, p):
        audio.play("gc")

    def _gcstart(self, p):
        audio.play("gcstart")

    def _boss_exposed(self, p):
        audio.play("core_burst")

    def _hurt(self, p):
        if p.get("mode") == "alias":
            return
        audio.play("hurt")

    def _dash(self, p):
        audio.play("dash")

    def _write(self, p):
        audio.play("write")

    def _ui(self, p):
        audio.play("ui")

    def _explode(self, p):
        if p["dud"]:
            audio.play("weak")

    def _cascade(self, p):
        if p["tier"] == 8:
            audio.play("hijack")
        else:
            audio.play("clear")

    def _minion(self, p):
        audio.play("link", 0.5)

    def _enemy_shot(self, p):
        kind = getattr(p.get("node"), "kind", "")
        if kind == "MARKSMAN":
            audio.play("corehit", 0.55)
        elif kind == "GATE":
            audio.play("warn", 0.5)
        elif kind == "LOH":
            audio.play("boom", 0.45)
        elif kind == "SPLITTER":
            audio.play("weak", 0.6)
        else:
            audio.play("write", 0.35)

    # ---------------------------------------------------------- 第一波机制音效
    def _shield_up(self, p):
        audio.play("shield_up", 0.8)

    def _shield_hit(self, p):
        audio.play("shield_hit", 0.7)

    def _shield_break(self, p):
        audio.play("shield_break", 0.9)

    def _boss_phase(self, p):
        audio.play("boss_phase")

    def _pylon_down(self, p):
        audio.play("pylon_down", 0.9)

    def _ring_fire(self, p):
        # 预警音（ring_warn）暂不接：gc_ring 目前是瞬发，没有独立的预警帧。
        audio.play("ring_fire", 0.85)

    def _damage(self, p):
        if p.get("mode") == "immune":
            audio.play("boss_invuln", 0.45)

    # ---------------------------------------------------------- 最终 BOSS 音效
    def _final_phase_entered(self, p):
        phase = p.get("phase")
        audio.play("final_projection" if phase == "mark" else "final_phase",
                   0.9)

    def _final_marks_spawned(self, p):
        audio.play("final_marks", 0.85)

    def _final_cursor_spawned(self, p):
        audio.play("final_cursor", 0.8)

    def _final_echo_spawned(self, p):
        audio.play("final_echo", 0.8)

    def _final_echo_cleared(self, p):
        audio.play("final_echo_clear", 0.8)

    def _final_p1_cleared(self, p):
        audio.play("final_phase_clear", 0.85)

    def _final_boss_defeated(self, p):
        audio.play("final_victory", 0.9)

    def _final_mark_destroyed(self, p):
        audio.play("final_mark_down", 0.85)

    def _final_boss_stunned(self, p):
        audio.play("final_stun", 0.9)

    def _final_address_link(self, p):
        audio.play("final_address", 0.85)

    def _final_skill(self, p):
        audio.play("final_warn", 0.72)

    def _final_weakened(self, p):
        audio.play("final_weak", 0.8)

    def _discard(self, p):
        # 复用已有 cue：离手、重抽、空牌堆和最后一次淘汰各有反馈。
        audio.play("place", 0.55)
        if p.get("drawn") is not None:
            audio.play("select", 0.45)
        else:
            audio.play("deny", 0.30)
        if not p.get("returned"):
            audio.play("gc", 0.35)

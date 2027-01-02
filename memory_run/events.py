# -*- coding: utf-8 -*-
"""全项目事件名注册表与每场战斗独立的事件总线。

命名规范见 ``docs/EVENT_NAMING.md``。

设计约束：
- 事件是“已经发生的事实”，不是命令；发送方不 import 监听方。
- 同一次 emit 内同步调用监听方，保证表现与旧代码同一帧、同一顺序。
- payload 及其中节点/边引用只读；监听方不要修改游戏状态，也不要长期持有。
- 总线按战斗创建，不放进全局；战斗结束后随 Battle 一起丢弃。
"""
import traceback

# --- 战斗开始 / 手牌 ---
BATTLE_DECK_ONLINE = "BATTLE_DECK_ONLINE"
BATTLE_DRAW = "BATTLE_DRAW"
BATTLE_CARD_CAST = "BATTLE_CARD_CAST"
BATTLE_CARD_RELEASED = "BATTLE_CARD_RELEASED"
BATTLE_CARD_DISCARD = "BATTLE_CARD_DISCARD"
BATTLE_NOTICE = "BATTLE_NOTICE"
BATTLE_CUT_RESULT = "BATTLE_CUT_RESULT"

# --- 边与卡牌动作 ---
BATTLE_EDGE_CUT = "BATTLE_EDGE_CUT"
BATTLE_EDGE_BARRIER = "BATTLE_EDGE_BARRIER"

BATTLE_LINK = "BATTLE_LINK"
BATTLE_WEAK = "BATTLE_WEAK"
BATTLE_WEAKEN_EDGE = "BATTLE_WEAKEN_EDGE"
BATTLE_SWEEP = "BATTLE_SWEEP"
BATTLE_ALIAS = "BATTLE_ALIAS"
BATTLE_CAST = "BATTLE_CAST"
BATTLE_REFLECT = "BATTLE_REFLECT"
BATTLE_STEAL = "BATTLE_STEAL"
BATTLE_COMPRESS = "BATTLE_COMPRESS"
BATTLE_ECC = "BATTLE_ECC"
BATTLE_DOWNSAMPLE = "BATTLE_DOWNSAMPLE"
BATTLE_DELAY_SET = "BATTLE_DELAY_SET"
BATTLE_LOSSY = "BATTLE_LOSSY"

# --- 伤害、GC 与节点 ---
BATTLE_EXPLODE = "BATTLE_EXPLODE"
BATTLE_DAMAGE = "BATTLE_DAMAGE"
BATTLE_CRIT_HIT = "BATTLE_CRIT_HIT"
BATTLE_NODE_KILLED = "BATTLE_NODE_KILLED"
BATTLE_ALIAS_POOL_KILLED = "BATTLE_ALIAS_POOL_KILLED"
BATTLE_SCORE = "BATTLE_SCORE"
BATTLE_LEAK = "BATTLE_LEAK"
BATTLE_GC_SHOCKWAVE = "BATTLE_GC_SHOCKWAVE"
BATTLE_SHOCK_HIT = "BATTLE_SHOCK_HIT"
BATTLE_GC_ERASED = "BATTLE_GC_ERASED"
BATTLE_CASCADE = "BATTLE_CASCADE"
BATTLE_ALIAS_EXPIRED = "BATTLE_ALIAS_EXPIRED"

# --- 敌人 ---
BATTLE_WARD = "BATTLE_WARD"
BATTLE_REINFORCEMENT = "BATTLE_REINFORCEMENT"
BATTLE_MINION_SPAWN = "BATTLE_MINION_SPAWN"
BATTLE_MELEE_TELEGRAPH = "BATTLE_MELEE_TELEGRAPH"
BATTLE_MELEE_WINDUP = "BATTLE_MELEE_WINDUP"
BATTLE_MELEE_HIT = "BATTLE_MELEE_HIT"
BATTLE_ENEMY_SHOT = "BATTLE_ENEMY_SHOT"
BATTLE_CYCLER_LINK = "BATTLE_CYCLER_LINK"
BATTLE_BOSS_EXPOSED = "BATTLE_BOSS_EXPOSED"
BATTLE_BOSS_RING = "BATTLE_BOSS_RING"
BATTLE_BOSS_PHASE = "BATTLE_BOSS_PHASE"
BATTLE_PYLON_DOWN = "BATTLE_PYLON_DOWN"
BATTLE_SHIELD_ABSORB = "BATTLE_SHIELD_ABSORB"
BATTLE_SHIELD_BREAK = "BATTLE_SHIELD_BREAK"
BATTLE_AUDIT = "BATTLE_AUDIT"
BATTLE_BAD_ACCESS = "BATTLE_BAD_ACCESS"

# --- 最终 BOSS 三阶段 ---
BATTLE_FINAL_PHASE_ENTERED = "BATTLE_FINAL_PHASE_ENTERED"
BATTLE_FINAL_P1_STATE_ENTERED = "BATTLE_FINAL_P1_STATE_ENTERED"
BATTLE_FINAL_MARKS_SPAWNED = "BATTLE_FINAL_MARKS_SPAWNED"
BATTLE_FINAL_CURSOR_SPAWNED = "BATTLE_FINAL_CURSOR_SPAWNED"
BATTLE_FINAL_ECHO_SPAWNED = "BATTLE_FINAL_ECHO_SPAWNED"
BATTLE_FINAL_ECHO_CLEARED = "BATTLE_FINAL_ECHO_CLEARED"
BATTLE_FINAL_P1_CLEARED = "BATTLE_FINAL_P1_CLEARED"
BATTLE_FINAL_PHASE_CHANGED = "BATTLE_FINAL_PHASE_CHANGED"
BATTLE_FINAL_BOSS_DEFEATED = "BATTLE_FINAL_BOSS_DEFEATED"
BATTLE_FINAL_MARK_DESTROYED = "BATTLE_FINAL_MARK_DESTROYED"
BATTLE_FINAL_BOSS_STUNNED = "BATTLE_FINAL_BOSS_STUNNED"
BATTLE_FINAL_ADDRESS_LINK = "BATTLE_FINAL_ADDRESS_LINK"
BATTLE_FINAL_SKILL = "BATTLE_FINAL_SKILL"
BATTLE_FINAL_WEAKENED = "BATTLE_FINAL_WEAKENED"

# --- 玩家与房间 ---
BATTLE_PLAYER_HURT = "BATTLE_PLAYER_HURT"
BATTLE_PLAYER_DIED = "BATTLE_PLAYER_DIED"
BATTLE_REDUNDANCY = "BATTLE_REDUNDANCY"
BATTLE_DASH = "BATTLE_DASH"
BATTLE_WRITE = "BATTLE_WRITE"
BATTLE_WRITE_HIT = "BATTLE_WRITE_HIT"
BATTLE_NECRO_BOMB = "BATTLE_NECRO_BOMB"
BATTLE_DEAD_CODE = "BATTLE_DEAD_CODE"
BATTLE_SLASH_TRAIL = "BATTLE_SLASH_TRAIL"
BATTLE_TARGET_PICK = "BATTLE_TARGET_PICK"
BATTLE_ROOM_CLEAR = "BATTLE_ROOM_CLEAR"

# --- DeepSeek 深度思考 ---
BATTLE_DEEPSEEK_READY = "BATTLE_DEEPSEEK_READY"
BATTLE_DEEPSEEK_STRIKE = "BATTLE_DEEPSEEK_STRIKE"

# --- 插件：运行层 / 事件 / 商店钩子（#260） ---
RUN_ROOM_CLEARED = "RUN_ROOM_CLEARED"
RUN_LAYER_STARTED = "RUN_LAYER_STARTED"
SHOP_OPENED = "SHOP_OPENED"
SHOP_PURCHASED = "SHOP_PURCHASED"
MAP_NODE_ENTERED = "MAP_NODE_ENTERED"
MAP_MERGE_PAID = "MAP_MERGE_PAID"
MAP_REVERT_PAID = "MAP_REVERT_PAID"
CARD_ADDED = "CARD_ADDED"
MAP_EVENT_ENTERED = "MAP_EVENT_ENTERED"
MAP_EVENT_FINISHED = "MAP_EVENT_FINISHED"

# --- 插件：表现事件（只给 UI / 音频监听；不参与规则结算） ---
PLUGIN_TRIGGERED = "PLUGIN_TRIGGERED"
PLUGIN_ACTIVATED = "PLUGIN_ACTIVATED"


class EventBus:
    """一场战斗内的同步事件总线。

    监听方按订阅顺序同步执行；发送方不会知道监听方是谁。
    """

    __slots__ = ("_subs", "strict")

    def __init__(self, strict=True):
        self._subs = {}
        self.strict = strict

    def subscribe(self, name, handler):
        self._subs.setdefault(name, []).append(handler)
        return handler

    def unsubscribe(self, name, handler):
        handlers = self._subs.get(name)
        if not handlers:
            return False
        try:
            handlers.remove(handler)
        except ValueError:
            return False
        if not handlers:
            self._subs.pop(name, None)
        return True

    def emit(self, name, **payload):
        """同步派发；返回本次快照中实际调用到的监听方数量。

        strict=True 时监听器异常向上抛（测试/开发用）；
        游戏内总线使用 strict=False，记录异常后继续派发，避免一个表现
        监听器把已经完成的战斗状态迁移打断。
        """
        handlers = tuple(self._subs.get(name, ()))
        if not handlers:
            return 0
        for handler in handlers:
            try:
                handler(payload)
            except Exception:
                if self.strict:
                    raise
                print(f"[event] listener failed: {name}", flush=True)
                traceback.print_exc()
        return len(handlers)

    def clear(self):
        self._subs.clear()

    def subscriber_count(self, name=None):
        if name is None:
            return sum(len(v) for v in self._subs.values())
        return len(self._subs.get(name, ()))

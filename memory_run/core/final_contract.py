# -*- coding: utf-8 -*-
"""最终BOSS P1 Mark 的代码接口与数据模型。

本模块只定义契约，不实现正式 Mark 状态机或 AI：
- 节点 kind / 标记槽位与角色 / 阶段与 P1 状态常量
- P1 默认布局与配置模板
- Battle.final_state 使用的 FinalBossState / FinalMarkState
- RunState.final_debt 使用的 FinalDebt / FinalDebtRecord

事件名见 Issue #172；按 docs/EVENT_NAMING.md 约束，实现 PR 在真正
emit/subscribe 时再把事件注册进 memory_run/events.py。
"""
from dataclasses import dataclass, field


# ---------------------------------------------------------------- 节点 kind
FINAL_BOSS_KIND = "RUNTIME_FINAL"
FINAL_MARK_KIND = "FINAL_MARK"
FINAL_CURSOR_KIND = "FINAL_CURSOR"

# ---------------------------------------------------------------- 阶段与 P1 状态
FINAL_PHASE_MARK = "mark"
FINAL_PHASE_SWEEP = "sweep"
FINAL_PHASE_COMPACT = "compact"
FINAL_PHASES = (FINAL_PHASE_MARK, FINAL_PHASE_SWEEP, FINAL_PHASE_COMPACT)

FINAL_P1_IDLE = "idle"
FINAL_P1_PROJECTION = "projection"
FINAL_P1_SUMMON_MARKS = "summon_marks"
FINAL_P1_CLEAR_ECHOES = "clear_echoes"
FINAL_P1_CLEARED = "cleared"
FINAL_P1_STATES = (
    FINAL_P1_IDLE,
    FINAL_P1_PROJECTION,
    FINAL_P1_SUMMON_MARKS,
    FINAL_P1_CLEAR_ECHOES,
    FINAL_P1_CLEARED,
)

# ---------------------------------------------------------------- 四标记
FINAL_MARK_SLOTS = ("top", "bottom", "left", "right")
FINAL_MARK_ROLES = ("REFILL", "WRITE_PROTECT", "SHORT_SPAWN", "OVERCLOCK")
FINAL_MARK_ROLE_CN = {
    "REFILL": "回血",
    "WRITE_PROTECT": "防御",
    "SHORT_SPAWN": "召唤",
    "OVERCLOCK": "攻击",
}

# 占位 HP：100 HP = 1 格；P1 阶段标记休眠，P3 才使用 HP 规则。
FINAL_MARK_UNIT_HP = 100.0
FINAL_MARK_UNITS = {
    "REFILL": 4,
    "WRITE_PROTECT": 2,
    "SHORT_SPAWN": 2,
    "OVERCLOCK": 2,
}
FINAL_MARK_MAX_HP = {
    role: units * FINAL_MARK_UNIT_HP for role, units in FINAL_MARK_UNITS.items()
}

# 归一化 PLAY 坐标。P1/P2/P3 共用同一组固定位置。
FINAL_MARK_LAYOUT = {
    "top": {"role": "REFILL", "p": (0.50, 0.34)},
    "bottom": {"role": "WRITE_PROTECT", "p": (0.50, 0.72)},
    "left": {"role": "SHORT_SPAWN", "p": (0.18, 0.53)},
    "right": {"role": "OVERCLOCK", "p": (0.82, 0.53)},
}
FINAL_BOSS_DEFAULT_POS = (0.50, 0.53)
FINAL_CURSOR_DEFAULT_POS = (0.50, 0.82)

FINAL_ECHO_CAPS = {"normal": 6, "elite": 4}

# P1 阶段 Boss 投影不可选中/不可伤害；这些标志供 B 读取，A 实现负责写入。
FINAL_BOSS_DATA_KEYS = (
    "final_boss",
    "final_phase",
    "final_p1_state",
)
FINAL_MARK_DATA_KEYS = (
    "final_slot",
    "final_role",
    "final_mark",
    "final_hp",
    "final_max_hp",
)
FINAL_CURSOR_DATA_KEYS = ("final_cursor",)
FINAL_ECHO_DATA_KEYS = ("final_echo_source", "final_echo_elite")

# 债务来源
FINAL_DEBT_UNVISITED = "unvisited"
FINAL_DEBT_DAMAGE_KILLED = "damage_killed"
FINAL_DEBT_SOURCES = (FINAL_DEBT_UNVISITED, FINAL_DEBT_DAMAGE_KILLED)


def marked_enemy_debt_id(battle_id, level_node_id):
    """跨战斗稳定的被标记敌人 ID：地图 commit + 关卡内节点 id。"""
    return "%s:%s" % (battle_id, level_node_id)


# ---------------------------------------------------------------- P1 配置模板
def default_final_mark_states():
    """返回默认四标记状态（仅数据模板，不创建 graph 节点）。"""
    return {
        slot: FinalMarkState(
            slot=slot,
            role=spec["role"],
            hp=FINAL_MARK_MAX_HP[spec["role"]],
            max_hp=FINAL_MARK_MAX_HP[spec["role"]],
        )
        for slot, spec in FINAL_MARK_LAYOUT.items()
    }


def default_final_p1_config():
    """给 C 的 P1 遭遇配置模板；字段名即接口契约。"""
    return {
        "boss": {
            "id": "runtime_final",
            "kind": FINAL_BOSS_KIND,
            "p": list(FINAL_BOSS_DEFAULT_POS),
        },
        "marks": [
            {
                "id": "final_mark_%s" % slot,
                "kind": FINAL_MARK_KIND,
                "slot": slot,
                "role": spec["role"],
                "p": list(spec["p"]),
            }
            for slot, spec in FINAL_MARK_LAYOUT.items()
        ],
        "cursor": {
            "id": "final_cursor",
            "kind": FINAL_CURSOR_KIND,
            "p": list(FINAL_CURSOR_DEFAULT_POS),
        },
        "echo_caps": dict(FINAL_ECHO_CAPS),
    }


# ---------------------------------------------------------------- 状态模型
@dataclass
class FinalMarkState:
    slot: str
    role: str
    node_id: str = ""
    hp: float = 0.0
    max_hp: float = 0.0
    linked: bool = False
    protected: bool = False
    alive: bool = True
    # 供 HUD 直接读取的稳定运行时字段（与 node.data 同源）。
    final_lockout: float = 0.0
    final_mark_iframe: float = 0.0
    final_refill_protocol: float = 0.0
    final_refill_used: bool = False
    final_destroyed: bool = False

    def to_dict(self):
        return {
            "slot": self.slot,
            "role": self.role,
            "node_id": self.node_id,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "linked": self.linked,
            "protected": self.protected,
            "alive": self.alive,
            "final_lockout": self.final_lockout,
            "final_mark_iframe": self.final_mark_iframe,
            "final_refill_protocol": self.final_refill_protocol,
            "final_refill_used": self.final_refill_used,
            "final_destroyed": self.final_destroyed,
        }


@dataclass
class FinalBossState:
    active: bool = False
    phase: str = FINAL_PHASE_MARK
    p1_state: str = FINAL_P1_IDLE
    marks: dict = field(default_factory=dict)
    cursor_id: str = ""
    echo_ids: list = field(default_factory=list)
    # P1 阶段时钟：state 进入时刻 + 持续时间；duration<=0 表示没有固定结束点。
    p1_state_started: float = 0.0
    p1_state_duration: float = 0.0
    p1_state_ends: float = 0.0
    p1_state_next: str = ""
    # 当前技能的预警契约；无技能时为空 dict。
    warning: dict = field(default_factory=dict)
    # 已归零、正飞向 Boss 的标记碎块；到点扣血后从列表移除。
    mark_collisions: list = field(default_factory=list)
    # HUD 可直接展示的汇总值。
    debt_count: int = 0
    linked_mark_count: int = 0
    boss_shield_mult: float = 1.0

    def to_dict(self):
        return {
            "active": self.active,
            "phase": self.phase,
            "p1_state": self.p1_state,
            "marks": {slot: mark.to_dict() for slot, mark in self.marks.items()},
            "cursor_id": self.cursor_id,
            "echo_ids": list(self.echo_ids),
            "p1_state_started": self.p1_state_started,
            "p1_state_duration": self.p1_state_duration,
            "p1_state_ends": self.p1_state_ends,
            "p1_state_next": self.p1_state_next,
            "warning": dict(self.warning),
            "mark_collisions": [dict(c) for c in self.mark_collisions],
            "debt_count": self.debt_count,
            "linked_mark_count": self.linked_mark_count,
            "boss_shield_mult": self.boss_shield_mult,
        }


@dataclass
class FinalDebtRecord:
    node_id: str
    kind: str
    source: str
    elite: bool = False
    visited: bool = False
    cleared: bool = False
    echo_allowed: bool = True
    battle_id: str = ""

    def to_dict(self):
        return {
            "node_id": self.node_id,
            "kind": self.kind,
            "source": self.source,
            "elite": self.elite,
            "visited": self.visited,
            "cleared": self.cleared,
            "echo_allowed": self.echo_allowed,
            "battle_id": self.battle_id,
        }


@dataclass
class FinalDebt:
    """跨战斗的标记债务记录；最终 Mark 回声从这里取候选。"""
    records: list = field(default_factory=list)

    def _record(self, node_id, kind, source, elite=False, visited=False,
                battle_id="", echo_allowed=True):
        if source not in FINAL_DEBT_SOURCES:
            raise ValueError("unknown final debt source: %r" % (source,))
        for record in self.records:
            if record.node_id == node_id and record.source == source:
                return record
        record = FinalDebtRecord(
            node_id=node_id, kind=kind, source=source, elite=bool(elite),
            visited=bool(visited), battle_id=battle_id,
            echo_allowed=bool(echo_allowed),
        )
        self.records.append(record)
        return record

    def record_unvisited(self, node_id, kind, elite=False, battle_id="",
                         echo_allowed=True):
        """记录未访问战斗节点中的被标记对象（visited=False）。"""
        return self._record(node_id, kind, FINAL_DEBT_UNVISITED,
                            elite=elite, visited=False, battle_id=battle_id,
                            echo_allowed=echo_allowed)

    def record_damage_killed(self, node_id, kind, elite=False, battle_id="",
                             echo_allowed=True):
        """记录已访问但被伤害击杀、未干净回收的标记对象。"""
        return self._record(node_id, kind, FINAL_DEBT_DAMAGE_KILLED,
                            elite=elite, visited=True, battle_id=battle_id,
                            echo_allowed=echo_allowed)

    def mark_cleared(self, node_id):
        """标记被 CUT/GC 干净回收；返回被更新的记录数。"""
        count = 0
        for record in self.records:
            if record.node_id == node_id and not record.cleared:
                record.cleared = True
                count += 1
        return count

    def unresolved_count(self):
        return sum(1 for r in self.records
                   if not r.cleared and r.echo_allowed)

    def echo_candidates(self, normal_limit=None, elite_limit=None, rng=None):
        """返回回声候选：优先挑选「伤害击杀未断链回收」的被标记敌人，其次补未访问债务；按局内随机顺序抽取避免每次固定。"""
        if normal_limit is None:
            normal_limit = FINAL_ECHO_CAPS["normal"]
        if elite_limit is None:
            elite_limit = FINAL_ECHO_CAPS["elite"]
        pool = [r for r in self.records
                if not r.cleared and r.echo_allowed]
        # 优先度：真正被玩家伤害击杀（未通过断链回收）的债务 > 未访问节点的债务
        dmg_killed = [r for r in pool if r.source == FINAL_DEBT_DAMAGE_KILLED]
        unvisited = [r for r in pool if r.source != FINAL_DEBT_DAMAGE_KILLED]
        if rng is not None:
            rng.shuffle(dmg_killed)
            rng.shuffle(unvisited)
        ordered = dmg_killed + unvisited
        elites = [r for r in ordered if r.elite][:max(0, int(elite_limit))]
        normals = [r for r in ordered if not r.elite][:max(0, int(normal_limit))]
        return elites + normals

    def snapshot(self):
        return [record.to_dict() for record in self.records]

    @classmethod
    def from_snapshot(cls, records):
        """从 ``snapshot()`` / 存档里的列表恢复，忽略损坏或旧格式项。"""
        out = cls()
        if not isinstance(records, (list, tuple)):
            return out
        for raw in records:
            if not isinstance(raw, dict):
                continue
            source = raw.get("source")
            if source not in FINAL_DEBT_SOURCES:
                continue
            node_id = raw.get("node_id")
            kind = raw.get("kind")
            if not isinstance(node_id, str) or not node_id:
                continue
            if not isinstance(kind, str) or not kind:
                continue
            out.records.append(FinalDebtRecord(
                node_id=node_id, kind=kind, source=source,
                elite=bool(raw.get("elite", False)),
                visited=bool(raw.get("visited", False)),
                cleared=bool(raw.get("cleared", False)),
                echo_allowed=bool(raw.get("echo_allowed", True)),
                battle_id=str(raw.get("battle_id", "")),
            ))
        return out

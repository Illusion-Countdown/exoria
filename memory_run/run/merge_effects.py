# -*- coding: utf-8 -*-
"""Git 分支合并（MERGE）随机效应池与合并冲突（Merge Conflict）规则。

纯数据 + 纯运行态逻辑，不依赖 battle / ui，方便测试与跨房持久化。
设计原则：
- 每次 MERGE 必然掷出 1 条清晰明了的正面「合并效应」（5 选 1）；
- 伴随 35% 概率触发 1 条轻度「合并冲突」（3 选 1）；
- 即时类效果（碎片 / 回血修格 / 扣血 / 坏死格）在合并瞬间结算；
- 战斗类效果（护盾 / WORK 上限 / WRITE 伤害 / 开局 WORK 占用）挂入
  ``run.pending_merge_buffs``，在玩家进入下一场战斗时自动生效并清空，
  保证即便是合并到商店或事件房也不会浪费收益。
"""
import copy

CONFLICT_CHANCE = 0.35

MERGE_BUFF_POOL = (
    {
        "id": "CACHE_SHIELD",
        "name": "同步护盾",
        "kind": "battle",
        "shield": 16.0,
        "summary": "下场战斗开场 +16 护盾",
    },
    {
        "id": "WORK_BURST",
        "name": "并行算力",
        "kind": "battle",
        "work_cap_bonus": 2,
        "extra_draw": 1,
        "summary": "下场战斗 WORK 上限 +2，开局多抽 1 张牌",
    },
    {
        "id": "SHARD_BOUNTY",
        "name": "碎片合流",
        "kind": "instant",
        "shards": 4,
        "summary": "立刻获得 +4 碎片",
    },
    {
        "id": "PATCH_HEAL",
        "name": "热修补丁",
        "kind": "instant",
        "heal": 12,
        "repair_dead": 1,
        "fallback_shards": 2,
        "summary": "立刻恢复 +12 HP，并修 1 个坏死格（无坏死格则 +2 碎片）",
    },
    {
        "id": "OVERCLOCK_WRITE",
        "name": "写入超频",
        "kind": "battle",
        "write_bonus": 4.0,
        "speed_bonus": 18.0,
        "summary": "下场战斗 WRITE 伤害 +4、移速 +18",
    },
)

MERGE_CONFLICT_POOL = (
    {
        "id": "CONFLICT_LEAK",
        "name": "指针冲突",
        "kind": "instant",
        "hp_loss": 6,
        "summary": "合并冲突：立刻失去 6 HP（最低留 1 点）",
    },
    {
        "id": "CONFLICT_DIRTY",
        "name": "脏页残留",
        "kind": "instant",
        "add_dead": 1,
        "fallback_hp_loss": 5,
        "summary": "合并冲突：产生 1 个坏死格（无空位则失 5 HP）",
    },
    {
        "id": "CONFLICT_OVERHEAD",
        "name": "校验开销",
        "kind": "battle",
        "start_work_used": 2.0,
        "summary": "合并冲突：下场战斗开局先占用 2 点 WORK",
    },
)

BUFF_BY_ID = {item["id"]: item for item in MERGE_BUFF_POOL}
CONFLICT_BY_ID = {item["id"]: item for item in MERGE_CONFLICT_POOL}


def roll_merge_outcome(rng, conflict_chance=CONFLICT_CHANCE):
    """按给定 rng 掷出本次 MERGE 的正面效应与可选冲突。"""
    buff = copy.deepcopy(rng.choice(MERGE_BUFF_POOL))
    conflict = None
    if rng.random() < float(conflict_chance):
        conflict = copy.deepcopy(rng.choice(MERGE_CONFLICT_POOL))
    return {
        "buff": buff,
        "conflict": conflict,
    }


def apply_merge_outcome(run, outcome, target_cid=None):
    """将一次 MERGE 的结果应用到 RunState，返回面向玩家的一句话摘要。"""
    if not isinstance(outcome, dict) or run is None:
        return ""
    buff = outcome.get("buff") or {}
    conflict = outcome.get("conflict")
    pending = getattr(run, "pending_merge_buffs", None)
    if not isinstance(pending, list):
        pending = []
        run.pending_merge_buffs = pending

    parts = []
    bid = buff.get("id")
    bname = buff.get("name") or "合并校验"
    if buff.get("kind") == "instant":
        if bid == "SHARD_BOUNTY":
            gain = int(buff.get("shards", 4))
            run.shards = int(run.shards) + gain
            parts.append("【%s】+%d 碎片" % (bname, gain))
        elif bid == "PATCH_HEAL":
            heal = int(buff.get("heal", 12))
            old_hp = float(run.hp)
            run.hp = min(float(run.max_hp), old_hp + heal)
            actual_heal = int(round(run.hp - old_hp))
            repaired = 0
            dead = getattr(run.deck.grid, "dead", None)
            if dead:
                for cell in list(dead)[:int(buff.get("repair_dead", 1))]:
                    dead.discard(cell)
                    repaired += 1
            if repaired > 0:
                parts.append("【%s】回血 +%d、修复 %d 坏死格" % (bname, actual_heal, repaired))
            else:
                fb = int(buff.get("fallback_shards", 2))
                run.shards = int(run.shards) + fb
                parts.append("【%s】回血 +%d、额外 +%d 碎片" % (bname, actual_heal, fb))
        else:
            parts.append("【%s】%s" % (bname, buff.get("summary", "")))
    elif buff.get("kind") == "battle":
        entry = copy.deepcopy(buff)
        entry["role"] = "buff"
        if target_cid:
            entry["source_cid"] = str(target_cid)
        pending.append(entry)
        parts.append("【%s】%s" % (bname, buff.get("summary", "")))

    if isinstance(conflict, dict):
        cid = conflict.get("id")
        cname = conflict.get("name") or "合并冲突"
        if conflict.get("kind") == "instant":
            if cid == "CONFLICT_LEAK":
                loss = int(conflict.get("hp_loss", 6))
                old_hp = float(run.hp)
                run.hp = max(1.0, old_hp - loss)
                actual = int(round(old_hp - run.hp))
                parts.append("冲突「%s」-%d HP" % (cname, actual))
            elif cid == "CONFLICT_DIRTY":
                added = run.add_dead_cells(int(conflict.get("add_dead", 1)))
                if added > 0:
                    parts.append("冲突「%s」+%d 坏死格" % (cname, added))
                else:
                    loss = int(conflict.get("fallback_hp_loss", 5))
                    old_hp = float(run.hp)
                    run.hp = max(1.0, old_hp - loss)
                    parts.append("冲突「%s」-%d HP" % (cname, int(round(old_hp - run.hp))))
        elif conflict.get("kind") == "battle":
            entry = copy.deepcopy(conflict)
            entry["role"] = "conflict"
            if target_cid:
                entry["source_cid"] = str(target_cid)
            pending.append(entry)
            parts.append("冲突「%s」下场开局占用 %d WORK"
                         % (cname, int(round(float(conflict.get("start_work_used", 2.0))))))

    return " · ".join(p for p in parts if p)


def format_outcome_lines(outcome):
    """返回用于在地图节点预览面板展示的短文案列表 [(label, text, is_conflict), ...]。"""
    if not isinstance(outcome, dict):
        return []
    out = []
    buff = outcome.get("buff")
    if isinstance(buff, dict):
        out.append((
            "合并效应 · %s" % (buff.get("name") or "校验"),
            str(buff.get("summary") or ""),
            False,
        ))
    conflict = outcome.get("conflict")
    if isinstance(conflict, dict):
        out.append((
            "合并冲突 · %s" % (conflict.get("name") or "冲突"),
            str(conflict.get("summary") or ""),
            True,
        ))
    return out

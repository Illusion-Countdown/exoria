# -*- coding: utf-8 -*-
"""插件系统运行时（Issue #260）。

设计见 ``docs/PLUGIN_SYSTEM.md`` v0.2。本模块负责：

- 插件架（``RunState.plugins``）、可变容量（``RunState.plugin_capacity``）；
- 安装 / 卸载 / 替换 / 战斗外换位事务；
- 复制插件（``copy: previous``）的完整有效规则解析；
- 套装三件组件 → 结果插件的自动合成与候选池移除；
- 触发调度（passive / active / battle / out_of_battle / event / time / condition）；
- 条件、次数、冷却、重入与队列保护；
- 常驻修正的「先加后乘」聚合；
- 战斗外 / 事件钩子与表现事件名。

规则效果由运行时直接执行；表现事件只供 UI / 音频监听。战斗层（A）在
确定性结算点调用 :func:`dispatch_hook` / :func:`tick_time` /
:func:`check_conditions`，并通过 ``host`` 提供伤害等即时效果接口。
"""
import copy
import json
import math
from collections import deque
from pathlib import Path

PLUGIN_CAPACITY_START = 3

TRIGGER_TYPES = (
    "passive", "active", "battle", "out_of_battle", "event", "time", "condition",
)
EFFECT_TYPES = (
    "stat", "movement", "buff", "damage", "heal", "repair_dead", "add_dead",
    "grant_card", "upgrade_card", "remove_card", "currency",
    "currency_percent", "ui_flag", "grant_plugin",
    "grant_overclock", "grant_shield", "refund_work", "apply_dangling",
)
PASSIVE_EFFECT_TYPES = ("stat", "movement", "ui_flag")
STAT_KEYS = (
    "write_damage", "card_damage", "all_damage", "max_hp", "speed",
    "hand_limit", "memory_capacity", "card_work_cost", "card_uses",
    "shop_price", "merge_cost", "revert_cost", "dodge_chance",
    "atk", "crit_rate", "crit_dmg",
    "work_regen_rate", "event_rarity_bonus", "anomaly_crit_bonus",
    "shop_free_refresh", "shard_damage_pct",
)
CONDITION_KEYS = (
    "hp_pct", "hp", "quality", "dead_cells", "shards", "gop", "hand_size",
    "card_key", "card_archetype", "enemy_kind", "hit", "cost_hp", "event_id",
    "installed_count",
)
PLUGIN_ARCHETYPES = ("gc", "write", "quality", "control")
CONDITION_OPS = ("lt", "lte", "gt", "gte", "eq", "ne", "in")
CURRENCIES = ("shards", "gop")
DAMAGE_TARGETS = ("nearest", "random_hostile", "all_hostiles",
                  "trigger_target", "enemy_kind")
USE_SCOPES = ("battle", "layer", "run")
SET_PART_IDS = ("A", "B", "C")

# 与 memory_run.events 中的常量保持一致；run 层按分层规则不能 import events，
# 这里用集合保存钩子白名单（由 plugin_runtime_test 校验同步）。
BATTLE_HOOKS = {
    "BATTLE_DECK_ONLINE", "BATTLE_CARD_CAST", "BATTLE_WRITE_HIT",
    "BATTLE_CRIT_HIT", "BATTLE_NODE_KILLED", "BATTLE_PLAYER_HURT",
    "BATTLE_GC_SHOCKWAVE", "BATTLE_ROOM_CLEAR",
}
RUN_HOOKS = {
    "RUN_ROOM_CLEARED", "RUN_LAYER_STARTED", "SHOP_OPENED",
    "SHOP_PURCHASED", "MAP_NODE_ENTERED", "MAP_MERGE_PAID",
    "MAP_REVERT_PAID", "CARD_ADDED",
}
EVENT_HOOKS = {"MAP_EVENT_ENTERED", "MAP_EVENT_FINISHED"}
ALL_HOOKS = BATTLE_HOOKS | RUN_HOOKS | EVENT_HOOKS

DEFAULT_CATALOG_PATH = (Path(__file__).resolve().parent.parent
                        / "content" / "plugins" / "plugins.json")


class PluginError(ValueError):
    """插件数据或插件操作不合法。"""


# ---------------------------------------------------------------- catalog
def _is_num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_text(value):
    return isinstance(value, str) and bool(value.strip())


def _validate_when(when, where, errors):
    if when is None:
        return
    if not isinstance(when, dict):
        errors.append("%s.when 必须是对象" % where)
        return
    for key, spec in when.items():
        if key not in CONDITION_KEYS:
            errors.append("%s.when 未知条件键: %s" % (where, key))
        if not isinstance(spec, dict):
            errors.append("%s.when.%s 必须是 {op: value}" % (where, key))
            continue
        if not spec:
            errors.append("%s.when.%s 不能为空" % (where, key))
        for op in spec:
            if op not in CONDITION_OPS:
                errors.append("%s.when.%s 未知比较符: %s" % (where, key, op))


def _validate_effect(effect, where, errors, passive_ok):
    if not isinstance(effect, dict):
        errors.append("%s 必须是对象" % where)
        return
    etype = effect.get("type")
    if etype not in EFFECT_TYPES:
        errors.append("%s.type 未注册: %r" % (where, etype))
        return
    if passive_ok and etype not in PASSIVE_EFFECT_TYPES:
        errors.append("%s passive 只允许 stat / movement / ui_flag" % where)
    if not passive_ok and etype in PASSIVE_EFFECT_TYPES:
        errors.append("%s 非 passive 片段不能使用 %s" % (where, etype))

    if etype == "stat":
        if effect.get("stat") not in STAT_KEYS:
            errors.append("%s.stat 不在白名单: %r" % (where, effect.get("stat")))
        if effect.get("op") not in ("add", "mul"):
            errors.append("%s.op 必须是 add / mul" % where)
        if not _is_num(effect.get("value")):
            errors.append("%s.value 必须是数值" % where)
        _validate_when(effect.get("when"), where, errors)
    elif etype == "movement":
        if effect.get("mode", "auto_patrol") != "auto_patrol":
            errors.append("%s.mode 只支持 auto_patrol" % where)
        for key in ("speed_scale", "band_design_px"):
            if key in effect and not _is_num(effect[key]):
                errors.append("%s.%s 必须是数值" % (where, key))
    elif etype == "buff":
        if effect.get("stat") not in STAT_KEYS:
            errors.append("%s.stat 不在白名单: %r" % (where, effect.get("stat")))
        if effect.get("op") not in ("add", "mul"):
            errors.append("%s.op 必须是 add / mul" % where)
        if not _is_num(effect.get("value")):
            errors.append("%s.value 必须是数值" % where)
        if effect.get("consume_on") is not None and \
                effect.get("consume_on") not in ALL_HOOKS:
            errors.append("%s.consume_on 不是已注册钩子" % where)
        if "stack_max" in effect and (
                not isinstance(effect["stack_max"], int)
                or effect["stack_max"] < 1):
            errors.append("%s.stack_max 必须是正整数" % where)
        if "duration_s" in effect and (
                not _is_num(effect["duration_s"])
                or effect["duration_s"] < 0):
            errors.append("%s.duration_s 必须是非负数值" % where)
    elif etype == "damage":
        if effect.get("target") not in DAMAGE_TARGETS:
            errors.append("%s.target 不合法: %r" % (where, effect.get("target")))
        if not _is_num(effect.get("amount")):
            errors.append("%s.amount 必须是数值" % where)
    elif etype in ("heal", "repair_dead", "add_dead"):
        key = "amount" if etype == "heal" else "count"
        if not _is_num(effect.get(key)):
            errors.append("%s.%s 必须是数值" % (where, key))
    elif etype in ("grant_card", "upgrade_card", "remove_card"):
        if "key" in effect and not _is_text(effect.get("key")):
            errors.append("%s.key 必须是非空字符串" % where)
    elif etype == "currency":
        if effect.get("currency") not in CURRENCIES:
            errors.append("%s.currency 必须是 shards / gop" % where)
        if not _is_num(effect.get("amount")):
            errors.append("%s.amount 必须是数值" % where)
    elif etype == "currency_percent":
        if effect.get("currency") not in CURRENCIES:
            errors.append("%s.currency 必须是 shards / gop" % where)
        if not _is_num(effect.get("percent")):
            errors.append("%s.percent 必须是数值" % where)
    elif etype == "ui_flag":
        if not _is_text(effect.get("key")):
            errors.append("%s.key 必须是非空字符串" % where)
        if "value" not in effect:
            errors.append("%s.value 必填" % where)
    elif etype == "grant_plugin":
        if not _is_text(effect.get("id")) and not _is_text(effect.get("pool")):
            errors.append("%s 需要 id 或 pool" % where)
    elif etype == "grant_overclock":
        if not _is_num(effect.get("stacks", 1)) or effect.get("stacks", 1) <= 0:
            errors.append("%s.stacks 必须是正数值" % where)
        if "dur" in effect and (not _is_num(effect.get("dur")) or effect.get("dur") <= 0):
            errors.append("%s.dur 必须是正数值" % where)
    elif etype == "grant_shield":
        if not _is_num(effect.get("amount")) or effect.get("amount", 0) <= 0:
            errors.append("%s.amount 必须是正数值" % where)
        if "dur" in effect and (not _is_num(effect.get("dur")) or effect.get("dur") <= 0):
            errors.append("%s.dur 必须是正数值" % where)
    elif etype == "refund_work":
        if not _is_num(effect.get("amount")) or effect.get("amount", 0) <= 0:
            errors.append("%s.amount 必须是正数值" % where)
    elif etype == "apply_dangling":
        if effect.get("target") not in DAMAGE_TARGETS:
            errors.append("%s.target 不合法: %r" % (where, effect.get("target")))
        for key in ("dur", "bonus", "burst"):
            if key in effect and not _is_num(effect.get(key)):
                errors.append("%s.%s 必须是数值" % (where, key))


def _validate_trigger(trigger, where, errors):
    if not isinstance(trigger, dict):
        errors.append("%s 必须是对象" % where)
        return
    ttype = trigger.get("type")
    if ttype not in TRIGGER_TYPES:
        errors.append("%s.type 未注册: %r" % (where, ttype))
        return

    effects = trigger.get("effects")
    if not isinstance(effects, list) or not effects:
        errors.append("%s.effects 必须是非空数组" % where)
        effects = []
    for i, effect in enumerate(effects):
        _validate_effect(effect, "%s.effects[%d]" % (where, i), errors,
                         ttype == "passive")

    if ttype == "passive":
        if "uses" in trigger or "cooldown_s" in trigger:
            errors.append("%s passive 不允许 uses / cooldown_s" % where)
    if "uses" in trigger:
        uses = trigger["uses"]
        if not isinstance(uses, dict):
            errors.append("%s.uses 必须是对象" % where)
        else:
            if not isinstance(uses.get("max"), int) or uses.get("max", 0) < 1:
                errors.append("%s.uses.max 必须是正整数" % where)
            if uses.get("per") not in USE_SCOPES:
                errors.append("%s.uses.per 必须是 battle / layer / run" % where)
    if "cooldown_s" in trigger:
        if not _is_num(trigger.get("cooldown_s")) or trigger.get("cooldown_s", 0) < 0:
            errors.append("%s.cooldown_s 必须是非负数值" % where)

    _validate_when(trigger.get("when"), where, errors)

    if ttype == "active":
        has_uses = "uses" in trigger
        has_cd = _is_num(trigger.get("cooldown_s")) and trigger.get("cooldown_s", 0) > 0
        if not (has_uses or has_cd):
            errors.append("%s active 必须配置 uses 或正数 cooldown_s" % where)
        if trigger.get("scene") not in (None, "battle"):
            errors.append("%s.scene 只允许 battle" % where)
    elif ttype == "time":
        if not _is_num(trigger.get("every_s")) or trigger.get("every_s", 0) <= 0:
            errors.append("%s time 必须有 every_s > 0" % where)
    elif ttype == "condition":
        if "uses" not in trigger:
            errors.append("%s condition 必须显式配置 uses" % where)
    elif ttype == "battle":
        if trigger.get("on") not in BATTLE_HOOKS:
            errors.append("%s.on 不是已注册战斗钩子: %r"
                          % (where, trigger.get("on")))
    elif ttype == "out_of_battle":
        if trigger.get("on") not in RUN_HOOKS:
            errors.append("%s.on 不是已注册运行层钩子: %r"
                          % (where, trigger.get("on")))
    elif ttype == "event":
        if trigger.get("on") not in EVENT_HOOKS:
            errors.append("%s.on 不是已注册事件钩子: %r"
                          % (where, trigger.get("on")))


def _has_slots(value):
    if isinstance(value, dict):
        if "slots" in value:
            return True
        return any(_has_slots(v) for v in value.values())
    if isinstance(value, list):
        return any(_has_slots(v) for v in value)
    return False


def validate_catalog(data):
    """返回 catalog 的错误列表（空列表表示合法）。"""
    errors = []
    if not isinstance(data, dict):
        return ["插件 catalog 必须是 JSON 对象"]
    plugins = data.get("plugins")
    sets = data.get("sets", [])
    if not isinstance(plugins, list):
        errors.append("plugins 必须是数组")
        plugins = []
    if not isinstance(sets, list):
        errors.append("sets 必须是数组")
        sets = []

    seen = set()
    sets_by_id = {}
    for i, s in enumerate(sets):
        where = "sets[%d]" % i
        if not isinstance(s, dict):
            errors.append("%s 必须是对象" % where)
            continue
        sid = s.get("id")
        if not _is_text(sid):
            errors.append("%s.id 必须是非空字符串" % where)
        elif sid in sets_by_id:
            errors.append("set id 重复: %s" % sid)
        else:
            sets_by_id[sid] = s
        components = s.get("components")
        if not isinstance(components, list) or len(components) != 3:
            errors.append("%s.components 必须正好 3 个组件" % where)
        elif len(set(components)) != len(components):
            errors.append("%s.components 不能重复" % where)
        if not _is_text(s.get("result")):
            errors.append("%s.result 必须是非空字符串" % where)

    plugin_ids = set()
    for i, p in enumerate(plugins):
        where = "plugins[%d]" % i
        if not isinstance(p, dict):
            errors.append("%s 必须是对象" % where)
            continue
        pid = p.get("id")
        if not _is_text(pid) or not pid.startswith("PLG_"):
            errors.append("%s.id 必须是 PLG_* 非空字符串" % where)
        elif pid in plugin_ids:
            errors.append("plugin id 重复: %s" % pid)
        else:
            plugin_ids.add(pid)
        if not _is_text(p.get("name")):
            errors.append("%s.name 必须是非空字符串" % where)
        if not _is_text(p.get("desc")):
            errors.append("%s.desc 必须是非空字符串" % where)
        if p.get("rarity") not in (0, 1, 2):
            errors.append("%s.rarity 必须是 0/1/2" % where)
        if p.get("archetype") is not None and p.get("archetype") not in PLUGIN_ARCHETYPES:
            errors.append("%s.archetype 不合法: %r" % (where, p.get("archetype")))
        if _has_slots(p):
            errors.append("%s 不允许 slots 字段" % where)

        if p.get("copy") is not None:
            if p.get("copy") != "previous":
                errors.append("%s.copy 只允许 previous" % where)
            if p.get("triggers"):
                errors.append("%s 复制插件不能带 triggers" % where)
            if any(k in p for k in ("set", "set_part", "synthesis_only")):
                errors.append("%s 复制插件不能带套装字段" % where)
            continue

        triggers = p.get("triggers")
        if not isinstance(triggers, list) or not (1 <= len(triggers) <= 2):
            errors.append("%s.triggers 必须是 1–2 段的数组" % where)
            triggers = triggers if isinstance(triggers, list) else []
        for j, trigger in enumerate(triggers):
            _validate_trigger(trigger, "%s.triggers[%d]" % (where, j), errors)
        if p.get("set_part") is not None and p.get("set_part") not in SET_PART_IDS:
            errors.append("%s.set_part 必须是 A/B/C" % where)
        if p.get("set") is not None and not _is_text(p.get("set")):
            errors.append("%s.set 必须是非空字符串" % where)

    for sid, s in sets_by_id.items():
        components = s.get("components") if isinstance(s.get("components"), list) else []
        for cid in components:
            if cid not in plugin_ids:
                errors.append("set %s 的组件不存在: %s" % (sid, cid))
        result = s.get("result")
        if result and result not in plugin_ids:
            errors.append("set %s 的结果不存在: %s" % (sid, result))
        if result and isinstance(result, str):
            rp = next((p for p in plugins if isinstance(p, dict)
                       and p.get("id") == result), None)
            if rp is not None and not rp.get("synthesis_only"):
                errors.append("set %s 的结果必须 synthesis_only" % sid)
    return errors


class PluginCatalog:
    """已解析的插件定义 + 套装配方 + 池。"""

    def __init__(self, data=None):
        data = copy.deepcopy(data) if isinstance(data, dict) else {}
        self.data = data
        self.plugins = {}
        for p in data.get("plugins", []) if isinstance(data.get("plugins"), list) else []:
            if isinstance(p, dict) and _is_text(p.get("id")):
                self.plugins[p["id"]] = p
        self.sets = {}
        for s in data.get("sets", []) if isinstance(data.get("sets"), list) else []:
            if isinstance(s, dict) and _is_text(s.get("id")):
                self.sets[s["id"]] = s
        self.pools = data.get("pools") if isinstance(data.get("pools"), dict) else {}

    @classmethod
    def load(cls, path=None):
        global _DEFAULT_CATALOG
        if path is None and _DEFAULT_CATALOG is not None:
            return _DEFAULT_CATALOG
        target = Path(path) if path is not None else DEFAULT_CATALOG_PATH
        if not target.is_file():
            return cls({"schema": 2, "plugins": [], "sets": []})
        if path is not None:
            try:
                key = str(target.resolve())
                mtime = target.stat().st_mtime_ns
            except OSError:
                key, mtime = str(target), None
            cached = _CATALOG_CACHE.get(key)
            if cached is not None and cached[0] == mtime:
                return cached[1]
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise PluginError("插件 catalog 读取失败: %s" % exc)
        errors = validate_catalog(data)
        if errors:
            raise PluginError("插件 catalog 不合法: " + "；".join(errors[:8]))
        cat = cls(data)
        if path is None:
            _DEFAULT_CATALOG = cat
        else:
            _CATALOG_CACHE[key] = (mtime, cat)
        return cat

    def set_for_component(self, plugin_id):
        for s in self.sets.values():
            if plugin_id in (s.get("components") or []):
                return s
        return None


_DEFAULT_CATALOG = None
_CATALOG_CACHE = {}


def load_plugin_catalog(path=None):
    return PluginCatalog.load(path)


def _as_catalog(catalog):
    if isinstance(catalog, PluginCatalog):
        return catalog
    if isinstance(catalog, dict):
        return PluginCatalog(catalog)
    if isinstance(catalog, list):
        return PluginCatalog({"plugins": catalog, "sets": []})
    return PluginCatalog.load()


# ---------------------------------------------------------------- state
def _ensure_run(run):
    if not isinstance(getattr(run, "plugins", None), list):
        run.plugins = []
    if not isinstance(getattr(run, "plugin_capacity", None), int):
        run.plugin_capacity = PLUGIN_CAPACITY_START
    state = getattr(run, "plugin_state", None)
    if not isinstance(state, dict):
        state = {}
        run.plugin_state = state
    state.setdefault("uses", {})
    state.setdefault("latches", {})
    state.setdefault("layer_marks", {})
    state.setdefault("completed_sets", [])
    if not isinstance(state.get("completed_sets"), list):
        state["completed_sets"] = []
    if not hasattr(run, "plugin_battle_active"):
        run.plugin_battle_active = False
    return run


def _result(ok=True, reason="", **extra):
    out = {"ok": bool(ok), "reason": reason}
    out.update(extra)
    return out


# ---------------------------------------------------------------- 解析
def _copy_triggers(triggers):
    """复制前一张的完整有效触发；去掉元流程 grant_plugin，保留代价。"""
    out = []
    for trigger in triggers or []:
        if not isinstance(trigger, dict):
            continue
        nt = copy.deepcopy(trigger)
        effects = [e for e in nt.get("effects", [])
                   if isinstance(e, dict) and e.get("type") != "grant_plugin"]
        if not effects:
            continue
        nt["effects"] = effects
        out.append(nt)
    return out


def resolved_plugins(run, catalog=None):
    """按插件架顺序返回解析后的有效插件（含复制解析结果）。"""
    _ensure_run(run)
    cat = _as_catalog(catalog)
    out = []
    previous = None
    for pid in list(run.plugins):
        pdef = cat.plugins.get(pid)
        is_copy = bool(pdef and pdef.get("copy") == "previous")
        if pdef is None:
            out.append({
                "id": pid, "def": None, "name": pid, "desc": "",
                "triggers": [], "copy": False, "copy_active": False,
                "copy_source": None, "source_id": pid, "missing": True,
            })
            previous = pid
            continue
        if is_copy:
            prev_def = cat.plugins.get(previous) if previous else None
            prev_is_copy = bool(prev_def and prev_def.get("copy") == "previous")
            active = bool(prev_def and not prev_is_copy)
            triggers = _copy_triggers(prev_def.get("triggers", [])) if active else []
            out.append({
                "id": pid, "def": pdef, "name": pdef.get("name", pid),
                "desc": pdef.get("desc", ""), "triggers": triggers,
                "archetype": prev_def.get("archetype") if active else None,
                "copy": True, "copy_active": active,
                "copy_source": previous if active else None,
                "source_id": previous if active else None,
                "missing": False,
            })
        else:
            out.append({
                "id": pid, "def": pdef, "name": pdef.get("name", pid),
                "desc": pdef.get("desc", ""),
                "archetype": pdef.get("archetype"),
                "triggers": copy.deepcopy(pdef.get("triggers", [])),
                "copy": False, "copy_active": False, "copy_source": None,
                "source_id": pid, "missing": False,
            })
        previous = pid
    return out


def _removed_candidates(run):
    _ensure_run(run)
    state = run.plugin_state
    return set(state.get("completed_sets", []) or [])


def _completed_component_ids(run, cat):
    ids = set()
    for sid in run.plugin_state.get("completed_sets", []) or []:
        s = cat.sets.get(sid)
        if s:
            ids.update(s.get("components", []) or [])
            if s.get("result"):
                ids.add(s["result"])
    return ids


def available_plugin_ids(run, catalog=None, pool=None):
    """候选池：排除已装、插件背包暂存、合成专用、已完成套装的组件/结果。"""
    _ensure_run(run)
    cat = _as_catalog(catalog)
    pv = getattr(run, "plugin_vault", None) or []
    excluded = set(run.plugins) | set(pv) | _completed_component_ids(run, cat)
    if isinstance(pool, str):
        raw = cat.pools.get(pool)
        if isinstance(raw, list):
            pool = raw
        elif isinstance(raw, dict) and isinstance(raw.get("ids"), list):
            pool = raw["ids"]
        else:
            pool = None
    allowed = None if pool is None else set(pool)
    out = []
    for pid, pdef in cat.plugins.items():
        if pid in excluded or pdef.get("synthesis_only"):
            continue
        if allowed is not None and pid not in allowed:
            continue
        out.append(pid)
    return sorted(out)


def _other_components_installed(run, set_def, new_pid):
    others = [c for c in set_def.get("components", []) if c != new_pid]
    return (len(others) == 2 and all(c in run.plugins for c in others)
            and set_def.get("result") not in run.plugins
            and set_def.get("id") not in run.plugin_state.get("completed_sets", []))


def _synthesize(run, set_def, new_pid):
    components = list(set_def.get("components", []))
    others = [c for c in components if c != new_pid]
    idxs = [run.plugins.index(c) for c in others]
    position = min(idxs)
    for c in others:
        run.plugins.remove(c)
    position = min(position, len(run.plugins))
    run.plugins.insert(position, set_def["result"])
    state = run.plugin_state
    if set_def["id"] not in state["completed_sets"]:
        state["completed_sets"].append(set_def["id"])
    if hasattr(run, "record_loss"):
        try:
            from memory_run.content import plugin_pool
            parts = " + ".join(plugin_pool.plugin_name(c) for c in components)
            res_name = plugin_pool.plugin_name(set_def["result"])
        except Exception:
            parts = " + ".join(components)
            res_name = str(set_def["result"])
        run.record_loss(
            "synth",
            parts,
            "你已集齐【%s】三件套！这 3 枚组件已自动消耗并合体为 1 格终极插件「%s」。" % (
                set_def.get("name", "守护进程"), res_name),
            extra="提示：这不是插件消失，而是三合一升级，为你腾出了 2 个插件槽位！",
        )
    return _result(True, installed=set_def["result"], replaced=None,
                   synthesized=set_def["id"], removed=others,
                   used_component=new_pid, index=position)


def install_plugin(run, plugin_id, catalog=None, replace_id=None):
    """安装插件；容量满时用 ``replace_id`` 先卸后装。返回结果 dict。"""
    _ensure_run(run)
    cat = _as_catalog(catalog)
    # 调用方显式传入的 catalog（测试桩 / 自定义内容包）留给战斗层继续解析。
    if catalog is not None:
        run.plugin_catalog = cat
    if getattr(run, "plugin_battle_active", False):
        return _result(False, "战斗内不能安装/替换插件")
    if plugin_id not in cat.plugins:
        return _result(False, "未知插件: %s" % plugin_id)
    pdef = cat.plugins[plugin_id]
    if plugin_id in run.plugins:
        return _result(False, "同一插件 ID 只能装一个: %s" % plugin_id)
    if pdef.get("synthesis_only"):
        return _result(False, "合成结果插件不能直接获得: %s" % plugin_id)

    set_def = cat.set_for_component(plugin_id)
    if set_def is not None and _other_components_installed(run, set_def, plugin_id):
        return _synthesize(run, set_def, plugin_id)

    n = len(run.plugins)
    if replace_id is not None:
        if replace_id not in run.plugins:
            return _result(False, "要替换的插件未安装: %s" % replace_id)
        idx = run.plugins.index(replace_id)
        run.plugins.pop(idx)
        if hasattr(run, "record_loss"):
            try:
                from memory_run.content import plugin_pool
                rname = plugin_pool.plugin_name(replace_id)
            except Exception:
                rname = str(replace_id)
            run.record_loss("plugin", rname, "插件槽已满，因替换安装新插件而被卸下。")
    else:
        if n >= int(run.plugin_capacity):
            return _result(False, "插件名额已满（%d/%d）"
                           % (n, int(run.plugin_capacity)))
        idx = len(run.plugins)
    run.plugins.insert(idx, plugin_id)
    if len(run.plugins) > int(run.plugin_capacity):
        # 事务回退（理论上不会发生）
        run.plugins.pop(idx)
        if replace_id is not None:
            run.plugins.insert(idx, replace_id)
        return _result(False, "插件名额不足")
    return _result(True, installed=plugin_id, replaced=replace_id,
                   synthesized=None, removed=[], index=idx)


def uninstall_plugin(run, plugin_id, catalog=None):
    _ensure_run(run)
    if getattr(run, "plugin_battle_active", False):
        return _result(False, "战斗内不能卸载插件")
    if plugin_id not in run.plugins:
        return _result(False, "插件未安装: %s" % plugin_id)
    run.plugins.remove(plugin_id)
    return _result(True, removed=plugin_id)


def replace_plugin(run, old_id, new_id, catalog=None):
    _ensure_run(run)
    if old_id not in run.plugins:
        return _result(False, "要替换的插件未安装: %s" % old_id)
    if old_id == new_id:
        return _result(False, "新插件与旧插件相同")
    return install_plugin(run, new_id, catalog=catalog, replace_id=old_id)


def _index_of(run, item):
    if isinstance(item, int):
        if 0 <= item < len(run.plugins):
            return item
        return -1
    try:
        return run.plugins.index(item)
    except ValueError:
        return -1


def swap_plugins(run, a, b):
    """战斗外交换两个插件的位置（a/b 可以是 ID 或下标）。"""
    _ensure_run(run)
    if getattr(run, "plugin_battle_active", False):
        return _result(False, "战斗内不能换位")
    ia, ib = _index_of(run, a), _index_of(run, b)
    if ia < 0 or ib < 0:
        return _result(False, "插件不存在")
    if ia != ib:
        run.plugins[ia], run.plugins[ib] = run.plugins[ib], run.plugins[ia]
    return _result(True, a=ia, b=ib)


def move_plugin(run, from_index, to_index):
    _ensure_run(run)
    if getattr(run, "plugin_battle_active", False):
        return _result(False, "战斗内不能换位")
    n = len(run.plugins)
    if not (0 <= from_index < n and 0 <= to_index < n):
        return _result(False, "插件下标越界")
    if from_index != to_index:
        pid = run.plugins.pop(from_index)
        run.plugins.insert(to_index, pid)
    return _result(True, from_index=from_index, to_index=to_index)


def set_plugin_capacity(run, capacity):
    """C 事件扩槽接口；容量不能低于当前已装数量。"""
    _ensure_run(run)
    if not isinstance(capacity, int) or isinstance(capacity, bool):
        return _result(False, "容量必须是整数")
    if capacity < len(run.plugins):
        return _result(False, "容量不能低于已装插件数量")
    run.plugin_capacity = capacity
    return _result(True, capacity=capacity)


def expand_plugin_capacity(run, delta):
    _ensure_run(run)
    if not isinstance(delta, int) or isinstance(delta, bool) or delta <= 0:
        return _result(False, "扩槽必须为正整数")
    run.plugin_capacity += delta
    return _result(True, capacity=run.plugin_capacity)


def grant_plugin(run, plugin_id=None, pool=None, catalog=None, replace_id=None):
    """事件/商店获取接口：按 ID 或候选池给 1 个插件；失败不产生代价。"""
    _ensure_run(run)
    cat = _as_catalog(catalog)
    if plugin_id is None:
        candidates = available_plugin_ids(run, cat, pool=pool)
        if not candidates:
            return _result(False, "没有可获得的插件")
        plugin_id = run.rng.choice(candidates)
    # 实机交互模式：新插件统一先入插件背包（plugin_vault），随后自动跳整备由玩家亲自拖入插件槽！
    if getattr(run, "plugins_to_vault_first", False) and replace_id is None:
        if plugin_id not in cat.plugins:
            return _result(False, "未知插件: %s" % plugin_id)
        pdef = cat.plugins[plugin_id]
        if pdef.get("synthesis_only"):
            return _result(False, "合成结果插件不能直接获得: %s" % plugin_id)
        pv = getattr(run, "plugin_vault", None)
        if pv is None:
            run.plugin_vault = []
            pv = run.plugin_vault
        if plugin_id in run.plugins or plugin_id in pv:
            return _result(False, "同一插件 ID 只能持有一个: %s" % plugin_id)
        pv.append(plugin_id)
        if hasattr(run, "new_plugin_ids") and isinstance(run.new_plugin_ids, set):
            run.new_plugin_ids.add(plugin_id)
        run.needs_prep_redirect = True
        if hasattr(run, "record_gain"):
            run.record_gain(
                "plugin", plugin_id, pdef.get("name") or plugin_id,
                source="插件收获", desc=pdef.get("desc") or "",
                rarity=int(pdef.get("rarity", 0) or 0),
            )
        return _result(True, installed=None, vaulted=plugin_id, granted=plugin_id,
                       replaced=None, synthesized=None, removed=[])
    result = install_plugin(run, plugin_id, catalog=cat, replace_id=replace_id)
    if result.get("ok"):
        result["granted"] = plugin_id
    return result


# ---------------------------------------------------------------- 条件 / 数值
def _compare(value, op, target):
    try:
        if op == "lt":
            return value < target
        if op == "lte":
            return value <= target
        if op == "gt":
            return value > target
        if op == "gte":
            return value >= target
        if op == "eq":
            return value == target
        if op == "ne":
            return value != target
        if op == "in":
            return value in target
    except TypeError:
        return False
    return False


def _context_values(run, payload=None):
    payload = payload if isinstance(payload, dict) else {}
    out = {
        "hp": run.hp,
        "hp_pct": 100.0 * run.hp / max(1, run.max_hp),
        "quality": run.quality(),
        "dead_cells": len(run.deck.grid.dead),
        "shards": run.shards,
        "gop": getattr(run, "gop", 0),
        "hand_size": payload.get("hand_size", 0),
        "card_key": payload.get("card_key"),
        "card_archetype": payload.get("card_archetype"),
        "enemy_kind": payload.get("enemy_kind"),
        "hit": payload.get("hit"),
        "cost_hp": payload.get("cost_hp", 0),
        "event_id": payload.get("event_id"),
        "installed_count": len(getattr(run, "plugins", [])),
    }
    for key in CONDITION_KEYS:
        if key in payload:
            out[key] = payload[key]
    return out


def check_when(run, when, payload=None, session=None):
    if not when:
        return True
    values = _context_values(run, payload)
    if session is not None:
        values["installed_count"] = len(run.plugins)
    for key, spec in when.items():
        if key not in values:
            return False
        value = values[key]
        if not isinstance(spec, dict):
            spec = {"eq": spec}
        for op, target in spec.items():
            if not _compare(value, op, target):
                return False
    return True


# ---------------------------------------------------------------- 聚合修正
def aggregate_modifiers(run, catalog=None, session=None, context=None):
    """返回 {"stats": {stat: {add, mul}}, "movement": [...], "ui_flags": {}}。

    常驻修正按「先加后乘」聚合；同名 stat 的 mul 相乘、add 相加。
    若传 session，还会聚合当前战斗 buff。
    """
    _ensure_run(run)
    cat = _as_catalog(catalog)
    stats = {}
    movement = []
    ui_flags = {}

    def _add_stat(stat, op, value):
        slot = stats.setdefault(stat, {"add": 0.0, "mul": 1.0})
        if op == "add":
            slot["add"] += float(value)
        elif op == "mul":
            slot["mul"] *= float(value)

    for entry in resolved_plugins(run, cat):
        for trigger in entry.get("triggers", []):
            if trigger.get("type") != "passive":
                continue
            for effect in trigger.get("effects", []):
                etype = effect.get("type")
                if etype == "stat":
                    flt = effect.get("filter")
                    if flt:
                        ctx = context if isinstance(context, dict) else {}
                        if any(ctx.get(k) != v for k, v in flt.items()):
                            continue
                    if effect.get("when") and not check_when(
                            run, effect.get("when"), context, session):
                        continue
                    _add_stat(effect.get("stat"), effect.get("op"), effect.get("value", 0))
                elif etype == "movement":
                    movement.append(copy.deepcopy(effect))
                elif etype == "ui_flag":
                    ui_flags[effect.get("key")] = copy.deepcopy(effect.get("value"))

    if session is not None:
        for buff in session.buffs:
            for _ in range(max(1, int(buff.get("stacks", 1)))):
                _add_stat(buff.get("stat"), buff.get("op"), buff.get("value", 0))
    return {"stats": stats, "movement": movement, "ui_flags": ui_flags}


def stat_total(run, stat, base, catalog=None, session=None, context=None):
    """按先加后乘返回修正后的 stat；上下限由使用方/A 层夹紧。"""
    mods = aggregate_modifiers(run, catalog=catalog, session=session,
                               context=context)["stats"].get(stat)
    if not mods:
        return base
    return (float(base) + mods["add"]) * mods["mul"]


# ---------------------------------------------------------------- 会话
class PluginSession:
    """一场战斗（或一次运行层调用）的临时插件会话。

    持久计数（run / layer 作用域）写入 ``run.plugin_state``；战斗内的
    使用次数、冷却、buff、时间累计只在内存中，不进入存档。
    """

    def __init__(self, run, catalog=None, host=None, layer_token=None):
        _ensure_run(run)
        self.run = run
        self.catalog = _as_catalog(catalog)
        self.host = host
        self.layer_token = (layer_token if layer_token is not None
                            else str(getattr(run, "plugin_layer_token", "default")))
        self.battle_time = 0.0
        self.cooldowns = {}
        self.battle_uses = {}
        self.time_acc = {}
        self.buffs = []
        self.active_plugins = set()
        self.processing = False
        self._depth = 0
        self.queue = deque()
        self.frame_triggers = 0
        self.log = []

    # ------------------------------------------------------------ 重置
    def reset_battle(self):
        self.battle_time = 0.0
        self.cooldowns = {}
        self.battle_uses = {}
        self.time_acc = {}
        self.buffs = []
        self.active_plugins = set()
        self.processing = False
        self._depth = 0
        self.queue = deque()
        self.frame_triggers = 0

    def _log(self, msg):
        self.log.append(str(msg))
        if len(self.log) > 200:
            del self.log[:100]

    # ------------------------------------------------------------ 计数
    def _use_key(self, pid, ti, per):
        base = "%s#%d" % (pid, ti)
        if per == "layer":
            return base + "@layer:" + str(self.layer_token)
        return base

    def _use_count(self, per, key):
        if per == "battle":
            return int(self.battle_uses.get(key, 0))
        return int(self.run.plugin_state["uses"].get(key, 0))

    def _add_use(self, per, key):
        if per == "battle":
            self.battle_uses[key] = int(self.battle_uses.get(key, 0)) + 1
        else:
            self.run.plugin_state["uses"][key] = int(
                self.run.plugin_state["uses"].get(key, 0)) + 1

    def _uses_ok(self, pid, ti, trigger):
        uses = trigger.get("uses")
        if not uses:
            return True
        per = uses.get("per", "run")
        return self._use_count(per, self._use_key(pid, ti, per)) < int(uses.get("max", 0))

    def _spend_use(self, pid, ti, trigger):
        uses = trigger.get("uses")
        if not uses:
            return
        per = uses.get("per", "run")
        key = self._use_key(pid, ti, per)
        self._add_use(per, key)
        if per == "layer":
            self.run.plugin_state["layer_marks"][key] = self.layer_token

    def _cooldown_ok(self, pid, ti, trigger):
        cd = float(trigger.get("cooldown_s", 0) or 0)
        if cd <= 0:
            return True
        return self.battle_time >= float(self.cooldowns.get((pid, ti), 0.0))

    def _set_cooldown(self, pid, ti, trigger):
        cd = float(trigger.get("cooldown_s", 0) or 0)
        if cd > 0:
            self.cooldowns[(pid, ti)] = self.battle_time + cd

    # ------------------------------------------------------------ 效果
    def _apply_effect(self, effect, context):
        etype = effect.get("type")
        run = self.run
        if etype == "heal":
            amount = float(effect.get("amount", 0))
            run.hp = max(1, min(run.max_hp, int(round(run.hp + amount))))
        elif etype == "repair_dead":
            run.repair_dead(int(effect.get("count", 0)), cost_per=0)
        elif etype == "add_dead":
            run.add_dead_cells(int(effect.get("count", 0)))
        elif etype in ("currency", "currency_percent"):
            currency = effect.get("currency", "shards")
            if etype == "currency":
                amount = float(effect.get("amount", 0))
            else:
                current = self._get_currency(currency)
                amount = math.floor(current * float(effect.get("percent", 0)) / 100.0)
            self._add_currency(currency, amount)
        elif etype == "grant_card":
            key = effect.get("key")
            if key:
                run.add_card(key)
            elif self.host is not None and hasattr(self.host, "apply_effect"):
                self.host.apply_effect(copy.deepcopy(effect), context)
        elif etype == "buff":
            self._add_buff(effect, context.get("plugin"))
        elif etype in ("damage", "upgrade_card", "remove_card",
                       "grant_overclock", "grant_shield", "refund_work",
                       "apply_dangling"):
            if self.host is not None and hasattr(self.host, "apply_effect"):
                self.host.apply_effect(copy.deepcopy(effect), context)
            else:
                self._log("skip effect without host: %s" % etype)
        elif etype in PASSIVE_EFFECT_TYPES or etype == "grant_plugin":
            self._log("skip non-trigger effect: %s" % etype)
        else:
            self._log("unknown effect: %s" % etype)

    def _get_currency(self, currency):
        if currency == "shards":
            return int(self.run.shards)
        if self.host is not None and hasattr(self.host, "get_currency"):
            try:
                return int(self.host.get_currency(currency))
            except Exception:
                pass
        return int(getattr(self.run, currency, 0))

    def _add_currency(self, currency, amount):
        delta = int(amount)
        if currency == "shards":
            self.run.shards = max(0, int(self.run.shards) + delta)
        elif self.host is not None and hasattr(self.host, "add_currency"):
            try:
                self.host.add_currency(currency, delta)
                return
            except Exception:
                pass
        else:
            current = int(getattr(self.run, currency, 0))
            setattr(self.run, currency, max(0, current + delta))

    def _add_buff(self, effect, source):
        stack_max = int(effect.get("stack_max", 1) or 1)
        key = (source, effect.get("stat"), effect.get("op"),
               effect.get("value"), effect.get("consume_on"))
        for buff in self.buffs:
            if buff["_key"] == key:
                if buff.get("stacks", 1) < stack_max:
                    buff["stacks"] = buff.get("stacks", 1) + 1
                return
        buff = {
            "_key": key,
            "stat": effect.get("stat"), "op": effect.get("op"),
            "value": effect.get("value", 0), "stacks": 1,
            "stack_max": stack_max, "consume_on": effect.get("consume_on"),
            "remaining": effect.get("duration_s"),
            "source": source,
        }
        self.buffs.append(buff)

    def _consume_buffs(self, hook):
        for buff in list(self.buffs):
            if buff.get("consume_on") == hook:
                buff["stacks"] = int(buff.get("stacks", 1)) - 1
                if buff["stacks"] <= 0:
                    self.buffs.remove(buff)

    def _tick_buffs(self, dt):
        for buff in list(self.buffs):
            remaining = buff.get("remaining")
            if remaining is None:
                continue
            remaining = float(remaining) - float(dt)
            buff["remaining"] = remaining
            if remaining <= 0:
                self.buffs.remove(buff)

    # ------------------------------------------------------------ 执行
    def _try_execute(self, entry, ti, trigger, payload, hook=None):
        pid = entry["id"]
        if pid in self.active_plugins:
            return None
        if not check_when(self.run, trigger.get("when"), payload, self):
            return None
        if not self._uses_ok(pid, ti, trigger):
            return None
        if not self._cooldown_ok(pid, ti, trigger):
            return None
        self._spend_use(pid, ti, trigger)
        self._set_cooldown(pid, ti, trigger)
        self.frame_triggers += 1
        self.active_plugins.add(pid)
        context = {
            "plugin": pid, "trigger_index": ti, "trigger": trigger,
            "hook": hook, "payload": payload, "run": self.run,
            "session": self, "host": self.host,
        }
        try:
            for effect in trigger.get("effects", []):
                try:
                    self._apply_effect(effect, context)
                except Exception as exc:  # 运行期单条失败只记录并跳过
                    self._log("effect failed %s: %s" % (effect.get("type"), exc))
        finally:
            self.active_plugins.discard(pid)
        return {"plugin": pid, "trigger": ti, "hook": hook,
                "effects": len(trigger.get("effects", []))}

    def _run_hook(self, hook, payload):
        results = []
        fired = set()
        for entry in resolved_plugins(self.run, self.catalog):
            pid = entry["id"]
            if pid in fired:
                continue
            for ti, trigger in enumerate(entry.get("triggers", [])):
                if trigger.get("type") not in ("battle", "out_of_battle", "event"):
                    continue
                if trigger.get("on") != hook:
                    continue
                fired_res = self._try_execute(entry, ti, trigger, payload, hook)
                if fired_res is not None:
                    results.append(fired_res)
                    fired.add(pid)
                    break
        return results

    def _run_condition_triggers(self, payload):
        results = []
        latches = self.run.plugin_state["latches"]
        for entry in resolved_plugins(self.run, self.catalog):
            pid = entry["id"]
            if pid in self.active_plugins:
                continue
            for ti, trigger in enumerate(entry.get("triggers", [])):
                if trigger.get("type") != "condition":
                    continue
                key = "%s#%d" % (pid, ti)
                ok = check_when(self.run, trigger.get("when"), payload, self)
                if not ok:
                    latches.pop(key, None)
                    continue
                if latches.get(key):
                    continue
                result = self._try_execute(entry, ti, trigger, payload,
                                           trigger.get("on") or "condition")
                if result is not None:
                    latches[key] = True
                    results.append(result)
        return results

    def check_conditions(self, payload=None):
        """在触发分发点检查 condition 片段（false → true 时触发）。"""
        if self.processing:
            return []
        out = []
        self.processing = True
        self._depth = 0
        self.queue.clear()
        try:
            out.extend(self._run_condition_triggers(payload or {}))
            while self.queue:
                hook, hook_payload, depth = self.queue.popleft()
                self._depth = depth
                out.extend(self._run_hook(hook, hook_payload))
                self._consume_buffs(hook)
            return out
        finally:
            self.processing = False
            self._depth = 0

    def dispatch(self, hook, payload=None):
        """处理一个战斗 / 战斗外 / 事件钩子，返回触发的插件结果列表。"""
        payload = payload if isinstance(payload, dict) else {}
        if self.processing:
            depth = self._depth + 1
            if depth > 3:
                self._log("trigger chain depth > 3: %s" % hook)
                return []
            self.queue.append((hook, copy.deepcopy(payload), depth))
            return []
        out = []
        self.processing = True
        self._depth = 0
        self.queue.append((hook, copy.deepcopy(payload), 0))
        try:
            out.extend(self._run_condition_triggers(payload))
            while self.queue:
                h, p, depth = self.queue.popleft()
                self._depth = depth
                if self.frame_triggers >= 16:
                    self._log("frame trigger limit reached; skip %s" % h)
                    continue
                out.extend(self._run_hook(h, p))
                self._consume_buffs(h)
        finally:
            self.processing = False
            self._depth = 0
        return out

    def tick_time(self, dt):
        """推进战斗模拟时间；结算 time 片段与 buff 持续时间。"""
        dt = max(0.0, float(dt))
        self.battle_time += dt
        self._tick_buffs(dt)
        results = []
        for entry in resolved_plugins(self.run, self.catalog):
            pid = entry["id"]
            if pid in self.active_plugins:
                continue
            for ti, trigger in enumerate(entry.get("triggers", [])):
                if trigger.get("type") != "time":
                    continue
                key = (pid, ti)
                every = float(trigger.get("every_s", 0) or 0)
                if every <= 0:
                    continue
                acc = float(self.time_acc.get(key, 0.0)) + dt
                if acc < every:
                    self.time_acc[key] = acc
                    continue
                self.time_acc[key] = acc - every
                result = self._try_execute(entry, ti, trigger, {},
                                           trigger.get("on") or "time")
                if result is not None:
                    results.append(result)
        return results

    def activate(self, plugin_id):
        """玩家点击主动插件（只应战斗内调用）；返回结果 dict。"""
        if not getattr(self.run, "plugin_battle_active", False):
            return _result(False, "主动插件只能在战斗内触发")
        for entry in resolved_plugins(self.run, self.catalog):
            if entry["id"] != plugin_id:
                continue
            for ti, trigger in enumerate(entry.get("triggers", [])):
                if trigger.get("type") != "active":
                    continue
                result = self._try_execute(entry, ti, trigger, {},
                                           trigger.get("on") or "active")
                if result is not None:
                    return _result(True, result=result)
                return _result(False, "主动插件未就绪（次数/冷却/条件）")
            return _result(False, "该插件没有主动片段")
        return _result(False, "插件未安装: %s" % plugin_id)


# ---------------------------------------------------------------- 入口
def _session(run, catalog=None, host=None, layer_token=None):
    _ensure_run(run)
    session = getattr(run, "plugin_session", None)
    if session is None:
        session = PluginSession(run, catalog=catalog, host=host,
                                layer_token=layer_token)
        run.plugin_session = session
    else:
        if catalog is not None:
            session.catalog = _as_catalog(catalog)
        if host is not None:
            session.host = host
        if layer_token is not None:
            session.layer_token = layer_token
    return session


def begin_battle(run, catalog=None, host=None, layer_token=None):
    """开始一场战斗：重置战斗内次数/冷却/time/buff，并启用插件钩子。"""
    session = PluginSession(run, catalog=catalog, host=host,
                            layer_token=layer_token)
    session.reset_battle()
    run.plugin_battle_active = True
    run.plugin_session = session
    return session


def end_battle(run):
    _ensure_run(run)
    run.plugin_battle_active = False
    run.plugin_session = None


def dispatch_hook(run, hook, payload=None, catalog=None, host=None,
                  layer_token=None):
    """分发战斗 / 战斗外 / 事件钩子；返回触发结果列表。"""
    session = _session(run, catalog=catalog, host=host, layer_token=layer_token)
    return session.dispatch(hook, payload)


def tick_time(run, dt, catalog=None, host=None, layer_token=None):
    session = _session(run, catalog=catalog, host=host, layer_token=layer_token)
    return session.tick_time(dt)


def check_conditions(run, payload=None, catalog=None, host=None,
                     layer_token=None):
    session = _session(run, catalog=catalog, host=host, layer_token=layer_token)
    return session.check_conditions(payload)


def activate_plugin(run, plugin_id, catalog=None, host=None,
                    layer_token=None):
    session = _session(run, catalog=catalog, host=host, layer_token=layer_token)
    return session.activate(plugin_id)


def reset_frame(run):
    session = getattr(run, "plugin_session", None)
    if session is not None:
        session.frame_triggers = 0


def set_layer_token(run, token):
    """进入新层时设置层 token（也用于按层计数的插件）。"""
    _ensure_run(run)
    run.plugin_layer_token = str(token)
    session = getattr(run, "plugin_session", None)
    if session is not None:
        session.layer_token = run.plugin_layer_token


__all__ = [
    "PLUGIN_CAPACITY_START", "TRIGGER_TYPES", "EFFECT_TYPES", "STAT_KEYS",
    "CONDITION_KEYS", "BATTLE_HOOKS", "RUN_HOOKS", "EVENT_HOOKS",
    "ALL_HOOKS", "PluginError", "PluginCatalog", "load_plugin_catalog",
    "validate_catalog", "resolved_plugins", "available_plugin_ids",
    "install_plugin", "uninstall_plugin", "replace_plugin", "swap_plugins",
    "move_plugin", "set_plugin_capacity", "expand_plugin_capacity",
    "grant_plugin", "aggregate_modifiers", "stat_total", "check_when",
    "PluginSession", "begin_battle", "end_battle", "dispatch_hook",
    "tick_time", "check_conditions", "activate_plugin", "reset_frame",
    "set_layer_token",
]

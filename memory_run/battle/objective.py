# -*- coding: utf-8 -*-
"""战斗任务目标：仅 ANNIHILATE / TIMED_CLEAR / BREAK_CORE / TIMED_BREAK_CORE。

时钟与存档契约（#299）：
- 倒计时仅在 Battle.state == "playing" 的 active 战斗时间推进；
  intro、pause、菜单、结算/奖励、clear/dead 界面均不扣减倒计时。
- 顿帧与慢动作严格遵循现有 BattleClock 约定（CLOCK_POLICY = "active_world_dt"）：
  clock.hitstop > 0 时冻结倒计时；plan 专注慢动作按 0.35 缩放；
  clock.slow(scale, dur) 按 clock.time_scale() 缩放。
- 同帧结算优先级固定为：玩家死亡判负 > 超时判负 > 核心击破/清场胜利。
- 战斗内目标进度不写入地图存档，重进战斗或 REF 快照回滚时完整重置
  （SAVE_POLICY = "reset_on_reenter"）。
"""
import math

VALID_MODES = ("ANNIHILATE", "TIMED_CLEAR", "BREAK_CORE", "TIMED_BREAK_CORE")
TIMED_MODES = ("TIMED_CLEAR", "TIMED_BREAK_CORE")
CORE_MODES = ("BREAK_CORE", "TIMED_BREAK_CORE")
NON_HOSTILE_KINDS = frozenset({"ROOT", "PLAYER", "SPLITTER_ANCHOR"})
CLOCK_POLICY = "active_world_dt"
SAVE_POLICY = "reset_on_reenter"


class ObjectiveConfigError(ValueError):
    """战斗目标配置非法或核心目标无法在本场解析时抛出的 fail-fast 错误。"""
    pass


def _parse_positive_time(value, label="time_limit_s"):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ObjectiveConfigError("%s 必须是大于 0 的有限数字" % label)
    val = float(value)
    if not math.isfinite(val) or val <= 0.0:
        raise ObjectiveConfigError("%s 必须是大于 0 的有限数字" % label)
    return val


def normalize_objective(raw):
    """规范化并校验关卡 objective；无配置（None）默认旧版 ANNIHILATE。

    非法配置一律抛出 ObjectiveConfigError，禁止静默退回 ANNIHILATE。
    """
    if raw is None:
        return {"mode": "ANNIHILATE", "time_limit_s": None, "core_targets": []}
    if not isinstance(raw, dict):
        raise ObjectiveConfigError("objective 必须是对象")
    if "mode" not in raw:
        raise ObjectiveConfigError("objective 缺少必填字段 mode")
    mode_raw = raw.get("mode")
    if not isinstance(mode_raw, str) or not mode_raw.strip():
        raise ObjectiveConfigError("objective.mode 必须是非空字符串")
    mode = mode_raw.strip().upper()
    if mode not in VALID_MODES:
        raise ObjectiveConfigError(
            "未知战斗目标: %s（允许 %s）" % (mode, " / ".join(VALID_MODES)))

    has_limit = "time_limit_s" in raw or "time_limit" in raw
    raw_limit = raw.get("time_limit_s") if "time_limit_s" in raw else raw.get("time_limit")
    if raw_limit is not None:
        limit = _parse_positive_time(raw_limit)
    elif mode in TIMED_MODES:
        raise ObjectiveConfigError("%s 必须配置大于 0 的 time_limit_s" % mode)
    else:
        limit = None
    if mode in TIMED_MODES and (not has_limit or limit is None):
        raise ObjectiveConfigError("%s 必须配置大于 0 的 time_limit_s" % mode)

    if "core_targets" in raw:
        raw_targets = raw.get("core_targets")
    elif "core" in raw:
        raw_targets = raw.get("core")
    else:
        raw_targets = None

    if raw_targets is None:
        targets = []
    elif isinstance(raw_targets, str):
        text = raw_targets.strip()
        if not text:
            raise ObjectiveConfigError("core_targets 不能为空字符串")
        targets = [text]
    elif isinstance(raw_targets, (list, tuple)):
        targets = []
        seen = set()
        for item in raw_targets:
            if not isinstance(item, str) or not item.strip():
                raise ObjectiveConfigError("core_targets 每一项必须是非空字符串")
            cleaned = item.strip()
            if cleaned not in seen:
                seen.add(cleaned)
                targets.append(cleaned)
    else:
        raise ObjectiveConfigError("core_targets 必须是字符串数组")

    if mode in CORE_MODES and not targets:
        raise ObjectiveConfigError("%s 必须配置非空 core_targets" % mode)
    return {"mode": mode, "time_limit_s": limit, "core_targets": targets}


def _collect_match_values(kind, data, name):
    values = set()
    for raw in (
        kind,
        name,
        data.get("core"),
        data.get("_level_id"),
        data.get("id"),
        data.get("split_origin_id"),
        data.get("split_origin_name"),
    ):
        if isinstance(raw, str):
            text = raw.strip()
            if text:
                values.add(text)
    return values


def node_is_core(kind, data, name, core_targets):
    """核心可按敌人 kind、关卡节点 id、name、data.core 或分裂体母体标识匹配。"""
    if not core_targets:
        return False
    if str(kind or "").strip().upper() in NON_HOSTILE_KINDS:
        return False
    values = _collect_match_values(kind, data or {}, name)
    return any(str(t) in values for t in core_targets)


def spec_is_core(spec, core_targets):
    """判断关卡/波次节点定义 spec 是否属于指定核心目标。"""
    if not isinstance(spec, dict) or not core_targets:
        return False
    if str(spec.get("kind") or "").strip().upper() in NON_HOSTILE_KINDS:
        return False
    return node_is_core(spec.get("kind"), spec, spec.get("name"), core_targets)


def validate_battle_objective(objective, nodes, extra_waves=None):
    """在战斗加载期校验 core_targets 每一项都能解析到本场敌对节点/后续波次。"""
    obj = objective or {"mode": "ANNIHILATE", "time_limit_s": None, "core_targets": []}
    mode = obj.get("mode", "ANNIHILATE")
    if mode not in CORE_MODES:
        return
    targets = obj.get("core_targets") or []
    if not targets:
        raise ObjectiveConfigError("%s 必须配置非空 core_targets" % mode)
    waves = extra_waves or ()
    missing = []
    for target in targets:
        matched_live = any(
            getattr(n, "alive", False)
            and getattr(n, "hostile", False)
            and str(getattr(n, "kind", "") or "").strip().upper() not in NON_HOSTILE_KINDS
            and node_is_core(n.kind, n.data, n.name, (target,))
            for n in nodes
        )
        matched_wave = any(
            spec_is_core(spec, (target,))
            for wave in waves
            for spec in (wave.get("nodes") or ())
        )
        if not (matched_live or matched_wave):
            missing.append(str(target))
    if missing:
        raise ObjectiveConfigError(
            "core_targets 存在本场无法解析的目标: %s" % ", ".join(missing))


def build_objective_state(battle):
    """构造供 UI 只读消费的目标状态快照；修改返回值不会影响 Battle 内部状态。"""
    obj = getattr(battle, "objective", None) or {
        "mode": "ANNIHILATE", "time_limit_s": None, "core_targets": [],
    }
    mode = obj.get("mode", "ANNIHILATE")
    timed = mode in TIMED_MODES
    has_core = mode in CORE_MODES
    limit = obj.get("time_limit_s")
    elapsed = float(getattr(battle, "time", 0.0))
    if timed and limit is not None:
        remaining = max(0.0, float(limit) - elapsed)
        timed_out = (
            getattr(battle, "ending", None) == "timeout"
            or elapsed >= float(limit) - 1e-9
        )
    else:
        remaining = None
        timed_out = False

    targets = tuple(obj.get("core_targets") or ())
    live_cores = []
    pending_cores = []
    if has_core and targets:
        for n in getattr(battle.graph, "nodes", ()):
            if (n.alive and n.hostile
                    and node_is_core(n.kind, n.data, n.name, targets)):
                locks = (battle.gate_lock_count(n)
                         if n.kind == "GATE" and hasattr(battle, "gate_lock_count")
                         else 0)
                live_cores.append({
                    "uid": n.uid,
                    "id": n.data.get("split_origin_id") or n.data.get("_level_id"),
                    "kind": n.kind,
                    "name": n.name,
                    "hp": float(max(0.0, n.hp)),
                    "max_hp": float(n.max_hp),
                    "x": float(n.x),
                    "y": float(n.y),
                    "split_gen": int(n.data.get("split_gen", 0)) if n.kind == "SPLITTER" else 0,
                    "targetable": bool(getattr(n, "targetable", True)),
                    "shield_hp": float(n.data.get("shield_hp", 0.0) or 0.0),
                    "gate_locks": int(locks),
                })
        for idx, wave in enumerate(getattr(battle, "extra_waves", ()) or (), start=1):
            for spec in wave.get("nodes") or ():
                if spec_is_core(spec, targets):
                    pending_cores.append({
                        "wave_offset": idx,
                        "id": spec.get("id"),
                        "kind": spec.get("kind"),
                        "name": spec.get("name") or spec.get("id") or spec.get("kind"),
                    })

    state_map = {
        "intro": "pending",
        "playing": "active",
        "clear": "won",
        "dead": "failed",
    }
    status = state_map.get(getattr(battle, "state", "intro"), "active")
    fail_reason = getattr(battle, "ending", None) if status == "failed" else None

    return {
        "mode": mode,
        "timed": timed,
        "has_core": has_core,
        "time_limit_s": float(limit) if limit is not None else None,
        "elapsed_s": elapsed,
        "time_remaining_s": remaining,
        "timed_out": bool(timed_out),
        "clock_policy": CLOCK_POLICY,
        "core_targets": targets,
        "core_total": int(getattr(battle, "_objective_core_total", 0)),
        "core_remaining": live_cores,
        "core_pending_waves": pending_cores,
        "core_remaining_count": len(live_cores) + len(pending_cores),
        "status": status,
        "fail_reason": fail_reason,
        "save_policy": SAVE_POLICY,
    }

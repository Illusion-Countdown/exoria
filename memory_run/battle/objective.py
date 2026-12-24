# -*- coding: utf-8 -*-
"""战斗任务目标：仅 ANNIHILATE / TIMED_CLEAR / BREAK_CORE / TIMED_BREAK_CORE。"""

VALID_MODES = ("ANNIHILATE", "TIMED_CLEAR", "BREAK_CORE", "TIMED_BREAK_CORE")
TIMED_MODES = ("TIMED_CLEAR", "TIMED_BREAK_CORE")
CORE_MODES = ("BREAK_CORE", "TIMED_BREAK_CORE")


class ObjectiveConfigError(ValueError):
    pass


def normalize_objective(raw):
    """规范化并校验关卡 objective；无配置默认旧版 ANNIHILATE。"""
    if raw is None:
        return {"mode": "ANNIHILATE", "time_limit_s": None, "core_targets": []}
    if not isinstance(raw, dict):
        raise ObjectiveConfigError("objective 必须是对象")
    mode = str(raw.get("mode") or "ANNIHILATE").strip().upper()
    if mode not in VALID_MODES:
        raise ObjectiveConfigError("未知战斗目标: %s" % mode)
    limit = raw.get("time_limit_s", raw.get("time_limit"))
    if mode in TIMED_MODES:
        if isinstance(limit, bool) or not isinstance(limit, (int, float)) or float(limit) <= 0:
            raise ObjectiveConfigError("%s 必须配置大于 0 的 time_limit_s" % mode)
        limit = float(limit)
    else:
        limit = float(limit) if isinstance(limit, (int, float)) and not isinstance(limit, bool) and limit > 0 else None
    targets = raw.get("core_targets") or raw.get("core") or []
    if isinstance(targets, str):
        targets = [targets]
    if not isinstance(targets, (list, tuple)):
        raise ObjectiveConfigError("core_targets 必须是字符串数组")
    targets = [str(t).strip() for t in targets if str(t).strip()]
    if mode in CORE_MODES and not targets:
        raise ObjectiveConfigError("%s 必须配置非空 core_targets" % mode)
    return {"mode": mode, "time_limit_s": limit, "core_targets": targets}


def node_is_core(kind, data, name, core_targets):
    """核心可按敌人 kind、关卡节点 id、name 或 data.core 匹配。"""
    if not core_targets:
        return False
    data = data or {}
    values = {
        str(kind or ""),
        str(data.get("core") or ""),
        str(data.get("_level_id") or ""),
        str(name or ""),
    }
    return any(str(t) in values for t in core_targets)


def spec_is_core(spec, core_targets):
    if not isinstance(spec, dict):
        return False
    return node_is_core(spec.get("kind"), spec, spec.get("name") or spec.get("id"), core_targets)

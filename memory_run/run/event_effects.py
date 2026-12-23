# -*- coding: utf-8 -*-
"""运行层事件 / 奖励的原子效果结算（纯标准库，不 import battle/ui/pygame）。

效果见 docs/EVENT_EFFECTS.md：hp,max_hp,speed,shards,card,card_random,upgrade_card,
remove_card,lose_card,repair_dead,necro,grant_plugin,lose_plugin,plugin_capacity。
一次选项/奖励先校验并冻结状态，再按「先全部代价，后全部收益」执行；任一步失败完整回滚。
"""
import copy

HP_FLOOR = 1.0
MAX_HP_FLOOR = 1.0
SPEED_FLOOR = 40.0
MAX_CARD_DRAW = 3
MAX_PLUGIN_GRANT = 2
MAX_PLUGIN_CAPACITY = 6
PLUGIN_CAPACITY_START = 4

KNOWN_TYPES = (
    "max_hp", "hp", "speed", "shards", "card", "card_random", "upgrade_card",
    "repair_dead", "lose_card", "remove_card", "grant_plugin", "lose_plugin",
    "plugin_capacity", "necro",
)
_SIGNED_INT_TYPES = ("max_hp", "hp", "speed", "shards", "plugin_capacity")
_COUNT_TYPES = ("card_random", "repair_dead", "lose_card", "necro", "remove_card")
_CARD_TYPES = ("card", "remove_card")


class EffectError(ValueError):
    """效果数据不合法或当前状态无法支付。"""


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _clamp(value, low, high):
    return low if value < low else (high if value > high else value)


def _max_hp(run, delta):
    old_max = float(run.max_hp)
    run.max_hp = max(MAX_HP_FLOOR, old_max + delta)
    if delta > 0:
        run.hp = min(float(run.hp) + delta, old_max)
    else:
        run.hp = min(float(run.hp), run.max_hp)
    run.hp = _clamp(float(run.hp), HP_FLOOR, run.max_hp)
    return "生命上限 %+d（当前 %.0f/%.0f）" % (delta, run.hp, run.max_hp)


def _hp(run, delta):
    run.hp = _clamp(float(run.hp) + delta, HP_FLOOR, float(run.max_hp))
    return "生命 %+d（当前 %.0f/%.0f）" % (delta, run.hp, run.max_hp)


def _speed(run, delta):
    run.speed = max(SPEED_FLOOR, float(run.speed) + delta)
    return "移速 %+d（当前 %.0f）" % (delta, run.speed)


def _shards(run, delta):
    current = int(getattr(run, "shards", 0))
    value = current + delta
    if value < 0:
        raise EffectError("碎片不足（需要 %d，当前 %d）" % (-delta, current))
    run.shards = value
    return "碎片 %+d（当前 %d）" % (delta, value)


def _card(run, key):
    key = key or ""
    try:
        run.deck.add(key)
    except Exception as exc:
        raise EffectError("无法获得卡牌 %s: %s" % (key or "?", exc))
    return "获得「%s」×1" % key


def _card_random(run, count):
    count = max(1, min(MAX_CARD_DRAW, int(count or 1)))
    picked = run.make_card_rewards(count)
    for key in picked:
        run.deck.add(key)
    return "随机获得 %s" % "、".join(picked)


def _repair_dead(run, count):
    count = max(1, int(count or 1))
    dead = sorted(run.deck.grid.dead)
    fixed = 0
    for cell in dead[:count]:
        run.deck.grid.dead.discard(cell)
        fixed += 1
    if fixed:
        for card in list(run.deck.vault):
            if run.deck.grid.auto_place(card):
                run.deck.vault.remove(card)
    return "修复坏死格 %d/%d" % (fixed, count)


def _lose_card(run, count=1):
    count = max(1, int(count or 1))
    cards = list(run.deck.cards)
    if not cards:
        return "没有可收回的牌"
    picked = run.rng.sample(cards, min(count, len(cards)))
    for card in picked:
        run.deck.remove_card(card)
    return "随机收回 %s" % "、".join(getattr(c, "key", "?") for c in picked)


def _remove_card(run, key, count=1):
    key = key or ""
    count = max(1, int(count or 1))
    cards = list(run.deck.cards_of(key))
    if len(cards) < count:
        raise EffectError("缺少可交出的「%s」（需要 %d，拥有 %d）" % (key or "?", count, len(cards)))
    vault = set(id(c) for c in getattr(run.deck, "vault", []))
    cards.sort(key=lambda c: (0 if id(c) in vault else (1 if not getattr(c, "anchor", None) else 2)))
    for card in cards[:count]:
        run.deck.remove_card(card)
    return "交出「%s」×%d" % (key, count)


def _upgrade_card(run, key=None):
    cards = [c for c in run.deck.cards if not getattr(c, "up", False)]
    if key:
        cards = [c for c in cards if c.key == key]
    if not cards:
        return "没有可升级的牌"
    vault = set(id(c) for c in getattr(run.deck, "vault", []))
    cards.sort(key=lambda c: (0 if id(c) in vault else (1 if not getattr(c, "anchor", None) else 2)))
    card = cards[0]
    card.up = True
    return "升级卡 %s++" % getattr(card, "key", "?")


def _normalize_replacements(value):
    """把 ``replacements`` 规整为插件 ID 列表；None 表示没有替换选择。"""
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        raise EffectError("replacements 必须是插件 ID 或插件 ID 列表")
    out = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise EffectError("replacements 只能包含非空插件 ID")
        out.append(item.strip())
    return out


def _effective_grant_pool(run, pool):
    """自定义关卡可用 ``plugin_config.pool`` 限定按池获取的范围。"""
    level = getattr(run, "level", None)
    cfg = level.get("plugin_config") if isinstance(level, dict) else None
    if isinstance(cfg, dict) and "pool" in cfg and cfg.get("pool") is not None:
        return cfg.get("pool")
    return pool


def _lose_plugin(run, count=1):
    """随机失去已装插件（事件代价）；只在战斗外可用，使用本局 ``run.rng``。"""
    from memory_run.run import plugin_runtime as pr
    from memory_run.content import plugin_pool
    if getattr(run, "plugin_battle_active", False):
        raise EffectError("战斗内不能失去插件")
    count = max(1, int(count or 1))
    pool = list(getattr(run, "plugins", []) or [])
    if len(pool) < count:
        raise EffectError("没有足够的已装插件可失去（需要 %d，当前 %d）" % (count, len(pool)))
    picked = []
    for _ in range(count):
        pid = run.rng.choice(pool)
        result = pr.uninstall_plugin(run, pid)
        if not result.get("ok"):
            raise EffectError(result.get("reason") or "插件卸下失败")
        pool.remove(pid)
        picked.append(pid)
    return "随机失去插件 " + "、".join(
        "「%s」" % plugin_pool.plugin_name(pid) for pid in picked)


def _grant_plugin(run, spec, pending_replacements=None):
    # 复用 main 的插件运行时（#260）：容量/重复/套装/随机池全部由其事务接口处理。
    from memory_run.run import plugin_runtime as pr
    from memory_run.content import plugin_pool
    pending = pending_replacements if pending_replacements is not None else []
    count = int(spec.get("count", 1) or 1)
    if not (1 <= count <= MAX_PLUGIN_GRANT):
        raise EffectError("grant_plugin.count 只能是 1 或 2")
    cat = pr.load_plugin_catalog()
    granted = []
    for _ in range(count):
        plugin_id = spec.get("id")
        if not plugin_id:
            pool = _effective_grant_pool(run, spec.get("pool"))
            candidates = pr.available_plugin_ids(run, cat, pool=pool)
            if not candidates:
                raise EffectError("没有可获得的插件")
            plugin_id = run.rng.choice(candidates)
        full = len(run.plugins) >= int(getattr(run, "plugin_capacity", PLUGIN_CAPACITY_START))
        replace_id = None
        if full:
            if not pending:
                raise EffectError("插件位已满（%d/%d），需要先替换"
                                  % (len(run.plugins), int(run.plugin_capacity)))
            replace_id = pending[0]
        result = pr.grant_plugin(run, plugin_id=plugin_id, catalog=cat,
                                 replace_id=replace_id)
        if not result.get("ok"):
            raise EffectError(result.get("reason") or "插件授予失败")
        if replace_id is not None and result.get("replaced") == replace_id:
            pending.pop(0)
        granted.append(result.get("installed") or plugin_id)
    return "获得插件" + "、".join(
        "「%s」" % plugin_pool.plugin_name(pid) for pid in granted)


def _plugin_capacity(run, delta):
    current = int(getattr(run, "plugin_capacity", 4))
    value = current + delta
    if value < 1:
        raise EffectError("插件名额不能少于 1")
    if value > MAX_PLUGIN_CAPACITY:
        raise EffectError("插件名额最多 %d（当前 %d）" % (MAX_PLUGIN_CAPACITY, current))
    run.plugin_capacity = value
    return "插件名额 %+d（当前 %d）" % (delta, value)


def _necro(run, count):
    count = max(1, int(count or 1))
    added = run.add_dead_cells(count)
    return "增加坏死格 %d/%d" % (added, count)


_APPLY = {
    "max_hp": lambda run, eff: _max_hp(run, int(eff.get("delta", 0))),
    "hp": lambda run, eff: _hp(run, int(eff.get("delta", 0))),
    "speed": lambda run, eff: _speed(run, int(eff.get("delta", 0))),
    "shards": lambda run, eff: _shards(run, int(eff.get("delta", 0))),
    "card": lambda run, eff: _card(run, eff.get("key")),
    "card_random": lambda run, eff: _card_random(run, eff.get("count", 1)),
    "repair_dead": lambda run, eff: _repair_dead(run, eff.get("count", 1)),
    "lose_card": lambda run, eff: _lose_card(run, eff.get("count", 1)),
    "remove_card": lambda run, eff: _remove_card(run, eff.get("key"), eff.get("count", 1)),
    "upgrade_card": lambda run, eff: _upgrade_card(run, eff.get("key")),
    "grant_plugin": lambda run, eff: _grant_plugin(run, eff),
    "lose_plugin": lambda run, eff: _lose_plugin(run, eff.get("count", 1)),
    "plugin_capacity": lambda run, eff: _plugin_capacity(run, int(eff.get("delta", 0))),
    "necro": lambda run, eff: _necro(run, eff.get("count", 1)),
}


def check_effects(effects):
    errors = []
    if effects is None:
        return errors
    if not isinstance(effects, list):
        return ["效果必须是数组"]
    for i, eff in enumerate(effects):
        where = "effects[%d]" % i
        if not isinstance(eff, dict):
            errors.append("%s 必须是对象" % where)
            continue
        kind = eff.get("type")
        if kind not in KNOWN_TYPES:
            errors.append("%s 未知类型: %r" % (where, kind))
            continue
        if kind in _SIGNED_INT_TYPES and not _is_int(eff.get("delta")):
            errors.append("%s 缺少整数 delta" % where)
        if kind in _COUNT_TYPES and "count" in eff and (not _is_int(eff.get("count")) or eff.get("count") < 1):
            errors.append("%s count 必须是正整数" % where)
        if kind in _CARD_TYPES and (not isinstance(eff.get("key"), str) or not eff.get("key").strip()):
            errors.append("%s 缺少 key" % where)
        if kind in ("shards", "plugin_capacity") and _is_int(eff.get("delta")) and eff["delta"] == 0:
            errors.append("%s delta 不能为 0" % where)
        if kind == "upgrade_card" and "key" in eff and (not isinstance(eff.get("key"), str) or not eff.get("key").strip()):
            errors.append("%s key 必须是非空字符串" % where)
        if kind == "grant_plugin":
            has_id = isinstance(eff.get("id"), str) and bool(eff.get("id").strip())
            has_pool = isinstance(eff.get("pool"), str) and bool(eff.get("pool").strip())
            if has_id == has_pool:
                errors.append("%s 必须且只能指定 id 或 pool 之一" % where)
            count = eff.get("count", 1)
            if not _is_int(count) or not (1 <= count <= MAX_PLUGIN_GRANT):
                errors.append("%s count 只能是 1 或 2" % where)
            elif count > 1 and has_id:
                errors.append("%s count > 1 时只能按 pool 抽取" % where)
        if kind == "lose_plugin":
            count = eff.get("count", 1)
            if not _is_int(count) or count < 1:
                errors.append("%s count 必须是正整数" % where)
            if eff.get("random") is not True:
                errors.append("%s 只支持 random: true" % where)
    return errors


def check_option(run, option, replacements=None):
    """校验事件选项当前是否可选。

    ``replacements`` 为满容量时玩家已选择的旧插件 ID（或列表），顺序对应会
    溢出容量的授予；没有提供时满容量授予报「需要先替换」。任何校验都不改 run。
    """
    option = option or {}
    costs, gains = option.get("cost") or [], option.get("gain") or []
    errors = check_effects(costs) + check_effects(gains)
    if errors:
        return errors
    try:
        pending_replacements = _normalize_replacements(replacements)
    except EffectError as exc:
        return [str(exc)]

    installed = list(getattr(run, "plugins", []) or [])
    capacity = int(getattr(run, "plugin_capacity", PLUGIN_CAPACITY_START))
    loses = 0
    for eff in costs:
        kind = eff.get("type")
        if kind == "shards" and int(getattr(run, "shards", 0)) + int(eff.get("delta", 0)) < 0:
            errors.append("碎片不足（需要 %d，当前 %d）" % (-int(eff.get("delta", 0)), int(getattr(run, "shards", 0))))
        elif kind == "remove_card":
            key, need = eff.get("key", ""), int(eff.get("count", 1))
            have = len(run.deck.cards_of(key))
            if have < need:
                errors.append("缺少可交出的「%s」（需要 %d，拥有 %d）" % (key, need, have))
        elif kind == "lose_plugin":
            loses += int(eff.get("count", 1) or 1)
    if loses > len(installed):
        errors.append("没有足够的已装插件可失去（需要 %d，当前 %d）" % (loses, len(installed)))
    installed_count = len(installed) - min(loses, len(installed))

    from memory_run.run import plugin_runtime as pr
    from memory_run.content import plugin_pool
    try:
        cat = pr.load_plugin_catalog()
    except Exception as exc:  # 目录损坏时给出可读原因，不中断校验
        return errors + ["插件目录不可用: %s" % exc]

    for eff in gains:
        kind = eff.get("type")
        if kind == "plugin_capacity":
            new_capacity = capacity + int(eff.get("delta", 0))
            if new_capacity < 1:
                errors.append("插件名额不能少于 1")
            elif new_capacity > MAX_PLUGIN_CAPACITY:
                errors.append("插件名额最多 %d（当前 %d）" % (MAX_PLUGIN_CAPACITY, capacity))
            else:
                capacity = new_capacity
        elif kind == "grant_plugin":
            count = int(eff.get("count", 1) or 1)
            if eff.get("id"):
                pdef = cat.plugins.get(eff.get("id"))
                if pdef is None or pdef.get("synthesis_only"):
                    errors.append("未知或不可直接获得的插件: %s" % eff.get("id"))
                elif eff.get("id") in installed and loses == 0:
                    errors.append("已安装同名插件: %s" % eff.get("id"))
                elif eff.get("id") in (getattr(run, "plugin_backpack", None) or []):
                    errors.append("插件背包中已有同名插件: %s" % eff.get("id"))
            else:
                pool = eff.get("pool")
                if plugin_pool.pool_ids(pool) is None:
                    errors.append("未知插件池: %s" % pool)
                    continue
                effective_pool = _effective_grant_pool(run, pool)
                candidates = pr.available_plugin_ids(run, cat, pool=effective_pool)
                # 失去插件后其 ID 会重新成为候选；+loses 是保守估算，最终仍由
                # apply_option 的原子事务精确校验。
                if len(candidates) + loses < count:
                    errors.append("没有足够的插件可授予（需要 %d，可用 %d）"
                                  % (count, len(candidates) + loses))
                    continue
            for _ in range(count):
                if installed_count >= capacity:
                    if pending_replacements:
                        pending_replacements.pop(0)
                    else:
                        errors.append("插件位已满（%d/%d），需要先替换"
                                      % (installed_count, capacity))
                        break
                installed_count += 1
    return errors


def _snapshot(run):
    snap = {"deck": copy.deepcopy(run.deck), "stats": copy.deepcopy(getattr(run, "stats", None)),
            "last_room": copy.deepcopy(getattr(run, "last_room", None))}
    for name in ("hp", "max_hp", "speed", "shards", "plugins",
                 "plugin_capacity", "plugin_backpack", "plugin_state"):
        if hasattr(run, name):
            snap[name] = copy.deepcopy(getattr(run, name))
    rng = getattr(run, "rng", None)
    if rng is not None and hasattr(rng, "getstate"):
        snap["rng_state"] = rng.getstate()
    return snap


def _restore(run, snap):
    for name in ("deck", "stats", "last_room", "hp", "max_hp", "speed", "shards",
                 "plugins", "plugin_capacity", "plugin_backpack",
                 "plugin_state"):
        if name in snap:
            setattr(run, name, snap[name])
    rng = getattr(run, "rng", None)
    if rng is not None and "rng_state" in snap and hasattr(rng, "setstate"):
        rng.setstate(snap["rng_state"])


def _apply_one(run, eff, pending):
    if eff["type"] == "grant_plugin":
        return _grant_plugin(run, eff, pending)
    return _APPLY[eff["type"]](run, eff)


def _run_atomic(run, effects, replacements=None):
    errors = check_effects(effects)
    if errors:
        return [], errors
    try:
        pending = _normalize_replacements(replacements)
    except EffectError as exc:
        return [], [str(exc)]
    snap = _snapshot(run)
    log = []
    try:
        for eff in effects or []:
            log.append(_apply_one(run, eff, pending))
    except EffectError as exc:
        _restore(run, snap)
        return [], [str(exc)]
    except Exception as exc:
        _restore(run, snap)
        return [], ["%s: %s" % ((effects or [{}])[len(log)].get("type", "?"), exc)]
    return log, []


def apply_effects(run, effects, replacements=None):
    return _run_atomic(run, effects, replacements=replacements)


def apply_option(run, option, replacements=None):
    option = option or {}
    costs, gains = option.get("cost") or [], option.get("gain") or []
    pre = check_option(run, option, replacements=replacements)
    if pre:
        return {"ok": False, "log": [], "errors": pre}
    try:
        pending = _normalize_replacements(replacements)
    except EffectError as exc:
        return {"ok": False, "log": [], "errors": [str(exc)]}
    snap = _snapshot(run)
    log = []
    try:
        for eff in costs:
            log.append(_apply_one(run, eff, pending))
        for eff in gains:
            log.append(_apply_one(run, eff, pending))
    except EffectError as exc:
        _restore(run, snap)
        return {"ok": False, "log": [], "errors": [str(exc)]}
    except Exception as exc:
        _restore(run, snap)
        return {"ok": False, "log": [], "errors": ["结算失败: %s" % exc]}
    return {"ok": True, "log": log, "errors": []}


def _resolve_picks(reward, picks):
    options = reward.get("options") if isinstance(reward, dict) else None
    if not isinstance(options, list) or not options:
        return [], ["奖励缺少 options"]
    picked, seen = [], set()
    for item in picks or []:
        if isinstance(item, bool):
            raise EffectError("选项下标不合法")
        if isinstance(item, int):
            if item < 0 or item >= len(options):
                raise EffectError("选项下标越界: %s" % item)
            opt = options[item]
        elif isinstance(item, str):
            opt = next((o for o in options if o.get("id") == item), None)
            if opt is None:
                raise EffectError("没有这个奖励选项: %s" % item)
        else:
            raise EffectError("选项下标不合法")
        oid = opt.get("id")
        if oid in seen:
            raise EffectError("同一个奖励选项不能重复选择: %s" % oid)
        seen.add(oid)
        picked.append(opt)
    return picked, []


def apply_reward(run, reward, picks):
    reward = reward or {}
    try:
        picked, errors = _resolve_picks(reward, picks)
    except EffectError as exc:
        return {"ok": False, "log": [], "errors": [str(exc)], "picked": []}
    if errors:
        return {"ok": False, "log": [], "errors": errors, "picked": []}
    need = int(reward.get("pick", 1) or 1)
    if len(picked) != need:
        return {"ok": False, "log": [], "errors": ["需要选择 %d 项，实际选择 %d 项" % (need, len(picked))], "picked": []}
    effects = []
    for opt in picked:
        if opt.get("cost"):
            return {"ok": False, "log": [], "picked": [], "errors": ["奖励选项不能带代价: %s" % opt.get("id")]}
        effects.extend(opt.get("gain") or [])
    log, errors = _run_atomic(run, effects)
    if errors:
        return {"ok": False, "log": [], "errors": errors, "picked": []}
    return {"ok": True, "log": log, "errors": [], "picked": [o.get("id") for o in picked]}

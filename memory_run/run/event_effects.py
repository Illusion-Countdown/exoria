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
PLUGIN_CAPACITY_START = 3

KNOWN_TYPES = (
    "max_hp", "hp", "speed", "shards", "card", "card_random", "upgrade_card",
    "repair_dead", "lose_card", "remove_card", "grant_plugin", "lose_plugin",
    "plugin_capacity", "necro",
    # 第一层 / 第二层奖励与事件新增效果类型
    "work_cap", "work_regen_pct", "write_power", "write_damage_pct",
    "memory_cells", "backpack_capacity", "card_draft", "card_work_discount",
    "grant_set_piece", "uninstall_random_plugin", "rewind", "jump",
    "remove_rarity_card", "remove_upgraded_card", "uninstall_plugin",
    "card_random_upgraded", "plugin_draft", "hand_limit", "copy_card",
    "shop_slots", "ref", "atk", "crit_rate", "crit_dmg",
    "card_uses", "stat_level",
)
KNOWN_REQUIRES = (
    "shards_gte", "dead_lte", "max_hp_gte", "deck_size_gte",
    "plugins_gte", "hp_pct_gte",
)
_SIGNED_INT_TYPES = ("max_hp", "hp", "speed", "shards", "plugin_capacity",
                     "work_cap", "write_power", "memory_cells",
                     "backpack_capacity", "rewind", "jump", "hand_limit",
                     "shop_slots", "ref", "atk", "crit_rate", "crit_dmg",
                     "card_uses", "stat_level")
_COUNT_TYPES = ("card_random", "repair_dead", "lose_card", "necro", "remove_card",
                "remove_rarity_card", "remove_upgraded_card", "uninstall_plugin",
                "card_random_upgraded", "copy_card")
_CARD_TYPES = ("card", "remove_card")


class EffectError(ValueError):
    """效果数据不合法或当前状态无法支付。"""


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _clamp(value, low, high):
    return low if value < low else (high if value > high else value)


def _max_hp(run, delta, heal_same=False):
    old_max = float(run.max_hp)
    run.max_hp = max(MAX_HP_FLOOR, old_max + delta)
    if heal_same and delta > 0:
        run.hp = _clamp(float(run.hp) + delta, HP_FLOOR, run.max_hp)
        return "生命上限 %+d，并回复等量生命值（当前 %.0f/%.0f）" % (
            delta, run.hp, run.max_hp)
    # 提高上限本身不回当前生命；需要同时回血的选项可设 heal_same 或带 hp 效果。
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


def _mark_card_acquired(run, card, source="补给 / 事件"):
    """统一登记通过事件/补给获得的新卡牌：标记 NEW、置待整备、推送「获得新牌」展示窗。"""
    if run is None or card is None:
        return
    if not getattr(run, "plugins_to_vault_first", False):
        return
    uid = getattr(card, "uid", None)
    if uid is not None:
        try:
            run.new_card_uids.add(int(uid))
        except Exception:
            pass
    run.needs_prep_redirect = True
    rec = getattr(run, "record_gain", None)
    if callable(rec):
        from memory_run.core.cards import CARD_DEFS
        key = getattr(card, "key", "")
        d = CARD_DEFS.get(key) or {}
        upgraded = bool(getattr(card, "up", False))
        name = (d.get("cn") or d.get("name") or key) + ("++" if upgraded else "")
        rec(
            "card",
            key,
            name,
            source=source,
            desc=str(d.get("desc") or "已放入底部背包，待会儿可去整备台拖进内存格或合成 ++。"),
            rarity=int(d.get("rarity", 0) or 0),
            upgraded=upgraded,
        )


def _card(run, key, count=1):
    key = key or ""
    count = max(1, int(count or 1))
    try:
        for _ in range(count):
            card = run.deck.add(key, auto=False)
            _mark_card_acquired(run, card, source="补给 / 事件")
    except Exception as exc:
        raise EffectError("无法获得卡牌 %s: %s" % (key or "?", exc))
    return "获得「%s」×%d" % (key, count)


def _card_random(run, count, rarity_tier=None):
    from memory_run.core.cards import CARD_DEFS
    from memory_run.run import node_scaling
    count = max(1, min(MAX_CARD_DRAW, int(count or 1)))
    if rarity_tier is not None:
        picked = node_scaling.weighted_card_pick(run, list(CARD_DEFS.keys()), count, rarity_tier=rarity_tier)
    else:
        picked = run.make_card_rewards(count)
    for key in picked:
        card = run.deck.add(key, auto=False)
        _mark_card_acquired(run, card, source="补给 / 事件")
    return "随机获得 %s" % "、".join(picked)


def _repair_dead(run, count):
    count = max(1, int(count or 1))
    dead = sorted(run.deck.grid.dead)
    fixed = 0
    for cell in dead[:count]:
        run.deck.grid.dead.discard(cell)
        fixed += 1
    return "修复坏死格 %d/%d" % (fixed, count)


def _lose_card(run, count=1):
    count = max(1, int(count or 1))
    cards = list(run.deck.cards)
    if not cards:
        return "没有可收回的牌"
    picked = run.rng.sample(cards, min(count, len(cards)))
    for card in picked:
        run.deck.remove_card(card)
        if hasattr(run, "record_loss"):
            run.record_loss("card", getattr(card, "name", getattr(card, "key", "?")),
                            "因事件/惩罚效果随机销毁了这张卡牌。")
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
        if hasattr(run, "record_loss"):
            run.record_loss("card", getattr(card, "name", key),
                            "因事件/系统代价交出并移除了这张卡牌。")
    return "交出「%s」×%d" % (key, count)


def _upgrade_card(run, key=None, count=1):
    cards = [c for c in run.deck.cards if not getattr(c, "up", False)]
    if key:
        cards = [c for c in cards if c.key == key]
    if not cards:
        return "没有可升级的牌"
    vault = set(id(c) for c in getattr(run.deck, "vault", []))
    cards.sort(key=lambda c: (0 if id(c) in vault else (1 if not getattr(c, "anchor", None) else 2)))
    n = max(1, int(count or 1))
    picked = cards[:n]
    for card in picked:
        card.up = True
    return "升级卡 " + "、".join("%s++" % getattr(c, "key", "?") for c in picked)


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
        if hasattr(run, "record_loss"):
            run.record_loss("plugin", plugin_pool.plugin_name(pid),
                            "因事件/惩罚代价随机失去了这枚已装插件。")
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
            if spec.get("rarity_tier") is not None:
                from memory_run.run import node_scaling
                plugin_id = node_scaling.weighted_plugin_pick(
                    run, candidates, cat, 1, rarity_tier=spec.get("rarity_tier"))[0]
            else:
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
    current = int(getattr(run, "plugin_capacity", PLUGIN_CAPACITY_START))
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


# ---------------------------------------------------------------- 第一层奖励关卡效果
def _work_cap(run, delta):
    delta = int(delta)
    run.max_work_bonus = max(0, int(getattr(run, "max_work_bonus", 0) or 0) + delta)
    return "work 上限 %+d（当前加成 %+d）" % (delta, int(run.max_work_bonus))


def _work_regen_pct(run, pct):
    pct = int(pct)
    if pct <= 0:
        raise EffectError("work 恢复速度加成必须为正整数")
    # 设下限 2.0s/点，防止多次叠加导致工作内存恢复过快而失控。
    run.work_regen = max(2.0, float(run.work_regen) / (1.0 + pct / 100.0))
    return "work 恢复速度 +%d%%（%.2f 秒/点）" % (pct, float(run.work_regen))


def _write_power(run, delta):
    delta = int(delta)
    run.write_power_bonus = float(getattr(run, "write_power_bonus", 0.0) or 0.0) + delta
    return "WRITE 基础伤害 %+d（当前 +%.0f）" % (delta, float(run.write_power_bonus))


def _write_damage_pct(run, pct):
    pct = int(pct)
    if pct <= 0:
        raise EffectError("WRITE 伤害加成必须为正整数")
    run.write_damage_pct = float(getattr(run, "write_damage_pct", 0.0) or 0.0) + pct
    return "WRITE 伤害 +%d%%（当前 +%.0f%%）" % (pct, float(run.write_damage_pct))


def _backpack_capacity(run, delta):
    delta = int(delta)
    run.backpack_capacity = max(0, int(getattr(run, "backpack_capacity", 0) or 0) + delta)
    hand_bonus = min(2, int(run.backpack_capacity) // 2)
    return "存储扩容 %+d 格（手牌上限 +%d、外置画质缓存 +%d 格）" % (
        delta, hand_bonus, int(run.backpack_capacity))


def _memory_cells(run, delta):
    """给内存网格永久加格：优先扩展较短边保持方正，上限 7×7（49 格）；满格时自动折算为碎片与算力。"""
    delta = int(delta)
    if delta <= 0:
        raise EffectError("内存扩容必须为正整数")
    grid = run.deck.grid
    w, h = int(grid.w), int(grid.h)
    max_side = 7
    if w >= max_side and h >= max_side:
        bonus_shards = max(2, delta)
        run.shards = int(run.shards) + bonus_shards
        run.max_work_bonus = max(0, int(getattr(run, "max_work_bonus", 0) or 0) + 1)
        return "内存已达上限 7×7，折算碎片 +%d 与 work 上限 +1" % bonus_shards
    cur = w * h
    target = min(max_side * max_side, cur + delta)
    candidates = []
    for nw in range(w, max_side + 1):
        for nh in range(h, max_side + 1):
            if nw == w and nh == h:
                continue
            area = nw * nh
            if area >= target:
                # 优先满足目标格数中面积最紧凑、且长宽最方正（偏向宽>=高）的网格
                candidates.append((area, abs(nw - nh), 0 if nw >= nh else 1, nw, nh))
    if candidates:
        _area, _diff, _bias, new_w, new_h = min(candidates)
    else:
        new_w, new_h = max_side, max_side
    added = new_w * new_h - cur
    run._expand_to(new_w, new_h)
    # 永久扩容要同时抬高插件缩格的基准，否则下一场战斗会被重新压回旧尺寸。
    run.plugin_base_grid = (new_w, new_h)
    return "内存扩容 +%d 格（%d×%d → %d×%d）" % (added, w, h, new_w, new_h)


def _card_draft(run, eff):
    """展示 N 张候选牌取若干张。当前按本局 RNG 自动抽取（交互选牌后续接入）。"""
    from memory_run.core.cards import CARD_DEFS
    show = max(1, int(eff.get("show", 4) or 4))
    pick = max(1, int(eff.get("count", 1) or 1))
    pick = min(pick, show)
    upgraded = bool(eff.get("upgraded", False))
    rarity = eff.get("rarity")
    keys = [key for key, d in CARD_DEFS.items()
            if rarity is None or int(d.get("rarity", 0)) >= int(rarity)]
    if not keys:
        raise EffectError("没有可展示的卡牌")
    tier = eff.get("rarity_tier")
    if tier is not None:
        from memory_run.run import node_scaling
        shown = node_scaling.weighted_card_pick(run, keys, min(show, len(keys)), rarity_tier=tier)
    else:
        shown = run.rng.sample(keys, min(show, len(keys)))
    chosen = run.rng.sample(shown, min(pick, len(shown)))
    for key in chosen:
        card = run.deck.add(key, up=upgraded, auto=False)
        _mark_card_acquired(run, card, source="卡牌选拔")
    tag = "++" if upgraded else ""
    return "展示 %s，获选 %s" % (
        "、".join(k + tag for k in shown),
        "、".join(k + tag for k in chosen))


def _card_work_discount(run, eff):
    """让若干张已有牌的 work 消耗永久 −1（兼容统一 ++ 升级后的实际费用）。"""
    from memory_run.content.card_defs import card_effective_work
    count = max(1, int(eff.get("count", 1) or 1))
    show = eff.get("show")
    cards = [c for c in run.deck.cards
             if int(card_effective_work(c)) - int(getattr(c, "work_discount", 0) or 0) > 0]
    if not cards:
        return "没有可减费的牌"
    pool = list(cards)
    if show:
        pool = run.rng.sample(pool, min(int(show), len(pool)))
    chosen = run.rng.sample(pool, min(count, len(pool)))
    for card in chosen:
        card.work_discount = int(getattr(card, "work_discount", 0) or 0) + 1
    return "卡牌 work 消耗 −1：" + "、".join(
        "%s%s" % (getattr(c, "key", "?"), "++" if getattr(c, "up", False) else "")
        for c in chosen)


def _grant_set_piece(run, count=1):
    """获得尚未拥有的守护进程套装组件；集齐后回退为随机可用插件。"""
    from memory_run.run import plugin_runtime as pr
    cat = pr.load_plugin_catalog()
    count = max(1, int(count or 1))
    granted = []
    for _ in range(count):
        available = set(pr.available_plugin_ids(run, cat))
        pieces = []
        for sdef in cat.sets.values():
            for pid in sdef.get("components") or []:
                if pid in available and pid not in pieces:
                    pieces.append(pid)
        if pieces:
            pid = run.rng.choice(sorted(pieces))
        else:
            others = sorted(pr.available_plugin_ids(run, cat, pool="runtime_plugin"))
            if not others:
                raise EffectError("没有可获得的插件")
            pid = run.rng.choice(others)
        result = pr.grant_plugin(run, plugin_id=pid, catalog=cat)
        if not result.get("ok"):
            raise EffectError(result.get("reason") or "套装组件授予失败")
        granted.append(result.get("installed") or pid)
    return "获得套装组件 " + "、".join(granted)


def _uninstall_random_plugin(run, count=1):
    from memory_run.run import plugin_runtime as pr
    from memory_run.content import plugin_pool
    count = max(1, int(count or 1))
    picked = []
    for _ in range(count):
        options = [pid for pid in list(run.plugins or []) if pid not in picked]
        if not options:
            break
        pid = run.rng.choice(options)
        result = pr.uninstall_plugin(run, pid)
        if not result.get("ok"):
            raise EffectError(result.get("reason") or "插件卸下失败")
        picked.append(pid)
        if hasattr(run, "record_loss"):
            run.record_loss("plugin", plugin_pool.plugin_name(pid),
                            "按事件/奖励效果卸下了这枚插件。")
    if not picked:
        return "没有可回收的插件"
    return "无损卸下插件 " + "、".join(
        "「%s」" % plugin_pool.plugin_name(pid) for pid in picked)


def _map_inventory(run, kind, delta):
    map_state = getattr(run, "map", None)
    if map_state is None:
        raise EffectError("当前没有地图，无法获得 %s" % ("REVERT 回退" if kind == "rewind" else "MERGE 合并"))
    delta = int(delta)
    if delta <= 0:
        raise EffectError("数量必须为正整数")
    if kind == "rewind":
        added = int(map_state.grant_revert(delta))
        label, held = "REVERT 回退", int(map_state.revert_left)
    else:
        added = int(map_state.grant_merge(delta))
        label, held = "MERGE 合并", int(map_state.merge_left)
    return "%s %+d（当前 %d）" % (label, added, held)


def _remove_rarity_card(run, rarity=2, count=1):
    from memory_run.core.cards import CARD_DEFS
    rarity = int(rarity if rarity is not None else 2)
    count = max(1, int(count or 1))
    cards = [c for c in run.deck.cards
             if int((CARD_DEFS.get(c.key) or {}).get("rarity", 0)) >= rarity]
    if len(cards) < count:
        raise EffectError("缺少足够的稀有牌（需要 %d，拥有 %d）" % (count, len(cards)))
    vault = set(id(c) for c in getattr(run.deck, "vault", []))
    cards.sort(key=lambda c: (0 if id(c) in vault else (1 if not getattr(c, "anchor", None) else 2)))
    picked = cards[:count]
    for card in picked:
        run.deck.remove_card(card)
        if hasattr(run, "record_loss"):
            run.record_loss("card", getattr(card, "name", getattr(card, "key", "?")),
                            "因事件代价交出了这张稀有卡牌。")
    return "交出稀有牌：" + "、".join(getattr(c, "key", "?") for c in picked)


def _remove_upgraded_card(run, count=1):
    count = max(1, int(count or 1))
    cards = [c for c in run.deck.cards if getattr(c, "up", False)]
    if len(cards) < count:
        raise EffectError("缺少足够的 ++ 牌（需要 %d，拥有 %d）" % (count, len(cards)))
    vault = set(id(c) for c in getattr(run.deck, "vault", []))
    cards.sort(key=lambda c: (0 if id(c) in vault else (1 if not getattr(c, "anchor", None) else 2)))
    picked = cards[:count]
    for card in picked:
        run.deck.remove_card(card)
        if hasattr(run, "record_loss"):
            run.record_loss("card", getattr(card, "name", getattr(card, "key", "?")),
                            "因事件代价交出了这张 ++ 强化卡牌。")
    return "交出 ++ 牌：" + "、".join("%s++" % getattr(c, "key", "?") for c in picked)


def _uninstall_plugin(run, count=1):
    from memory_run.run import plugin_runtime as pr
    from memory_run.content import plugin_pool
    if getattr(run, "plugin_battle_active", False):
        raise EffectError("战斗内不能卸下插件")
    count = max(1, int(count or 1))
    pool = list(getattr(run, "plugins", []) or [])
    if len(pool) < count:
        raise EffectError("没有足够的已装插件可交出（需要 %d，当前 %d）" % (count, len(pool)))
    picked = []
    for _ in range(count):
        pid = run.rng.choice(pool)
        res = pr.uninstall_plugin(run, pid)
        if not res.get("ok"):
            raise EffectError(res.get("reason") or "插件卸下失败")
        pool.remove(pid)
        picked.append(pid)
        if hasattr(run, "record_loss"):
            run.record_loss("plugin", plugin_pool.plugin_name(pid),
                            "因事件选项代价交出并移除了这枚插件。")
    return "交出插件 " + "、".join("「%s」" % plugin_pool.plugin_name(pid) for pid in picked)


def _card_random_upgraded(run, count=1, rarity_tier=None):
    from memory_run.core.cards import CARD_DEFS
    from memory_run.run import node_scaling
    count = max(1, min(MAX_CARD_DRAW, int(count or 1)))
    keys = list(CARD_DEFS.keys())
    if not keys:
        raise EffectError("没有可抽取的卡牌")
    if rarity_tier is not None:
        picked = node_scaling.weighted_card_pick(run, keys, count, rarity_tier=rarity_tier)
    else:
        picked = [run.rng.choice(keys) for _ in range(count)]
    for key in picked:
        card = run.deck.add(key, up=True, auto=False)
        _mark_card_acquired(run, card, source="强化补给")
    return "随机获得 ++ 牌：" + "、".join("%s++" % k for k in picked)


def _plugin_draft(run, eff, pending_replacements=None):
    from memory_run.run import plugin_runtime as pr
    from memory_run.content import plugin_pool
    pending = pending_replacements if pending_replacements is not None else []
    show = max(1, int(eff.get("show", 3) or 3))
    count = max(1, min(show, int(eff.get("count", 1) or 1)))
    cat = pr.load_plugin_catalog()
    pool = _effective_grant_pool(run, eff.get("pool") or "runtime_plugin")
    candidates = pr.available_plugin_ids(run, cat, pool=pool)
    if len(candidates) < count:
        raise EffectError("没有足够的未拥有插件可供选择（需要 %d，可用 %d）" % (count, len(candidates)))
    tier = eff.get("rarity_tier")
    if tier is not None:
        from memory_run.run import node_scaling
        shown = node_scaling.weighted_plugin_pick(run, candidates, cat, min(show, len(candidates)), rarity_tier=tier)
    else:
        shown = run.rng.sample(candidates, min(show, len(candidates)))
    chosen = run.rng.sample(shown, min(count, len(shown)))
    granted = []
    for pid in chosen:
        full = len(run.plugins) >= int(getattr(run, "plugin_capacity", PLUGIN_CAPACITY_START))
        replace_id = None
        if full:
            if not pending:
                raise EffectError("插件位已满（%d/%d），需要先替换"
                                  % (len(run.plugins), int(run.plugin_capacity)))
            replace_id = pending[0]
        res = pr.grant_plugin(run, plugin_id=pid, catalog=cat, replace_id=replace_id)
        if not res.get("ok"):
            raise EffectError(res.get("reason") or "插件授予失败")
        if replace_id is not None and res.get("replaced") == replace_id:
            pending.pop(0)
        granted.append(res.get("installed") or pid)
    return "选得插件" + "、".join("「%s」" % plugin_pool.plugin_name(pid) for pid in granted)


def _hand_limit(run, delta):
    delta = int(delta)
    if delta <= 0:
        raise EffectError("手牌上限加成必须为正整数")
    cur = int(getattr(run, "hand_limit_bonus", 0) or 0)
    run.hand_limit_bonus = min(2, max(0, cur + delta))
    total = min(5, 3 + run.hand_limit_bonus + min(2, int(getattr(run, "backpack_capacity", 0) or 0) // 2))
    return "手牌上限 +%d（当前战斗手牌上限 %d）" % (delta, total)


def _copy_card(run, count=1):
    count = max(1, int(count or 1))
    cards = list(run.deck.cards)
    if not cards:
        raise EffectError("牌组里没有可复制的牌")
    picked = run.rng.sample(cards, min(count, len(cards)))
    names = []
    for src in picked:
        cloned = run.deck.add(src.key, up=bool(getattr(src, "up", False)), auto=False)
        cloned.work_discount = int(getattr(src, "work_discount", 0) or 0)
        _mark_card_acquired(run, cloned, source="卡牌复制")
        names.append("%s%s" % (src.key, "++" if getattr(src, "up", False) else ""))
    return "复制卡牌：" + "、".join(names)


def _shop_slots(run, delta):
    delta = int(delta)
    if delta <= 0:
        raise EffectError("商店货架扩容必须为正整数")
    from memory_run.run.runstate import SHOP_SLOTS_MAX, SHOP_SLOTS_START
    if hasattr(run, "expand_shop_slots"):
        added = run.expand_shop_slots(delta)
    else:
        before = int(getattr(run, "shop_slot_count", SHOP_SLOTS_START) or SHOP_SLOTS_START)
        after = min(SHOP_SLOTS_MAX, before + delta)
        run.shop_slot_count = after
        added = after - before
    cur = int(getattr(run, "shop_slot_count", SHOP_SLOTS_START) or SHOP_SLOTS_START)
    if added <= 0:
        return "商店货架已达上限（%d/%d 格）" % (cur, SHOP_SLOTS_MAX)
    return "商店货架 +%d 格（当前 %d/%d 格）" % (added, cur, SHOP_SLOTS_MAX)


def _ref_anchor(run, delta):
    delta = int(delta)
    if delta <= 0:
        raise EffectError("REF 数量必须为正整数")
    from memory_run.run.runstate import REF_MAX
    before = int(getattr(run, "refs", 0) or 0)
    after = min(REF_MAX, before + delta)
    run.refs = after
    added = after - before
    if added <= 0:
        return "REF 免死锚点已满（%d/%d）" % (after, REF_MAX)
    return "获得 REF 免死锚点 +%d（当前 %d/%d）" % (added, after, REF_MAX)


def _atk(run, delta):
    delta = int(delta)
    run.atk_bonus = max(-10.0, float(getattr(run, "atk_bonus", 0.0) or 0.0) + delta)
    cur = run.effective_atk() if hasattr(run, "effective_atk") else (18.0 + run.atk_bonus)
    return "算力攻击 ATK %+d（当前 %.0f）" % (delta, cur)


def _crit_rate(run, delta):
    delta = int(delta)
    run.crit_rate_bonus = max(-0.5, float(getattr(run, "crit_rate_bonus", 0.0) or 0.0) + delta / 100.0)
    cur = (run.effective_crit_rate() if hasattr(run, "effective_crit_rate") else 0.14) * 100.0
    return "暴击率 %+d%%（当前 %.0f%%）" % (delta, cur)


def _crit_dmg(run, delta):
    delta = int(delta)
    run.crit_dmg_bonus = max(-0.5, float(getattr(run, "crit_dmg_bonus", 0.0) or 0.0) + delta / 100.0)
    cur = (run.effective_crit_dmg() if hasattr(run, "effective_crit_dmg") else 1.65) * 100.0
    return "暴击伤害 %+d%%（当前 %.0f%%）" % (delta, cur)


def _card_uses(run, delta):
    delta = int(delta)
    if delta <= 0:
        raise EffectError("洗回次数等级加成必须为正整数")
    if hasattr(run, "upgrade_stat_level"):
        _old, _new, _g, msg = run.upgrade_stat_level("card_uses", delta)
        return msg
    run.card_uses_bonus = max(0, int(getattr(run, "card_uses_bonus", 0) or 0) + delta)
    return "洗回次数 等级 +%d（所有牌单场额外洗回 +%d 次）" % (delta, delta)


def _stat_level(run, stat_key, delta):
    from memory_run.run.runstate import STAT_LEVEL_DEFS
    if stat_key not in STAT_LEVEL_DEFS:
        raise EffectError("未知基础属性等级键: %r" % (stat_key,))
    delta = int(delta)
    if delta <= 0:
        raise EffectError("属性等级提升必须为正整数")
    _old, _new, _g, msg = run.upgrade_stat_level(stat_key, delta, heal_hp=True)
    return msg


_APPLY = {
    "max_hp": lambda run, eff: _max_hp(run, int(eff.get("delta", 0)), bool(eff.get("heal_same", False))),
    "hp": lambda run, eff: _hp(run, int(eff.get("delta", 0))),
    "speed": lambda run, eff: _speed(run, int(eff.get("delta", 0))),
    "shards": lambda run, eff: _shards(run, int(eff.get("delta", 0))),
    "card": lambda run, eff: _card(run, eff.get("key"), eff.get("count", 1)),
    "card_random": lambda run, eff: _card_random(run, eff.get("count", 1), eff.get("rarity_tier")),
    "repair_dead": lambda run, eff: _repair_dead(run, eff.get("count", 1)),
    "lose_card": lambda run, eff: _lose_card(run, eff.get("count", 1)),
    "remove_card": lambda run, eff: _remove_card(run, eff.get("key"), eff.get("count", 1)),
    "upgrade_card": lambda run, eff: _upgrade_card(run, eff.get("key"), eff.get("count", 1)),
    "grant_plugin": lambda run, eff: _grant_plugin(run, eff),
    "lose_plugin": lambda run, eff: _lose_plugin(run, eff.get("count", 1)),
    "plugin_capacity": lambda run, eff: _plugin_capacity(run, int(eff.get("delta", 0))),
    "necro": lambda run, eff: _necro(run, eff.get("count", 1)),
    "work_cap": lambda run, eff: _work_cap(run, eff.get("delta", 0)),
    "work_regen_pct": lambda run, eff: _work_regen_pct(run, eff.get("pct", 0)),
    "write_power": lambda run, eff: _write_power(run, eff.get("delta", 0)),
    "write_damage_pct": lambda run, eff: _write_damage_pct(run, eff.get("pct", 0)),
    "memory_cells": lambda run, eff: _memory_cells(run, eff.get("delta", 0)),
    "backpack_capacity": lambda run, eff: _backpack_capacity(run, eff.get("delta", 0)),
    "card_draft": lambda run, eff: _card_draft(run, eff),
    "card_work_discount": lambda run, eff: _card_work_discount(run, eff),
    "grant_set_piece": lambda run, eff: _grant_set_piece(run, eff.get("count", 1)),
    "uninstall_random_plugin": lambda run, eff: _uninstall_random_plugin(run, eff.get("count", 1)),
    "rewind": lambda run, eff: _map_inventory(run, "rewind", eff.get("delta", 0)),
    "jump": lambda run, eff: _map_inventory(run, "jump", eff.get("delta", 0)),
    "remove_rarity_card": lambda run, eff: _remove_rarity_card(run, eff.get("rarity", 2), eff.get("count", 1)),
    "remove_upgraded_card": lambda run, eff: _remove_upgraded_card(run, eff.get("count", 1)),
    "uninstall_plugin": lambda run, eff: _uninstall_plugin(run, eff.get("count", 1)),
    "card_random_upgraded": lambda run, eff: _card_random_upgraded(run, eff.get("count", 1), eff.get("rarity_tier")),
    "plugin_draft": lambda run, eff: _plugin_draft(run, eff),
    "hand_limit": lambda run, eff: _hand_limit(run, eff.get("delta", 1)),
    "copy_card": lambda run, eff: _copy_card(run, eff.get("count", 1)),
    "shop_slots": lambda run, eff: _shop_slots(run, eff.get("delta", 1)),
    "ref": lambda run, eff: _ref_anchor(run, eff.get("delta", 1)),
    "atk": lambda run, eff: _atk(run, eff.get("delta", 0)),
    "crit_rate": lambda run, eff: _crit_rate(run, eff.get("delta", 0)),
    "crit_dmg": lambda run, eff: _crit_dmg(run, eff.get("delta", 0)),
    "card_uses": lambda run, eff: _card_uses(run, eff.get("delta", 1)),
    "stat_level": lambda run, eff: _stat_level(run, eff.get("stat"), eff.get("delta", 1)),
}


def check_requires_schema(requires):
    errors = []
    if requires is None:
        return errors
    if not isinstance(requires, list):
        return ["requires 必须是数组"]
    for i, req in enumerate(requires):
        where = "requires[%d]" % i
        if not isinstance(req, dict):
            errors.append("%s 必须是对象" % where)
            continue
        kind = req.get("type")
        if kind not in KNOWN_REQUIRES:
            errors.append("%s 未知条件类型: %r" % (where, kind))
            continue
        val = req.get("value")
        if not _is_int(val) or val < 0:
            errors.append("%s value 必须是非负整数" % where)
    return errors


def check_requires(run, requires):
    """检查事件选项软条件（不消耗资源）；返回未满足原因列表。"""
    errors = check_requires_schema(requires)
    if errors or not requires:
        return errors
    for req in requires:
        kind = req["type"]
        val = int(req["value"])
        if kind == "shards_gte":
            cur = int(getattr(run, "shards", 0) or 0)
            if cur < val:
                errors.append("需要当前碎片 ≥%d（当前 %d）" % (val, cur))
        elif kind == "dead_lte":
            cur = len(getattr(run.deck.grid, "dead", ()))
            if cur > val:
                errors.append("需要当前坏死格 ≤%d（当前 %d）" % (val, cur))
        elif kind == "max_hp_gte":
            cur = float(getattr(run, "max_hp", 0) or 0)
            if cur < val:
                errors.append("需要生命上限 ≥%d（当前 %.0f）" % (val, cur))
        elif kind == "deck_size_gte":
            cur = len(getattr(run.deck, "cards", ()))
            if cur < val:
                errors.append("需要当前牌组牌数 ≥%d（当前 %d）" % (val, cur))
        elif kind == "plugins_gte":
            cur = len(getattr(run, "plugins", ()) or ())
            if cur < val:
                errors.append("需要当前插件数 ≥%d（当前 %d）" % (val, cur))
        elif kind == "hp_pct_gte":
            mx = max(1.0, float(getattr(run, "max_hp", 1) or 1))
            pct = float(getattr(run, "hp", 0) or 0) * 100.0 / mx
            if pct + 1e-6 < val:
                errors.append("需要当前生命值 ≥%d%%（当前 %.0f%%）" % (val, pct))
    return errors


def require_text(req):
    kind = req.get("type")
    val = int(req.get("value", 0) or 0)
    if kind == "shards_gte":
        return "需碎片 ≥%d" % val
    if kind == "dead_lte":
        return "需坏死格 ≤%d" % val
    if kind == "max_hp_gte":
        return "需生命上限 ≥%d" % val
    if kind == "deck_size_gte":
        return "需牌数 ≥%d" % val
    if kind == "plugins_gte":
        return "需插件 ≥%d" % val
    if kind == "hp_pct_gte":
        return "需生命 ≥%d%%" % val
    return str(kind)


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
        if kind == "card" and "count" in eff and (not _is_int(eff.get("count")) or eff.get("count") < 1):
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
        if kind in ("work_regen_pct", "write_damage_pct"):
            pct = eff.get("pct")
            if not _is_int(pct) or pct <= 0:
                errors.append("%s pct 必须是正整数" % where)
        if kind in ("work_cap", "write_power", "memory_cells", "backpack_capacity",
                    "rewind", "jump", "hand_limit", "card_uses", "stat_level"):
            if _is_int(eff.get("delta")) and eff["delta"] <= 0:
                errors.append("%s delta 必须大于 0" % where)
        if kind == "stat_level":
            from memory_run.run.runstate import STAT_LEVEL_DEFS
            if eff.get("stat") not in STAT_LEVEL_DEFS:
                errors.append("%s 未知 stat_level 属性: %r" % (where, eff.get("stat")))
        if kind == "card_draft":
            show, count = eff.get("show", 4), eff.get("count", 1)
            if not _is_int(show) or not (1 <= show <= 8):
                errors.append("%s show 必须是 1–8 的整数" % where)
            if not _is_int(count) or count < 1 or (_is_int(show) and count > show):
                errors.append("%s count 必须是 1–show 的整数" % where)
            if "upgraded" in eff and not isinstance(eff.get("upgraded"), bool):
                errors.append("%s upgraded 必须是布尔值" % where)
            if "rarity" in eff and eff.get("rarity") is not None and (
                    not _is_int(eff.get("rarity")) or not (0 <= eff.get("rarity") <= 2)):
                errors.append("%s rarity 必须是 0–2 的整数" % where)
        if kind == "plugin_draft":
            show, count = eff.get("show", 3), eff.get("count", 1)
            if not _is_int(show) or not (1 <= show <= 6):
                errors.append("%s show 必须是 1–6 的整数" % where)
            if not _is_int(count) or count < 1 or (_is_int(show) and count > show):
                errors.append("%s count 必须是 1–show 的整数" % where)
        if kind == "remove_rarity_card":
            rarity = eff.get("rarity", 2)
            if not _is_int(rarity) or not (0 <= rarity <= 2):
                errors.append("%s rarity 必须是 0–2 的整数" % where)
        if kind in ("card_work_discount", "grant_set_piece", "uninstall_random_plugin"):
            count = eff.get("count", 1)
            if not _is_int(count) or count < 1:
                errors.append("%s count 必须是正整数" % where)
    return errors


def check_option(run, option, replacements=None):
    """校验事件选项当前是否可选。

    ``replacements`` 为满容量时玩家已选择的旧插件 ID（或列表），顺序对应会
    溢出容量的授予；没有提供时满容量授予报「需要先替换」。任何校验都不改 run。
    """
    option = option or {}
    requires = option.get("requires") or []
    costs, gains = option.get("cost") or [], option.get("gain") or []
    errors = check_requires_schema(requires) + check_effects(costs) + check_effects(gains)
    if errors:
        return errors
    errors.extend(check_requires(run, requires))
    try:
        pending_replacements = _normalize_replacements(replacements)
    except EffectError as exc:
        return [str(exc)]

    from memory_run.core.cards import CARD_DEFS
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
        elif kind == "remove_rarity_card":
            rarity = int(eff.get("rarity", 2))
            need = int(eff.get("count", 1))
            have = sum(1 for c in run.deck.cards if int((CARD_DEFS.get(c.key) or {}).get("rarity", 0)) >= rarity)
            if have < need:
                errors.append("缺少足够的稀有牌（需要 %d，拥有 %d）" % (need, have))
        elif kind == "remove_upgraded_card":
            need = int(eff.get("count", 1))
            have = sum(1 for c in run.deck.cards if getattr(c, "up", False))
            if have < need:
                errors.append("缺少足够的 ++ 牌（需要 %d，拥有 %d）" % (need, have))
        elif kind in ("lose_plugin", "uninstall_plugin"):
            loses += int(eff.get("count", 1) or 1)
    if loses > len(installed):
        errors.append("没有足够的已装插件可交出（需要 %d，当前 %d）" % (loses, len(installed)))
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
            else:
                pool = eff.get("pool")
                if plugin_pool.pool_ids(pool) is None:
                    errors.append("未知插件池: %s" % pool)
                    continue
                effective_pool = _effective_grant_pool(run, pool)
                candidates = pr.available_plugin_ids(run, cat, pool=effective_pool)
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
        elif kind == "plugin_draft":
            count = int(eff.get("count", 1) or 1)
            pool = _effective_grant_pool(run, eff.get("pool") or "runtime_plugin")
            candidates = pr.available_plugin_ids(run, cat, pool=pool)
            if len(candidates) + loses < count:
                errors.append("没有足够的未拥有插件可供选择（需要 %d，可用 %d）"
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
        elif kind == "copy_card":
            if not getattr(run.deck, "cards", None):
                errors.append("牌组为空，没有可复制的牌")
    return errors


def _snapshot(run):
    snap = {"deck": copy.deepcopy(run.deck), "stats": copy.deepcopy(getattr(run, "stats", None)),
            "last_room": copy.deepcopy(getattr(run, "last_room", None))}
    for name in ("hp", "max_hp", "speed", "shards", "plugins", "plugin_capacity",
                 "plugin_state", "work_regen", "plugin_base_grid",
                 "max_work_bonus", "write_power_bonus", "write_damage_pct",
                 "atk_bonus", "crit_rate_bonus", "crit_dmg_bonus",
                 "card_uses_bonus", "stat_levels",
                 "backpack_capacity", "hand_limit_bonus",
                 "shop_slot_count", "refs"):
        if hasattr(run, name):
            snap[name] = copy.deepcopy(getattr(run, name))
    map_state = getattr(run, "map", None)
    if map_state is not None and hasattr(map_state, "rewind_left"):
        snap["map_inventory"] = (int(map_state.rewind_left), int(map_state.jump_left))
    rng = getattr(run, "rng", None)
    if rng is not None and hasattr(rng, "getstate"):
        snap["rng_state"] = rng.getstate()
    return snap


def _restore(run, snap):
    for name in ("deck", "stats", "last_room", "hp", "max_hp", "speed", "shards",
                 "plugins", "plugin_capacity", "plugin_state", "work_regen",
                 "plugin_base_grid", "max_work_bonus", "write_power_bonus",
                 "write_damage_pct", "atk_bonus", "crit_rate_bonus",
                 "crit_dmg_bonus", "card_uses_bonus", "stat_levels",
                 "backpack_capacity", "hand_limit_bonus",
                 "shop_slot_count", "refs"):
        if name in snap:
            setattr(run, name, snap[name])
    map_state = getattr(run, "map", None)
    if map_state is not None and "map_inventory" in snap:
        map_state.rewind_left, map_state.jump_left = snap["map_inventory"]
    rng = getattr(run, "rng", None)
    if rng is not None and "rng_state" in snap and hasattr(rng, "setstate"):
        rng.setstate(snap["rng_state"])


def _apply_one(run, eff, pending):
    if eff["type"] == "grant_plugin":
        return _grant_plugin(run, eff, pending)
    if eff["type"] == "plugin_draft":
        return _plugin_draft(run, eff, pending)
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

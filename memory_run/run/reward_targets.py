# -*- coding: utf-8 -*-
"""第一层奖励房「玩家自选目标」规则接口（#351，对接 D 侧 #350 / PR #353）。

职责：
- ``prepare(run, session)``：基于当前选中的奖励选项生成确定性候选分组，
  不修改 ``run``，也不推进 ``run.rng``（预览/返回零副作用）。
- ``commit(run, session, plan, picks)``：校验候选未过期且选择数量/ID 合法后，
  在单个原子事务内结算全部选中选项的效果（含自选目标与普通数值奖励）；
  任一步失败完整回滚 ``run``。
"""
import hashlib
import random

from memory_run.content import plugin_pool
from memory_run.content.card_defs import (
    CARD_DEFS, SHAPE_NAMES, card_effective_desc, card_effective_uses,
    card_effective_work,
)
from memory_run.core.cards import Card
from memory_run.run import event_effects as ee
from memory_run.run import plugin_runtime as pr

TARGET_TYPES = frozenset({
    "card_draft",
    "card_work_discount",
    "upgrade_card",
    "grant_set_piece",
    "uninstall_random_plugin",
    "plugin_draft",
    "copy_card",
    "uninstall_plugin",
    "remove_rarity_card",
    "remove_upgraded_card",
})


def _needs_target(eff):
    if not isinstance(eff, dict):
        return False
    kind = eff.get("type")
    if kind not in TARGET_TYPES:
        return False
    if kind == "upgrade_card" and eff.get("key"):
        return False
    return True


def _session_selected_indices(session):
    sel = getattr(session, "selected", None)
    if getattr(session, "kind", None) == "event":
        return [sel] if isinstance(sel, int) and not isinstance(sel, bool) else []
    return list(sel or [])


def _fingerprint(run, session):
    """生成只读状态指纹，用于 commit 时识别过期计划。"""
    deck_sig = tuple(
        (int(getattr(c, "uid", 0)), str(c.key), bool(getattr(c, "up", False)),
         int(getattr(c, "work_discount", 0) or 0))
        for c in getattr(run.deck, "cards", [])
    )
    plugins_sig = tuple(getattr(run, "plugins", []) or [])
    sel_sig = tuple(_session_selected_indices(session))
    return (
        str(getattr(session, "commit_id", "")),
        str(getattr(session, "kind", "")),
        str((getattr(session, "content", None) or {}).get("id", "")),
        sel_sig,
        deck_sig,
        plugins_sig,
        int(getattr(run, "plugin_capacity", 3)),
        int(getattr(run, "shards", 0)),
    )


def _preview_rng(run, session, fp):
    """独立确定性预览 RNG：重复进入/返回给相同候选，且绝不推进 run.rng。"""
    raw = "%s|%s|%r" % (
        getattr(run, "seed", 0),
        getattr(run, "step", 0),
        fp,
    )
    digest = hashlib.sha256(raw.encode("utf-8")).digest()
    seed = int.from_bytes(digest[:8], "big")
    return random.Random(seed)


def _card_current_work(card):
    return max(0, int(card_effective_work(card))
               - int(getattr(card, "work_discount", 0) or 0))


def _shape_cn(key):
    shape = CARD_DEFS[key].get("shape", (1, 1))
    return SHAPE_NAMES.get(shape, "%d×%d" % (shape[0], shape[1]))


def _duplicate_labels(cards):
    """同名牌多张实例时追加 #1/#2 区分，供 UI 与核对清单清晰展示。"""
    counts = {}
    for c in cards:
        k = (c.key, bool(getattr(c, "up", False)))
        counts[k] = counts.get(k, 0) + 1
    seen = {}
    labels = {}
    for c in cards:
        k = (c.key, bool(getattr(c, "up", False)))
        if counts[k] > 1:
            seen[k] = seen.get(k, 0) + 1
            labels[c.uid] = "%s #%d" % (c.name, seen[k])
        else:
            labels[c.uid] = c.name
    return labels


def _prepare_card_draft(eff, rng):
    show = max(1, int(eff.get("show", 4) or 4))
    count = min(show, max(1, int(eff.get("count", 1) or 1)))
    upgraded = bool(eff.get("upgraded", False))
    rarity = eff.get("rarity")
    keys = [k for k, d in CARD_DEFS.items()
            if rarity is None or int(d.get("rarity", 0)) >= int(rarity)]
    if len(keys) < count:
        return None, "没有足够的可选卡牌"
    shown = rng.sample(keys, min(show, len(keys)))
    items = []
    for key in shown:
        preview = Card(key, up=upgraded)
        work = card_effective_work(preview)
        uses = card_effective_uses(preview)
        desc = card_effective_desc(preview)
        items.append({
            "id": key,
            "name": preview.name,
            "card_key": key,
            "upgraded": upgraded,
            "lines": [
                "工作内存 %d · %d 次 · %s" % (work, uses, _shape_cn(key)),
                desc,
            ],
        })
    title = "选择 %d 张%s卡牌" % (count, "升级" if upgraded else "")
    return {"title": title, "count": count, "items": items}, ""


def _prepare_card_work_discount(run, eff, rng):
    count = max(1, int(eff.get("count", 1) or 1))
    show = eff.get("show")
    eligible = [c for c in run.deck.cards if _card_current_work(c) > 0]
    if len(eligible) < count:
        return None, "牌组中可减费的卡牌不足（需要 %d，可用 %d）" % (count, len(eligible))
    pool = list(eligible)
    if show:
        pool = rng.sample(pool, min(int(show), len(pool)))
    labels = _duplicate_labels(pool)
    items = []
    for c in pool:
        cur_w = _card_current_work(c)
        uses = card_effective_uses(c)
        items.append({
            "id": "uid:%d" % c.uid,
            "card_uid": int(c.uid),
            "name": labels[c.uid],
            "card_key": c.key,
            "lines": [
                "工作内存 %d → %d · %d 次 · %s" % (cur_w, max(0, cur_w - 1), uses, _shape_cn(c.key)),
                card_effective_desc(c),
            ],
        })
    return {"title": "选择 %d 张牌永久减费 −1" % count, "count": count, "items": items}, ""


def _prepare_upgrade_card(run, eff):
    count = max(1, int(eff.get("count", 1) or 1))
    eligible = [c for c in run.deck.cards if not getattr(c, "up", False)]
    if len(eligible) < count:
        return None, "牌组中可升级的卡牌不足（需要 %d，可用 %d）" % (count, len(eligible))
    labels = _duplicate_labels(eligible)
    items = []
    for c in eligible:
        up_preview = Card(c.key, up=True)
        up_preview.work_discount = int(getattr(c, "work_discount", 0) or 0)
        cur_w = _card_current_work(c)
        up_w = _card_current_work(up_preview)
        up_uses = card_effective_uses(up_preview)
        items.append({
            "id": "uid:%d" % c.uid,
            "card_uid": int(c.uid),
            "name": "%s → %s" % (labels[c.uid], up_preview.name),
            "card_key": c.key,
            "lines": [
                "升级后：%d→%d 费 · %d 次 · %s" % (cur_w, up_w, up_uses, _shape_cn(c.key)),
                card_effective_desc(up_preview),
            ],
        })
    return {"title": "选择 %d 张牌升级为 ++" % count, "count": count, "items": items}, ""


def _prepare_grant_set_piece(run, eff, projected_free_slots):
    count = max(1, int(eff.get("count", 1) or 1))
    if projected_free_slots < count:
        return None, "插件槽位不足（需要 %d 空位，当前可用 %d）" % (count, max(0, projected_free_slots))
    cat = pr.load_plugin_catalog()
    available = set(pr.available_plugin_ids(run, cat))
    pieces = []
    for sdef in cat.sets.values():
        for pid in sdef.get("components") or []:
            if pid in available and pid not in pieces:
                pieces.append(pid)
    pool = sorted(pieces) if pieces else sorted(
        pr.available_plugin_ids(run, cat, pool="runtime_plugin"))
    if len(pool) < count:
        return None, "没有足够的可选套装组件/插件"
    items = []
    for pid in pool:
        pdef = cat.plugins.get(pid) or {}
        name = str(pdef.get("name") or plugin_pool.plugin_name(pid))
        desc = str(pdef.get("desc") or pdef.get("summary") or "套装组件插件")
        tag = "守护进程套装组件" if pid in pieces else "可用运行时插件"
        items.append({
            "id": pid,
            "plugin_id": pid,
            "name": name,
            "lines": [tag, desc],
        })
    return {"title": "选择 %d 枚套装组件" % count, "count": count, "items": items}, ""


def _prepare_uninstall_plugin(run, eff, cost_mode=False):
    count = max(1, int(eff.get("count", 1) or 1))
    installed = list(getattr(run, "plugins", []) or [])
    if len(installed) < count:
        return None, "当前没有足够已安装的插件可%s（需要 %d，已装 %d）" % (
            "交出" if cost_mode else "回收", count, len(installed))
    cat = pr.load_plugin_catalog()
    items = []
    for pid in installed:
        pdef = cat.plugins.get(pid) or {}
        name = str(pdef.get("name") or plugin_pool.plugin_name(pid))
        desc = str(pdef.get("desc") or pdef.get("summary") or "无损卸下并保留插件槽")
        items.append({
            "id": pid,
            "plugin_id": pid,
            "name": name,
            "lines": ["交出该插件（保留插件槽）" if cost_mode else "无损卸下（保留空槽）", desc],
        })
    title = ("选择 %d 枚要交出的已装插件" % count) if cost_mode else ("选择 %d 枚要回收的已装插件" % count)
    return {"title": title, "count": count, "items": items}, ""


def _prepare_plugin_draft(run, eff, rng, projected_free_slots):
    show = max(1, int(eff.get("show", 3) or 3))
    count = min(show, max(1, int(eff.get("count", 1) or 1)))
    if projected_free_slots < count:
        return None, "插件槽位不足（需要 %d 空位，当前可用 %d）" % (count, max(0, projected_free_slots))
    cat = pr.load_plugin_catalog()
    pool = ee._effective_grant_pool(run, eff.get("pool") or "runtime_plugin")
    candidates = pr.available_plugin_ids(run, cat, pool=pool)
    if len(candidates) < count:
        return None, "没有足够的未拥有插件可供选择（需要 %d，可用 %d）" % (count, len(candidates))
    shown = rng.sample(candidates, min(show, len(candidates)))
    rarity_cn = {0: "普通插件", 1: "进阶插件", 2: "稀有插件"}
    items = []
    for pid in shown:
        pdef = cat.plugins.get(pid) or {}
        name = str(pdef.get("name") or plugin_pool.plugin_name(pid))
        desc = str(pdef.get("desc") or pdef.get("summary") or "")
        tag = rarity_cn.get(int(pdef.get("rarity", 0) or 0), "插件")
        items.append({
            "id": pid,
            "plugin_id": pid,
            "name": name,
            "lines": [tag, desc],
        })
    return {"title": "从 %d 枚插件中选择 %d 枚" % (len(shown), count), "count": count, "items": items}, ""


def _prepare_copy_card(run, eff):
    count = max(1, int(eff.get("count", 1) or 1))
    eligible = list(run.deck.cards)
    if len(eligible) < count:
        return None, "牌组中没有可复制的卡牌"
    labels = _duplicate_labels(eligible)
    items = []
    for c in eligible:
        cur_w = _card_current_work(c)
        uses = card_effective_uses(c)
        items.append({
            "id": "uid:%d" % c.uid,
            "card_uid": int(c.uid),
            "name": labels[c.uid],
            "card_key": c.key,
            "lines": [
                "复制（保留 ++ 与减费）：%d 费 · %d 次 · %s" % (cur_w, uses, _shape_cn(c.key)),
                card_effective_desc(c),
            ],
        })
    return {"title": "选择 %d 张牌进行复制" % count, "count": count, "items": items}, ""


def _prepare_remove_rarity_card(run, eff):
    rarity = int(eff.get("rarity", 2) if eff.get("rarity") is not None else 2)
    count = max(1, int(eff.get("count", 1) or 1))
    eligible = [c for c in run.deck.cards
                if int((CARD_DEFS.get(c.key) or {}).get("rarity", 0)) >= rarity]
    if len(eligible) < count:
        return None, "牌组中稀有牌不足（需要 %d，拥有 %d）" % (count, len(eligible))
    labels = _duplicate_labels(eligible)
    items = []
    for c in eligible:
        cur_w = _card_current_work(c)
        uses = card_effective_uses(c)
        items.append({
            "id": "uid:%d" % c.uid,
            "card_uid": int(c.uid),
            "name": labels[c.uid],
            "card_key": c.key,
            "lines": [
                "将交出此稀有牌 · %d 费 · %d 次 · %s" % (cur_w, uses, _shape_cn(c.key)),
                card_effective_desc(c),
            ],
        })
    return {"title": "选择 %d 张要交出的稀有牌" % count, "count": count, "items": items}, ""


def _prepare_remove_upgraded_card(run, eff):
    count = max(1, int(eff.get("count", 1) or 1))
    eligible = [c for c in run.deck.cards if getattr(c, "up", False)]
    if len(eligible) < count:
        return None, "牌组中 ++ 牌不足（需要 %d，拥有 %d）" % (count, len(eligible))
    labels = _duplicate_labels(eligible)
    items = []
    for c in eligible:
        cur_w = _card_current_work(c)
        uses = card_effective_uses(c)
        items.append({
            "id": "uid:%d" % c.uid,
            "card_uid": int(c.uid),
            "name": labels[c.uid],
            "card_key": c.key,
            "lines": [
                "将交出此 ++ 牌 · %d 费 · %d 次 · %s" % (cur_w, uses, _shape_cn(c.key)),
                card_effective_desc(c),
            ],
        })
    return {"title": "选择 %d 张要交出的 ++ 牌" % count, "count": count, "items": items}, ""


def prepare(run, session):
    """为 session 已选选项中需要玩家自选目标的效果生成确定性候选计划（兼容奖励与事件）。"""
    selected = _session_selected_indices(session)
    options = list(getattr(session, "options", None) or [])
    is_event = getattr(session, "kind", None) == "event"
    if not selected:
        return {"groups": [], "error": "尚未选择选项"}
    fp = _fingerprint(run, session)
    rng = _preview_rng(run, session, fp)

    # 预估同次结算里插件扩容 / 卸下后可用插件空位，避免组合选法被误拦截。
    cap = int(getattr(run, "plugin_capacity", 3))
    used_slots = len(getattr(run, "plugins", []) or [])
    for idx in selected:
        if 0 <= idx < len(options):
            for eff in (options[idx].get("cost") or []) + (options[idx].get("gain") or []):
                if eff.get("type") == "plugin_capacity":
                    cap = min(ee.MAX_PLUGIN_CAPACITY, cap + int(eff.get("delta", 0) or 0))
                elif eff.get("type") in ("uninstall_random_plugin", "uninstall_plugin", "lose_plugin"):
                    used_slots = max(0, used_slots - max(1, int(eff.get("count", 1) or 1)))
    free_slots = cap - used_slots

    groups = []
    for idx in selected:
        if idx < 0 or idx >= len(options):
            return {"groups": [], "error": "选项下标越界"}
        opt = options[idx]
        opt_id = opt.get("id")
        buckets = (("cost", opt.get("cost") or []), ("gain", opt.get("gain") or [])) if is_event else (("gain", opt.get("gain") or []),)
        for bucket_name, eff_list in buckets:
            for j, eff in enumerate(eff_list):
                if not _needs_target(eff):
                    continue
                kind = eff["type"]
                if kind == "card_draft":
                    g, err = _prepare_card_draft(eff, rng)
                elif kind == "card_work_discount":
                    g, err = _prepare_card_work_discount(run, eff, rng)
                elif kind == "upgrade_card":
                    g, err = _prepare_upgrade_card(run, eff)
                elif kind == "grant_set_piece":
                    g, err = _prepare_grant_set_piece(run, eff, free_slots)
                    if g is not None:
                        free_slots -= g["count"]
                elif kind == "uninstall_random_plugin":
                    g, err = _prepare_uninstall_plugin(run, eff, cost_mode=False)
                elif kind == "uninstall_plugin":
                    g, err = _prepare_uninstall_plugin(run, eff, cost_mode=(bucket_name == "cost"))
                elif kind == "plugin_draft":
                    g, err = _prepare_plugin_draft(run, eff, rng, free_slots)
                    if g is not None:
                        free_slots -= g["count"]
                elif kind == "copy_card":
                    g, err = _prepare_copy_card(run, eff)
                elif kind == "remove_rarity_card":
                    g, err = _prepare_remove_rarity_card(run, eff)
                elif kind == "remove_upgraded_card":
                    g, err = _prepare_remove_upgraded_card(run, eff)
                else:
                    g, err = None, "不支持的自选目标类型: %s" % kind
                if err:
                    return {"groups": [], "error": err}
                g["source"] = (opt_id, j) if (not is_event) else (opt_id, bucket_name, j)
                g["type"] = kind
                groups.append(g)

    return {
        "groups": groups,
        "selected": selected,
        "fingerprint": fp,
        "error": "",
    }


def _apply_targeted(run, eff, group, chosen_ids):
    """按玩家选中的具体目标执行单个自选效果；失败抛 EffectError 触发整体回滚。"""
    kind = eff["type"]
    by_id = {item["id"]: item for item in group["items"]}
    picked_items = [by_id[tok] for tok in chosen_ids]

    if kind == "card_draft":
        upgraded = bool(eff.get("upgraded", False))
        names = []
        for item in picked_items:
            key = item["card_key"]
            if key not in CARD_DEFS:
                raise ee.EffectError("未知卡牌: %s" % key)
            card = run.deck.add(key, up=upgraded, auto=False)
            ee._mark_card_acquired(run, card, source="自选补给")
            names.append(item["name"])
        return "自选获得卡牌：" + "、".join(names)

    if kind == "card_work_discount":
        by_uid = {int(c.uid): c for c in run.deck.cards}
        names = []
        for item in picked_items:
            card = by_uid.get(int(item["card_uid"]))
            if card is None:
                raise ee.EffectError("目标卡牌已不在牌组中")
            if _card_current_work(card) <= 0:
                raise ee.EffectError("「%s」当前已为 0 费，无法再减费" % card.name)
            card.work_discount = int(getattr(card, "work_discount", 0) or 0) + 1
            names.append(item["name"])
        return "卡牌 work 消耗 −1：" + "、".join(names)

    if kind == "upgrade_card":
        by_uid = {int(c.uid): c for c in run.deck.cards}
        names = []
        for item in picked_items:
            card = by_uid.get(int(item["card_uid"]))
            if card is None:
                raise ee.EffectError("目标卡牌已不在牌组中")
            if getattr(card, "up", False):
                raise ee.EffectError("「%s」已处于升级形态" % card.name)
            card.up = True
            names.append(card.name)
        return "升级卡牌：" + "、".join(names)

    if kind == "grant_set_piece":
        cat = pr.load_plugin_catalog()
        names = []
        for item in picked_items:
            pid = item["plugin_id"]
            res = pr.grant_plugin(run, plugin_id=pid, catalog=cat)
            if not res.get("ok"):
                raise ee.EffectError(res.get("reason") or "套装组件授予失败")
            names.append(item["name"])
        return "获得套装组件：" + "、".join(names)

    if kind in ("uninstall_random_plugin", "uninstall_plugin"):
        names = []
        for item in picked_items:
            pid = item["plugin_id"]
            if pid not in (run.plugins or []):
                raise ee.EffectError("插件「%s」当前未安装" % item["name"])
            res = pr.uninstall_plugin(run, pid)
            if not res.get("ok"):
                raise ee.EffectError(res.get("reason") or "插件卸下失败")
            names.append("「%s」" % item["name"])
            if hasattr(run, "record_loss"):
                run.record_loss("plugin", item["name"],
                                "因事件选项代价交出并移除了这枚插件。" if kind == "uninstall_plugin"
                                else "按奖励效果无损卸下了这枚插件。")
        prefix = "交出插件：" if kind == "uninstall_plugin" else "无损卸下插件："
        return prefix + "、".join(names)

    if kind == "plugin_draft":
        cat = pr.load_plugin_catalog()
        names = []
        for item in picked_items:
            pid = item["plugin_id"]
            res = pr.grant_plugin(run, plugin_id=pid, catalog=cat)
            if not res.get("ok"):
                raise ee.EffectError(res.get("reason") or "插件授予失败")
            names.append("「%s」" % item["name"])
        return "自选获得插件：" + "、".join(names)

    if kind == "copy_card":
        by_uid = {int(c.uid): c for c in run.deck.cards}
        names = []
        for item in picked_items:
            card = by_uid.get(int(item["card_uid"]))
            if card is None:
                raise ee.EffectError("目标卡牌已不在牌组中")
            cloned = run.deck.add(card.key, up=bool(getattr(card, "up", False)), auto=False)
            cloned.work_discount = int(getattr(card, "work_discount", 0) or 0)
            if getattr(run, "plugins_to_vault_first", False):
                if hasattr(run, "new_card_uids") and isinstance(run.new_card_uids, set):
                    run.new_card_uids.add(cloned.uid)
                run.needs_prep_redirect = True
                if hasattr(run, "record_gain"):
                    d = CARD_DEFS.get(card.key) or {}
                    run.record_gain(
                        "card", card.key, item["name"], source="奖励复制",
                        desc=d.get("desc", ""), rarity=int(d.get("rarity", 0) or 0),
                        upgraded=bool(getattr(cloned, "up", False)),
                    )
            names.append(item["name"])
        return "复制卡牌：" + "、".join(names)

    if kind in ("remove_rarity_card", "remove_upgraded_card"):
        by_uid = {int(c.uid): c for c in run.deck.cards}
        names = []
        for item in picked_items:
            card = by_uid.get(int(item["card_uid"]))
            if card is None:
                raise ee.EffectError("目标卡牌已不在牌组中")
            run.deck.remove_card(card)
            names.append(item["name"])
            if hasattr(run, "record_loss"):
                run.record_loss("card", item["name"],
                                "因事件选项代价交出并销毁了这张稀有卡牌。" if kind == "remove_rarity_card"
                                else "因事件选项代价交出并销毁了这张 ++ 强化卡牌。")
        return ("交出稀有牌：" if kind == "remove_rarity_card" else "交出 ++ 牌：") + "、".join(names)

    raise ee.EffectError("不支持的自选目标类型: %s" % kind)


def commit(run, session, plan, picks):
    """校验 plan/picks 并原子结算全部选中奖励/事件（失败自动完整回滚）。"""
    if not isinstance(plan, dict) or not isinstance(plan.get("groups"), list):
        return {"ok": False, "stale": True, "errors": ["无效的候选计划"], "log": [], "picked": []}
    is_event = getattr(session, "kind", None) == "event"
    selected = _session_selected_indices(session)
    options = list(getattr(session, "options", None) or [])
    need_opts = 1 if is_event else int(getattr(session, "pick", 1) or 1)
    if len(selected) != need_opts:
        return {
            "ok": False, "stale": True,
            "errors": ["需要选择 %d 项，当前已选 %d 项" % (need_opts, len(selected))],
            "log": [], "picked": [],
        }
    if selected != list(plan.get("selected") or []) or _fingerprint(run, session) != plan.get("fingerprint"):
        return {
            "ok": False, "stale": True,
            "errors": ["候选目标已过期，请返回重新选择"],
            "log": [], "picked": [],
        }

    groups = plan["groups"]
    if not isinstance(picks, (list, tuple)) or len(picks) != len(groups):
        return {"ok": False, "errors": ["自选目标分组数量不匹配"], "log": [], "picked": []}

    target_map = {}
    for g, chosen in zip(groups, picks):
        if not isinstance(chosen, (list, tuple)):
            return {"ok": False, "errors": ["目标选择格式非法"], "log": [], "picked": []}
        if len(chosen) != int(g["count"]):
            return {
                "ok": False,
                "errors": ["「%s」需要选择 %d 项，实际选择 %d 项" % (
                    g.get("title", "目标"), int(g["count"]), len(chosen))],
                "log": [], "picked": [],
            }
        if len(set(chosen)) != len(chosen):
            return {"ok": False, "errors": ["同一组内不能重复选择同一目标"], "log": [], "picked": []}
        valid_ids = {item["id"] for item in g.get("items") or []}
        for tok in chosen:
            if tok not in valid_ids:
                return {"ok": False, "errors": ["所选目标不在候选列表中: %s" % tok], "log": [], "picked": []}
        target_map[tuple(g["source"])] = (g, list(chosen))

    # 校验全部效果合法
    for idx in selected:
        opt = options[idx]
        if is_event:
            errs = ee.check_option(run, opt)
            if errs:
                return {"ok": False, "errors": errs, "log": [], "picked": []}
        else:
            if opt.get("cost"):
                return {"ok": False, "errors": ["奖励选项不能带代价: %s" % opt.get("id")], "log": [], "picked": []}
            errs = ee.check_effects(opt.get("gain") or [])
            if errs:
                return {"ok": False, "errors": errs, "log": [], "picked": []}

    snap = ee._snapshot(run)
    log = []
    try:
        for idx in selected:
            opt = options[idx]
            opt_id = opt.get("id")
            if is_event:
                for bucket_name, eff_list in (("cost", opt.get("cost") or []), ("gain", opt.get("gain") or [])):
                    for j, eff in enumerate(eff_list):
                        src = (opt_id, bucket_name, j)
                        if src in target_map:
                            g, chosen = target_map[src]
                            log.append(_apply_targeted(run, eff, g, chosen))
                        else:
                            log.append(ee._apply_one(run, eff, []))
            else:
                for j, eff in enumerate(opt.get("gain") or []):
                    src = (opt_id, j)
                    if src in target_map:
                        g, chosen = target_map[src]
                        log.append(_apply_targeted(run, eff, g, chosen))
                    else:
                        log.append(ee._apply_one(run, eff, []))
    except ee.EffectError as exc:
        ee._restore(run, snap)
        return {"ok": False, "errors": [str(exc)], "log": [], "picked": []}
    except Exception as exc:
        ee._restore(run, snap)
        return {"ok": False, "errors": ["结算失败: %s" % exc], "log": [], "picked": []}

    return {
        "ok": True,
        "log": log,
        "errors": [],
        "picked": [options[i].get("id") for i in selected],
    }

# -*- coding: utf-8 -*-
"""单存档：地图运行态 + RunState 快照 + 会话读写。

存档写到 ``save/run.json``；``.gitignore`` 负责忽略 ``save/``。

本模块不修改 ``run/runstate.py``：快照通过读取/写回 RunState 的公开
属性完成，接入由 App 负责。
"""
import copy
import json
import random
from pathlib import Path

from memory_run.content import GIRL_BY_ID, GIRLS, DEFAULT_GIRL_ID
from memory_run.core.cards import Card, Deck
from memory_run.core.final_contract import FinalDebt

SAVE_VERSION = 1
ROOT = Path(__file__).resolve().parents[2]
SAVE_DIR = ROOT / "save"
SAVE_PATH = SAVE_DIR / "run.json"

_RUN_FIELDS = (
    "tutorial", "seed", "girl_id", "max_hp", "hp", "speed", "work_regen",
    "base_atk", "atk_bonus", "base_crit_rate", "crit_rate_bonus",
    "base_crit_dmg", "crit_dmg_bonus", "card_uses_bonus", "stat_levels",
    "refs", "ref_shop_bought", "shards", "score", "step", "bosses_cleared",
    "rooms_cleared", "perfects", "grid_bonus", "rd_choice", "ended",
    "victory", "tutorial_done", "max_work_bonus", "write_power_bonus",
    "write_damage_pct", "backpack_capacity", "hand_limit_bonus",
    "shop_mem_expands", "stat_upgrades", "shop_slot_count",
    "shop_purchases", "shop_direct_expands",
)


class SaveError(ValueError):
    """存档读取或写入失败。"""


# ---------------------------------------------------------------- RunState
def capture_run(run):
    """把 RunState 变成可 JSON 序列化的字典。"""
    deck = run.deck
    return {
        "plugins": copy.deepcopy(getattr(run, "plugins", [])),
        "plugin_vault": copy.deepcopy(getattr(run, "plugin_vault", [])),
        "plugin_capacity": int(getattr(run, "plugin_capacity", 3)),
        "plugin_base_grid": list(getattr(
            run, "plugin_base_grid", (run.deck.grid.w, run.deck.grid.h))),
        "plugin_state": copy.deepcopy(getattr(
            run, "plugin_state",
            {"uses": {}, "latches": {}, "layer_marks": {}, "completed_sets": []})),
        "final_debt": copy.deepcopy(run.final_debt.snapshot()),
        "fields": {name: getattr(run, name, None) for name in _RUN_FIELDS},
        "stats": copy.deepcopy(run.stats),
        "log": copy.deepcopy(run.log),
        "last_room": copy.deepcopy(run.last_room),
        "pending_merge_buffs": copy.deepcopy(getattr(run, "pending_merge_buffs", [])),
        "modules": copy.deepcopy(run.modules),
        "rules": copy.deepcopy(run.rules),
        "level": copy.deepcopy(run.level),
        "deck": {
            "w": deck.grid.w,
            "h": deck.grid.h,
            "dead": [[r, c] for r, c in sorted(deck.grid.dead)],
            "rd_cap": deck.rd_cap,
            "cards": [_card_to_dict(card) for card in deck.cards],
            "vault": [_card_to_dict(card) for card in deck.vault],
        },
        "rng": _rng_to_list(run.rng.getstate()),
    }


def restore_run(run, data):
    """把 :func:`capture_run` 的数据写回一个 RunState。"""
    if not isinstance(data, dict):
        raise SaveError("RunState 快照必须是对象")

    fields = data.get("fields", {})
    for name in _RUN_FIELDS:
        if name in fields:
            setattr(run, name, fields[name])

    run.stats = copy.deepcopy(data.get("stats", run.stats))
    run.log = copy.deepcopy(data.get("log", []))
    run.plugins = [str(pid) for pid in data.get("plugins", [])]
    run.plugin_vault = [str(pid) for pid in data.get("plugin_vault", [])]
    try:
        run.plugin_capacity = max(len(run.plugins),
                                  int(data.get("plugin_capacity", 3)))
    except (TypeError, ValueError):
        run.plugin_capacity = max(len(run.plugins), 3)
    state = data.get("plugin_state")
    if not isinstance(state, dict):
        state = {}
    run.plugin_state = {
        "uses": copy.deepcopy(state.get("uses", {})),
        "latches": copy.deepcopy(state.get("latches", {})),
        "layer_marks": copy.deepcopy(state.get("layer_marks", {})),
        "completed_sets": copy.deepcopy(state.get("completed_sets", [])),
    }
    run.plugin_battle_active = False
    run.plugin_session = None
    run.final_debt = FinalDebt.from_snapshot(data.get("final_debt"))
    run.last_room = copy.deepcopy(data.get("last_room", None))
    raw_merge_buffs = data.get("pending_merge_buffs")
    run.pending_merge_buffs = (
        copy.deepcopy(raw_merge_buffs) if isinstance(raw_merge_buffs, list) else []
    )
    run.ref_shop_bought = bool(getattr(run, "ref_shop_bought", False))
    run.modules = copy.deepcopy(data.get("modules", []))
    run.rules = copy.deepcopy(data.get("rules", []))
    run.level = copy.deepcopy(data.get("level", None))
    run.girl_id = str(run.girl_id or DEFAULT_GIRL_ID)
    run.girl = GIRL_BY_ID.get(run.girl_id, GIRLS[0])
    run.deck = _deck_from_dict(data.get("deck", {}))
    base = data.get("plugin_base_grid")
    if (isinstance(base, list) and len(base) == 2
            and all(isinstance(v, int) and v >= 1 for v in base)):
        run.plugin_base_grid = (min(7, base[0]), min(7, base[1]))
    else:
        run.plugin_base_grid = (run.deck.grid.w, run.deck.grid.h)
    run.rng = random.Random()
    run.rng.setstate(_rng_from_list(data.get("rng")))
    return run


def _card_to_dict(card):
    return {
        "key": card.key,
        "up": bool(card.up),
        "rot": int(card.rot),
        "anchor": list(card.anchor) if card.anchor else None,
        "work_discount": int(getattr(card, "work_discount", 0) or 0),
    }


def _deck_from_dict(data):
    deck = Deck()
    if not isinstance(data, dict):
        return deck

    deck.grid.w = int(data.get("w", deck.grid.w))
    deck.grid.h = int(data.get("h", deck.grid.h))
    deck.grid.owner = {}
    deck.grid.dead = {(int(r), int(c)) for r, c in data.get("dead", [])}
    deck.rd_cap = int(data.get("rd_cap", 100))

    for spec in data.get("cards", []):
        card = Card(spec["key"], bool(spec.get("up", False)))
        card.rot = int(spec.get("rot", 0))
        card.work_discount = max(0, int(spec.get("work_discount", 0) or 0))
        anchor = spec.get("anchor")
        if anchor:
            if not deck.grid.place(card, int(anchor[0]), int(anchor[1]),
                                   card.rot):
                card.anchor = None
                deck.vault.append(card)
        deck.cards.append(card)

    for spec in data.get("vault", []):
        card = Card(spec["key"], bool(spec.get("up", False)))
        card.rot = int(spec.get("rot", 0))
        card.work_discount = max(0, int(spec.get("work_discount", 0) or 0))
        card.anchor = None
        deck.vault.append(card)

    return deck


def _rng_to_list(state):
    version, internal, gauss = state
    return [int(version), [int(x) for x in internal], gauss]


def _rng_from_list(raw):
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        raise SaveError("RNG 快照格式错误")
    return (int(raw[0]), tuple(int(x) for x in raw[1]), raw[2])


# ---------------------------------------------------------------- 会话
def session_path(path=None):
    return Path(path) if path is not None else SAVE_PATH


def save_session(map_state, seed=None, layer_index=0, run=None, path=None,
                 pending_room=None):
    """原子写入单存档；失败抛 :class:`SaveError`。

    ``run`` 传入 :func:`capture_run` 的结果时，读档可直接恢复 RunState。
    ``pending_room`` 保存尚未选择/结算完成的事件/奖励/惩罚房快照，避免读档直接失效。
    """
    target = session_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": SAVE_VERSION,
        "seed": seed,
        "layer_index": int(layer_index),
        "run": copy.deepcopy(run),
        "map": map_state.to_dict(),
    }
    if isinstance(pending_room, dict):
        payload["pending_room"] = copy.deepcopy(pending_room)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    tmp = target.with_name(target.name + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(target)
    except OSError as exc:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise SaveError("写入存档失败: %s" % exc)
    return target


def load_session(path=None):
    """读取单存档；版本不兼容或损坏时抛 :class:`SaveError`。"""
    target = session_path(path)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except OSError as exc:
        raise SaveError("读取存档失败: %s" % exc)
    except json.JSONDecodeError as exc:
        raise SaveError("存档 JSON 解析失败: %s" % exc)

    if not isinstance(data, dict):
        raise SaveError("存档必须是 JSON 对象")
    if data.get("version") != SAVE_VERSION:
        raise SaveError("存档版本不兼容: %r" % data.get("version"))
    if not isinstance(data.get("map"), dict):
        raise SaveError("存档缺少地图状态")
    return data


def load_map_state(data, payload_provider=None, payload_restorer=None):
    """从 :func:`load_session` 的结果恢复 MapState。"""
    from memory_run.run.mapstate import MapState
    return MapState.from_dict(data["map"],
                              payload_provider=payload_provider,
                              payload_restorer=payload_restorer)

# -*- coding: utf-8 -*-
"""插件内容目录（#175 / #258 C 侧）。

只依赖标准库，负责读取 ``content/plugins/plugins.json``、查询公开候选池、
插件基础定价与商店按层权重抽取。安装/替换/套装合成由 ``run.plugin_runtime``
负责，事件原子结算由 ``run.event_effects`` 负责；本模块不修改 RunState。
"""
import copy
import json
from pathlib import Path

PLUGIN_FILE = Path(__file__).resolve().parent / "plugins" / "plugins.json"
PLUGIN_POOL_ID = "runtime_plugin"

# 与 run/event_effects.py 的 MAX_PLUGIN_CAPACITY、run/plugin_runtime.py 的初始容量一致。
PLUGIN_CAPACITY_START = 4
PLUGIN_CAPACITY_MIN = 1
PLUGIN_CAPACITY_MAX = 6
PLUGIN_SHOP_SLOTS_MAX = 2

# 插件目录缺失/旧版本没有 shop 段时的保底配置（与 plugins.json 当前值一致）。
DEFAULT_SHOP_CONFIG = {
    "pool": PLUGIN_POOL_ID,
    "default_slots": 1,
    "max_slots": 2,
    "price": {"base": 5, "per_rarity": 2},
    "weights": {
        "runtime": {"0": 60, "1": 30, "2": 10},
        "application": {"0": 45, "1": 35, "2": 20},
        "kernel": {"0": 30, "1": 35, "2": 35},
    },
}


class PluginError(ValueError):
    """插件目录或授予请求不合法。"""


# ---------------------------------------------------------------- 读取
def load_catalog(path=None):
    """读取并返回完整插件目录对象（schema / pools / shop / plugins / sets）。"""
    path = Path(path or PLUGIN_FILE)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PluginError("插件目录读取失败: %s" % exc)
    plugins = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(plugins, list) or not plugins:
        raise PluginError("插件目录没有 plugins 列表")
    return data


def load_plugins(path=None):
    return load_catalog(path)["plugins"]


def plugin_map(path=None):
    return {p.get("id"): p for p in load_plugins(path) if isinstance(p, dict)}


def plugin_ids():
    return [p["id"] for p in load_plugins()]


def get_plugin(plugin_id):
    for p in load_plugins():
        if p.get("id") == plugin_id:
            return p
    return None


def plugin_name(plugin_id):
    p = get_plugin(plugin_id)
    return str(p.get("name") or plugin_id) if p else str(plugin_id)


def is_direct_plugin(plugin):
    """是否可直接获取（非合成专用）。"""
    return isinstance(plugin, dict) and not bool(plugin.get("synthesis_only"))


def direct_plugin_ids(path=None):
    return [p["id"] for p in load_plugins(path) if is_direct_plugin(p)]


# ---------------------------------------------------------------- 池
def pool_ids(pool, path=None):
    """返回具名池的 ID 列表；未知池返回 ``None``。"""
    raw = (load_catalog(path).get("pools") or {}).get(pool)
    if isinstance(raw, list):
        return list(raw)
    if isinstance(raw, dict) and isinstance(raw.get("ids"), list):
        return list(raw["ids"])
    return None


def known_pool_ids(path=None):
    pools = load_catalog(path).get("pools") or {}
    return sorted(pools) if isinstance(pools, dict) else []


# ---------------------------------------------------------------- 商店配置
def load_shop_config(path=None):
    """返回完整商店配置；旧目录没有 ``shop`` 时回退默认值。"""
    data = load_catalog(path)
    raw = data.get("shop") if isinstance(data.get("shop"), dict) else {}
    cfg = copy.deepcopy(DEFAULT_SHOP_CONFIG)
    for key in ("pool", "default_slots", "max_slots"):
        if key in raw:
            cfg[key] = raw[key]
    if isinstance(raw.get("price"), dict):
        cfg["price"].update(raw["price"])
    if isinstance(raw.get("weights"), dict):
        cfg["weights"] = copy.deepcopy(raw["weights"])
    return cfg


# 语义更明确的别名；两者返回同一份新 dict。
get_shop_config = load_shop_config


def shop_weights(layer="runtime", path=None):
    """返回 ``{rarity(int): weight}``；未知层回退 runtime / default。"""
    weights = load_shop_config(path).get("weights") or {}
    table = weights.get(str(layer)) if isinstance(weights, dict) else None
    if not isinstance(table, dict):
        table = weights.get("runtime") if isinstance(weights, dict) else None
    if not isinstance(table, dict):
        table = weights.get("default") if isinstance(weights, dict) else None
    if not isinstance(table, dict):
        table = DEFAULT_SHOP_CONFIG["weights"]["runtime"]
    out = {}
    for key, value in table.items():
        try:
            rarity = int(key)
            weight = float(value)
        except (TypeError, ValueError):
            continue
        if rarity in (0, 1, 2) and weight >= 0:
            out[rarity] = weight
    return out


def plugin_price_base(plugin, shop=None):
    """插件基础标价：显式 ``price`` 优先，否则用 ``base + rarity * per_rarity``。"""
    if isinstance(plugin, dict):
        price = plugin.get("price")
        if (isinstance(price, (int, float)) and not isinstance(price, bool)
                and float(price) >= 0 and float(price).is_integer()):
            return int(price)
        formula = (shop or load_shop_config()).get("price") or {}
        rarity = int(plugin.get("rarity", 0) or 0)
        return max(0, int(formula.get("base", 5))
                   + rarity * int(formula.get("per_rarity", 2)))
    return 0


def draw_shop_ids(candidates, defs, layer, rng, count, shop=None):
    """按层稀有度权重不放回抽取最多 ``count`` 枚插件 ID。

    - 权重来自 ``shop_weights(layer)``，候选自己的 ``rarity`` 决定权重；
    - 同一商店不重复，候选列表不修改；
    - 只调用传入的 ``rng``（应为本局 ``run.rng``），同种子同结果。
    """
    count = max(0, int(count or 0))
    remaining = []
    for pid in candidates or []:
        if pid in remaining:
            continue
        if isinstance(defs.get(pid), dict):
            remaining.append(pid)
    weights = shop_weights(layer)
    out = []
    while len(out) < count and remaining:
        ws = []
        for pid in remaining:
            rarity = int(defs[pid].get("rarity", 0) or 0)
            ws.append(max(0.0, float(weights.get(rarity, 0.0))))
        if sum(ws) <= 0:
            picked = rng.choice(remaining)
        else:
            picked = rng.choices(remaining, weights=ws, k=1)[0]
        out.append(picked)
        remaining.remove(picked)
    return out


# ---------------------------------------------------------------- 事件授予（兼容接口）
def grant_candidates(spec, installed=()):
    """返回 ``grant_plugin`` 当前可授予的插件 id；没有合法目标抛 PluginError。

    这是只读内容侧候选快照；真正安装时请走 ``plugin_runtime.grant_plugin``，
    由运行时同时排除已装、已完成套装的组件/结果以及合成专用插件。
    """
    spec = spec or {}
    installed = list(installed or [])
    plugins = [p for p in load_plugins() if is_direct_plugin(p)]
    if spec.get("id"):
        p = next((x for x in plugins if x.get("id") == spec.get("id")), None)
        if p is None:
            raise PluginError("未知或不可直接获得的插件: %s" % spec.get("id"))
        if p["id"] in installed:
            raise PluginError("已安装同名插件: %s" % p["id"])
        return [p["id"]]
    pool = spec.get("pool")
    ids = pool_ids(pool) if pool else None
    if ids is None:
        raise PluginError("未知插件池: %s" % pool)
    candidates = sorted(pid for pid in ids
                        if pid not in installed
                        and pid in {p["id"] for p in plugins})
    if not candidates:
        raise PluginError("插件池没有可授予的插件")
    return candidates


def resolve_grant(spec, installed=(), rng=None):
    candidates = grant_candidates(spec, installed)
    if len(candidates) == 1:
        return candidates[0]
    if rng is None:
        raise PluginError("按池抽插件需要本局 RNG")
    return rng.choice(candidates)

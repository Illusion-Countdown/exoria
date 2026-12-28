# -*- coding: utf-8 -*-
"""关卡 JSON 的校验、归一化与读写。

关卡文件放在 ``memory_run/content/levels/*.json``，结构沿用房间数据：

    {
      "code": "custom_01",
      "title": "CUSTOM 01",
      "cn": "自定义关卡",
      "zone": 0,
      "danger": 1,
      "boss": false,
      "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                 "name": "SCOPE", "hp": 24, ...}],
      "edges": [["scope", "minion_1", "STRONG"]]
    }

``p`` 是相对 ``PLAY`` 的 0..1 归一化坐标。敌人 kind 见 ``KEEP_ENEMIES``
（当前 23 种），外加 ``ROOT``。节点/关卡上的额外字段（``boss``、
``barrier``、``partner``、``extra_waves`` 等）在归一化时原样保留。

关卡级字段 ``type`` 决定这关怎么用：

- ``"battle"``（默认）：普通战斗关卡，必须有节点和 ROOT；
- ``"shop"``：商店关卡，复用现有商店，``nodes`` / ``edges`` 可以是空的，
  也不要求 ROOT；``pool`` 选商店池（可选，缺省沿用 ``card_pool()``），
  ``shards`` 是进入商店时的初始碎片（默认 0）；
- ``"event"``：名字预留给后续版本，当前校验会拒绝。

自定义关卡插件配置（#258）是可选的顶层对象 ``plugin_config``，``battle`` 与
``shop`` 两种关卡都可以携带：

- ``pool``：插件池名（如 ``"runtime_plugin"``）或直接可获取插件 ID 的数组；
  限定本关商店/事件按池抽取与自由选卡的可选范围，缺省为 ``runtime_plugin``；
- ``choices``：显式可选的插件 ID 数组（自由选卡用），必须是 ``pool`` 的子集；
  缺省等同于 ``pool`` 的全部可直接获取插件；
- ``initial``：进入关卡时已经按顺序安装的插件 ID 数组（不可重复、不可为合成
  专用结果），缺省为空；
- ``capacity``：起始插件名额，1–6 的整数，缺省 4；``initial`` 数量不能超过它；
- ``shop_slots``：本关商店插件位数量，0–2 的整数，缺省沿用商店配置（1）。

正式流程仍然只能通过商店/事件获得插件；这些字段只服务自定义关卡入口。

后续波次 ``extra_waves`` 每波还有 ``name`` / ``wait`` / ``spawn`` /
``entrances``：``wait`` 是清场后的等待秒数（>= 0.2，默认 1.5），
``spawn`` 是 ``batch`` / ``sequence`` / ``group``，``entrances`` 是
PLAY 归一化的出生口；缺省时运行时回退到节点 ``p``。

敌人默认 HP 以 ``memory_run/battle/constants.py`` 的 ``ENEMY_HP`` 为准
（旧版本里叫 ``DEFAULT_HP``，这里两个名字都认）。content 层按分层规则
不能静态 import battle，所以这里用 importlib 惰性读取，读不到时退回
本模块内置的同值表。

``GATE`` 节点额外支持两个字段（#125）：

- ``gate_id``：同一波次内唯一的 GATE 标识；归一化时缺省取节点 id。
- ``gate_locks``：最多两条锁边来源节点 id；每条都必须是对应 GATE 的
  STRONG 入边，数量等于 ``min(2, 该 GATE 的 STRONG 入边数)``。归一化会
  把锁边排到边列表前面，使 Battle 自动选择的前两条强入边与配置一致；
  字段缺省时按边顺序自动取前两条。
"""
import copy
import importlib
import json
from pathlib import Path

from memory_run.content import plugin_pool
from memory_run.content.level_catalog import (
    TWIN_CAT_GUARDIAN_CODE, CAPTCHA_BOSS_CODE, GROK_BOSS_CODE,
)

# ---------------------------------------------------------------- 常量
LEVEL_DIR = Path(__file__).resolve().parent / "levels"

ROOT_KIND = "ROOT"

# 当前 23 种敌人：前 7 种保持旧编辑器 1-7 号位，接着 7 种是 v0.6 新增，
# 最后 9 种是 v0.8 应用层（编辑器 Alt+1-9）。
KEEP_ENEMIES = (
    "MINION",
    "PYLON",
    "WARD",
    "CYCLER",
    "ALLOCATOR",
    "QUANTIZER",
    "GC_CORE",
    "RUNNER",
    "BRUTE",
    "MARKSMAN",
    "SHORT",
    "SPLITTER",
    "GATE",
    "LOH",
    # v0.8 应用层：两组条款组内单位 + 三个通用换皮怪（GEMINI 不在此列）。
    "AD_SERVER",
    "AD_LOADER",
    "POPUP",
    "AUTH_GATE",
    "LOGIN",
    "CAPTCHA",
    "REQUEST",
    "ENDPOINT",
    "WORKER",
)

VALID_KINDS = (ROOT_KIND,) + KEEP_ENEMIES
EDGE_TYPES = ("STRONG", "WEAK")

# 运行时内部 Boss 节点：只允许出现在指定内部关卡里，不进入公开编辑器、
# ENEMY_* 表或 KEEP_ENEMIES。REF_ANCHOR 由战斗层生成，不是可编辑节点。
RUNTIME_INTERNAL_KINDS = ("REFSTORM",)
RUNTIME_INTERNAL_LEVEL_CODES = ("rt_08_refstorm",)

# #283/#312 第一层双子守卫：TWIN_SYNC 由战斗层生成，不进入关卡 JSON。
# 公开编辑器不暴露这两个 kind；仅本地展示关与正式守卫关可写。
TWIN_INTERNAL_KINDS = ("TWIN_A", "TWIN_B")
TWIN_INTERNAL_LEVEL_CODES = ("twin_cat_demo", TWIN_CAT_GUARDIAN_CODE)

# 第二层新增区段 Boss（九宫门禁 · 验证码主宰 & 毒舌刺头 · Grok）内部节点
APP_BOSS_INTERNAL_KINDS = ("CAPTCHA_BOSS", "GROK_BOSS")
APP_BOSS_INTERNAL_LEVEL_CODES = (CAPTCHA_BOSS_CODE, GROK_BOSS_CODE)

# 敌人分组、中文名与编辑器默认半径。数值均为暂定值，后续按体验调整。
# 半径沿用 battle/core.py 的 1920 设计基准（ws(...) 的入参），编辑器按
# 当前逻辑宽度等比换算；HP 则优先读取 battle.constants。
ENEMY_GROUPS = {
    "MINION": "normal", "PYLON": "normal", "WARD": "normal",
    "CYCLER": "normal", "ALLOCATOR": "normal", "QUANTIZER": "normal",
    "RUNNER": "normal", "BRUTE": "normal", "MARKSMAN": "normal",
    "SHORT": "normal",
    "SPLITTER": "elite", "GATE": "elite", "LOH": "elite",
    "GC_CORE": "boss",
    # v0.8 应用层：只有条款源 AD_SERVER / AUTH_GATE 是精英；
    # 组内普通成员与通用换皮怪都是普通，不混入精英分组。
    "AD_SERVER": "elite", "AUTH_GATE": "elite",
    "AD_LOADER": "normal", "POPUP": "normal", "LOGIN": "normal",
    "CAPTCHA": "normal", "REQUEST": "normal", "ENDPOINT": "normal",
    "WORKER": "normal",
}

ENEMY_NAMES = {
    "MINION": "游离小兵", "PYLON": "强链塔架", "WARD": "契约盾卫",
    "CYCLER": "双环精", "ALLOCATOR": "页框分配者", "QUANTIZER": "压码干扰灵",
    "GC_CORE": "回收核心", "RUNNER": "死循环信使", "BRUTE": "溢出重装体",
    "MARKSMAN": "野指针狙击灵", "SHORT": "短路火花", "SPLITTER": "递归分裂体",
    "GATE": "双锁门兄弟", "LOH": "LOH 大对象",
    # 应用层敌人（按 WORLDBUILDING.md v2.3 统一命名）
    "AD_SERVER": "黑产广告源", "AD_LOADER": "弹窗加载器", "POPUP": "流氓弹窗",
    "AUTH_GATE": "门禁网关", "LOGIN": "登录窗口", "CAPTCHA": "人机验证",
    "REQUEST": "纸鹤封包", "ENDPOINT": "云桥端点", "WORKER": "协程工蜂",
}

ENEMY_RADIUS = {
    "ROOT": 15,
    "MINION": 24, "PYLON": 24, "WARD": 28, "CYCLER": 24,
    "ALLOCATOR": 24, "QUANTIZER": 28, "GC_CORE": 40,
    "RUNNER": 20, "BRUTE": 34, "MARKSMAN": 24, "SHORT": 18,
    "SPLITTER": 32, "GATE": 32, "LOH": 56,
    # v0.8 应用层：沿用 battle/constants.py APP_ENEMY_RADIUS 的 1920 设计值。
    "AD_SERVER": 32, "AD_LOADER": 22, "POPUP": 18,
    "AUTH_GATE": 32, "LOGIN": 22, "CAPTCHA": 24,
    "REQUEST": 20, "ENDPOINT": 24, "WORKER": 20,
}

GATE_LOCK_LIMIT = 2

# 多波次字段（#137）：后续波次的刷新节拍与出生口。
WAVE_SPAWN_MODES = ("batch", "sequence", "group")
DEFAULT_WAVE_SPAWN = "batch"
DEFAULT_WAVE_WAIT = 1.5
MIN_WAVE_WAIT = 0.2

# 关卡类型：battle 是默认的战斗关，shop 是商店关；event 只预留名字。
DEFAULT_LEVEL_TYPE = "battle"
SUPPORTED_LEVEL_TYPES = ("battle", "shop")
LEVEL_TYPES = SUPPORTED_LEVEL_TYPES + ("event",)

# 自定义关卡插件配置（#258）。
DEFAULT_PLUGIN_POOL = "runtime_plugin"
DEFAULT_PLUGIN_CAPACITY = 3
MIN_PLUGIN_CAPACITY = 1
MAX_PLUGIN_CAPACITY = 6
MAX_PLUGIN_SHOP_SLOTS = 2
PLUGIN_CONFIG_KEYS = ("pool", "choices", "initial", "capacity", "shop_slots")

DEFAULT_CODE = "custom_01"

# battle/constants.py 找不到时用的兜底值，与那边保持一致。
_FALLBACK_HP = {
    "MINION": 24,
    "PYLON": 80,
    "WARD": 100,
    "CYCLER": 50,
    "ALLOCATOR": 70,
    "QUANTIZER": 100,
    "GC_CORE": 600,
    "RUNNER": 20,
    "BRUTE": 96,
    "MARKSMAN": 48,
    "SHORT": 12,
    "SPLITTER": 96,
    "GATE": 96,
    "LOH": 320,
    "AD_SERVER": 160,
    "AD_LOADER": 40,
    "POPUP": 20,
    "AUTH_GATE": 160,
    "LOGIN": 50,
    "CAPTCHA": 60,
    "REQUEST": 20,
    "ENDPOINT": 80,
    "WORKER": 24,
    # 运行时内部区 Boss（仅 rt_08_refstorm）；与 battle.constants.DEFAULT_HP 一致。
    "REFSTORM": 420,
    "TWIN_A": 520, "TWIN_B": 520,
    "CAPTCHA_BOSS": 620, "GROK_BOSS": 740,
}

_HP_TABLE_NAMES = ("ENEMY_HP", "DEFAULT_HP", "NODE_HP")
_HP_CACHE = None


class LevelError(ValueError):
    """关卡数据或关卡文件不合法。"""


# ---------------------------------------------------------------- 工具
def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _clamp01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else float(v))


def _is_point(p):
    return (isinstance(p, (list, tuple)) and len(p) == 2
            and _is_number(p[0]) and _is_number(p[1])
            and 0.0 <= float(p[0]) <= 1.0
            and 0.0 <= float(p[1]) <= 1.0)


def _level_type(value):
    """把 ``type`` 归一到小写；缺省返回 battle；非法值返回 None。

    ``"event"`` 会原样返回：名字已预留，但校验层目前仍会拒绝。
    """
    if value is None:
        return DEFAULT_LEVEL_TYPE
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    if not text:
        return DEFAULT_LEVEL_TYPE
    if text in LEVEL_TYPES:
        return text
    return None


# ---------------------------------------------------------------- 插件配置
def _plugin_catalog_info():
    """读取插件目录的只读索引；目录故障返回 None（由调用方报错）。"""
    try:
        data = plugin_pool.load_catalog()
    except Exception:
        return None
    plugins = {p.get("id"): p for p in data.get("plugins", [])
               if isinstance(p, dict) and isinstance(p.get("id"), str)}
    pools = data.get("pools") if isinstance(data.get("pools"), dict) else {}
    direct = {pid for pid, p in plugins.items() if not p.get("synthesis_only")}
    return {"plugins": plugins, "pools": pools, "direct": direct}


def _named_plugin_pool(pool, info):
    raw = info["pools"].get(pool)
    if isinstance(raw, dict):
        raw = raw.get("ids")
    if not isinstance(raw, list):
        return None
    return {pid for pid in raw if isinstance(pid, str)}


def validate_plugin_config(config, where, errors):
    """校验关卡 ``plugin_config``；只读插件目录，不修改数据。"""
    if not isinstance(config, dict):
        errors.append("%s 必须是对象" % where)
        return
    for key in config:
        if key not in PLUGIN_CONFIG_KEYS:
            errors.append("%s 未知字段: %s（允许 %s）"
                          % (where, key, " / ".join(PLUGIN_CONFIG_KEYS)))
    info = _plugin_catalog_info()
    if info is None:
        errors.append("%s 无法读取插件目录，不能校验插件配置" % where)
        return

    pool_ids = set(info["direct"])
    if "pool" in config:
        pool = config.get("pool")
        if isinstance(pool, str):
            if not pool.strip():
                errors.append("%s.pool 必须是非空池名或插件 ID 数组" % where)
                pool_ids = set()
            else:
                named = _named_plugin_pool(pool.strip(), info)
                if named is None:
                    errors.append("%s.pool 未知插件池: %s" % (where, pool))
                    pool_ids = set()
                else:
                    pool_ids = named & info["direct"]
        elif isinstance(pool, list):
            pool_ids = set()
            for i, pid in enumerate(pool):
                pw = "%s.pool[%d]" % (where, i)
                if not isinstance(pid, str) or not pid.strip():
                    errors.append("%s 必须是非空插件 ID" % pw)
                elif pid in pool_ids:
                    errors.append("%s 重复: %s" % (pw, pid))
                elif pid not in info["direct"]:
                    errors.append("%s 未知或不可直接获得的插件: %s" % (pw, pid))
                else:
                    pool_ids.add(pid)
        else:
            errors.append("%s.pool 必须是池名字符串或插件 ID 数组" % where)
            pool_ids = set()

    if "choices" in config:
        choices = config.get("choices")
        if not isinstance(choices, list):
            errors.append("%s.choices 必须是插件 ID 数组" % where)
        else:
            seen = set()
            for i, pid in enumerate(choices):
                cw = "%s.choices[%d]" % (where, i)
                if not isinstance(pid, str) or not pid.strip():
                    errors.append("%s 必须是非空插件 ID" % cw)
                elif pid in seen:
                    errors.append("%s 重复: %s" % (cw, pid))
                elif pid not in info["direct"]:
                    errors.append("%s 未知或不可直接获得的插件: %s" % (cw, pid))
                elif pid not in pool_ids:
                    errors.append("%s 不在本关 pool 中: %s" % (cw, pid))
                else:
                    seen.add(pid)

    capacity = DEFAULT_PLUGIN_CAPACITY
    if "capacity" in config:
        raw_cap = config.get("capacity")
        if (not isinstance(raw_cap, int) or isinstance(raw_cap, bool)
                or not (MIN_PLUGIN_CAPACITY <= raw_cap <= MAX_PLUGIN_CAPACITY)):
            errors.append("%s.capacity 必须是 %d–%d 的整数"
                          % (where, MIN_PLUGIN_CAPACITY, MAX_PLUGIN_CAPACITY))
        else:
            capacity = raw_cap

    if "initial" in config:
        initial = config.get("initial")
        if not isinstance(initial, list):
            errors.append("%s.initial 必须是插件 ID 数组" % where)
        else:
            seen = set()
            for i, pid in enumerate(initial):
                iw = "%s.initial[%d]" % (where, i)
                if not isinstance(pid, str) or not pid.strip():
                    errors.append("%s 必须是非空插件 ID" % iw)
                elif pid in seen:
                    errors.append("%s 重复: %s" % (iw, pid))
                elif pid not in info["direct"]:
                    errors.append("%s 未知或不可直接获得的插件: %s" % (iw, pid))
                else:
                    seen.add(pid)
            if len(seen) > capacity:
                errors.append("%s.initial 数量 %d 超过插件容量 %d"
                              % (where, len(seen), capacity))

    if "shop_slots" in config:
        slots = config.get("shop_slots")
        if (not isinstance(slots, int) or isinstance(slots, bool)
                or not (0 <= slots <= MAX_PLUGIN_SHOP_SLOTS)):
            errors.append("%s.shop_slots 必须是 0–%d 的整数"
                          % (where, MAX_PLUGIN_SHOP_SLOTS))


def _normalize_plugin_config(config):
    """尽力整理 ``plugin_config``；非法输入由 ``validate_plugin_config`` 报错。"""
    if not isinstance(config, dict):
        return None
    out = {}
    if "pool" in config:
        pool = config.get("pool")
        if isinstance(pool, str) and pool.strip():
            out["pool"] = pool.strip()
        elif isinstance(pool, list):
            ids = []
            for pid in pool:
                if isinstance(pid, str) and pid.strip() and pid not in ids:
                    ids.append(pid.strip())
            out["pool"] = ids
    for key in ("choices", "initial"):
        if key in config and isinstance(config.get(key), list):
            ids = []
            for pid in config[key]:
                if isinstance(pid, str) and pid.strip() and pid not in ids:
                    ids.append(pid.strip())
            out[key] = ids
    capacity = config.get("capacity")
    if (isinstance(capacity, int) and not isinstance(capacity, bool)
            and MIN_PLUGIN_CAPACITY <= capacity <= MAX_PLUGIN_CAPACITY):
        out["capacity"] = capacity
    slots = config.get("shop_slots")
    if (isinstance(slots, int) and not isinstance(slots, bool)
            and 0 <= slots <= MAX_PLUGIN_SHOP_SLOTS):
        out["shop_slots"] = slots
    return out


def _wave_default_name(index):
    """``extra_waves[index]`` 在游戏里是第 index+2 波（第 1 波是关卡本体）。"""
    return "WAVE %d" % (index + 2)


def _hp_table():
    """惰性读取 battle.constants 的敌人 HP 表（名字兼容新旧版本）。"""
    global _HP_CACHE
    if _HP_CACHE is not None:
        return _HP_CACHE
    table = dict(_FALLBACK_HP)
    try:
        mod = importlib.import_module("memory_run.battle.constants")
    except Exception:          # pygame 没装 / 导入失败也不影响编辑与校验
        mod = None
    if mod is not None:
        for name in _HP_TABLE_NAMES:
            found = getattr(mod, name, None)
            if isinstance(found, dict):
                table.update({str(k).upper(): v for k, v in found.items()
                              if _is_number(v) and v > 0})
                break
    _HP_CACHE = table
    return table


def _allowed_kinds_for(code):
    """公开关卡只认 VALID_KINDS；指定内部关卡额外允许运行时 Boss 节点。"""
    extra = ()
    if isinstance(code, str):
        c = code.strip()
        if c in RUNTIME_INTERNAL_LEVEL_CODES:
            extra += RUNTIME_INTERNAL_KINDS
        if c in TWIN_INTERNAL_LEVEL_CODES:
            extra += TWIN_INTERNAL_KINDS
        if c in APP_BOSS_INTERNAL_LEVEL_CODES:
            extra += APP_BOSS_INTERNAL_KINDS
    if extra:
        return VALID_KINDS + extra
    return VALID_KINDS


def node_hp(kind):
    """返回某类节点的默认 HP；ROOT 返回 0（它本身不可被击杀）。"""
    kind = str(kind).upper()
    if kind == ROOT_KIND:
        return 0
    table = _hp_table()
    if kind in table:
        return int(table[kind])
    raise ValueError("未知节点类型: %r" % (kind,))


def enemy_group(kind):
    """返回 ``normal`` / ``elite`` / ``boss``；未知 kind 按普通处理。"""
    return ENEMY_GROUPS.get(str(kind).upper(), "normal")


def enemy_name(kind):
    """返回敌人中文名；未知 kind 原样返回。"""
    kind = str(kind).upper()
    return ENEMY_NAMES.get(kind, kind)


def enemy_radius(kind):
    """返回编辑器默认半径（1920 设计像素，调用方按当前宽度换算）。"""
    kind = str(kind).upper()
    return ENEMY_RADIUS.get(kind, ENEMY_RADIUS["MINION"])


def _default_name(kind, index):
    if kind == ROOT_KIND:
        return "SCOPE" if index == 0 else "SCOPE.%02d" % (index + 1)
    return "%s.%02d" % (kind, index + 1)


def _edge_parts(edge):
    """从关卡边（列表或对象）取 ``(a, b, kind)``；非法返回 None。"""
    if isinstance(edge, dict):
        a, b, kind = edge.get("a"), edge.get("b"), edge.get("kind")
    elif isinstance(edge, (list, tuple)) and len(edge) >= 3:
        a, b, kind = edge[0], edge[1], edge[2]
    else:
        return None
    if not isinstance(a, str) or not isinstance(b, str):
        return None
    return a, b, (kind.upper() if isinstance(kind, str) else kind)


def _strong_sources(edges, target_id):
    """按边顺序返回指向 ``target_id`` 的 STRONG 边来源节点 id。"""
    sources = []
    for edge in edges:
        parts = _edge_parts(edge)
        if parts is not None and parts[2] == "STRONG" and parts[1] == target_id:
            sources.append(parts[0])
    return sources


def _validate_gate_config(nodes, edges, where, errors):
    """校验某一波内 GATE 的 ``gate_id`` / ``gate_locks`` 字段。"""
    if not isinstance(nodes, list) or not isinstance(edges, list):
        return
    seen_ids = {}
    for i, node in enumerate(nodes):
        if not isinstance(node, dict) or node.get("kind") != "GATE":
            continue
        here = "%s[%d]" % (where, i)
        nid = node.get("id") if isinstance(node.get("id"), str) else ""

        gate_id = node.get("gate_id")
        if gate_id is not None:
            if not isinstance(gate_id, str) or not gate_id.strip():
                errors.append("%s.gate_id 必须是非空字符串" % here)
            else:
                text = gate_id.strip()
                if text in seen_ids:
                    errors.append("%s.gate_id 重复: %s" % (here, text))
                else:
                    seen_ids[text] = i

        locks = node.get("gate_locks")
        if locks is None:
            continue
        if not isinstance(locks, list):
            errors.append("%s.gate_locks 必须是来源节点 id 数组" % here)
            continue
        sources = _strong_sources(edges, nid)
        expected = min(GATE_LOCK_LIMIT, len(sources))
        if len(locks) > GATE_LOCK_LIMIT:
            errors.append("%s.gate_locks 最多 %d 条"
                          % (here, GATE_LOCK_LIMIT))
        if any(not isinstance(s, str) or not s for s in locks):
            errors.append("%s.gate_locks 的元素必须是非空节点 id" % here)
        elif len(set(locks)) != len(locks):
            errors.append("%s.gate_locks 不能重复" % here)
        else:
            missing = [s for s in locks if s not in sources]
            if missing:
                errors.append("%s.gate_locks 找不到对应的 STRONG 入边: %s"
                              % (here, ", ".join(missing)))
            if len(locks) != expected:
                errors.append(
                    "%s.gate_locks 需要 %d 条来源（当前 GATE 有 %d 条 STRONG 入边）"
                    % (here, expected, len(sources)))


def _normalize_gate_config(nodes, edges):
    """补齐 GATE 字段，并把锁边排到边列表前面。

    返回重排后的边列表。每个 GATE 的 ``gate_locks`` 最终都会是明确的
    来源 id 列表；即使原数据没有该字段，也按当前边顺序取前两条强入边，
    与 Battle 的自动选锁保持一致。
    """
    for node in nodes:
        if not isinstance(node, dict) or node.get("kind") != "GATE":
            continue
        gate_id = node.get("gate_id")
        if not isinstance(gate_id, str) or not gate_id.strip():
            node["gate_id"] = str(node.get("id") or "")
        else:
            node["gate_id"] = gate_id.strip()
        sources = _strong_sources(edges, node.get("id"))
        chosen = []
        raw = node.get("gate_locks")
        if isinstance(raw, list):
            for src in raw:
                if (isinstance(src, str) and src in sources
                        and src not in chosen
                        and len(chosen) < GATE_LOCK_LIMIT):
                    chosen.append(src)
        for src in sources:
            if len(chosen) >= GATE_LOCK_LIMIT:
                break
            if src not in chosen:
                chosen.append(src)
        node["gate_locks"] = chosen

    lock_pairs = set()
    for node in nodes:
        if not isinstance(node, dict) or node.get("kind") != "GATE":
            continue
        for src in node.get("gate_locks", []):
            lock_pairs.add((src, node.get("id")))
    locked, rest = [], []
    for edge in edges:
        a, b, ekind = edge
        if ekind == "STRONG" and (a, b) in lock_pairs:
            locked.append(edge)
        else:
            rest.append(edge)
    return locked + rest


def _safe_filename(code):
    text = str(code).strip()
    cleaned = "".join(ch if (ch.isalnum() or ch in "_-") else "_"
                      for ch in text).strip("_")
    return cleaned or "level"


def level_path(code):
    """``<LEVEL_DIR>/<code>.json``；code 里不安全的字符会被替换。"""
    return LEVEL_DIR / (_safe_filename(code) + ".json")


# ---------------------------------------------------------------- 校验
def validate_level(data):
    """校验关卡数据。

    返回错误信息列表；空列表表示合法。不抛异常，方便编辑器把原因
    直接显示在状态栏。
    """
    errors = []

    if not isinstance(data, dict):
        return ["关卡必须是 JSON 对象（dict）"]

    code = data.get("code")
    if not isinstance(code, str) or not code.strip():
        errors.append("code 必须是非空字符串")
    allowed_kinds = _allowed_kinds_for(code) if isinstance(code, str) else VALID_KINDS

    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append("title 必须是非空字符串")

    if "boss" in data and not isinstance(data.get("boss"), bool):
        errors.append("boss 必须是布尔值")

    # ------------------------------------------------------------ 类型 / 商店字段
    level_type = _level_type(data.get("type"))
    if level_type is None:
        errors.append("type 非法: %r（允许 battle / shop）"
                      % (data.get("type"),))
        level_type = DEFAULT_LEVEL_TYPE
    elif level_type == "event":
        errors.append("type 'event' 暂未支持（字段已预留，等后续版本）")
    is_shop = level_type == "shop"

    pool = data.get("pool")
    if pool is not None and (not isinstance(pool, str) or not pool.strip()):
        errors.append("pool 必须是非空字符串")

    shards = data.get("shards", 0)
    if shards is None:
        shards = 0
    if (not _is_number(shards) or float(shards) < 0
            or not float(shards).is_integer()):
        errors.append("shards 必须是 >=0 的整数")

    # ------------------------------------------------------------ 插件配置（#258）
    if "plugin_config" in data:
        validate_plugin_config(data.get("plugin_config"), "plugin_config", errors)

    # ------------------------------------------------------------ 节点
    nodes = data.get("nodes")
    ids = {}
    if nodes is None and is_shop:
        nodes = []
    if not isinstance(nodes, list):
        errors.append("nodes 必须是数组")
        nodes = []
    elif not nodes and not is_shop:
        errors.append("nodes 必须是非空数组")
    else:
        for i, spec in enumerate(nodes):
            where = "nodes[%d]" % i
            if not isinstance(spec, dict):
                errors.append("%s 必须是对象" % where)
                continue

            nid = spec.get("id")
            if not isinstance(nid, str) or not nid.strip():
                errors.append("%s.id 必须是非空字符串" % where)
            elif nid in ids:
                errors.append("节点 id 重复: %s" % nid)
            else:
                ids[nid] = i

            kind = spec.get("kind")
            if kind not in allowed_kinds:
                errors.append("%s.kind 非法: %r（允许 %s）"
                              % (where, kind, ", ".join(allowed_kinds)))

            if not _is_point(spec.get("p")):
                errors.append("%s.p 必须是两个 0..1 之间的数字" % where)

            hp = spec.get("hp")
            if hp is not None and (not _is_number(hp) or hp <= 0):
                errors.append("%s.hp 必须是正数" % where)

        if not is_shop and not any(
                isinstance(s, dict) and s.get("kind") == ROOT_KIND
                for s in nodes):
            errors.append("至少需要一个 ROOT 节点")

    # ------------------------------------------------------------ 边
    edges = data.get("edges", [])
    if not isinstance(edges, list):
        errors.append("edges 必须是数组")
        edges = []

    seen = set()
    for i, edge in enumerate(edges):
        where = "edges[%d]" % i

        if isinstance(edge, dict):
            a, b, kind = edge.get("a"), edge.get("b"), edge.get("kind")
        elif isinstance(edge, (list, tuple)) and len(edge) >= 3:
            a, b, kind = edge[0], edge[1], edge[2]
        else:
            errors.append("%s 必须是 [起点, 终点, 类型]" % where)
            continue

        if not isinstance(a, str) or not isinstance(b, str):
            errors.append("%s 的端点必须是节点 id 字符串" % where)
        elif a not in ids or b not in ids:
            missing = [x for x in (a, b) if x not in ids]
            errors.append("%s 的端点不存在: %s" % (where, ", ".join(missing)))
        else:
            if a == b:
                errors.append("%s 不能是自环（%s）" % (where, a))
            key = (a, b)
            if key in seen:
                errors.append("%s 是重复边（%s -> %s）" % (where, a, b))
            seen.add(key)

        ekind = kind.upper() if isinstance(kind, str) else kind
        if ekind not in EDGE_TYPES:
            errors.append("%s.kind 必须是 STRONG 或 WEAK（当前 %r）"
                          % (where, kind))

    _validate_gate_config(nodes, edges, "nodes", errors)

    # ------------------------------------------------------------ 后续波次
    waves = data.get("extra_waves", [])
    if not isinstance(waves, list):
        errors.append("extra_waves 必须是数组")
        waves = []
    elif is_shop and waves:
        errors.append("商店关卡不支持 extra_waves")
    for wi, wave in enumerate(waves):
        where = "extra_waves[%d]" % wi
        if not isinstance(wave, dict):
            errors.append("%s 必须是对象" % where)
            continue

        wname = wave.get("name")
        if wname is not None and (not isinstance(wname, str) or not wname.strip()):
            errors.append("%s.name 必须是非空字符串" % where)

        wwait = wave.get("wait")
        if wwait is not None and (not _is_number(wwait)
                                  or float(wwait) < MIN_WAVE_WAIT):
            errors.append("%s.wait 必须是 >= %.1f 的数字"
                          % (where, MIN_WAVE_WAIT))

        wspawn = wave.get("spawn")
        if wspawn is not None and (
                not isinstance(wspawn, str)
                or wspawn.strip().lower() not in WAVE_SPAWN_MODES):
            errors.append("%s.spawn 必须是 %s 之一"
                          % (where, " / ".join(WAVE_SPAWN_MODES)))

        wentr = wave.get("entrances")
        if wentr is not None:
            if not isinstance(wentr, list):
                errors.append("%s.entrances 必须是数组" % where)
            else:
                for ei, pt in enumerate(wentr):
                    if not _is_point(pt):
                        errors.append("%s.entrances[%d] 必须是 0..1 坐标"
                                      % (where, ei))

        wnodes = wave.get("nodes")
        wids = set()
        if not isinstance(wnodes, list) or not wnodes:
            errors.append("%s.nodes 必须是非空数组" % where)
        else:
            for ni, spec in enumerate(wnodes):
                nw = "%s.nodes[%d]" % (where, ni)
                if not isinstance(spec, dict):
                    errors.append("%s 必须是对象" % nw)
                    continue
                nid = spec.get("id")
                if not isinstance(nid, str) or not nid.strip():
                    errors.append("%s.id 必须是非空字符串" % nw)
                elif nid in wids:
                    errors.append("%s.id 重复: %s" % (nw, nid))
                else:
                    wids.add(nid)
                kind = spec.get("kind")
                if kind not in allowed_kinds:
                    errors.append("%s.kind 非法: %r" % (nw, kind))
                if not _is_point(spec.get("p")):
                    errors.append("%s.p 必须是两个 0..1 之间的数字" % nw)
        wedges = wave.get("edges", [])
        if not isinstance(wedges, list):
            errors.append("%s.edges 必须是数组" % where)
            continue
        wseen = set()
        for ei, edge in enumerate(wedges):
            ew = "%s.edges[%d]" % (where, ei)
            if isinstance(edge, dict):
                a, b, kind = edge.get("a"), edge.get("b"), edge.get("kind")
            elif isinstance(edge, (list, tuple)) and len(edge) >= 3:
                a, b, kind = edge[0], edge[1], edge[2]
            else:
                errors.append("%s 必须是 [起点, 终点, 类型]" % ew)
                continue
            if not isinstance(a, str) or not isinstance(b, str):
                errors.append("%s 的端点必须是节点 id 字符串" % ew)
                continue
            if a not in wids or b not in wids:
                errors.append("%s 的端点不存在" % ew)
                continue
            if a == b:
                errors.append("%s 不能是自环" % ew)
            if (a, b) in wseen:
                errors.append("%s 是重复边" % ew)
            wseen.add((a, b))
            ekind = kind.upper() if isinstance(kind, str) else kind
            if ekind not in EDGE_TYPES:
                errors.append("%s.kind 必须是 STRONG 或 WEAK" % ew)

        _validate_gate_config(
            wnodes if isinstance(wnodes, list) else [], wedges,
            "%s.nodes" % where, errors)

    return errors


# ---------------------------------------------------------------- 归一化
def normalize_level(data):
    """把关卡整理成统一形状，同时保留所有额外字段。

    会补齐 code/title/cn/zone/danger/boss/type/shards，把节点 ``p`` 变成
    ``[x, y]`` 浮点、边变成 ``[a, b, "STRONG"]``，并给缺 HP 的敌人
    填上 ``node_hp(kind)``。非法输入是 ``validate_level`` 的职责，这里
    只做尽力而为的修补（如坐标越界会被夹回 0..1）。
    """
    if not isinstance(data, dict):
        raise LevelError("关卡必须是 JSON 对象（dict）")

    out = copy.deepcopy(data)

    code = str(out.get("code") or "").strip() or DEFAULT_CODE
    allowed_kinds = _allowed_kinds_for(code)
    title = str(out.get("title") or "").strip() or code.upper()
    cn = str(out.get("cn") or "").strip() or title

    out["code"] = code
    out["title"] = title
    out["cn"] = cn

    zone = out.get("zone", 0)
    out["zone"] = int(zone) if _is_number(zone) else 0
    danger = out.get("danger", 1)
    out["danger"] = int(danger) if _is_number(danger) else 1
    out["boss"] = bool(out.get("boss", False))

    level_type = _level_type(out.get("type"))
    if level_type is None or level_type == "event":
        level_type = DEFAULT_LEVEL_TYPE
    out["type"] = level_type

    pool = out.get("pool")
    if isinstance(pool, str) and pool.strip():
        out["pool"] = pool.strip()
    else:
        out.pop("pool", None)

    shards = out.get("shards", 0)
    if (_is_number(shards) and float(shards) >= 0
            and float(shards).is_integer()):
        out["shards"] = int(shards)
    else:
        out["shards"] = 0

    if "plugin_config" in out:
        cfg = _normalize_plugin_config(out.get("plugin_config"))
        if cfg is None:
            out.pop("plugin_config", None)
        else:
            out["plugin_config"] = cfg

    # ------------------------------------------------------------ 节点
    nodes = []
    raw_nodes = out.get("nodes")
    for i, spec in enumerate(raw_nodes if isinstance(raw_nodes, list) else []):
        if not isinstance(spec, dict):
            continue
        node = copy.deepcopy(spec)

        kind = str(node.get("kind") or "").strip().upper()
        node["kind"] = kind

        nid = str(node.get("id") or "").strip() or "node_%d" % (i + 1)
        node["id"] = nid

        p = node.get("p")
        if _is_point(p):
            node["p"] = [float(p[0]), float(p[1])]
        else:
            node["p"] = [0.5, 0.5]

        name = node.get("name")
        if not isinstance(name, str) or not name.strip():
            node["name"] = _default_name(kind, i)

        hp = node.get("hp")
        if _is_number(hp) and hp > 0:
            node["hp"] = int(hp) if float(hp).is_integer() else float(hp)
        elif kind in KEEP_ENEMIES or (kind in RUNTIME_INTERNAL_KINDS
                                      and kind in allowed_kinds) \
                or (kind in TWIN_INTERNAL_KINDS and kind in allowed_kinds) \
                or (kind in APP_BOSS_INTERNAL_KINDS and kind in allowed_kinds):
            node["hp"] = node_hp(kind)
        else:
            node.pop("hp", None)

        nodes.append(node)
    out["nodes"] = nodes

    # ------------------------------------------------------------ 边
    edges = []
    raw_edges = out.get("edges")
    for edge in (raw_edges if isinstance(raw_edges, list) else []):
        if isinstance(edge, dict):
            a, b, kind = edge.get("a"), edge.get("b"), edge.get("kind")
        elif isinstance(edge, (list, tuple)) and len(edge) >= 3:
            a, b, kind = edge[0], edge[1], edge[2]
        else:
            continue
        if not isinstance(a, str) or not isinstance(b, str):
            continue
        ekind = kind.upper() if isinstance(kind, str) else ""
        if ekind not in EDGE_TYPES:
            ekind = "STRONG"
        edges.append([a, b, ekind])
    out["edges"] = _normalize_gate_config(nodes, edges)

    # ------------------------------------------------------------ 后续波次
    waves = []
    raw_waves = out.get("extra_waves")
    for wi, wave in enumerate(raw_waves if isinstance(raw_waves, list) else []):
        if not isinstance(wave, dict):
            continue
        wout = copy.deepcopy(wave)
        wout["name"] = (str(wout.get("name") or "").strip()
                        or _wave_default_name(wi))

        wwait = wout.get("wait", DEFAULT_WAVE_WAIT)
        if not _is_number(wwait) or float(wwait) < MIN_WAVE_WAIT:
            wwait = DEFAULT_WAVE_WAIT
        wout["wait"] = (int(wwait) if float(wwait).is_integer()
                        else float(wwait))

        wspawn = wout.get("spawn", DEFAULT_WAVE_SPAWN)
        if (not isinstance(wspawn, str)
                or wspawn.strip().lower() not in WAVE_SPAWN_MODES):
            wspawn = DEFAULT_WAVE_SPAWN
        else:
            wspawn = wspawn.strip().lower()
        wout["spawn"] = wspawn

        raw_entr = wout.get("entrances")
        if isinstance(raw_entr, list):
            entr = [[float(pt[0]), float(pt[1])]
                    for pt in raw_entr if _is_point(pt)]
            if entr:
                wout["entrances"] = entr
            else:
                wout.pop("entrances", None)
        else:
            wout.pop("entrances", None)

        wnodes = []
        raw_wnodes = wave.get("nodes")
        for i, spec in enumerate(raw_wnodes if isinstance(raw_wnodes, list) else []):
            if not isinstance(spec, dict):
                continue
            node = copy.deepcopy(spec)
            kind = str(node.get("kind") or "").strip().upper()
            node["kind"] = kind
            node["id"] = str(node.get("id") or "").strip() or "wave%d_%d" % (wi + 1, i + 1)
            p = node.get("p")
            node["p"] = ([float(p[0]), float(p[1])] if _is_point(p)
                         else [0.5, 0.5])
            if not isinstance(node.get("name"), str) or not node["name"].strip():
                node["name"] = _default_name(kind, i)
            hp = node.get("hp")
            if _is_number(hp) and hp > 0:
                node["hp"] = int(hp) if float(hp).is_integer() else float(hp)
            elif kind in KEEP_ENEMIES or (kind in RUNTIME_INTERNAL_KINDS
                                          and kind in allowed_kinds) \
                    or (kind in TWIN_INTERNAL_KINDS
                        and kind in allowed_kinds) \
                    or (kind in APP_BOSS_INTERNAL_KINDS
                        and kind in allowed_kinds):
                node["hp"] = node_hp(kind)
            wnodes.append(node)
        wout["nodes"] = wnodes
        wedges = []
        for edge in (wave.get("edges") if isinstance(wave.get("edges"), list) else []):
            if isinstance(edge, dict):
                a, b, kind = edge.get("a"), edge.get("b"), edge.get("kind")
            elif isinstance(edge, (list, tuple)) and len(edge) >= 3:
                a, b, kind = edge[0], edge[1], edge[2]
            else:
                continue
            if not isinstance(a, str) or not isinstance(b, str):
                continue
            ekind = kind.upper() if isinstance(kind, str) else ""
            if ekind not in EDGE_TYPES:
                ekind = "STRONG"
            wedges.append([a, b, ekind])
        wout["edges"] = _normalize_gate_config(wnodes, wedges)
        waves.append(wout)
    out["extra_waves"] = waves

    return out


# ---------------------------------------------------------------- 新建
def new_level(code=DEFAULT_CODE, title=None, cn=None, zone=0, danger=1,
              boss=False, type=DEFAULT_LEVEL_TYPE, pool=None, shards=0,
              plugin_config=None, **extra):
    """新建一张空白关卡。

    默认是只含 ROOT 的战斗关卡；``type="shop"`` 时建商店关卡，不生成
    节点/边，并写入 ``pool`` / ``shards``。``extra`` 里的关卡级字段
    （如 intro/hint/tips）会一并保留。
    """
    code = str(code or DEFAULT_CODE).strip() or DEFAULT_CODE
    title = str(title or "").strip() or code.upper()
    cn = str(cn or "").strip() or title

    level_type = _level_type(type) or DEFAULT_LEVEL_TYPE
    if level_type == "event":
        level_type = DEFAULT_LEVEL_TYPE

    out = copy.deepcopy(extra)
    out.update({
        "code": code,
        "title": title,
        "cn": cn,
        "zone": int(zone) if _is_number(zone) else 0,
        "danger": int(danger) if _is_number(danger) else 1,
        "boss": bool(boss),
        "type": level_type,
        "shards": int(shards) if (_is_number(shards) and float(shards) >= 0
                                  and float(shards).is_integer()) else 0,
        "nodes": [],
        "edges": [],
        "extra_waves": [],
    })
    if isinstance(pool, str) and pool.strip():
        out["pool"] = pool.strip()
    if isinstance(plugin_config, dict):
        out["plugin_config"] = copy.deepcopy(plugin_config)
    if level_type == "battle":
        out["nodes"] = [{
            "id": "scope",
            "kind": ROOT_KIND,
            "p": [0.5, 0.08],
            "name": "SCOPE",
        }]
    return out


# ---------------------------------------------------------------- 读写
def load_level_file(path):
    """读取并校验单个关卡文件，返回归一化后的 data。"""
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LevelError("%s: 读取失败: %s" % (path.name, exc))

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LevelError("%s: JSON 解析失败: %s" % (path.name, exc))

    errors = validate_level(data)
    if errors:
        raise LevelError("%s: %s" % (path.name, "；".join(errors)))
    return normalize_level(data)


def load_levels(dir=None):
    """读取目录下全部 ``*.json``，返回按 code 排序的关卡列表。

    任意一个文件不合法都会抛 :class:`LevelError`；只想跳过坏文件时，
    请自己遍历目录并逐文件调用 :func:`load_level_file`。
    """
    folder = Path(dir) if dir is not None else LEVEL_DIR
    if not folder.is_dir():
        raise LevelError("关卡目录不存在: %s" % folder)

    levels = []
    for path in sorted(folder.glob("*.json")):
        levels.append(load_level_file(path))
    levels.sort(key=lambda lv: str(lv.get("code", "")))
    return levels


def save_level(level, path=None):
    """校验后把关卡写入 JSON；校验失败抛 :class:`LevelError` 且不落盘。

    ``path`` 省略时写到 ``LEVEL_DIR/<code>.json``。
    """
    errors = validate_level(level)
    if errors:
        raise LevelError("；".join(errors))

    data = normalize_level(level)
    target = Path(path) if path is not None else level_path(data["code"])
    target.parent.mkdir(parents=True, exist_ok=True)

    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp = target.with_name(target.name + ".tmp")
    try:
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(target)
    except OSError as exc:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise LevelError("写入失败: %s: %s" % (target, exc))
    return target

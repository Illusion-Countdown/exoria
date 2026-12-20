# -*- coding: utf-8 -*-
"""运行层插件目录读取与事件/奖励 ``grant_plugin`` 候选解析（内容侧，#175 C 部分）。

只依赖标准库。插件触发效果由 #175 运行时消费本目录。
"""
import json
from pathlib import Path

PLUGIN_FILE = Path(__file__).resolve().parent / "plugins" / "plugins.json"
PLUGIN_POOL_ID = "runtime_plugin"


class PluginError(ValueError):
    """插件目录或授予请求不合法。"""


def load_plugins(path=None):
    path = Path(path or PLUGIN_FILE)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PluginError("插件目录读取失败: %s" % exc)
    plugins = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(plugins, list) or not plugins:
        raise PluginError("插件目录没有 plugins 列表")
    return plugins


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


def grant_candidates(spec, installed=()):
    """返回 ``grant_plugin`` 当前可授予的插件 id；没有合法目标抛 PluginError。"""
    spec = spec or {}
    installed = list(installed or [])
    plugins = [p for p in load_plugins() if not p.get("synthesis_only")]
    if spec.get("id"):
        p = next((x for x in plugins if x.get("id") == spec.get("id")), None)
        if p is None:
            raise PluginError("未知插件: %s" % spec.get("id"))
        if p["id"] in installed:
            raise PluginError("已安装同名插件: %s" % p["id"])
        return [p["id"]]
    if spec.get("pool") != PLUGIN_POOL_ID:
        raise PluginError("未知插件池: %s" % spec.get("pool"))
    candidates = sorted(p["id"] for p in plugins if p["id"] not in installed)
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

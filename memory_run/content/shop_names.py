# -*- coding: utf-8 -*-
"""两层商店的店名表。只读内容模块，不依赖 UI / pygame。"""

SHOP_NAMES = {
    # 运行时层：栈、寄存器、堆、野指针、断点。
    "runtime": (
        "栈底黑市",
        "寄存器当铺",
        "野指针暗栈",
        "堆外补给所",
        "零号缓存库",
        "断点典当行",
    ),
    # 应用层：页表、事件总线、网关、路由、中间件。
    "application": (
        "页表黑金库",
        "事件总线交易所",
        "网关暗市",
        "路由典当行",
        "中间件黑箱",
        "沙箱补给站",
    ),
    "kernel": (
        "内核黑匣子",
        "特权级暗仓",
    ),
}


def shop_names_for(layer):
    """返回该层的商店名元组；未知层回退运行时层。"""
    key = str(layer or "runtime")
    return SHOP_NAMES.get(key) or SHOP_NAMES["runtime"]


def shop_name(layer, index=0):
    """按该层第 index 个商店取固定店名。"""
    names = shop_names_for(layer)
    try:
        n = int(index)
    except (TypeError, ValueError):
        n = 0
    return names[n % len(names)]


def name_shop_nodes(commits, layer):
    """给地图里的商店节点按出现顺序补齐 ``name``（已有名字不覆盖）。

    同一张图内商店数量不超过店名池长度，因此每个商店都有独立店名；
    返回原列表，方便生成器/读档时原地补齐旧地图。
    """
    index = 0
    for commit in commits or []:
        if not isinstance(commit, dict) or commit.get("type") != "shop":
            continue
        if not str(commit.get("name") or "").strip():
            commit["name"] = shop_name(layer, index)
        index += 1
    return commits

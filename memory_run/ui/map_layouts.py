# -*- coding: utf-8 -*-
"""五种地图布局（每层各五张）：入口预览与正式地图共用同一套归一化坐标。

每张地图仍是左→右的推进方向（起点在左下、终点在右上/上方），但中心线、
分叉宽度与轨道摆动不同，避免五张地图都变成同一条盘山 S 折线。
"""

import math

MAP_LAYOUTS = {
    "runtime": [
        {
            "key": "echo_gorge", "name": "回响裂谷",
            # 两段深谷回声：高峰—谷底—高峰，而不是一条平滑 S。
            "centers": [0.82, 0.62, 0.34, 0.28, 0.44, 0.62, 0.56, 0.34, 0.24, 0.28, 0.36],
            "offsets": [0.045, 0.052, 0.060, 0.055, 0.060, 0.055, 0.060, 0.055, 0.060, 0.055, 0.050],
        },
        {
            "key": "switchback", "name": "盘山栈道",
            # 经典盘山 S（seed=1 时命中，与旧主视觉连续）。
            "centers": [0.82, 0.6425, 0.47, 0.305, 0.235, 0.37, 0.535, 0.6825, 0.73, 0.5675, 0.345],
            "offsets": [0.058, 0.065, 0.070, 0.072, 0.070, 0.068, 0.070, 0.072, 0.070, 0.065, 0.058],
        },
        {
            "key": "fanout_coral", "name": "扇出珊瑚",
            # 中段扇出最大、两端收束的珊瑚扇。
            "centers": [0.80, 0.76, 0.70, 0.63, 0.55, 0.47, 0.39, 0.33, 0.29, 0.26, 0.25],
            "offsets": [0.025, 0.045, 0.070, 0.100, 0.130, 0.155, 0.150, 0.125, 0.090, 0.055, 0.030],
        },
        {
            "key": "twin_isles", "name": "双核浮岛",
            # 两团浮岛：左侧鼓包—中央窄桥—右侧鼓包。
            "centers": [0.78, 0.70, 0.55, 0.48, 0.44, 0.45, 0.42, 0.34, 0.25, 0.20, 0.24],
            "offsets": [0.030, 0.075, 0.110, 0.100, 0.065, 0.025, 0.030, 0.080, 0.120, 0.105, 0.040],
        },
        {
            "key": "hollow_ring", "name": "环形空洞",
            # 上下双弧围出中央空洞。
            "centers": [0.80, 0.74, 0.66, 0.57, 0.49, 0.43, 0.37, 0.32, 0.28, 0.25, 0.24],
            "offsets": [0.025, 0.045, 0.085, 0.120, 0.155, 0.180, 0.180, 0.150, 0.110, 0.070, 0.035],
        },
    ],
    "application": [
        {
            "key": "double_helix", "name": "双螺旋握手",
            "centers": [0.82, 0.72, 0.62, 0.52, 0.42, 0.34, 0.28, 0.24, 0.21, 0.20, 0.20],
            "offsets": [0.050, 0.090, 0.060, 0.090, 0.060, 0.090, 0.060, 0.090, 0.060, 0.080, 0.055],
            "xwave": 0.015,
        },
        {
            "key": "stack_ascent", "name": "栈帧攀升",
            # 阶梯状上升（每两级一个平台），区别于平滑曲线。
            "centers": [0.82, 0.82, 0.70, 0.70, 0.56, 0.56, 0.44, 0.44, 0.32, 0.32, 0.20],
            "offsets": [0.060] * 11,
        },
        {
            "key": "popup_pulse", "name": "弹窗脉冲",
            # 对角线上两次向上鼓包。
            "centers": [0.78, 0.70, 0.62, 0.54, 0.42, 0.62, 0.54, 0.46, 0.34, 0.54, 0.20],
            "offsets": [0.045, 0.050, 0.060, 0.055, 0.080, 0.055, 0.050, 0.060, 0.080, 0.050, 0.045],
        },
        {
            "key": "cache_hive", "name": "缓存蜂巢",
            # 上/下错位的蜂窝爬升，配轻微 x 摆动。
            "centers": [0.80, 0.62, 0.70, 0.54, 0.60, 0.46, 0.50, 0.38, 0.40, 0.30, 0.24],
            "offsets": [0.065] * 11,
            "xwave": 0.018,
        },
        {
            "key": "dual_bus", "name": "双轨总线",
            # 三条并行总线轨道，宽间距 + 平缓抬升。
            "centers": [0.80, 0.77, 0.72, 0.67, 0.62, 0.56, 0.50, 0.44, 0.38, 0.32, 0.26],
            "offsets": [0.105] * 11,
        },
    ],
}


def variants_for(layer):
    return list(MAP_LAYOUTS.get(str(layer or "runtime"), MAP_LAYOUTS["runtime"]))


def variant_index_for_map(map_data):
    """按 seed 稳定选图；也支持 map data 显式指定 variant（键名/序号）。"""
    data = map_data or {}
    layer = str(data.get("layer") or "runtime")
    variants = variants_for(layer)
    raw = data.get("map_variant", data.get("variant"))
    if isinstance(raw, str):
        for i, v in enumerate(variants):
            if raw in (v["key"], v["name"]):
                return i
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw % len(variants)
    try:
        seed = int(data.get("seed") or 0)
    except (TypeError, ValueError):
        seed = 0
    return seed % len(variants)


def variant_for_map(map_data):
    data = map_data or {}
    layer = str(data.get("layer") or "runtime")
    return variants_for(layer)[variant_index_for_map(data)]


def _sample(values, t):
    if not values:
        return 0.5
    if len(values) == 1:
        return float(values[0])
    t = max(0.0, min(1.0, float(t)))
    f = t * (len(values) - 1)
    i = min(len(values) - 2, int(f))
    k = f - i
    return float(values[i]) * (1 - k) + float(values[i + 1]) * k


def normalized_layout(map_data):
    """返回 {commit_id: (nx, ny)}；入口缩略图和正式地图必须调用此函数。"""
    data = map_data or {}
    commits = list(data.get("commits") or [])
    if not commits:
        return {}
    layer = str(data.get("layer") or "runtime")
    variant = variant_for_map(data)
    lanes = list(data.get("lanes") or ["L1", "L2", "L3"])
    mid = (len(lanes) - 1) / 2.0
    ranks = [int(c.get("rank", 0) or 0) for c in commits]
    lo, hi = min(ranks), max(ranks)
    span = max(1, hi - lo)
    # 30 节点扩容地图：设计骨架自带每列纵坐标 y 与显式列数 columns，
    # 直接按画板坐标归一化（不再套用旧 25 节点 3 lane 弯带公式）。
    if all(isinstance(c.get("y"), (int, float)) and not isinstance(c.get("y"), bool)
           for c in commits):
        ys = [float(c["y"]) for c in commits]
        ylo, yhi = min(ys), max(ys)
        yspan = max(1e-6, yhi - ylo)
        norm = {}
        # 按列归组，既保留每张图独特的宏观大曲线，又把不同种子的线间距与起伏收敛到舒适平滑区间
        by_rank = {}
        for c, rank, y in zip(commits, ranks, ys):
            t = (rank - lo) / float(span)
            vy = (y - ylo) / yspan if yhi > ylo else 0.5
            nx = 0.045 + 0.91 * t
            ny = 0.09 + 0.82 * vy
            cid = c.get("id")
            norm[cid] = (max(0.02, min(0.98, nx)), max(0.07, min(0.93, ny)))
            by_rank.setdefault(rank, []).append((ny, cid))

        if len(commits) == 30 and data.get("map_key"):
            # 按 seed 生成 2～3 段柔和蜿蜒波浪，配合左下起点 → 右上终点的斜向爬升主轴
            try:
                seed_i = int(data.get("seed") or 0)
            except (TypeError, ValueError):
                seed_i = 0
            phase = ((seed_i * 1.6180339) % 1.0) * 6.2831853
            wave_amp = 0.055 + ((seed_i * 37) % 17) / 17.0 * 0.035
            wave_freq = 2.0 + ((seed_i * 13) % 7) / 7.0 * 1.1

            # 1) 稳定同列节点间距，同时沿对角线左下 → 右上布局并保留各图宏观地形起伏
            for rank, items in by_rank.items():
                items.sort(key=lambda pair: (pair[0], str(pair[1])))
                t_col = (rank - lo) / float(span)
                diag_y = 0.80 - 0.58 * t_col
                # 两端（起点、终点）收束锚定，中段展开平滑蜿蜒起伏
                env = math.sin(t_col * 3.1415926)
                seed_shift = math.sin(t_col * 3.1415926 * wave_freq + phase) * wave_amp * env
                k = len(items)
                if k == 1:
                    orig_y, cid = items[0]
                    cy = diag_y + (orig_y - 0.5) * 0.44 + seed_shift
                    norm[cid] = (norm[cid][0], max(0.10, min(0.90, cy)))
                    continue
                orig_ys = [p[0] for p in items]
                orig_span = orig_ys[-1] - orig_ys[0]
                orig_mid = (orig_ys[0] + orig_ys[-1]) * 0.5
                min_span = min(0.50, 0.20 * (k - 1))
                max_span = min(0.60, 0.28 * (k - 1))
                target_span = max(min_span, min(max_span, orig_span * 0.78 + 0.05))
                cy = diag_y + (orig_mid - 0.5) * 0.48 + seed_shift
                half = target_span * 0.5
                cy = max(0.08 + half, min(0.92 - half, cy))
                for idx_i, (_, cid) in enumerate(items):
                    frac = idx_i / float(k - 1) - 0.5
                    ny = cy + frac * target_span
                    norm[cid] = (norm[cid][0], max(0.08, min(0.92, ny)))

            # 2) 一轮轻度沿边平滑，保持起点/终点锚定在左下与右上，保证同列顺序与最小线缝
            neighbors = {cid: [] for cid in norm}
            for edge in data.get("links", []):
                a, b = edge.get("from"), edge.get("to")
                if a in norm and b in norm:
                    neighbors[a].append(b)
                    neighbors[b].append(a)
            rank_of = {c.get("id"): int(c.get("rank", 0) or 0) for c in commits}
            for _ in range(1):
                updated = {}
                for cid, (x, y) in norm.items():
                    r_id = rank_of.get(cid)
                    nb = neighbors.get(cid)
                    if r_id in (lo, hi) or not nb:
                        updated[cid] = (x, y)
                    else:
                        avg_y = sum(norm[n][1] for n in nb) / float(len(nb))
                        delta = (avg_y - y) * 0.18
                        updated[cid] = (x, max(0.08, min(0.92, y + max(-0.045, min(0.045, delta)))))
                # 保证同列节点不越序、不挤窄
                for rank, items in by_rank.items():
                    cids = [cid for _, cid in sorted(items, key=lambda pair: (pair[0], str(pair[1])))]
                    if len(cids) < 2:
                        continue
                    min_gap = 0.17 if len(cids) <= 3 else 0.15
                    ys_col = [updated[cid][1] for cid in cids]
                    for i in range(1, len(ys_col)):
                        if ys_col[i] - ys_col[i - 1] < min_gap:
                            mid = (ys_col[i] + ys_col[i - 1]) * 0.5
                            ys_col[i - 1] = mid - min_gap * 0.5
                            ys_col[i] = mid + min_gap * 0.5
                    # 边界回拉
                    if ys_col[0] < 0.08:
                        shift = 0.08 - ys_col[0]
                        ys_col = [v + shift for v in ys_col]
                    if ys_col[-1] > 0.92:
                        shift = ys_col[-1] - 0.92
                        ys_col = [v - shift for v in ys_col]
                    for cid, ny in zip(cids, ys_col):
                        updated[cid] = (updated[cid][0], max(0.08, min(0.92, ny)))
                norm = updated
        return norm
    norm = {}
    for c, rank in zip(commits, ranks):
        t = (rank - lo) / float(span)
        li = lanes.index(c.get("lane")) if c.get("lane") in lanes else int(mid)
        lp = ((li - mid) / mid) if mid > 0 else 0.0
        center = _sample(variant.get("centers"), t)
        off = _sample(variant.get("offsets"), t)
        wave = float(variant.get("xwave") or 0.0) * (1 if int(round(t * 10)) % 2 == 0 else -1)
        nx = 0.045 + 0.91 * t + lp * wave
        ny = center + lp * off
        norm[c.get("id")] = (max(0.02, min(0.98, nx)), max(0.05, min(0.95, ny)))
    return norm

# -*- coding: utf-8 -*-
"""轻量自定义关卡编辑器。

用法：
    python tools/level_editor.py
    python tools/level_editor.py --load memory_run/content/levels/custom_01.json
    python tools/level_editor.py --check

操作：
    1-7            选择旧 7 种敌人类型
    Shift+1-7      选择 v0.6 新增 7 种敌人类型（点击右列也可）
    Alt+1-9        选择 v0.8 应用层 9 种敌人类型（下方区块；Ctrl+1-9 同效）
    L              切换 GATE 锁边模式；点击 GATE 的 STRONG 入边切换锁
    + / -          放置数量
    左键           放置 / 选中 / 拖动
    右键           删除节点
    Tab            手动连边模式
    E              切换 STRONG / WEAK
    B              切换选中节点的 Boss 标记
    Delete         删除选中节点
    Ctrl+S         保存
    F              切换下一张关卡
    N              新建关卡（沿用当前类型）
    T              切换关卡类型 battle / shop
    P              编辑商店池 pool（Enter 确认 / Esc 取消）
    S              编辑初始碎片 shards（Enter 确认 / Esc 取消）
    点击左侧 PLUGIN 字段：编辑 plugin_config 的 pool / choices / initial /
                   capacity / shop_slots（Enter 确认 / Esc 取消；列表用逗号分隔）
    [ / ]          碎片 -10 / +10
    , / .          上一波 / 下一波
    O              出生口编辑模式（左键加、右键删）
    W / M / R      编辑当前波次的 wait / spawn / name
    Esc            退出
"""
import argparse
import copy
import math
import os
import re
import sys
from pathlib import Path

if "--check" in sys.argv:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run.const import (
    W, H, PLAY, BG, BG2, DIM, DIM2, WHITE, CYAN, AMBER, GREEN, RED,
    GOLD, PURPLE, blit_text, dim, panel, glow, vdist,
)
from memory_run.battle.constants import ENEMY_HP, ENEMY_COLORS
from memory_run.ui import enemy_art
from memory_run.content.level_schema import (
    DEFAULT_WAVE_SPAWN, EDGE_TYPES, GATE_LOCK_LIMIT, KEEP_ENEMIES, LEVEL_DIR,
    LevelError, MIN_WAVE_WAIT, WAVE_SPAWN_MODES, enemy_group, enemy_name,
    enemy_radius, load_level_file, load_levels, new_level, node_hp,
    save_level, validate_level,
)

FPS = 60
PANEL_W = 310
CANVAS = pygame.Rect(PANEL_W, 74, W - PANEL_W, PLAY.h - 74)


def _edge_kind_label(kind):
    return "WEAK" if kind == "WEAK" else "STRONG"


def _split_plugin_ids(text):
    """编辑器输入：逗号（中英文）/空白分隔的插件 ID 列表。"""
    return [part for part in re.split(r"[,，\s]+", str(text or "").strip()) if part]


def _abbrev(text, limit=22):
    text = str(text)
    return text if len(text) <= limit else text[:limit - 1] + "…"


class LevelEditor:
    def __init__(self, path=None):
        pygame.init()
        pygame.display.set_caption("RE-AI // Level Editor")
        flags = pygame.SCALED
        self.screen = pygame.display.set_mode((W, H), flags)
        self.clock = pygame.time.Clock()
        self.t = 0.0
        self.kind = "MINION"
        self.count = 1
        self.edge_kind = "STRONG"
        self.edge_mode = False
        self.edge_start = None
        self.selected = None
        self.dragging = False
        self.drag_off = (0.0, 0.0)
        self.status = ""
        self.files = []
        self.file_idx = 0
        self._next_id = 1
        self.input_field = None
        self.input_text = ""
        self.wave_index = -1
        self.entrance_mode = False
        self.lock_mode = False
        self.level = new_level("custom_01", "CUSTOM 01", "自定义关卡 01")
        self._refresh_files()
        if path:
            self.load_path(Path(path))
        elif self.files:
            self.load_path(self.files[0])

    # ------------------------------------------------------------ 波次视图
    @property
    def wave(self):
        """当前编辑的后续波次 dict；第 1 波（关卡本体）返回 None。"""
        if self.wave_index < 0:
            return None
        waves = self.level.get("extra_waves") or []
        if self.wave_index >= len(waves):
            return None
        return waves[self.wave_index]

    @property
    def nodes(self):
        wave = self.wave
        return self.level["nodes"] if wave is None else wave.setdefault("nodes", [])

    @property
    def edges(self):
        wave = self.wave
        return self.level["edges"] if wave is None else wave.setdefault("edges", [])

    # ------------------------------------------------------------ 文件
    def _refresh_files(self):
        self.files = sorted(LEVEL_DIR.glob("*.json"))
        if self.files:
            self.file_idx = min(self.file_idx, len(self.files) - 1)

    def load_path(self, path):
        try:
            self.level = load_level_file(path)
        except LevelError as exc:
            self.status = str(exc)
            return
        self.selected = None
        self.edge_start = None
        self.wave_index = -1
        self.entrance_mode = False
        self.lock_mode = False
        self._sync_next_id()
        self.status = "loaded " + Path(path).name

    def load_next(self):
        self._refresh_files()
        if not self.files:
            self.status = "no level files"
            return
        self.file_idx = (self.file_idx + 1) % len(self.files)
        self.load_path(self.files[self.file_idx])

    def save(self):
        errors = validate_level(self.level)
        if errors:
            self.status = "cannot save: " + "；".join(errors[:2])
            return
        if self.level.get("type") == "shop":
            self.level["boss"] = False
        else:
            self.level["boss"] = any(bool(n.get("boss")) for n in self.level["nodes"])
        try:
            path = save_level(self.level)
        except LevelError as exc:
            self.status = str(exc)
            return
        self._refresh_files()
        self.status = "saved " + path.name
        print("saved", path)

    def new_level(self):
        level_type = self.level.get("type", "battle")
        self.level = new_level("custom_%02d" % (len(self.files) + 1),
                               "CUSTOM %02d" % (len(self.files) + 1),
                               "自定义关卡 %02d" % (len(self.files) + 1),
                               type=level_type)
        self.selected = None
        self.edge_start = None
        self.input_field = None
        self.input_text = ""
        self.wave_index = -1
        self.entrance_mode = False
        self.lock_mode = False
        self._sync_next_id()
        self.status = "new %s level" % level_type

    def toggle_type(self):
        """在 battle / shop 之间切换关卡类型。"""
        if self.level.get("type") == "shop":
            self.level["type"] = "battle"
            if not any(n.get("kind") == "ROOT" for n in self.level["nodes"]):
                self.level["nodes"].insert(0, {
                    "id": "scope", "kind": "ROOT",
                    "p": [0.5, 0.08], "name": "SCOPE",
                })
                self._sync_next_id()
            self.status = "type battle"
        else:
            self.level["type"] = "shop"
            self.level.setdefault("shards", 0)
            self.status = "type shop：不加载地图，保存后从选关直接进商店"

    def _plugin_cfg(self, create=False):
        """返回关卡 plugin_config 对象；create=True 时按需创建。"""
        cfg = self.level.get("plugin_config")
        if isinstance(cfg, dict):
            return cfg
        if not create:
            return {}
        cfg = {}
        self.level["plugin_config"] = cfg
        return cfg

    def begin_input(self, field):
        """开始编辑字段：商店 card pool / shards 或 plugin_config.*。"""
        if field == "pool":
            self.input_text = str(self.level.get("pool") or "")
            self.input_field = field
        elif field == "shards":
            self.input_text = str(int(self.level.get("shards", 0) or 0))
            self.input_field = field
        elif isinstance(field, str) and field.startswith("plugin_"):
            key = field[len("plugin_"):]
            value = self._plugin_cfg(False).get(key)
            if key in ("choices", "initial", "pool") and isinstance(value, list):
                self.input_text = ", ".join(str(x) for x in value)
            elif value is None:
                self.input_text = ""
            else:
                self.input_text = str(value)
            self.input_field = field
        else:
            self.status = "未知编辑字段: %s" % field
            return
        self.status = "edit %s：Enter 确认 / Esc 取消" % field

    def begin_wave_input(self, field):
        """开始编辑当前波次的 name / wait / spawn。"""
        if self.wave is None:
            self.status = "先切到后续波次再编辑 " + field
            return
        self.input_text = str(self.wave.get(field, ""))
        self.input_field = field
        self.status = "edit wave.%s：Enter 确认 / Esc 取消" % field

    def commit_input(self):
        if self.input_field == "pool":
            text = self.input_text.strip()
            if text:
                self.level["pool"] = text
                self.status = "pool " + text
            else:
                self.level.pop("pool", None)
                self.status = "pool <default>"
        elif self.input_field == "shards":
            text = self.input_text.strip()
            if not text.isdigit():
                self.status = "shards 需要非负整数"
                return
            self.level["shards"] = int(text)
            self.status = "shards %d" % int(text)
        elif isinstance(self.input_field, str) and self.input_field.startswith("plugin_"):
            key = self.input_field[len("plugin_"):]
            text = self.input_text.strip()
            cfg = self._plugin_cfg(True)
            if key == "pool":
                if not text:
                    cfg.pop("pool", None)
                    self.status = "plugin pool <default runtime_plugin>"
                elif "," in text or "，" in text or text.upper().startswith("PLG_"):
                    ids = _split_plugin_ids(text)
                    cfg["pool"] = list(dict.fromkeys(ids))
                    self.status = "plugin pool [%d IDs]" % len(cfg["pool"])
                else:
                    cfg["pool"] = text
                    self.status = "plugin pool " + text
            elif key in ("choices", "initial"):
                ids = list(dict.fromkeys(_split_plugin_ids(text)))
                if ids:
                    cfg[key] = ids
                    self.status = "plugin %s [%d IDs]" % (key, len(ids))
                else:
                    cfg.pop(key, None)
                    default = "<pool>" if key == "choices" else "<none>"
                    self.status = "plugin %s %s" % (key, default)
            elif key == "capacity":
                if not text:
                    cfg.pop("capacity", None)
                    self.status = "plugin capacity <default 4>"
                elif text.isdigit() and 1 <= int(text) <= 6:
                    cfg["capacity"] = int(text)
                    self.status = "plugin capacity %d" % cfg["capacity"]
                else:
                    self.status = "plugin capacity 需要 1–6 的整数"
                    return
            elif key == "shop_slots":
                if not text:
                    cfg.pop("shop_slots", None)
                    self.status = "plugin shop_slots <default 1>"
                elif text.isdigit() and 0 <= int(text) <= 2:
                    cfg["shop_slots"] = int(text)
                    self.status = "plugin shop_slots %d" % cfg["shop_slots"]
                else:
                    self.status = "plugin shop_slots 需要 0–2 的整数"
                    return
            else:
                self.status = "未知插件字段: " + key
                return
        elif self.input_field in ("name", "wait", "spawn"):
            if self.wave is None:
                self.input_field = None
                self.input_text = ""
                return
            text = self.input_text.strip()
            if self.input_field == "name":
                if not text:
                    self.status = "name 不能为空"
                    return
                self.wave["name"] = text
                self.status = "name " + text
            elif self.input_field == "wait":
                try:
                    value = float(text)
                except ValueError:
                    self.status = "wait 需要数字"
                    return
                if value < MIN_WAVE_WAIT:
                    self.status = "wait 必须 >= %.1f" % MIN_WAVE_WAIT
                    return
                self.wave["wait"] = int(value) if value.is_integer() else value
                self.status = "wait %s" % self.wave["wait"]
            else:
                mode = text.lower()
                if mode not in WAVE_SPAWN_MODES:
                    self.status = ("spawn 只能是 "
                                   + " / ".join(WAVE_SPAWN_MODES))
                    return
                self.wave["spawn"] = mode
                self.status = "spawn " + mode
        self.input_field = None
        self.input_text = ""

    def adjust_shards(self, delta):
        try:
            value = int(self.level.get("shards", 0) or 0)
        except (TypeError, ValueError):
            value = 0
        self.level["shards"] = max(0, value + delta)
        self.status = "shards %d" % self.level["shards"]

    def _sync_next_id(self):
        nums = []
        for n in self.nodes:
            nid = str(n.get("id", ""))
            if nid.startswith("n") and nid[1:].isdigit():
                nums.append(int(nid[1:]))
        self._next_id = max(nums + [0]) + 1

    # ------------------------------------------------------------ 敌人槽位
    def _enemy_rects(self):
        """返回 ``(kind, rect)``。

        上方两列保留旧 7 种（1-7）与 v0.6 的 7 种（Shift+1-7）；
        v0.8 应用层 9 种排在下方独立区块（Alt+1-9 / Ctrl+1-9）。
        """
        rects = []
        width = (280 - 6) // 2
        for i, kind in enumerate(KEEP_ENEMIES):
            if i < 14:
                col, row = divmod(i, 7)
                rect = pygame.Rect(14 + col * (width + 6),
                                   154 + row * 38, width, 32)
            else:
                row, col = divmod(i - 14, 2)
                rect = pygame.Rect(14 + col * (width + 6),
                                   440 + row * 30, width, 28)
            rects.append((kind, rect))
        return rects

    def _set_kind(self, kind):
        self.kind = kind
        group = {"normal": "普通", "elite": "精英", "boss": "小BOSS"}.get(
            enemy_group(kind), "普通")
        self.status = "kind %s / %s / %s" % (kind, enemy_name(kind), group)

    def _node_radius(self, kind):
        """编辑器绘制/命中半径：从 1920 设计值换算到当前 2K 逻辑像素。"""
        return max(10, int(round(enemy_radius(kind) * W / 1920.0)))

    # ------------------------------------------------------------ GATE 锁边
    def _repair_gate_locks(self):
        """补齐当前波次内每个 GATE 的 gate_id / gate_locks。"""
        for gate in self.nodes:
            if gate.get("kind") != "GATE":
                continue
            if not gate.get("gate_id"):
                gate["gate_id"] = str(gate.get("id") or "")
            sources = [e[0] for e in self.edges
                       if e[1] == gate.get("id") and e[2] == "STRONG"]
            locks = gate.get("gate_locks")
            chosen = []
            if isinstance(locks, list):
                for src in locks:
                    if src in sources and src not in chosen:
                        chosen.append(src)
            for src in sources:
                if len(chosen) >= GATE_LOCK_LIMIT:
                    break
                if src not in chosen:
                    chosen.append(src)
            gate["gate_locks"] = chosen[:GATE_LOCK_LIMIT]

    def _gate_locked(self, edge):
        a, b, kind = edge
        if kind != "STRONG":
            return False
        dst = next((n for n in self.nodes if n.get("id") == b), None)
        return bool(dst and dst.get("kind") == "GATE"
                    and a in (dst.get("gate_locks") or []))

    def _toggle_gate_lock(self, edge_idx):
        """在 GATE 锁边模式里切换一条 STRONG 入边是否为锁。"""
        if edge_idx is None or not (0 <= edge_idx < len(self.edges)):
            self.status = "lock: 点击一条 GATE 的 STRONG 入边"
            return
        a, b, kind = self.edges[edge_idx]
        dst = next((n for n in self.nodes if n.get("id") == b), None)
        if dst is None or dst.get("kind") != "GATE":
            self.status = "锁边只能配置在 GATE 的入边上"
            return
        if kind != "STRONG":
            self.status = "锁边必须是 STRONG 边"
            return
        locks = dst.setdefault("gate_locks", [])
        if a in locks:
            locks.remove(a)
        else:
            if len(locks) >= GATE_LOCK_LIMIT:
                self.status = ("GATE 已有 %d 条锁边，先取消一条"
                               % GATE_LOCK_LIMIT)
                return
            locks.append(a)
        sources = [e[0] for e in self.edges
                   if e[1] == b and e[2] == "STRONG"]
        need = min(GATE_LOCK_LIMIT, len(sources))
        self.status = "gate %s locks %s" % (
            dst.get("gate_id") or b, "/".join(locks) or "-")
        if len(locks) != need:
            self.status += "（当前 %d/%d 条锁边）" % (len(locks), need)

    # ------------------------------------------------------------ 波次操作
    def wave_count(self):
        return 1 + len(self.level.get("extra_waves") or [])

    def wave_label(self, index):
        if index < 0:
            return "WAVE 1 · base"
        waves = self.level.get("extra_waves") or []
        if 0 <= index < len(waves):
            return str(waves[index].get("name") or ("WAVE %d" % (index + 2)))
        return "?"

    def select_wave(self, index):
        index = max(-1, min(index, self.wave_count() - 1))
        if index == self.wave_index:
            return
        self.wave_index = index
        self.selected = None
        self.edge_start = None
        self.dragging = False
        self.entrance_mode = False
        self.lock_mode = False
        self._sync_next_id()
        self.status = "edit " + self.wave_label(index)

    def add_wave(self):
        if self.level.get("type") == "shop":
            self.status = "商店关卡没有波次"
            return
        waves = self.level.setdefault("extra_waves", [])
        number = len(waves) + 2
        node = {"id": "w%d_1" % number, "kind": "MINION", "p": [0.5, 0.5],
                "name": "MINION.%02d" % number, "hp": node_hp("MINION")}
        waves.append({
            "name": "WAVE %d" % number,
            "wait": 1.5,
            "spawn": DEFAULT_WAVE_SPAWN,
            "nodes": [node],
            "edges": [],
        })
        self.wave_index = len(waves) - 1
        self.selected = None
        self.edge_start = None
        self._sync_next_id()
        self.status = "added " + self.wave_label(self.wave_index)

    def duplicate_wave(self):
        if self.wave_index < 0:
            self.status = "先切到后续波次再复制"
            return
        waves = self.level.setdefault("extra_waves", [])
        clone = copy.deepcopy(self.wave)
        number = len(waves) + 2
        clone["name"] = "WAVE %d" % number
        waves.append(clone)
        self.wave_index = len(waves) - 1
        self.selected = None
        self.edge_start = None
        self._sync_next_id()
        self.status = "duplicated " + self.wave_label(self.wave_index)

    def delete_wave(self):
        if self.wave_index < 0:
            self.status = "第 1 波是关卡本体，不能删除"
            return
        waves = self.level.get("extra_waves") or []
        del waves[self.wave_index]
        self.wave_index = min(self.wave_index, len(waves) - 1)
        self.selected = None
        self.edge_start = None
        self.entrance_mode = False
        self._sync_next_id()
        self.status = "wave deleted"

    # ------------------------------------------------------------ 出生口
    def _entrances(self):
        """当前波次的出生口；没有显式配置时回退到节点 p。"""
        wave = self.wave
        if wave is None:
            return []
        entrances = wave.get("entrances")
        if isinstance(entrances, list):
            return entrances
        return [[float(n["p"][0]), float(n["p"][1])]
                for n in wave.get("nodes", [])]

    def toggle_entrance_mode(self):
        if self.wave is None:
            self.status = "第 1 波没有出生口，先切到后续波次"
            return
        self.entrance_mode = not self.entrance_mode
        if self.entrance_mode and not isinstance(self.wave.get("entrances"), list):
            self.wave["entrances"] = [
                [float(n["p"][0]), float(n["p"][1])]
                for n in self.wave.get("nodes", [])]
        self.status = "entrance mode %s" % ("on" if self.entrance_mode else "off")

    def add_entrance(self, p):
        if self.wave is None:
            return
        entrances = self.wave.setdefault("entrances", [])
        entrances.append([float(p[0]), float(p[1])])
        self.status = "entrance +"

    def remove_entrance_at(self, pos, radius=24):
        if self.wave is None:
            return
        entrances = self.wave.get("entrances")
        if not isinstance(entrances, list):
            return
        best, best_d = None, radius
        for i, pt in enumerate(entrances):
            cx = int(PLAY.x + pt[0] * PLAY.w)
            cy = int(PLAY.y + pt[1] * PLAY.h)
            d = vdist(pos[0], pos[1], cx, cy)
            if d < best_d:
                best, best_d = i, d
        if best is not None:
            entrances.pop(best)
            self.status = "entrance -"

    # ------------------------------------------------------------ 坐标
    def _screen_center(self, node):
        px, py = node["p"]
        return (int(PLAY.x + px * PLAY.w), int(PLAY.y + py * PLAY.h))

    def _canvas_pos(self, pos):
        x = max(PLAY.x, min(PLAY.right - 1, pos[0]))
        y = max(PLAY.y, min(PLAY.bottom - 1, pos[1]))
        return ((x - PLAY.x) / PLAY.w, (y - PLAY.y) / PLAY.h)

    def _node_at(self, pos):
        best = None
        best_d = None
        for n in self.nodes:
            d = vdist(pos[0], pos[1], *self._screen_center(n))
            reach = max(30, self._node_radius(n.get("kind", "")))
            if d <= reach and (best_d is None or d < best_d):
                best, best_d = n, d
        return best

    def _edge_at(self, pos):
        best = None
        best_d = 10
        by_id = {n["id"]: n for n in self.nodes}
        for i, (a, b, kind) in enumerate(self.edges):
            if a not in by_id or b not in by_id:
                continue
            p1 = self._screen_center(by_id[a])
            p2 = self._screen_center(by_id[b])
            d = _seg_dist(pos, p1, p2)
            if d < best_d:
                best, best_d = i, d
        return best

    # ------------------------------------------------------------ 编辑
    def add_node(self, p):
        for i in range(max(1, self.count)):
            ang = math.tau * i / max(1, self.count)
            r = 0.045 if self.count > 1 else 0.0
            px = max(0.02, min(0.98, p[0] + math.cos(ang) * r))
            py = max(0.02, min(0.98, p[1] + math.sin(ang) * r))
            nid = "n%d" % self._next_id
            self._next_id += 1
            name = "SCOPE" if self.kind == "ROOT" else "%s.%02d" % (
                self.kind, self._next_id)
            node = {"id": nid, "kind": self.kind, "p": [px, py], "name": name}
            if self.kind != "ROOT":
                node["hp"] = node_hp(self.kind)
            if self.kind == "WARD":
                node["barrier"] = True
            if self.kind == "GATE":
                node["gate_id"] = nid
                node["gate_locks"] = []
            self.nodes.append(node)
        self.status = "placed %d x %s" % (self.count, self.kind)

    def delete_node(self, node):
        if node is None or node["kind"] == "ROOT":
            self.status = "ROOT cannot be deleted"
            return
        nid = node["id"]
        self.nodes[:] = [n for n in self.nodes if n["id"] != nid]
        self.edges[:] = [e for e in self.edges if e[0] != nid and e[1] != nid]
        self._repair_gate_locks()
        if self.selected is node:
            self.selected = None

    def delete_edge(self, idx):
        if idx is not None and 0 <= idx < len(self.edges):
            self.edges.pop(idx)
            self._repair_gate_locks()
            self.status = "edge deleted"

    def add_edge(self, a, b):
        if a is None or b is None or a is b:
            self.status = "self-loop rejected"
            return
        if a["kind"] == "ROOT" and b["kind"] == "ROOT":
            self.status = "ROOT-ROOT rejected"
            return
        for x, y, _k in self.edges:
            if (x, y) == (a["id"], b["id"]):
                self.status = "duplicate edge rejected"
                return
        self.edges.append([a["id"], b["id"], self.edge_kind])
        self._repair_gate_locks()
        self.status = "edge %s %s -> %s" % (self.edge_kind, a["id"], b["id"])

    # ------------------------------------------------------------ 输入
    def handle(self, ev):
        if ev.type == pygame.QUIT:
            return False
        if ev.type == pygame.KEYDOWN:
            mods = getattr(ev, "mod", 0)
            if self.input_field:
                if ev.key == pygame.K_ESCAPE:
                    self.input_field = None
                    self.input_text = ""
                    self.status = "input cancelled"
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.commit_input()
                elif ev.key == pygame.K_BACKSPACE:
                    self.input_text = self.input_text[:-1]
                elif ev.unicode and ev.unicode.isprintable():
                    self.input_text += ev.unicode
                return True
            if ev.key == pygame.K_ESCAPE:
                return False
            if ev.key == pygame.K_TAB:
                self.edge_mode = not self.edge_mode
                self.lock_mode = False
                self.edge_start = None
                self.status = "edge mode %s" % ("on" if self.edge_mode else "off")
            elif ev.key == pygame.K_l:
                self.lock_mode = not self.lock_mode
                self.edge_mode = False
                self.edge_start = None
                self.status = ("gate lock mode on：点击 GATE 的 STRONG 入边"
                               if self.lock_mode else "gate lock mode off")
            elif ev.key == pygame.K_e:
                self.edge_kind = "WEAK" if self.edge_kind == "STRONG" else "STRONG"
                self.status = "edge type " + self.edge_kind
            elif ev.key == pygame.K_b and self.selected:
                self.selected["boss"] = not bool(self.selected.get("boss"))
                self.status = "boss %s" % self.selected["boss"]
            elif ev.key in (pygame.K_DELETE, pygame.K_BACKSPACE):
                self.delete_node(self.selected)
            elif ev.key == pygame.K_n:
                self.new_level()
            elif ev.key == pygame.K_t:
                self.toggle_type()
            elif ev.key == pygame.K_p:
                self.begin_input("pool")
            elif ev.key == pygame.K_s and not (mods & pygame.KMOD_CTRL):
                self.begin_input("shards")
            elif ev.key == pygame.K_LEFTBRACKET:
                self.adjust_shards(-10)
            elif ev.key == pygame.K_RIGHTBRACKET:
                self.adjust_shards(10)
            elif ev.key == pygame.K_COMMA:
                self.select_wave(self.wave_index - 1)
            elif ev.key == pygame.K_PERIOD:
                self.select_wave(self.wave_index + 1)
            elif ev.key == pygame.K_o:
                self.toggle_entrance_mode()
            elif ev.key == pygame.K_w:
                self.begin_wave_input("wait")
            elif ev.key == pygame.K_m:
                self.begin_wave_input("spawn")
            elif ev.key == pygame.K_r:
                self.begin_wave_input("name")
            elif ev.key == pygame.K_f:
                self.load_next()
            elif ev.key == pygame.K_s and (mods & pygame.KMOD_CTRL):
                self.save()
            elif ev.key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
                self.count = min(20, self.count + 1)
            elif ev.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                self.count = max(1, self.count - 1)
            elif pygame.K_1 <= ev.key <= pygame.K_9:
                digit = ev.key - pygame.K_1
                if mods & (pygame.KMOD_ALT | pygame.KMOD_CTRL):
                    index = 14 + digit if digit < 9 else None
                elif mods & pygame.KMOD_SHIFT:
                    index = 7 + digit if digit < 7 else None
                else:
                    index = digit if digit < 7 else None
                if index is not None and index < len(KEEP_ENEMIES):
                    self._set_kind(KEEP_ENEMIES[index])
            return True
        if ev.type == pygame.MOUSEBUTTONDOWN:
            if self.entrance_mode:
                if ev.button == 1 and CANVAS.collidepoint(ev.pos):
                    self.add_entrance(self._canvas_pos(ev.pos))
                elif ev.button == 3:
                    self.remove_entrance_at(ev.pos)
                return True
            if ev.button == 3:
                n = self._node_at(ev.pos)
                if n:
                    self.delete_node(n)
                else:
                    self.delete_edge(self._edge_at(ev.pos))
                return True
            if ev.button != 1:
                return True
            # 左侧按钮/文件列表
            if self._panel_click(ev.pos):
                return True
            if not CANVAS.collidepoint(ev.pos):
                return True
            if self.level.get("type") == "shop":
                self.status = "商店关卡没有地图：T 切回战斗"
                return True
            if self.lock_mode:
                self._toggle_gate_lock(self._edge_at(ev.pos))
                return True
            n = self._node_at(ev.pos)
            if self.edge_mode:
                if n is not None:
                    if self.edge_start is None:
                        self.edge_start = n
                        self.status = "edge from " + n["id"]
                    else:
                        self.add_edge(self.edge_start, n)
                        self.edge_start = None
                return True
            if n is not None:
                self.selected = n
                self.dragging = True
                cx, cy = self._screen_center(n)
                self.drag_off = (ev.pos[0] - cx, ev.pos[1] - cy)
                if n.get("kind") == "GATE":
                    self.status = "GATE %s locks %s (max %d)  [L]" % (
                        n.get("gate_id") or n["id"],
                        "/".join(n.get("gate_locks") or []) or "-",
                        GATE_LOCK_LIMIT)
            else:
                self.add_node(self._canvas_pos(ev.pos))
            return True
        if ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            self.dragging = False
            return True
        if ev.type == pygame.MOUSEMOTION and self.dragging and self.selected:
            px = (ev.pos[0] - self.drag_off[0] - PLAY.x) / PLAY.w
            py = (ev.pos[1] - self.drag_off[1] - PLAY.y) / PLAY.h
            self.selected["p"] = [max(0.0, min(1.0, px)),
                                  max(0.0, min(1.0, py))]
            return True
        return True

    def _panel_click(self, pos):
        # 敌人类型行
        for kind, r in self._enemy_rects():
            if r.collidepoint(pos):
                self._set_kind(kind)
                return True
        # 文件行
        for i, path in enumerate(self.files[:6]):
            r = self._file_rects()[i]
            if r.collidepoint(pos):
                self.file_idx = i
                self.load_path(path)
                return True
        # 顶栏按钮
        for key, r in self._buttons().items():
            if r.collidepoint(pos):
                if key == "save":
                    self.save()
                elif key == "new":
                    self.new_level()
                elif key == "edge":
                    self.edge_mode = not self.edge_mode
                    self.lock_mode = False
                return True
        # 类型 / 商店 / 插件配置字段行
        for key, r in self._type_rows().items():
            if not r.collidepoint(pos):
                continue
            if key == "type":
                self.toggle_type()
            else:
                self.begin_input(key)
            return True
        # 波次列表与操作
        for i, r in enumerate(self._wave_row_rects()):
            if r.collidepoint(pos):
                self.select_wave(i - 1)
                return True
        for key, r in self._wave_buttons().items():
            if r.collidepoint(pos):
                {"add": self.add_wave, "dup": self.duplicate_wave,
                 "del": self.delete_wave}[key]()
                return True
        return False

    def _file_rects(self):
        """左列可见的关卡文件行（最多 6 个，F 可继续轮换）。"""
        return [pygame.Rect(14, 684 + i * 21, 280, 19)
                for i in range(min(len(self.files), 6))]

    def _wave_row_rects(self):
        """左列可见的波次行（最多 8 行）。"""
        return [pygame.Rect(14, 1146 + i * 20, 280, 18)
                for i in range(min(self.wave_count(), 8))]

    def _wave_buttons(self):
        return {
            "add": pygame.Rect(14, 1356, 84, 26),
            "dup": pygame.Rect(104, 1356, 84, 26),
            "del": pygame.Rect(194, 1356, 84, 26),
        }

    def _type_rows(self):
        return {
            "type": pygame.Rect(14, 888, 280, 22),
            "pool": pygame.Rect(14, 912, 280, 22),
            "shards": pygame.Rect(14, 936, 280, 22),
            "plugin_pool": pygame.Rect(14, 978, 280, 20),
            "plugin_choices": pygame.Rect(14, 1000, 280, 20),
            "plugin_initial": pygame.Rect(14, 1022, 280, 20),
            "plugin_capacity": pygame.Rect(14, 1044, 280, 20),
            "plugin_shop_slots": pygame.Rect(14, 1066, 280, 20),
        }

    def _buttons(self):
        return {
            "save": pygame.Rect(20, 20, 76, 32),
            "new": pygame.Rect(104, 20, 76, 32),
            "edge": pygame.Rect(188, 20, 104, 32),
        }

    # ------------------------------------------------------------ 绘制
    def draw(self):
        s = self.screen
        s.fill(BG)
        pygame.draw.rect(s, (5, 7, 10), pygame.Rect(0, 0, PANEL_W, H))
        pygame.draw.rect(s, (16, 22, 30), pygame.Rect(PANEL_W, 0, 1, H))
        self._draw_canvas(s)
        self._draw_panel(s)
        self._draw_status(s)
        pygame.display.flip()

    def _draw_canvas(self, s):
        # 战斗区域
        pygame.draw.rect(s, BG2, PLAY)
        for x in range(0, W + 1, 80):
            pygame.draw.line(s, (13, 18, 25), (x, PLAY.y), (x, PLAY.bottom), 1)
        for y in range(0, PLAY.h + 1, 80):
            pygame.draw.line(s, (13, 18, 25), (0, y), (W, y), 1)
        pygame.draw.rect(s, (48, 64, 82), PLAY, 1)
        is_shop = self.level.get("type") == "shop"
        draw_nodes = [] if is_shop else self.nodes
        draw_edges = [] if is_shop else self.edges
        if is_shop:
            blit_text(s, "SHOP LEVEL", (PLAY.centerx, PLAY.centery - 30), 44,
                      dim(CYAN, 0.45), bold=True, anchor="center")
            blit_text(s, "商店关卡不加载地图  //  T 切回战斗",
                      (PLAY.centerx, PLAY.centery + 30), 16, DIM2,
                      mono=True, anchor="center")
        by_id = {n["id"]: n for n in draw_nodes}
        for a, b, kind in draw_edges:
            if a not in by_id or b not in by_id:
                continue
            p1 = self._screen_center(by_id[a])
            p2 = self._screen_center(by_id[b])
            color = PURPLE if kind == "WEAK" else CYAN
            if self._gate_locked((a, b, kind)):
                pygame.draw.line(s, GOLD, p1, p2, 3)
                mid = ((p1[0] + p2[0]) // 2, (p1[1] + p2[1]) // 2 - 9)
                blit_text(s, "LOCK", mid, 8, GOLD, mono=True, anchor="center")
            elif kind == "WEAK":
                _dashed(s, color, p1, p2)
            else:
                pygame.draw.line(s, dim(color, 0.75), p1, p2, 2)
        for n in draw_nodes:
            x, y = self._screen_center(n)
            col = ENEMY_COLORS.get(n["kind"], WHITE)
            kind = n["kind"]
            if kind == "ROOT":
                col = (180, 196, 214)
            selected = self.selected is n
            radius = self._node_radius(kind)
            if selected:
                pygame.draw.circle(s, CYAN, (x, y), radius + 9, 2)
            glow(s, x, y, radius, col, 0.12)
            if kind == "ROOT":
                pts = [(x, y - radius), (x + radius, y),
                       (x, y + radius), (x - radius, y)]
                pygame.draw.polygon(s, dim(col, 0.7), pts, 2)
            elif enemy_art.draw_preview(
                    s, kind, x, y, radius * 2,
                    gate_locks=(len(n.get("gate_locks") or [])
                                if kind == "GATE" else 2)):
                pass
            else:
                pygame.draw.circle(s, dim(col, 0.8), (x, y), radius, 2)
                pygame.draw.circle(s, col, (x, y), 3)
            blit_text(s, n["id"], (x, y + radius + 8), 9, DIM2,
                      mono=True, anchor="center")
            if n.get("boss"):
                blit_text(s, "BOSS", (x, y - radius - 9), 8, GOLD,
                          mono=True, anchor="center")
            if n["kind"] == "GATE":
                blit_text(s, "LOCK %d" % len(n.get("gate_locks") or []),
                          (x, y - radius - 9), 8, GOLD,
                          mono=True, anchor="center")
        if not is_shop and self.wave is not None:
            for i, pt in enumerate(self._entrances()):
                cx = int(PLAY.x + pt[0] * PLAY.w)
                cy = int(PLAY.y + pt[1] * PLAY.h)
                pygame.draw.circle(s, GOLD, (cx, cy), 16, 2)
                blit_text(s, "E%d" % (i + 1), (cx, cy - 24), 9, GOLD,
                          mono=True, anchor="center")
        if self.edge_mode and self.edge_start:
            p1 = self._screen_center(self.edge_start)
            p2 = pygame.mouse.get_pos()
            pygame.draw.line(s, GOLD, p1, p2, 1)
        # 画布标题
        blit_text(s, "%s  //  %s" % (self.level.get("code", "?"),
                                     self.level.get("cn", "")),
                  (PANEL_W + 18, 16), 15, WHITE, bold=True)
        if is_shop:
            info = "SHOP  |  pool %s  |  shards %d" % (
                self.level.get("pool") or "<default>",
                int(self.level.get("shards", 0) or 0))
        elif self.wave is not None:
            info = "%s  |  wait %s  |  spawn %s  |  entrances %d" % (
                self.wave_label(self.wave_index),
                self.wave.get("wait", 1.5),
                self.wave.get("spawn", DEFAULT_WAVE_SPAWN),
                len(self._entrances()))
        else:
            info = "%s  |  %d nodes  |  %d edges" % (
                self.level.get("title", ""), len(self.nodes),
                len(self.edges))
        blit_text(s, info, (PANEL_W + 18, 42), 11, DIM, mono=True)

    def _draw_panel(self, s):
        blit_text(s, "LEVEL EDITOR", (20, 70), 11, CYAN, mono=True)
        blit_text(s, "ENEMIES  1-7 / S1-7 / A1-9", (14, 120), 10, DIM, mono=True)
        blit_text(s, "APPLICATION v0.8   Alt+1-9", (14, 424), 10, GOLD,
                  mono=True)
        for i, (kind, r) in enumerate(self._enemy_rects()):
            on = kind == self.kind
            pygame.draw.rect(s, (18, 28, 38) if on else (10, 14, 20), r, border_radius=4)
            if on:
                pygame.draw.rect(s, ENEMY_COLORS.get(kind, WHITE), r, 1, border_radius=4)
            if i < 7:
                key_label = "%d" % (i + 1)
            elif i < 14:
                key_label = "S%d" % (i - 6)
            else:
                key_label = "A%d" % (i - 13)
            if not enemy_art.draw_preview(
                    s, kind, r.x + 15, r.centery, r.h - 6):
                # 新 kind 的美术未接入时用类型色占位环，保证编辑器仍可辨认。
                tone = ENEMY_COLORS.get(kind, WHITE)
                pygame.draw.circle(s, tone, (r.x + 15, r.centery), 8, 1)
                pygame.draw.circle(s, tone, (r.x + 15, r.centery), 2)
            blit_text(s, "%s %s" % (key_label, kind),
                      (r.x + 31, r.y + 10), 9, WHITE, mono=True)
            blit_text(s, str(ENEMY_HP.get(kind, "?")), (r.right - 5,
                                                         r.y + 10),
                      8, DIM2, mono=True, anchor="topright")
        blit_text(s, "COUNT  %d   [+ / -]" % self.count, (14, 596), 11, DIM, mono=True)
        blit_text(s, "EDGE  %s   [E]" % self.edge_kind, (14, 616), 11,
                  PURPLE if self.edge_kind == "WEAK" else CYAN, mono=True)
        mode = "LOCK" if self.lock_mode else ("EDGE" if self.edge_mode else "PLACE")
        blit_text(s, "MODE  %s   [Tab / L]" % mode,
                  (14, 636), 11, GOLD if mode != "PLACE" else DIM, mono=True)
        blit_text(s, "FILES  [F next / click]", (14, 666), 10, DIM, mono=True)
        for i, (path, r) in enumerate(zip(self.files[:6], self._file_rects())):
            on = i == self.file_idx
            if on:
                pygame.draw.rect(s, (20, 34, 44), r, border_radius=3)
            blit_text(s, path.stem, (r.x + 6, r.y + 4), 10,
                      CYAN if on else DIM2, mono=True)
        # 顶栏按钮
        for key, r in self._buttons().items():
            label = {"save": "SAVE", "new": "NEW", "edge": "EDGE"}[key]
            pygame.draw.rect(s, (14, 20, 28), r, border_radius=4)
            pygame.draw.rect(s, CYAN if key == "edge" and self.edge_mode else DIM2,
                             r, 1, border_radius=4)
            blit_text(s, label, r.center, 10, WHITE, mono=True, anchor="center")
        blit_text(s, "Ctrl+S save   N new   F next", (14, 820), 9, DIM2, mono=True)
        blit_text(s, "Tab edge mode   E STRONG/WEAK", (14, 836), 9, DIM2, mono=True)
        blit_text(s, "B boss   Del remove   RMB delete", (14, 852), 9, DIM2, mono=True)
        blit_text(s, "L gate lock   Shift+1-7 v0.6   Alt+1-9 app", (14, 868), 9,
                  DIM2, mono=True)

        # 类型 / 商店 / 插件配置字段
        is_shop = self.level.get("type") == "shop"
        rows = self._type_rows()
        cfg = self._plugin_cfg(False)
        p_pool = cfg.get("pool", "<default runtime_plugin>")
        if isinstance(p_pool, list):
            p_pool = ",".join(p_pool) if p_pool else "<none>"
        if "choices" in cfg:
            p_choices = cfg.get("choices")
            p_choices = (",".join(p_choices) if p_choices else "<none>") \
                if isinstance(p_choices, list) else str(p_choices)
        else:
            p_choices = "<pool>"
        p_initial = cfg.get("initial")
        p_initial = (",".join(p_initial) if p_initial else "<none>") \
            if isinstance(p_initial, list) else "<none>"
        p_cap = cfg.get("capacity", "<default 4>")
        p_slots = cfg.get("shop_slots", "<default 1>")
        entries = (
            ("type", "TYPE    %s" % ("SHOP" if is_shop else "BATTLE"),
             "[T]", GOLD if is_shop else WHITE),
            ("pool", "POOL    %s" % (self.level.get("pool") or "<default>"),
             "[P]", WHITE),
            ("shards", "SHARDS  %d" % int(self.level.get("shards", 0) or 0),
             "[S]  [ ]", WHITE),
            ("plugin_pool", "P-POOL  %s" % _abbrev(p_pool, 20), "[EDIT]", WHITE),
            ("plugin_choices", "P-CHOICE %s" % _abbrev(p_choices, 18), "[EDIT]", WHITE),
            ("plugin_initial", "P-INIT  %s" % _abbrev(p_initial, 20), "[EDIT]", WHITE),
            ("plugin_capacity", "P-CAP   %s" % p_cap, "[EDIT]", WHITE),
            ("plugin_shop_slots", "P-SHOP  %s" % p_slots, "[EDIT]", WHITE),
        )
        for key, text, hint, color in entries:
            r = rows[key]
            blit_text(s, text, (14, r.y + 6), 11, color, mono=True)
            blit_text(s, hint, (r.right - 6, r.y + 7), 9, DIM2,
                      mono=True, anchor="topright")
        blit_text(s, "PLUGIN CONFIG  [click row to edit]", (14, 964), 9,
                  DIM, mono=True)
        if self.input_field:
            blit_text(s, "> %s_" % self.input_text, (14, 1092), 13, WHITE,
                      mono=True)
            blit_text(s, "Enter confirm / Esc cancel", (14, 1110), 9, DIM2,
                      mono=True)

        # 波次列表
        blit_text(s, "WAVES   [,] prev   [.] next", (14, 1130), 10, DIM,
                  mono=True)
        for i, r in enumerate(self._wave_row_rects()):
            on = (i - 1) == self.wave_index
            if on:
                pygame.draw.rect(s, (20, 34, 44), r, border_radius=3)
            label = "WAVE 1 · base" if i == 0 else self.wave_label(i - 1)
            blit_text(s, label, (r.x + 6, r.y + 4), 10,
                      CYAN if on else DIM2, mono=True)
        if self.wave is not None and not self.input_field:
            blit_text(s, "W wait %s   M spawn %s   O entrances" % (
                self.wave.get("wait", 1.5),
                self.wave.get("spawn", DEFAULT_WAVE_SPAWN)),
                (14, 1312), 9, GOLD if self.entrance_mode else DIM, mono=True)
            blit_text(s, "R rename current wave", (14, 1328), 9, DIM2,
                      mono=True)
        for key, r in self._wave_buttons().items():
            pygame.draw.rect(s, (14, 20, 28), r, border_radius=4)
            pygame.draw.rect(s, DIM2, r, 1, border_radius=4)
            label = {"add": "ADD", "dup": "DUP", "del": "DEL"}[key]
            blit_text(s, label, r.center, 9, WHITE, mono=True, anchor="center")

    def _draw_status(self, s):
        panel(s, pygame.Rect(PANEL_W, H - 42, W - PANEL_W, 28), (10, 14, 20),
              (40, 56, 70), 4, alpha=235)
        blit_text(s, self.status or "ready", (PANEL_W + 14, H - 35), 11,
                  WHITE, mono=True)


def _seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    if dx == dy == 0:
        return vdist(p[0], p[1], ax, ay)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
    return vdist(p[0], p[1], ax + t * dx, ay + t * dy)


def _dashed(s, color, a, b, dash=8, gap=6, width=2):
    ax, ay = a
    bx, by = b
    length = math.hypot(bx - ax, by - ay)
    if length <= 0:
        return
    ux, uy = (bx - ax) / length, (by - ay) / length
    t = 0.0
    while t < length:
        e = min(length, t + dash)
        pygame.draw.line(s, color, (ax + ux * t, ay + uy * t),
                         (ax + ux * e, ay + uy * e), width)
        t += dash + gap


def check_all():
    try:
        levels = load_levels()
    except LevelError as exc:
        print("CHECK FAILED:", exc)
        return 1
    if not levels:
        print("CHECK FAILED: no levels")
        return 1
    for lv in levels:
        print("OK", lv["code"], len(lv["nodes"]), "nodes", len(lv["edges"]), "edges")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--load", default=None)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    if args.check:
        return check_all()
    ed = LevelEditor(args.load)
    running = True
    while running:
        for ev in pygame.event.get():
            running = ed.handle(ev) and running
        ed.t += ed.clock.tick(FPS) / 1000.0
        ed.draw()
    pygame.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

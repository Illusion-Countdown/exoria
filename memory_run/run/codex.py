# -*- coding: utf-8 -*-
"""敌人图鉴的已收录记录与持久化（Owner: C，#292）。

图鉴是跨局、跨角色的账号级记录，因此单独写入 ``save/codex.json``，
不塞进单局存档 ``save/run.json``，也不修改 RunState。文件格式：

    {"version": 1, "collected": ["RUNNER", "TWIN_CAT"]}

``collected`` 保存目录收录键，首次收录的先后顺序保留在文件里；界面展示
顺序始终由 ``content.enemy_codex.CODEX_ENTRIES`` 决定。只记录已经完成
首次介绍确认的条目：正在展示、尚未确认的弹窗不落盘，退出后下次会遇到
仍会再次介绍。

读取失败、版本不符或内容损坏时进入 ``unavailable`` 状态，不把损坏文件
当空记录，也不会在下一次收录时静默覆盖它。写入采用临时文件 + 原子替换；
写入失败会回滚内存里的本次收录并抛出 :class:`CodexError`。
"""
import json
from pathlib import Path

from memory_run.content.enemy_codex import (
    CODEX_ENTRIES, CODEX_VERSION, canonical_kind, entry_for_kind,
)
from memory_run.run.mapsave import SAVE_DIR


CODEX_PATH = SAVE_DIR / "codex.json"
_DEFAULT_PATH = object()


class CodexError(ValueError):
    """图鉴记录读取、校验或写入失败。"""


class CodexStore:
    """已收录敌人集合。

    ``path`` 省略时使用默认 ``save/codex.json``；显式传 ``None`` 创建只存在
    于内存的记录（自动化测试/临时会话用，不读写磁盘）。
    """

    def __init__(self, path=_DEFAULT_PATH):
        if path is _DEFAULT_PATH:
            path = CODEX_PATH
        self.path = Path(path) if path is not None else None
        self._collected = []
        self.load_error = None
        self.write_error = None
        self.reload()

    # ------------------------------------------------------------ 状态
    @property
    def available(self):
        return self.load_error is None

    @property
    def status(self):
        """``unavailable`` / ``empty`` / ``ready``，供只读查看页分状态处理。"""
        if not self.available:
            return "unavailable"
        return "ready" if self._collected else "empty"

    @property
    def error(self):
        """最近一次可展示的错误；正常或空记录时为 None。"""
        return self.load_error or self.write_error

    @property
    def collected(self):
        """本次会话已收录的目录键（按首次收录顺序）。"""
        return tuple(self._collected)

    def __len__(self):
        return len(self._collected)

    # ------------------------------------------------------------ 读取
    def reload(self):
        """重新读取记录文件；不存在视为空，损坏/不兼容抛入状态字段。"""
        self.load_error = None
        self.write_error = None
        self._collected = []
        if self.path is None:
            return False
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return False
        except OSError as exc:
            self.load_error = "读取图鉴记录失败: %s" % exc
            return False
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, UnicodeError) as exc:
            self.load_error = "图鉴记录不是有效的 JSON: %s" % exc
            return False
        if not isinstance(data, dict):
            self.load_error = "图鉴记录必须是 JSON 对象"
            return False
        version = data.get("version")
        if type(version) is not int or version != CODEX_VERSION:
            self.load_error = "图鉴记录版本不兼容: %r" % (version,)
            return False
        raw = data.get("collected")
        if not isinstance(raw, list):
            self.load_error = "图鉴记录缺少 collected 列表"
            return False
        result, seen = [], set()
        for item in raw:
            if not isinstance(item, str):
                self.load_error = "图鉴记录包含非字符串条目"
                return False
            canonical = canonical_kind(item)
            if canonical is None:
                self.load_error = "图鉴记录包含未知条目: %s" % item
                return False
            if canonical not in seen:
                seen.add(canonical)
                result.append(canonical)
        self._collected = result
        return bool(result)

    def contains(self, kind):
        """实际 kind 或其别名是否已收录；未收录/未知/记录不可用均为 False。"""
        canonical = canonical_kind(kind)
        return canonical is not None and canonical in self._collected

    def is_collected(self, entry_or_kind):
        kind = getattr(entry_or_kind, "kind", entry_or_kind)
        return self.contains(kind)

    def catalog_rows(self):
        """按目录稳定顺序返回 ``(entry, collected)``，供只读查看页使用。"""
        return tuple((entry, entry.kind in self._collected)
                     for entry in CODEX_ENTRIES)

    # ------------------------------------------------------------ 写入
    def record(self, kind):
        """收录一个实际 kind；首次收录成功返回 True，重复返回 False。

        只应在首次介绍确认完成后调用。记录不可用、未知 kind 或写盘失败抛
        :class:`CodexError`；失败时内存状态回滚，不会出现「界面已解锁但没
        存下来」的半成功。
        """
        if not self.available:
            raise CodexError(self.load_error or "图鉴记录不可用")
        entry = entry_for_kind(kind)
        if entry is None:
            raise CodexError("未知的图鉴条目: %r" % (kind,))
        canonical = entry.kind
        if canonical in self._collected:
            return False
        previous = list(self._collected)
        self._collected.append(canonical)
        try:
            self._save()
        except CodexError:
            self._collected = previous
            raise
        self.write_error = None
        return True

    def _save(self):
        if self.path is None:
            return
        payload = {"version": CODEX_VERSION, "collected": self._collected}
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(self.path)
        except OSError as exc:
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass
            self.write_error = "写入图鉴记录失败: %s" % exc
            raise CodexError(self.write_error) from exc


def ordered_collected(store):
    """已收录条目，按目录顺序（只读查询小工具）。"""
    return tuple(entry for entry in CODEX_ENTRIES if store.contains(entry.kind))

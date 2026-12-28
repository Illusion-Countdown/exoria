# -*- coding: utf-8 -*-
"""《系统教学手册》解锁状态与跨局持久化（save/manual.json）。

- 未解锁的机制不展示；首次触发时自动收录并标记为未读（用于弹出轻量提示条）；
- 无头/测试模式传 ``path=None`` 时仅在内存记录，不读写磁盘。
"""
import json
from pathlib import Path

from memory_run.content.manual_catalog import (
    ENTRY_BY_ID, ENTRY_INDEX, MANUAL_ENTRIES, MANUAL_VERSION,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANUAL_PATH = ROOT / "save" / "manual.json"
_UNSET = object()


class ManualStore:
    def __init__(self, path=_UNSET):
        self.path = DEFAULT_MANUAL_PATH if path is _UNSET else (Path(path) if path is not None else None)
        self._unlocked = []
        self._seen = set()
        self._unread = []
        self.tutorial_done = False
        self.tutorial_prompted = False
        self._load()

    def _load(self):
        if self.path is None or not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return
        if not isinstance(data, dict) or data.get("version") != MANUAL_VERSION:
            return
        raw_u = data.get("unlocked")
        raw_r = data.get("read")
        if isinstance(raw_u, list):
            for eid in raw_u:
                if isinstance(eid, str) and eid in ENTRY_BY_ID and eid not in self._seen:
                    self._seen.add(eid)
                    self._unlocked.append(eid)
        read_set = set(raw_r) if isinstance(raw_r, list) else set(self._unlocked)
        self._unread = [eid for eid in self._unlocked if eid not in read_set]
        self.tutorial_done = bool(data.get("tutorial_done", False))
        self.tutorial_prompted = bool(data.get("tutorial_prompted", self.tutorial_done))

    def _save(self):
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            read_ids = [eid for eid in self._unlocked if eid not in self._unread]
            payload = {
                "version": MANUAL_VERSION,
                "unlocked": list(self._unlocked),
                "read": read_ids,
                "tutorial_done": bool(self.tutorial_done),
                "tutorial_prompted": bool(self.tutorial_prompted),
            }
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    def unlock(self, entry_id):
        """解锁一条新机制；首次解锁返回 True，已解锁或非法返回 False。"""
        eid = str(entry_id or "").strip().upper()
        if eid not in ENTRY_BY_ID or eid in self._seen:
            return False
        self._seen.add(eid)
        self._unlocked.append(eid)
        if eid not in self._unread:
            self._unread.append(eid)
        self._save()
        return True

    def is_unlocked(self, entry_id):
        return str(entry_id or "").strip().upper() in self._seen

    def is_unread(self, entry_id):
        return str(entry_id or "").strip().upper() in self._unread

    def mark_read(self, entry_id):
        eid = str(entry_id or "").strip().upper()
        if eid in self._unread:
            self._unread.remove(eid)
            self._save()

    @property
    def unread_count(self):
        return len(self._unread)

    def mark_tutorial_prompted(self):
        if not self.tutorial_prompted:
            self.tutorial_prompted = True
            self._save()

    def mark_tutorial_done(self):
        self.tutorial_done = True
        self.tutorial_prompted = True
        self._save()

    @property
    def latest_unread(self):
        return self._unread[-1] if self._unread else None

    def unlocked_entries(self):
        """按目录稳定顺序返回所有已解锁词条（绝不包含未遇到的机制）。"""
        ids = sorted(self._unlocked, key=lambda eid: ENTRY_INDEX.get(eid, 999))
        return [ENTRY_BY_ID[eid] for eid in ids]

    @property
    def total_count(self):
        return len(MANUAL_ENTRIES)

    def __len__(self):
        return len(self._unlocked)

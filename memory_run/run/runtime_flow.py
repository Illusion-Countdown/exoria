# -*- coding: utf-8 -*-
"""地图上事件 / 奖励房间的纯逻辑会话（不依赖 pygame，方便测试）。

阶段：
- 选择事件：``choose`` → 点选项 ``preview``（展示实际代价/收益）→ 确认 ``feedback``（只显示所选分支反馈）→ 完成
- 无分支事件：``intro`` → 继续 ``after`` → 完成
- 奖励：``choose``（选够 pick 个）→ 确认 ``feedback`` → 完成

会话只做选择与调 :mod:`memory_run.run.event_effects`；不负责切换 App 状态或保存。
"""
import hashlib
import random

from memory_run.run import event_effects


class RuntimeSessionError(ValueError):
    """会话操作顺序或参数不合法。"""


class RuntimeSession:
    def __init__(self, commit_id, kind, content, complete_node=True,
                 exit_event=False, skip_dialogue=False):
        if kind not in ("event", "reward", "punishment"):
            raise RuntimeSessionError("未知房间类型: %r" % kind)
        if not isinstance(content, dict):
            raise RuntimeSessionError("房间缺少内容")
        self.commit_id = commit_id
        self.kind = kind
        self.content = content
        self.complete_node = bool(complete_node)
        self.exit_event = bool(exit_event)
        self.selected = None                  # 事件/惩罚：选项下标；奖励：下标列表
        self.result = None
        self.anomaly_triggered = False        # 高危异变事件是否触发小概率逆转暴击
        self.error = ""
        body_lines = [ln for ln in (content.get("body") or []) if str(ln).strip()]
        self.dialogue_idx = 0
        # 奖励房无前段对话；无头/显式跳过模式直接进入选项阶段以保持测试兼容。
        self.dialogue_done = bool(
            skip_dialogue or kind == "reward" or len(body_lines) == 0
            or content.get("structure") == "linear"
        )
        if kind == "reward":
            self.phase = "choose"
            self.selected = []
        elif kind == "punishment":
            self.phase = "choose" if content.get("options") else "intro"
        elif content.get("structure") == "linear":
            self.phase = "intro"
        else:
            self.phase = "choose"

    @property
    def dialogue_lines(self):
        return [str(ln).strip() for ln in (self.content.get("body") or []) if str(ln).strip()]

    def advance_dialogue(self):
        """推进一句 AVG 对话；到达最后一句后展开决策选项。"""
        if self.dialogue_done:
            return False
        total = len(self.dialogue_lines)
        if self.dialogue_idx + 1 < total:
            self.dialogue_idx += 1
        else:
            self.dialogue_done = True
        return True

    def skip_dialogue(self):
        """跳过剩余对话，直接展示选项卡片。"""
        self.dialogue_done = True
        self.dialogue_idx = max(0, len(self.dialogue_lines) - 1)
        return True

    def replay_dialogue(self):
        """从头重看本次事件的对话剧情。"""
        if self.dialogue_lines:
            self.dialogue_idx = 0
            self.dialogue_done = False
            return True
        return False

    @property
    def title(self):
        return str(self.content.get("title") or "")

    @property
    def options(self):
        return list(self.content.get("options") or [])

    @property
    def pick(self):
        return max(1, int(self.content.get("pick", 1) or 1))

    # ------------------------------------------------------------ 事件
    def choose(self, run, index):
        """选中一个事件选项，进入确认前预览；不修改 run。"""
        if self.kind != "event" or self.phase != "choose":
            return False
        if isinstance(index, bool) or not isinstance(index, int) or \
                index < 0 or index >= len(self.options):
            self.error = "选项不存在"
            return False
        option = self.options[index]
        errors = event_effects.check_option(run, option)
        if errors:
            self.error = errors[0]
            return False
        self.selected = index
        self.error = ""
        self.phase = "preview"
        return True

    def cancel_preview(self):
        if self.kind == "event" and self.phase == "preview":
            self.selected = None
            self.phase = "choose"
            return True
        return False

    def _emit_event_finished(self, run):
        """触发插件事件完成钩子（如 PLG_RECEIPT 事件回执、PLG_EVENT_DIVIDEND），仅结算后执行一次。"""
        if self.kind != "event" or self.selected is None:
            return
        try:
            from memory_run.run import plugin_runtime as pr
            opt = self.options[self.selected]
            cost_hp = sum(
                max(0, -int(e.get("delta", 0) or 0))
                for e in (opt.get("cost") or [])
                if e.get("type") == "hp" and int(e.get("delta", 0) or 0) < 0
            )
            pr.dispatch_hook(run, "MAP_EVENT_FINISHED", {
                "event_id": self.content.get("id", ""),
                "commit_id": self.commit_id,
                "cost_hp": cost_hp,
            })
        except Exception:
            pass

    def confirm_event(self, run):
        """确认所选事件选项：原子结算；成功后进入只显示该分支反馈的阶段。"""
        if self.kind != "event" or self.phase != "preview" or self.selected is None:
            return False
        option = self.options[self.selected]
        result = event_effects.apply_option(run, option)
        self.result = result
        if not result.get("ok"):
            self.error = "；".join(result.get("errors") or ["结算失败"])
            return False
        self.error = ""
        self.phase = "feedback"
        self._emit_event_finished(run)
        return True

    # ------------------------------------------------------------ 高危异变（原惩罚房）
    @staticmethod
    def effective_anomaly_chance(run, option):
        base = float((option or {}).get("anomaly_chance") or 0.0)
        if base <= 0.0 or not (option or {}).get("anomaly_gain"):
            return 0.0
        bonus = run.anomaly_crit_bonus() if hasattr(run, "anomaly_crit_bonus") else 0.0
        return min(0.95, max(0.0, base + float(bonus)))

    def _roll_anomaly(self, run, option):
        """基于本局 seed + 节点 ID + 选项 ID 的确定性判定（防反复进出刷概率），叠加命运类插件逆转率。"""
        forced = getattr(self, "_force_anomaly_result", None)
        if forced is not None:
            return bool(forced)
        chance = self.effective_anomaly_chance(run, option)
        if chance <= 0.0:
            return False
        seed = int(getattr(run, "seed", 0) or 0)
        raw = "%s:%s:%s" % (seed, str(self.commit_id), str(option.get("id") or ""))
        digest = hashlib.blake2b(raw.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "big") / float(1 << 64)
        return val < chance

    def choose_punishment(self, run, index):
        """高危异变结算：高概率承受代价，小概率（25%-30%）触发异变逆转免疫代价并获得强力正面增强。"""
        if self.kind != "punishment" or self.phase != "choose":
            return False
        if isinstance(index, bool) or not isinstance(index, int) or \
                index < 0 or index >= len(self.options):
            self.error = "选项不存在"
            return False
        option = self.options[index]
        errors = event_effects.check_option(run, option)
        if errors:
            self.error = errors[0]
            return False
        self.anomaly_triggered = False
        if self._roll_anomaly(run, option):
            log, errs = event_effects.apply_effects(run, list(option.get("anomaly_gain") or []))
            if not errs:
                self.anomaly_triggered = True
                self.result = {"ok": True, "log": log, "errors": [], "anomaly_triggered": True}
                self.selected = index
                self.error = ""
                self.phase = "feedback"
                return True
        result = event_effects.apply_option(run, option)
        self.result = result
        if not result.get("ok"):
            self.error = "；".join(result.get("errors") or ["结算失败"])
            return False
        self.selected = index
        self.error = ""
        self.phase = "feedback"
        return True

    def confirm_punishment(self, run):
        """无选项的强制惩罚房直接执行惩罚效果并进入反馈。"""
        if self.kind != "punishment" or self.phase != "intro":
            return False
        effects = list(self.content.get("cost") or self.content.get("effects") or [])
        log, errors = event_effects.apply_effects(run, effects)
        self.result = {"ok": not errors, "log": log, "errors": errors}
        if errors:
            self.error = "；".join(errors)
            return False
        self.error = ""
        self.phase = "feedback"
        return True

    # ------------------------------------------------------------ 无分支事件
    def advance_linear(self):
        if self.kind != "event" or self.phase != "intro":
            return False
        self.phase = "after"
        return True

    # ------------------------------------------------------------ 奖励
    def toggle_reward(self, index):
        if self.kind != "reward" or self.phase != "choose":
            return False
        if isinstance(index, bool) or not isinstance(index, int) or \
                index < 0 or index >= len(self.options):
            self.error = "选项不存在"
            return False
        picked = list(self.selected or [])
        if index in picked:
            picked.remove(index)
        elif self.pick == 1:
            picked = [index]
        elif len(picked) < self.pick:
            picked.append(index)
        else:
            self.error = "最多选择 %d 项；先取消一个已选项" % self.pick
            return False
        self.selected = picked
        self.error = ""
        return True

    @property
    def reward_ready(self):
        return self.kind == "reward" and self.phase == "choose" and \
            len(self.selected or []) == self.pick

    def confirm_reward(self, run):
        if not self.reward_ready:
            return False
        picks = list(self.selected or [])
        result = event_effects.apply_reward(run, self.content, picks)
        self.result = result
        if not result.get("ok"):
            self.error = "；".join(result.get("errors") or ["领取失败"])
            return False
        self.error = ""
        self.phase = "feedback"
        return True

    # ------------------------------------------------------------ 收尾
    @property
    def can_finish(self):
        if self.kind in ("reward", "punishment"):
            return self.phase == "feedback"
        if self.content.get("structure") == "linear":
            return self.phase == "after"
        return self.phase == "feedback"

    def preview(self, index=None):
        """返回选项的实际效果文本数据（供 UI 展示确认前代价/收益）。"""
        idx = self.selected if index is None else index
        if idx is None or not isinstance(idx, int) or idx < 0 or idx >= len(self.options):
            return None
        opt = self.options[idx]
        return {
            "label": opt.get("label", ""),
            "requires": list(opt.get("requires") or []),
            "cost": list(opt.get("cost") or []),
            "gain": list(opt.get("gain") or []),
            "feedback": opt.get("feedback", ""),
        }

    # ------------------------------------------------------------ 存档往返
    def to_dict(self):
        """序列化尚未结束的房间会话，防止未选选项前保存退出导致事件失效。"""
        import copy
        return {
            "commit_id": self.commit_id,
            "kind": self.kind,
            "content": copy.deepcopy(self.content),
            "complete_node": bool(self.complete_node),
            "exit_event": bool(self.exit_event),
            "phase": str(self.phase),
            "selected": copy.deepcopy(self.selected),
            "dialogue_idx": int(self.dialogue_idx),
            "dialogue_done": bool(self.dialogue_done),
        }

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            return None
        kind = data.get("kind")
        content = data.get("content")
        commit_id = data.get("commit_id")
        if kind not in ("event", "reward", "punishment") or not isinstance(content, dict) or not commit_id:
            return None
        sess = cls(
            commit_id, kind, content,
            complete_node=bool(data.get("complete_node", True)),
            exit_event=bool(data.get("exit_event", False)),
            skip_dialogue=bool(data.get("dialogue_done", False)),
        )
        phase = str(data.get("phase") or sess.phase)
        if phase in ("choose", "preview", "intro"):
            sess.phase = phase
        sess.selected = data.get("selected", sess.selected)
        sess.dialogue_idx = max(0, int(data.get("dialogue_idx", 0) or 0))
        sess.dialogue_done = bool(data.get("dialogue_done", sess.dialogue_done))
        return sess

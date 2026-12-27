"""奖励房的临时选择。候选与发放由规则层提供，绘制不调用结算。"""

from dataclasses import dataclass, field
from importlib.util import find_spec

import pygame

if find_spec("memory_run.run.reward_targets") is not None:
    from memory_run.run import reward_targets
else:
    reward_targets = None


TARGETS = {
    "card_draft",
    "card_work_discount",
    "upgrade_card",
    "grant_set_piece",
    "uninstall_random_plugin",
}
PAGE = 5
KEYS = (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5)
PAD = (pygame.K_KP1, pygame.K_KP2, pygame.K_KP3, pygame.K_KP4, pygame.K_KP5)


def needs_targets(session):
    return any(
        e["type"] in TARGETS and not (e["type"] == "upgrade_card" and e.get("key"))
        for i in session.selected
        for e in session.options[i].get("gain", [])
    )


@dataclass
class Picker:
    plan: dict
    picks: list = field(default_factory=list)
    step: int = 0
    page: int = 0

    def __post_init__(self):
        self.picks = [[] for _ in self.plan["groups"]]

    @property
    def group(self):
        groups = self.plan["groups"]
        return groups[self.step] if self.step < len(groups) else None

    @property
    def pages(self):
        return max(1, (len(self.group["items"]) + PAGE - 1) // PAGE) if self.group else 1

    @property
    def ready(self):
        return not self.group or len(self.picks[self.step]) == self.group["count"]

    def toggle(self, index):
        if not self.group or not 0 <= index < len(self.group["items"]):
            return "此处没有候选"
        token = self.group["items"][index]["id"]
        chosen = self.picks[self.step]
        need = self.group["count"]
        if token in chosen:
            chosen.remove(token)
        elif need == 1:
            chosen[:] = [token]
        elif len(chosen) < need:
            chosen.append(token)
        else:
            return "已选满，请先取消一项"
        return ""


def advance(session, run):
    picker = getattr(session, "picker", None)
    if not picker:
        if not session.reward_ready:
            session.error = "还需要选择 %d 项" % (session.pick - len(session.selected))
            return False
        if not needs_targets(session):
            return session.confirm_reward(run)
        if reward_targets is None:
            session.error = "当前版本未开放自选目标，请改选其他奖励"
            return False
        plan = reward_targets.prepare(run, session)
        if not plan.get("groups"):
            session.error = plan.get("error") or "没有可选目标，请改选"
            return False
        session.picker = Picker(plan)
    elif picker.group:
        if not picker.ready:
            session.error = "请按提示选够目标"
            return False
        picker.step += 1
        picker.page = 0
    else:
        result = reward_targets.commit(run, session, picker.plan, picker.picks)
        if not result.get("ok"):
            session.error = "；".join(result.get("errors") or ["领取失败，请返回重选"])
            if result.get("stale"):
                session.picker = None
            return False
        session.result = result
        session.phase = "feedback"
        session.picker = None
    session.error = ""
    return True


def command(ev, ui):
    if ev.type == pygame.KEYDOWN and not getattr(ev, "repeat", False):
        if ev.key in KEYS or ev.key in PAD:
            return "options", (KEYS if ev.key in KEYS else PAD).index(ev.key)
        if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            return "confirm", 0
        return {
            pygame.K_ESCAPE: ("back", 0),
            pygame.K_LEFT: ("prev", 0),
            pygame.K_RIGHT: ("next", 0),
        }.get(ev.key, (None, 0))
    if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
        for i, rect in enumerate(ui.get("options", [])):
            if rect.collidepoint(ev.pos):
                return "options", i
        for key in ("back", "confirm", "prev", "next"):
            if ui.get(key) and ui[key].collidepoint(ev.pos):
                return key, 0
    return None, 0


def handle(session, run, ev, ui):
    action, index = command(ev, ui)
    picker = getattr(session, "picker", None)
    page = (picker.step, picker.page) if picker else None
    if not action or (ev.type == pygame.MOUSEBUTTONDOWN and ui.get("picker_page") != page):
        return None
    if action == "confirm":
        if not advance(session, run):
            return "deny"
        return "select" if session.can_finish else "ui"
    if action == "options":
        if not picker:
            return "ui" if session.toggle_reward(index) else "deny"
        session.error = picker.toggle(picker.page * PAGE + index)
        return "deny" if session.error else "ui"
    if not picker:
        return "deny"
    if action == "back":
        if picker.step:
            picker.step -= 1
            picker.page = 0
        else:
            session.picker = None
    else:
        page = picker.page + (1 if action == "next" else -1)
        if not 0 <= page < picker.pages:
            return "deny"
        picker.page = page
    session.error = ""
    return "ui"

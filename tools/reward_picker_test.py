"""#350 奖励房。独立于规则实现，校验选择顺序与重复提交。"""
from pathlib import Path
import sys
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame
from memory_run.run.runtime_flow import RuntimeSession
from memory_run.ui import reward_picker as ui
from memory_run.ui.runtime_rooms import effect_text


def test_picker():
    session = RuntimeSession("a2", "reward", {
        "pick": 1, "options": [{"id": "opt_1", "gain": [{"type": "card_draft"}]}]})
    run = object()
    def press(key):
        return ui.handle(session, run, pygame.event.Event(pygame.KEYDOWN, key=key), {})

    assert press(pygame.K_1) == "ui"
    with patch.object(ui, "reward_targets", None):
        assert press(pygame.K_RETURN) == "deny" and not session.can_finish
    provider = Mock()
    provider.prepare.return_value = {"groups": [
        {"count": 1, "items": [{"id": "ECC"}]},
        {"count": 2, "items": [{"id": n} for n in range(7)]}]}
    provider.commit.side_effect = [{"ok": False, "errors": ["重试"]}, {"ok": True, "log": []}]
    with patch.object(ui, "reward_targets", provider):
        assert press(pygame.K_RETURN) == "ui"
        assert press(pygame.K_RETURN) == "deny"
        press(pygame.K_KP1)
        press(pygame.K_RETURN)
        press(pygame.K_5)
        press(pygame.K_RIGHT)
        press(pygame.K_2)
        assert press(pygame.K_1) == "deny"
        press(pygame.K_ESCAPE)
        press(pygame.K_RETURN)
        assert session.picker.picks == [["ECC"], [4, 6]]
        press(pygame.K_RETURN)
        provider.commit.assert_not_called()
        assert press(pygame.K_RETURN) == "deny" and session.error == "重试"
        assert press(pygame.K_RETURN) == "select" and session.can_finish
        provider.commit.assert_called_with(run, session, provider.prepare.return_value,
                                           [["ECC"], [4, 6]])
        assert provider.prepare.call_count == 1 and provider.commit.call_count == 2
    assert "×2" in effect_text({"type": "card", "key": "SHIELD", "count": 2})
    assert "5 选 2" in effect_text({"type": "card_draft", "count": 2, "show": 5})


if __name__ == "__main__":
    test_picker()
    print("REWARD PICKER OK")

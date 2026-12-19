# -*- coding: utf-8 -*-
"""#208 G 弃牌 UI：离手/重抽/空牌堆/最后次数的事件表现。"""
import os
import sys
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory_run import events
from memory_run.core.cards import Card
from memory_run.ui.battle_fx import BattleFx


class StubFx:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.calls.append((name, args, kwargs))
        return call


def labels(returned, uses_left, drawn):
    stub = StubFx()
    bus = events.EventBus()
    fx = BattleFx(bus, stub)
    bus.emit(events.BATTLE_CARD_DISCARD,
             player=SimpleNamespace(x=123.0, y=456.0),
             card=Card("CUT"), drawn=Card("STRIKE") if drawn else None,
             returned=returned, uses_left=uses_left)
    assert fx._last_discard is not None
    return [args[2] for name, args, _kwargs in stub.calls
            if name == "add_text"]


def main():
    assert labels(True, 1, True) == [
        "DISCARD " + Card("CUT").name,
        "REDRAW " + Card("STRIKE").name,
        "RETURN TO PILE · 1 LEFT",
    ]
    assert labels(False, 0, True) == [
        "DISCARD " + Card("CUT").name,
        "REDRAW " + Card("STRIKE").name,
        "FINAL USE · USED",
    ]
    assert labels(True, 1, False) == [
        "DISCARD " + Card("CUT").name,
        "PILE EMPTY · NO REDRAW",
        "RETURN TO PILE · 1 LEFT",
    ]
    print("DISCARD UI OK")


if __name__ == "__main__":
    main()

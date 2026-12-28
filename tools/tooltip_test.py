# -*- coding: utf-8 -*-
"""卡牌/插件悬浮说明：数据、仓库、商店、战斗手牌接入回归。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from memory_run.core.cards import Card  # noqa: E402
from memory_run.run import plugin_runtime as pr  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.tooltip import card_tooltip_data, plugin_tooltip_data  # noqa: E402
from memory_run.ui.warehouse import WarehouseScene  # noqa: E402


def test_data():
    d = card_tooltip_data("CUT")
    assert d["tag"].startswith("CARD") and d["title"] == "单剪"
    assert "剪断" in d["body"] and "1×2" in d["meta"]
    up = card_tooltip_data(Card("CUT", up=True))
    assert up["title"] == "单剪++"
    p = plugin_tooltip_data({"id": "PLG_STATIC_INLINE",
                             "name": "普攻狂化芯",
                             "archetype": "write",
                             "rarity": 2,
                             "desc": "右键普攻 WRITE 伤害 +50%；代价：卡牌伤害 −50%。"})
    assert p["tag"].startswith("PLUGIN") and p["title"] == "普攻狂化芯"
    assert "WRITE" in p["body"] and "稀有" in p["meta"] and "超频直写" in p["meta"]


def test_warehouse_hover():
    app = App(headless=True)
    assert app.reroll_entry(seed=1)
    assert app.start_formal_run()
    assert app.open_map_prep()
    wh = app.editor
    assert isinstance(wh, WarehouseScene)
    app.draw()
    # 内存网格卡牌
    rect, card = wh._grid_card_rects[0]
    app._mouse_pos = lambda: rect.center
    app.draw()
    assert wh._last_tooltip and wh._last_tooltip["title"].startswith(card.d["cn"])
    assert wh._last_tooltip["body"] == card.d["desc"]
    assert wh._last_tooltip_rect is not None
    # 插件格
    assert pr.install_plugin(app.run, "PLG_STATIC_INLINE").get("ok")
    app.draw()
    prect, _item = wh._plugin_slots[0]
    app._mouse_pos = lambda: prect.center
    app.draw()
    assert wh._last_tooltip["tag"].startswith("PLUGIN")
    assert "WRITE" in wh._last_tooltip["body"]
    # 仓库卡牌
    c = app.run.deck.add("CORRODE")
    app.run.deck.grid.remove(c)
    if c not in app.run.deck.vault:
        app.run.deck.vault.append(c)
    app.draw()
    slot = next((r for r, cc in wh._vault_slots if cc is c), None)
    assert slot is not None
    app._mouse_pos = lambda: slot.center
    app.draw()
    assert wh._last_tooltip["title"] == "腐蚀毒区"
    assert "毒区" in wh._last_tooltip["body"]
    # 离开后鼠标不再悬停，tooltip 清空
    app._mouse_pos = lambda: (5, 5)
    app.draw()
    assert wh._last_tooltip is None


def main():
    test_data()
    test_warehouse_hover()
    print("TOOLTIP OK")
    pygame.quit()


if __name__ == "__main__":
    main()

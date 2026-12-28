# -*- coding: utf-8 -*-
"""正式游戏入口：标题 → 入口 → 地图；不破坏自定义关卡流程。"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from memory_run.run import mapsave  # noqa: E402
from memory_run.ui import app as app_module  # noqa: E402
from memory_run.ui.app import App  # noqa: E402
from memory_run.ui.entry import composition, layer_for_seed  # noqa: E402


def main():
    app = App(fullscreen=False, headless=True)
    app.draw()
    assert "formal" in app.ui, "标题缺少正式远征入口"
    assert "custom" in app.ui, "标题缺少自定义关卡入口"

    # 入口可开；已移除手动种子与重掷按钮，每局自动随机种子
    assert app.open_entry()
    assert app.state == "entry"
    app.draw()
    for key in ("enter", "back"):
        assert key in app.ui, "入口缺少按钮 %s" % key
    assert "reroll" not in app.ui, "入口不应再显示手动重掷种子按钮"
    layer = app.entry_layer
    assert isinstance(layer, dict) and layer.get("commits"), "入口没有地图数据"
    assert len(layer["commits"]) == 30, "第一层应为 30 节点扩容新地图"
    assert layer["start"].endswith("_c00_0") and layer["guardian"].endswith("_c14_0")
    assert layer.get("columns") == 15 and layer.get("expanded") is True
    counts = composition(layer)
    assert counts.get("battle") == 11 and counts.get("event") == 6
    assert counts.get("punishment") == 1
    assert counts.get("shop") == 4 and counts.get("reward") == 4
    assert counts.get("boss") == 2 and counts.get("guardian") == 1

    # 同 seed 同图
    seed = app.entry_seed
    again, fallback = layer_for_seed(seed)
    assert not fallback
    assert [c.get("type") for c in again["commits"]] == \
           [c.get("type") for c in layer["commits"]], "同 seed 结果不一致"

    # 正常连续新开两局时自动随机换种子
    assert app.start_formal_run()
    seed_run1 = app.entry_seed
    assert app.start_formal_run()
    seed_run2 = app.entry_seed
    assert seed_run1 != seed_run2, "每次新开一局应自动生成新种子"

    # 测试接口仍支持显式指定种子以便确定性回归
    app.reroll_entry(seed=424242)
    assert app.entry_seed == 424242
    assert app.entry_layer is not None
    app.draw()

    # 进入第一层：接入现有地图流程
    assert app.start_formal_run()
    assert app.entry_seed == 424242
    assert app.state == "map", "进入第一层后应停在 Git 地图"
    assert app.map_state is not None
    assert app.map_state.head == app.entry_layer["start"]
    assert len(app.map_state.commits) == 30
    assert app.run is not None and app.run.deck.cards, "正式远征应有默认牌组"
    app.draw()

    # 自定义关卡流程不受影响
    app.state = "level"
    app.draw()
    assert "start" in app.ui and "editor" in app.ui
    app.card_counts["CUT"] = 1
    app.new_run(app.levels[0], ["CUT"])
    assert app.state == "battle" and app.battle is not None

    # 没有存档时“继续”只提示，不崩
    app.entry_has_save = False
    assert not app.continue_formal_run()

    check_continue_with_save()

    print("ENTRY OK")


def check_continue_with_save():
    """有存档时：入口能识别存档，点“继续”能回到地图。"""
    old_save = mapsave.SAVE_PATH
    old_app_save = app_module.SAVE_PATH
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "run.json"
        mapsave.SAVE_PATH = path
        app_module.SAVE_PATH = path
        try:
            app = App(fullscreen=False, headless=True)
            app.girl_id = "claude"
            assert app.open_entry()
            assert app.start_formal_run()
            assert app.save_map_session(), "未能写出存档"
            assert path.exists()

            # 换一个新入口，初始自机不同于存档；继续时应恢复存档角色。
            app2 = App(fullscreen=False, headless=True)
            app2.girl_id = "deepseek"
            assert app2.open_entry()
            assert app2.entry_has_save, "入口没有识别到存档"
            assert app2.entry_save_girl is not None
            assert app2.entry_save_girl["id"] == "claude"
            app2.draw()
            assert "continue" in app2.ui, "有存档时入口应有「继续」按钮"

            app2.state = "title"
            assert app2.continue_formal_run(), "继续上次远征失败"
            assert app2.state == "map", "继续后应回到地图"
            assert app2.map_state.head == app2.map_state.start
            assert app2.girl_id == "claude", "继续后应恢复存档自机"
        finally:
            mapsave.SAVE_PATH = old_save
            app_module.SAVE_PATH = old_app_save


if __name__ == "__main__":
    main()

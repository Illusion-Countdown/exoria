# -*- coding: utf-8 -*-
"""层守卫入口：插件容量 4/6 时先弹提醒，可返回探索或直接挑战。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from memory_run.ui.app import App  # noqa: E402


def click(app, pos):
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))


def main():
    app = App(headless=True)
    assert app.reroll_entry(seed=1)
    assert app.start_formal_run()
    state = app.map_state
    gid = next(cid for cid, c in state.commits.items()
               if c.get("type") == "guardian")
    assert app.run.plugin_capacity == 4
    # 测试直达守卫入口；真实游戏中需要走到该节点。
    state.head = gid
    state.visited.add(gid)
    hp0, shards0 = app.run.hp, app.run.shards
    calls = []
    def fake_start_battle():
        calls.append("battle")
        app.state = "battle"
    app.start_battle = fake_start_battle
    app.map_enter_node(gid)
    assert app.guardian_prompt and app.guardian_prompt["cid"] == gid
    assert app.state == "map" and app.battle is None
    assert app.guardian_prompt["title"]
    app.draw()
    assert {"guardian_back", "guardian_challenge"} <= set(app.ui)
    assert app.run.hp == hp0 and app.run.shards == shards0
    # 返回地图：留在原地，节点仍未通关，可再次提示
    click(app, app.ui["guardian_back"].center)
    assert app.guardian_prompt is None and app.state == "map"
    assert gid not in state.cleared
    assert app.run.hp == hp0 and app.run.shards == shards0
    app.map_enter_node(gid)
    assert app.guardian_prompt
    app.draw()
    # ESC 也等价于返回地图
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert app.guardian_prompt is None and app.state == "map"
    # 直接挑战：本次确认后放行，不再反复弹
    app.map_enter_node(gid)
    app.draw()
    click(app, app.ui["guardian_challenge"].center)
    assert app.guardian_prompt is None
    assert gid in app._guardian_ack
    assert app.state in ("battle", "runtime_room")
    # 容量已扩到 5：不再提示
    app2 = App(headless=True)
    assert app2.reroll_entry(seed=1)
    assert app2.start_formal_run()
    st2 = app2.map_state
    gid2 = next(cid for cid, c in st2.commits.items()
                if c.get("type") == "guardian")
    st2.head = gid2
    st2.visited.add(gid2)
    app2.run.plugin_capacity = 5
    app2.start_battle = lambda: setattr(app2, "state", "battle")
    app2.map_enter_node(gid2)
    assert app2.guardian_prompt is None
    assert app2.state in ("battle", "runtime_room")
    print("GUARDIAN NOTICE OK")
    pygame.quit()


if __name__ == "__main__":
    main()

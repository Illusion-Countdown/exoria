# -*- coding: utf-8 -*-
"""#332 弹窗广告组正式图集：六帧契约、状态选帧、实绘替换与缺图回退。"""
import json
import os
import pathlib
import shutil
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from memory_run.const import W, H, PLAY  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402
from memory_run.ui import application_ui as app_ui  # noqa: E402


def make_battle(server_extra=None, reload_meta=None):
    server = {"id": "server", "kind": "AD_SERVER", "p": [0.5, 0.25],
              "name": "AD_SERVER.01"}
    server.update(server_extra or {})
    nodes = [
        {"id": "scope", "kind": "ROOT", "p": [0.5, 0.08], "name": "SCOPE"},
        server,
        {"id": "loader", "kind": "AD_LOADER", "p": [0.5, 0.42],
         "name": "AD_LOADER.01"},
    ]
    level = {"code": "ad_group_art", "title": "ad_group_art",
             "cn": "ad_group_art", "zone": 0, "danger": 1, "boss": False,
             "nodes": nodes,
             "edges": [("scope", "server", "STRONG"),
                       ("scope", "loader", "STRONG")]}
    b = create_battle(RunState(level=level, deck_keys=None))
    b.state = "playing"
    b.intro_t = 0.0
    return b


def idle():
    return {"mouse": (PLAY.centerx, PLAY.centery), "mvx": 0, "mvy": 0}


def find(b, kind):
    return next(n for n in b.graph.nodes if n.alive and n.kind == kind)


def find_edge(b, flag, src=None):
    return next(e for e in b.graph.edges
                if e.alive and getattr(e, flag, False)
                and (src is None or e.src is src))


def draw_labels(b, nodes):
    labels = []
    orig = app_ui.blit_text

    def spy(dst, s, *args, **kwargs):
        labels.append(str(s))
        return orig(dst, s, *args, **kwargs)

    surf = pygame.Surface((W, H))
    surf.fill((0, 0, 0))
    app_ui.blit_text = spy
    try:
        for n in nodes:
            app_ui.draw_node(surf, b, n, n.x, n.y, False, 1.0)
    finally:
        app_ui.blit_text = orig
    return labels


def test_six_frames_and_draw_replacement():
    assert app_ui.AD_GROUP_KINDS == ("AD_SERVER", "AD_LOADER", "POPUP")
    assert app_ui.ad_group_missing_art() == []
    sheet = app_ui._ad_group_sheet()
    assert sheet is not None and sheet.get_size() == (768, 512)
    expected = {"server": 86, "exposed": 86, "loader": 58, "feed": 58,
                "block": 48, "close": 48}
    for frame, diameter in expected.items():
        art = app_ui._ad_group_frame_image(frame, diameter)
        assert art is not None, frame
        img, px, py = art
        assert img.get_size() == (diameter, diameter), frame
        assert abs(px - diameter / 2.0) <= 0.01, (frame, px)
        assert abs(py - diameter / 2.0) <= 0.01, (frame, py)
        # 正式图集四边留空，不拿不透明色块遮住节点/血条。
        assert img.get_at((0, 0)).a == 0, frame

    b = make_battle()
    b.update(1 / 60, idle())
    server, loader, popup = (find(b, "AD_SERVER"), find(b, "AD_LOADER"),
                             find(b, "POPUP"))
    # 正式美术接管后不再叠旧占位文字；其余 6 kind 的占位测试在 application_ui_test。
    labels = draw_labels(b, [server, loader, popup])
    for tag in ("AD", "LOAD", "POP"):
        assert tag not in labels, (tag, labels)


def test_server_exposed_and_loader_feed_frames():
    b = make_battle()
    server = find(b, "AD_SERVER")
    loader = find(b, "AD_LOADER")
    assert app_ui.ad_group_frame(b, server) == "server"
    assert app_ui.ad_group_frame(b, loader) == "feed"

    b.update(1 / 60, idle())
    popup = find(b, "POPUP")
    # 护盾存在不等于暴露；开壳只看 data.exposed_t。
    assert server.data["shield_hp"] == 15.0
    assert app_ui.ad_group_frame(b, server) == "server"
    assert app_ui.ad_group_frame(b, popup) == "close"

    # 再刷满两窗，供能仍存续时加载器保持 feed；断开最后供能边才回 loader。
    loader.timers["popup_spawn"] = 0.0
    b.update_ad_loader(loader, 1 / 60)
    assert len([n for n in b.graph.nodes if n.alive and n.kind == "POPUP"]) == 2
    assert app_ui.ad_group_frame(b, loader) == "feed"
    feed = find_edge(b, "ad_feed")
    assert b.cut_edge(feed)
    assert app_ui.ad_group_frame(b, loader) == "loader"

    close = find_edge(b, "ad_close", popup)
    assert b.cut_edge(close)
    assert not popup.alive
    assert app_ui.ad_group_frame(b, popup) is None
    assert server.data["exposed_t"] > 0
    assert app_ui.ad_group_frame(b, server) == "exposed"
    server.data["exposed_t"] = 0.0
    assert app_ui.ad_group_frame(b, server) == "server"


def test_popup_close_frame_honors_cut_semantics():
    # 无屏障：关闭边可剪，弹窗就显示叉号。
    b = make_battle()
    b.update(1 / 60, idle())
    popup = find(b, "POPUP")
    server = find(b, "AD_SERVER")
    assert popup.data.get("block_slot") == 0
    assert 0 in app_ui.blocked_slots(b)
    assert app_ui.ad_group_frame(b, popup) == "close"
    close = find_edge(b, "ad_close", popup)
    assert close.src is popup and close.dst is server
    assert b.cut_edge(close)
    assert not popup.alive and app_ui.ad_group_frame(b, popup) is None

    # 终点首剪屏障尚在：横杠；消耗屏障后（弹窗仍活）才换叉号。
    b = make_battle({"barrier": True})
    b.update(1 / 60, idle())
    popup, server = find(b, "POPUP"), find(b, "AD_SERVER")
    close = find_edge(b, "ad_close", popup)
    assert app_ui.ad_group_frame(b, popup) == "block"
    assert b.cut_edge(close) is False and popup.alive
    assert server.data.get("barrier_used") is True
    assert app_ui.ad_group_frame(b, popup) == "close"
    assert b.cut_edge(close) is True and not popup.alive
    assert app_ui.ad_group_frame(b, server) == "exposed"

    # 终点免切尚未解除：也是横杠；CAST 解除后才显示叉号。
    b = make_battle({"cut_immune": True})
    b.update(1 / 60, idle())
    popup, server = find(b, "POPUP"), find(b, "AD_SERVER")
    close = find_edge(b, "ad_close", popup)
    assert app_ui.ad_group_frame(b, popup) == "block"
    assert b.cut_edge(close) is False and popup.alive
    server.data["cast_stripped"] = True
    assert app_ui.ad_group_frame(b, popup) == "close"
    assert b.cut_edge(close) is True and not popup.alive

    # 没有存活 ad_close 出边时不能提示可关窗。
    b = make_battle()
    b.update(1 / 60, idle())
    popup = find(b, "POPUP")
    close = find_edge(b, "ad_close", popup)
    close.alive = False
    assert app_ui.ad_group_frame(b, popup) == "block"


def _restore_art_dir(old):
    app_ui._AD_GROUP_DIR = old
    app_ui.reset_ad_group_art_cache()


def test_missing_atlas_and_single_frame_fallbacks():
    old = app_ui._AD_GROUP_DIR
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        try:
            app_ui._AD_GROUP_DIR = tmp
            app_ui.reset_ad_group_art_cache()
            assert app_ui.ad_group_missing_art() == list(app_ui.AD_GROUP_FRAMES)
            b = make_battle()
            b.update(1 / 60, idle())
            server, loader, popup = (find(b, "AD_SERVER"),
                                     find(b, "AD_LOADER"),
                                     find(b, "POPUP"))
            # 整张图缺失：逐 kind 画旧占位，带旧标签，不抛异常。
            labels = draw_labels(b, [server, loader, popup])
            assert "AD" in labels and "LOAD" in labels and "POP" in labels
            assert app_ui.ad_group_frame(b, server) == "server"
            assert app_ui.ad_group_frame(b, popup) == "close"

            # 只有一帧缺失：其余帧继续走正式美术，仅缺的那一个 kind 回退。
            meta = json.loads((old / "rects.json").read_text(encoding="utf-8"))
            meta["frames"].pop("feed")
            (tmp / "rects.json").write_text(
                json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            shutil.copyfile(old / "ad_group.png", tmp / "ad_group.png")
            app_ui.reset_ad_group_art_cache()
            assert app_ui.ad_group_missing_art() == ["feed"]
            assert app_ui._ad_group_frame_image("server", 86) is not None
            assert app_ui._ad_group_frame_image("feed", 58) is None
            labels = draw_labels(b, [server, loader, popup])
            assert "LOAD" in labels  # 缺帧的加载器回退旧占位
            assert "AD" not in labels and "POP" not in labels
        finally:
            _restore_art_dir(old)
    assert app_ui.ad_group_missing_art() == []


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_six_frames_and_draw_replacement()
    test_server_exposed_and_loader_feed_frames()
    test_popup_close_frame_honors_cut_semantics()
    test_missing_atlas_and_single_frame_fallbacks()
    print("AD GROUP ART OK")


if __name__ == "__main__":
    main()
    pygame.quit()

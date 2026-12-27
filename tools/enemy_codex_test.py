# -*- coding: utf-8 -*-
"""敌人图鉴（#292）：目录契约、持久化、首次遭遇、只读查看与缺失状态。"""
import os
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from memory_run.core.model import Node  # noqa: E402
from memory_run.content.enemy_codex import (  # noqa: E402
    CODEX_ENTRIES, CODEX_VERSION, ENTRY_BY_KIND, canonical_kind, entry_for_kind,
)
from memory_run.content.level_schema import (  # noqa: E402
    ENEMY_GROUPS, ENEMY_NAMES, KEEP_ENEMIES, load_levels, new_level,
    normalize_level,
)
from memory_run.run.codex import CodexError, CodexStore  # noqa: E402
from memory_run.ui import codex_ui  # noqa: E402
from memory_run.ui.app import App  # noqa: E402


def click(app, pos, button=1):
    app.handle_event(pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"pos": pos, "button": button}))


def key(app, code):
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": code}))


def flat(s):
    """去掉换行/空格后比较，长文案会被查看页按像素宽度折行。"""
    return "".join(str(s).split())


@contextmanager
def capture_labels():
    seen = []
    original = codex_ui.blit_text

    def spy(dst, s, *args, **kwargs):
        seen.append(str(s))
        return original(dst, s, *args, **kwargs)

    codex_ui.blit_text = spy
    try:
        yield seen
    finally:
        codex_ui.blit_text = original


def battle_level():
    lv = new_level("codex_test", "CODEX TEST", "图鉴测试")
    lv["nodes"].extend([
        {"id": "runner", "kind": "RUNNER", "p": [0.30, 0.40]},
        {"id": "gate", "kind": "GATE", "p": [0.70, 0.40]},
        {"id": "brute", "kind": "BRUTE", "p": [0.50, 0.30]},
    ])
    lv["edges"].extend([
        ["scope", "runner", "STRONG"], ["scope", "gate", "STRONG"],
        ["scope", "brute", "STRONG"],
    ])
    return normalize_level(lv)


def test_catalog():
    assert len(CODEX_ENTRIES) == 26
    expected = tuple(KEEP_ENEMIES) + ("REFSTORM", "TWIN_CAT", "RUNTIME_FINAL")
    assert tuple(e.kind for e in CODEX_ENTRIES) == expected
    for entry in CODEX_ENTRIES[:len(KEEP_ENEMIES)]:
        assert entry.name == ENEMY_NAMES[entry.kind]
        assert entry.rank == ENEMY_GROUPS[entry.kind]
    assert entry_for_kind("TWIN_A") is entry_for_kind("TWIN_B")
    assert entry_for_kind("TWIN_A").kind == "TWIN_CAT"
    assert entry_for_kind("TWIN_A").name == "！？极其猫？！"
    assert entry_for_kind("ROOT") is None and entry_for_kind("FINAL_MARK") is None
    assert canonical_kind("twins_cat") is None
    for entry in CODEX_ENTRIES:
        assert entry.intro and entry.response and entry.atlas_key
        assert entry.rank in ("normal", "elite", "boss")
        for alias in entry.aliases:
            assert ENTRY_BY_KIND[alias] is entry
    print("[ok] 目录 26 条：23 个可编辑 kind + 引用风暴 + 双子守卫 + 梁文峰")


# #348：广告组三条定稿，对齐 #337 之后的供能 / 弹窗 / 破盾易伤循环。
AD_GROUP_COPY = {
    "AD_SERVER": (
        "广告源自己从不开火。它给加载器供能，每开一个弹窗，就给自己添 15 点护盾。",
        "剪金线停掉对应加载器。关掉一个弹窗，广告源会失去 15 点护盾，接下来 3.5 秒受到的伤害提高 25%。",
    ),
    "AD_LOADER": (
        "连着金色供能线时，每 4 秒尝试刷出一个弹窗。场上最多同时存在两个。",
        "剪断金线或击破加载器可以停刷。已经出现的弹窗还得单独关闭。",
    ),
    "POPUP": (
        "它占住手牌槽，还把护盾送给广告源。",
        "剪断青色关闭线或直接击破弹窗，就能取回被挡住的手牌。若屏障吸收了这次剪断，再剪一次。",
    ),
}
AD_GROUP_NAMES = {
    "AD_SERVER": "广告服务", "AD_LOADER": "广告加载器", "POPUP": "弹窗",
}
AD_GROUP_RANKS = {
    "AD_SERVER": "elite", "AD_LOADER": "normal", "POPUP": "normal",
}
AD_GROUP_REMOVED_HINTS = ("六秒", "履约", "条款", "锚点")


def test_ad_group_copy_matches_current_mechanics():
    """#348：三条介绍与对策采用定稿，键 / 名称 / 等级 / 图集键 / 别名保持不变。"""
    for kind, (intro, response) in AD_GROUP_COPY.items():
        entry = entry_for_kind(kind)
        assert entry is not None and entry.kind == kind
        assert entry.name == AD_GROUP_NAMES[kind]
        assert entry.rank == AD_GROUP_RANKS[kind]
        assert entry.atlas_key == kind and entry.aliases == ()
        assert (entry.intro, entry.response) == (intro, response), kind
        for removed in AD_GROUP_REMOVED_HINTS:
            assert removed not in entry.intro, (kind, removed)
            assert removed not in entry.response, (kind, removed)
    print("[ok] 广告组三条图鉴与现行供能/弹窗/破盾易伤说明一致，无已删除条款提示")


def open_codex_detail(app, index):
    """选中目录下标并绘制一次，返回详情页全部绘制文本（去空白）。"""
    app.codex_sel = index
    app._codex_scroll_to_selected()
    app.draw()
    with capture_labels() as seen:
        app.draw()
    return flat("\n".join(seen))


def test_l2_4_ad_group_intro_and_viewers_use_new_copy():
    """#348：正式 L2-4 的首次遭遇与标题 / 暂停两处查阅共用同一份新文案。"""
    levels = {lv["code"]: lv for lv in load_levels()}
    level = levels["l2_04_c8u"]
    ad_kinds = tuple(AD_GROUP_COPY)
    store = CodexStore(None)
    app = App(headless=True, codex_store=store)
    app.new_run(level, ["CUT", "SWEEP", "ECC"])
    assert app.state == "battle" and app.battle is not None
    queue = ([app.codex_intro] if app.codex_intro is not None else []) \
        + list(app.codex_intro_queue)
    assert set(ad_kinds) <= {e.kind for e in queue}, "L2-4 开场应介绍广告组三条"

    # 首次遭遇：逐条确认，弹窗绘制必须包含新介绍与新对策，且不出现旧条款字样。
    seen_ad = []
    for _ in range(12):
        if app.codex_intro is None or len(seen_ad) == len(ad_kinds):
            break
        entry = app.codex_intro
        if entry.kind in ad_kinds:
            with capture_labels() as seen:
                app.draw()
            text = flat("\n".join(seen))
            intro, response = AD_GROUP_COPY[entry.kind]
            assert flat(intro) in text, entry.kind
            assert flat(response) in text, entry.kind
            for removed in AD_GROUP_REMOVED_HINTS:
                assert removed not in text, (entry.kind, removed)
            seen_ad.append(entry.kind)
        assert entry.kind not in store.collected, "确认前不得收录"
        key(app, pygame.K_RETURN)
    assert seen_ad == list(ad_kinds), seen_ad
    assert all(store.contains(kind) for kind in ad_kinds)

    # 标题图鉴：从标题入口打开已收录详情。
    app.end_run(True)
    app.state = "title"
    app.draw()
    click(app, app.ui["codex"].center)
    assert app.state == "codex" and app.codex_from == "title"
    for index, kind in zip((14, 15, 16), ad_kinds):
        assert entry_for_kind(kind).kind == CODEX_ENTRIES[index].kind
        detail = open_codex_detail(app, index)
        intro, response = AD_GROUP_COPY[kind]
        assert flat(intro) in detail and flat(response) in detail, kind
        for removed in AD_GROUP_REMOVED_HINTS:
            assert removed not in detail, (kind, removed)
    key(app, pygame.K_ESCAPE)
    assert app.state == "title"

    # 暂停第三行查阅：全目录已收录、无首次弹窗，文案仍与首次遭遇一致。
    store_all = CodexStore(None)
    for entry in CODEX_ENTRIES:
        store_all.record(entry.kind)
    paused = App(headless=True, codex_store=store_all)
    paused.new_run(level, ["CUT", "SWEEP", "ECC"])
    assert paused.codex_intro is None
    key(paused, pygame.K_ESCAPE)
    assert paused.state == "pause"
    paused.draw()
    click(paused, paused.ui["codex"].center)
    assert paused.state == "codex" and paused.codex_from == "pause"
    for index, kind in zip((14, 15, 16), ad_kinds):
        detail = open_codex_detail(paused, index)
        intro, response = AD_GROUP_COPY[kind]
        assert flat(intro) in detail and flat(response) in detail, kind
        for removed in AD_GROUP_REMOVED_HINTS:
            assert removed not in detail, (kind, removed)
    print("[ok] L2-4 首次遭遇、标题图鉴与暂停查阅三条广告组文案一致且无旧条款提示")


def test_store_roundtrip():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "nested" / "codex.json"
        store = CodexStore(path)
        assert store.available and store.status == "empty" and len(store) == 0
        assert not path.exists(), "空记录不应提前创建文件"
        assert not store.contains("RUNNER")
        try:
            store.record("ROOT")
            raise AssertionError("ROOT 不应能收录")
        except CodexError:
            pass
        assert store.record("runner") is True
        assert store.record("RUNNER") is False
        assert store.record("TWIN_A") is True
        assert store.contains("TWIN_B") and store.contains("TWIN_CAT")
        assert store.record("TWIN_B") is False
        assert store.collected == ("RUNNER", "TWIN_CAT")
        assert store.record("GATE") is True
        assert path.exists()
        import json
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data == {"version": CODEX_VERSION,
                        "collected": ["RUNNER", "TWIN_CAT", "GATE"]}
        reloaded = CodexStore(path)
        assert reloaded.available and reloaded.status == "ready"
        assert reloaded.collected == store.collected
        rows = reloaded.catalog_rows()
        # 展示顺序按目录稳定排序，不受解锁先后影响。
        assert [e.kind for e, got in rows if got] == [
            "RUNNER", "GATE", "TWIN_CAT"]
        assert [e.kind for e, _got in rows] == [e.kind for e in CODEX_ENTRIES]
        memory = CodexStore(None)
        assert memory.path is None and memory.record("RUNNER") is True
        assert memory.collected == ("RUNNER",)
    print("[ok] 独立记录文件、重复收录、别名、稳定展示顺序与重载")


def test_store_failures_are_explicit_and_rollback():
    with tempfile.TemporaryDirectory() as folder:
        bad = Path(folder) / "codex.json"
        for text in ("{bad", "[]", '{"version": 99, "collected": []}',
                     '{"version": true, "collected": []}',
                     '{"version": 1, "collected": "RUNNER"}',
                     '{"version": 1, "collected": ["NOT_A_KIND"]}',
                     '{"version": 1, "collected": [123]}'):
            bad.write_text(text, encoding="utf-8")
            store = CodexStore(bad)
            assert store.status == "unavailable" and not store.available, text
            assert store.load_error and len(store) == 0
            try:
                store.record("RUNNER")
                raise AssertionError("不可用记录不应写入")
            except CodexError:
                pass
            assert bad.read_text(encoding="utf-8") == text, "损坏文件不应被覆盖"

        path = Path(folder) / "ok.json"
        store = CodexStore(path)
        original_save = store._save

        def broken_save():
            store.write_error = "模拟写盘失败"
            raise CodexError(store.write_error)

        store._save = broken_save
        try:
            store.record("BRUTE")
            raise AssertionError("写盘失败应抛出")
        except CodexError:
            pass
        assert store.collected == () and not store.contains("BRUTE")
        assert store.status == "empty", "半成功不能留在内存记录里"
        assert store.write_error == "模拟写盘失败"
        store._save = original_save
        assert store.record("BRUTE") is True
        assert CodexStore(path).collected == ("BRUTE",)
    print("[ok] 损坏/版本不符/未知项进入不可用；写入失败回滚且不覆盖原件")


def test_title_entry_and_empty_viewer():
    store = CodexStore(None)
    app = App(headless=True, codex_store=store)
    app.t = 0.5
    app.draw()
    assert app.state == "title" and "codex" in app.ui
    assert app.ui["codex"] == codex_ui.title_entry_rect()
    assert "formal" in app.ui and "custom" in app.ui, "原有标题入口应保留"
    click(app, app.ui["codex"].center)
    assert app.state == "codex" and app.codex_from == "title"
    assert store.status == "empty" and store.collected == ()
    with capture_labels() as seen:
        app.draw()
    text = "\n".join(seen)
    assert "敌人图鉴" in text and "尚未收录任何敌人" in text
    assert "只读 · 查看不会解锁图鉴" in text
    assert "已收录  0 / 26" in text
    assert set(app.ui) >= {"back", "rows", "list"}
    assert list(app.ui["rows"]) == list(range(10)), "首屏应显示目录前 10 条"
    # 点未收录条目、翻到末尾、按 HOME/END 都只改选中的只读行。
    click(app, app.ui["rows"][3].center)
    assert app.codex_sel == 3 and store.collected == ()
    key(app, pygame.K_END)
    assert app.codex_sel == 25 and app.codex_scroll > 0
    app.draw()
    assert 25 in app.ui["rows"] and 0 not in app.ui["rows"]
    key(app, pygame.K_HOME)
    assert app.codex_sel == 0 and app.codex_scroll == 0
    key(app, pygame.K_PAGEDOWN)
    assert app.codex_scroll > 0
    key(app, pygame.K_PAGEUP)
    assert app.codex_scroll == 0
    app.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, {"y": -1}))
    assert app.codex_scroll > 0
    store_before = store.collected
    key(app, pygame.K_ESCAPE)
    assert app.state == "title" and store.collected == store_before == ()
    print("[ok] 标题入口、空记录查看、只读不影响记录、长列表滚动与返回")


def test_first_encounter_flow_and_persistence():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "codex.json"
        store = CodexStore(path)
        app = App(headless=True, codex_store=store)
        app.new_run(battle_level(), ["CUT", "SWEEP", "ECC"])
        assert app.state == "battle" and app.battle is not None
        assert app.codex_intro is not None
        assert app.codex_intro.kind == "RUNNER"
        assert [e.kind for e in app.codex_intro_queue] == ["GATE", "BRUTE"]
        assert (app.codex_intro_pos, app.codex_intro_total) == (1, 3)
        assert not path.exists(), "尚未确认的弹窗不能提前落盘"
        assert store.collected == ()

        app.draw()
        assert set(app.ui) == {"confirm"}
        with capture_labels() as seen:
            app.draw()
        text = "\n".join(seen)
        assert "疾行体" in text and "首次遭遇" in text
        assert "它冲过去那一下，我连名字都没看清。" in text
        assert "高速追击后接突进撞击" in text
        assert "收录并继续  ENTER" in text

        # 弹窗期间战斗冻结，任何 update 都不会偷跑或自动确认。
        b = app.battle
        before = (b.time, b.intro_t, b.hp)
        app.update(1.0)
        assert (b.time, b.intro_t, b.hp) == before
        assert app.codex_intro.kind == "RUNNER" and store.collected == ()

        # 点弹窗外不确认；确认后才收录，并依次展示下一条。
        click(app, (8, 8))
        assert app.codex_intro.kind == "RUNNER" and store.collected == ()
        key(app, pygame.K_RETURN)
        assert store.collected == ("RUNNER",)
        assert app.codex_intro.kind == "GATE"
        assert (app.codex_intro_pos, app.codex_intro_total) == (2, 3)
        assert path.exists(), "确认后应立即原子落盘"
        app.draw()
        click(app, app.ui["confirm"].center)
        assert store.collected == ("RUNNER", "GATE")
        assert app.codex_intro.kind == "BRUTE"
        key(app, pygame.K_SPACE)
        assert store.collected == ("RUNNER", "GATE", "BRUTE")
        assert app.codex_intro is None and app.codex_intro_queue == []
        assert (app.codex_intro_pos, app.codex_intro_total) == (0, 0)

        # 全部确认后战斗恢复推进。
        intro_t = app.battle.intro_t
        app.update(0.1)
        assert app.battle.intro_t < intro_t

        # 读档/换一个 App：已收录不再弹；空记录的新账号仍会引导。
        again = App(headless=True, codex_store=CodexStore(path))
        again.new_run(battle_level(), ["CUT", "SWEEP", "ECC"])
        assert again.codex_intro is None and again.codex_intro_queue == []
        fresh = App(headless=True, codex_store=CodexStore(None))
        fresh.new_run(battle_level(), ["CUT", "SWEEP", "ECC"])
        assert fresh.codex_intro is not None and fresh.codex_intro.kind == "RUNNER"
    print("[ok] 首次遭遇逐条介绍、确认后收录、冻结、落盘、重开不重复")


def test_dynamic_spawn_aliases_and_readonly_viewer():
    store = CodexStore(None)
    lv = new_level("codex_dynamic", "CODEX DYNAMIC", "图鉴动态遭遇")
    lv["nodes"].append({"id": "runner", "kind": "RUNNER",
                        "p": [0.35, 0.45]})
    lv["edges"].append(["scope", "runner", "STRONG"])
    app = App(headless=True, codex_store=store)
    app.new_run(normalize_level(lv), ["CUT", "SWEEP", "ECC"])
    assert app.codex_intro.kind == "RUNNER"
    key(app, pygame.K_RETURN)
    assert app.codex_intro is None and store.collected == ("RUNNER",)

    # 运行中刷出的 POPUP，下一帧观察即入队；内部节点不会入队。
    b = app.battle
    b.graph.add_node(Node("POPUP", 500, 500, "TEST.POPUP"))
    b.graph.add_node(Node("FINAL_MARK", 520, 520, "TEST.MARK"))
    app._codex_observe_battle()
    assert app.codex_intro is not None and app.codex_intro.kind == "POPUP"
    key(app, pygame.K_RETURN)
    assert store.collected == ("RUNNER", "POPUP")

    # 双子两个实际 kind 归成同一条，只弹一次、只记一次。
    b.graph.add_node(Node("TWIN_A", 300, 300, "TEST.FLASH"))
    b.graph.add_node(Node("TWIN_B", 700, 300, "TEST.PRO"))
    app._codex_observe_battle()
    assert app.codex_intro is not None and app.codex_intro.kind == "TWIN_CAT"
    assert app.codex_intro_queue == []
    key(app, pygame.K_RETURN)
    assert store.collected == ("RUNNER", "POPUP", "TWIN_CAT")
    assert store.contains("TWIN_A") and store.contains("TWIN_B")

    # 从标题打开：第一条已收录高亮，点未收录条目不泄露文案也不解锁。
    app.end_run(True)
    app.state = "title"
    app.draw()
    click(app, app.ui["codex"].center)
    assert app.state == "codex"
    app.draw()
    assert app.codex_sel == 7, "应默认定位到目录中第一条已收录条目"
    with capture_labels() as seen:
        app.draw()
    text = "\n".join(seen)
    assert "疾行体" in text and "已收录  3 / 26" in text
    assert flat(entry_for_kind("RUNNER").intro) in flat(text)
    assert flat(entry_for_kind("RUNNER").response) in flat(text)
    locked_idx = next(idx for idx, rect in app.ui["rows"].items()
                      if idx not in (7, 16, 24))
    click(app, app.ui["rows"][locked_idx].center)
    assert app.codex_sel == locked_idx
    app.draw()
    with capture_labels() as seen:
        app.draw()
    text = "\n".join(seen)
    assert "这个敌人尚未收录" in text
    locked_entry = CODEX_ENTRIES[locked_idx]
    assert flat(locked_entry.intro) not in flat(text)
    assert flat(locked_entry.response) not in flat(text)
    assert store.collected == ("RUNNER", "POPUP", "TWIN_CAT")
    print("[ok] 动态刷怪、双子别名、已收录详情与未收录不泄露/不解锁")


def test_pause_entry_keeps_battle_frozen_and_returns_to_pause():
    store = CodexStore(None)
    store.record("RUNNER")
    lv = new_level("codex_pause", "CODEX PAUSE", "图鉴暂停")
    lv["nodes"].append({"id": "runner", "kind": "RUNNER",
                        "p": [0.35, 0.45]})
    lv["edges"].append(["scope", "runner", "STRONG"])
    app = App(headless=True, codex_store=store)
    app.new_run(normalize_level(lv), ["CUT", "SWEEP", "ECC"])
    assert app.codex_intro is None
    key(app, pygame.K_ESCAPE)
    assert app.state == "pause"
    app.draw()
    keys = list(app.ui)
    assert keys == ["resume", "help", "codex", "abandon"], keys
    click(app, app.ui["codex"].center)
    assert app.state == "codex" and app.codex_from == "pause"
    b = app.battle
    before = (b.time, b.intro_t, b.hp, app.run.hp)
    app.draw()
    click(app, app.ui["rows"][0].center)
    app.update(0.5)
    assert (b.time, b.intro_t, b.hp, app.run.hp) == before
    assert store.collected == ("RUNNER",), "暂停中查阅不得收录未解锁条目"
    key(app, pygame.K_ESCAPE)
    assert app.state == "pause" and app.battle is b
    app.update(0.5)
    assert (b.time, b.intro_t, b.hp) == before[:3]
    app.draw()
    assert "resume" in app.ui and "codex" in app.ui
    key(app, pygame.K_ESCAPE)
    assert app.state == "battle" and app.battle is b
    print("[ok] 暂停第三行入口、查阅冻结战斗、Esc 返回暂停且不恢复战斗")


def test_unavailable_viewer_and_missing_art():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "codex.json"
        path.write_text("{broken", encoding="utf-8")
        store = CodexStore(path)
        app = App(headless=True, codex_store=store)
        assert store.status == "unavailable"
        app.open_codex("title")
        with capture_labels() as seen:
            app.draw()
        text = "\n".join(seen)
        assert "图鉴记录暂不可用" in text and "记录不可用" in text
        assert "back" in app.ui and "rows" not in app.ui
        key(app, pygame.K_ESCAPE)
        assert app.state == "title"
        # 记录不可用时遭遇照常进入战斗，但不会假装解锁或覆盖坏文件。
        app.new_run(battle_level(), ["CUT", "SWEEP", "ECC"])
        assert app.state == "battle" and app.battle is not None
        assert app.codex_intro is None and store.collected == ()
        assert path.read_text(encoding="utf-8") == "{broken"

    entry = replace(entry_for_kind("RUNNER"), atlas_key="__MISSING_ART__")
    surf = pygame.Surface((486, 456), pygame.SRCALPHA)
    with capture_labels() as seen:
        ok = codex_ui.draw_entry_preview(surf, entry, surf.get_rect(), 1.0)
    assert ok is False and "图像资料暂缺" in seen
    # 当前目录所有条目的正式素材都能取到。
    for each in CODEX_ENTRIES:
        assert codex_ui.draw_entry_preview(surf, each, surf.get_rect(), 1.0), each.kind
    print("[ok] 记录不可用状态不崩溃、不覆盖；缺图有明确占位且 26 条预览可绘制")


def main():
    test_catalog()
    test_ad_group_copy_matches_current_mechanics()
    test_store_roundtrip()
    test_store_failures_are_explicit_and_rollback()
    test_title_entry_and_empty_viewer()
    test_first_encounter_flow_and_persistence()
    test_dynamic_spawn_aliases_and_readonly_viewer()
    test_pause_entry_keeps_battle_frozen_and_returns_to_pause()
    test_unavailable_viewer_and_missing_art()
    test_l2_4_ad_group_intro_and_viewers_use_new_copy()
    print("ENEMY CODEX OK")


if __name__ == "__main__":
    main()

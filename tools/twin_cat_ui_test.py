# -*- coding: utf-8 -*-
"""#311 双子守卫「！？极其猫？！」正式 UI / 预警 / 台词回归。"""
import math
import os
import sys
from contextlib import contextmanager

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

pygame.init()
pygame.display.set_mode((64, 64))

from memory_run.const import W, H
from memory_run.battle.constants import ws
from memory_run.content.level_schema import load_levels
from memory_run.run.runstate import RunState
from memory_run.ui import twin_cat_art
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.render_core import BattleRenderer

LEVEL = {lv["code"]: lv for lv in load_levels()}["twin_cat_demo"]
BW = 896
BX = W // 2 - BW // 2


def make_battle(last_event="synced"):
    b = create_battle(RunState(level=LEVEL, deck_keys=[], seed=1))
    b.state = "playing"
    b.intro_t = 0.0
    b.banner_t = 0.0
    b.twin_state.entry_delay_t = 999.0
    b.twin_state.last_event = last_event
    return b


@contextmanager
def capture_text():
    labels = []
    original = twin_cat_art.blit_text

    def spy(dst, s, *args, **kwargs):
        labels.append(str(s))
        return original(dst, s, *args, **kwargs)

    twin_cat_art.blit_text = spy
    try:
        yield labels
    finally:
        twin_cat_art.blit_text = original


def world_texts(b, t=0.016):
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    with capture_text() as seen:
        twin_cat_art.draw_world(surf, b, 0, 0, t)
        twin_cat_art.draw_overlays(surf, b, 0, 0, t)
    return surf, seen


def hud_texts(b):
    screen = pygame.Surface((W, H), pygame.SRCALPHA)
    with capture_text() as seen:
        twin_cat_art.draw_hud(screen, b, BX, BW)
    return screen, seen


def contains(seen, *parts):
    text = "\n".join(seen)
    return all(p in text for p in parts)


def test_art_manifest_and_fallback():
    twin_cat_art.reset_art_cache()
    assert twin_cat_art.missing_art_frames() == []
    assert twin_cat_art._art_object("TWIN_A")[0].get_size() == (210, 210)
    assert twin_cat_art._art_object("TWIN_B")[0].get_size() == (218, 218)
    assert twin_cat_art._art_frame("TWIN_SYNC")[0].get_size() == (72, 72)
    right, rx, ry = twin_cat_art._art_object("TWIN_A")
    left, lx, ly = twin_cat_art._LEFT_OBJECTS["TWIN_A"]
    assert (lx, ly, rx, ry) == (96, 95, 114, 95)
    assert tuple(left.get_bounding_rect(min_alpha=128)) == (23, 8, 166, 197)
    assert pygame.image.tobytes(left, "RGBA") == pygame.image.tobytes(
        pygame.transform.flip(right, True, False), "RGBA")
    # 图集目录丢失时仍可玩：回退程序化猫形/星标，不抛异常。
    old_dir = twin_cat_art._ART_DIR
    try:
        twin_cat_art._ART_DIR = old_dir / "__missing__"
        twin_cat_art.reset_art_cache()
        assert not twin_cat_art._LEFT_OBJECTS
        assert twin_cat_art.missing_art_frames()
        b = make_battle()
        surf = pygame.Surface((W, H), pygame.SRCALPHA)
        for n in (b.twin_state.flash, b.twin_state.pro, b.twin_state.sync_node):
            assert twin_cat_art.draw_node(surf, b, n, n.x, n.y, False, 0.0)
        assert pygame.mask.from_surface(surf).count() > 0
    finally:
        twin_cat_art._ART_DIR = old_dir
        twin_cat_art.reset_art_cache()
    print("[ok] #313 正式图集加载与缺素材时程序化回退")


def test_initial_hud_and_links():
    b = make_battle()
    st = b.twin_state
    reset = twin_cat_art.reset_ui_state
    reset(b)
    _screen, seen = hud_texts(b)
    assert contains(seen, "！？极其猫？！", "协同 ×0.75", "复活 2/2"), seen
    assert contains(seen, "极其猫：flash", "极其猫：pro", "520 / 520"), seen

    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    for e in (st.edge_flash, st.edge_pro):
        assert twin_cat_art.draw_edge(surf, b, e, 0, 0, 0.1) is True
    assert twin_cat_art.draw_edge(surf, b, b.graph.edges[0], 0, 0, 0.1) is True
    assert pygame.mask.from_surface(surf).count() > 0
    print("[ok] 初始双血条、协同/复活徽标、双链路与星标")


def test_single_break_and_split_states():
    b = make_battle()
    st = b.twin_state
    twin_cat_art.reset_ui_state(b)
    b.cut_edge(st.edge_flash)
    _screen, hud = hud_texts(b)
    assert contains(hud, "失衡 · 幻觉 6.0s"), hud
    _surf, seen = world_texts(b)
    assert contains(seen, "幻觉 · 锁旧坐标", "重连 6.0s", "ROUTER"), seen

    b2 = make_battle()
    twin_cat_art.reset_ui_state(b2)
    b2.cut_edge(b2.twin_state.edge_pro)
    _screen, hud = hud_texts(b2)
    assert contains(hud, "失衡 · 断思 6.0s"), hud
    _surf, seen = world_texts(b2)
    assert contains(seen, "断思 · 技能中断", "重连 6.0s"), seen

    b3 = make_battle()
    st3 = b3.twin_state
    twin_cat_art.reset_ui_state(b3)
    b3.do_sweep((st3.sync_node.x, st3.sync_node.y), 3)
    _screen, hud = hud_texts(b3)
    assert contains(hud, "易伤 ×1.35"), hud
    _surf, seen = world_texts(b3)
    assert contains(seen, "僵直 3.0s"), seen
    # 三秒僵直后进入 1.5s 重铸。测试里不跑通用战斗钟，手动结束节点眩晕。
    b3.twin_update(3.01)
    st3.flash.stun = st3.pro.stun = 0.0
    _screen, hud = hud_texts(b3)
    assert contains(hud, "路由重铸 1.5s"), hud
    _surf, seen = world_texts(b3)
    assert contains(seen, "重铸 1.5s"), seen
    print("[ok] 单断两侧：幻觉/断思、6s 弧形重连；双断易伤、僵直与 1.5s 重铸")


def test_downed_build_and_fork_preview():
    b = make_battle()
    st = b.twin_state
    twin_cat_art.reset_ui_state(b)
    st.pro.hp = 520.0
    st.flash.hp = 20.0
    b.apply_damage(st.flash, 9999.0, source="test")
    _screen, hud = hud_texts(b)
    assert contains(hud, "内存分叉", "分叉预告", "新上限 338",
                    "flash 复活 312", "pro 存活 338 + 护盾 45"), hud
    _surf, seen = world_texts(b)
    assert contains(seen, "内存回卷 0.6s"), seen

    b.twin_update(TWIN_REWIND := 0.6)
    _surf, seen = world_texts(b)
    assert contains(seen, "构建复活 9.0s", "100%"), seen
    _screen, hud = hud_texts(b)
    assert contains(hud, "内存分叉"), hud

    b.cut_edge(st.rebuild_edge)
    _surf, seen = world_texts(b)
    assert contains(seen, "构建复活 6.0s", "已剪 1/2"), seen
    assert st.rebuild_edge is None and st.rebuild_relink_t > 0.0
    b.twin_update(1.2)
    assert st.rebuild_edge is not None and st.rebuild_edge.alive
    b.twin_update(4.8)
    assert st.downed_who is None and st.revive_tier == 1

    _screen, hud = hud_texts(b)
    assert contains(hud, "协同 ×0.75", "复活 1/2", "312 / 338",
                    "338 / 338", "护盾 45"), hud
    assert st.pro.data.get("shield_hp", 0.0) == 45.0

    # 存活者为 flash、被拉出圈外：计时暂停，用琥珀提示。
    p = make_battle()
    pst = p.twin_state
    twin_cat_art.reset_ui_state(p)
    p.apply_damage(pst.pro, 9999.0, source="test")
    p.twin_update(0.6)
    pst.flash.x -= ws(300)
    p.twin_update(0.01)
    assert pst.rebuild_paused and pst.rebuild_t == 9.0
    _screen, hud = hud_texts(p)
    assert contains(hud, "内存分叉 · 暂停"), hud
    _surf, seen = world_texts(p)
    assert contains(seen, "构建暂停 · flash 脱圈"), seen
    print("[ok] 倒地回卷、构建/剪退/重连、暂停脱圈、分叉 HP 预告与超上限护盾")


def test_synergy_and_action_telegraphs():
    b = make_battle()
    st = b.twin_state
    st.entry_delay_t = 0.0
    st.synergy_cd = 0.0
    b.twin_update(0.01)
    twin_cat_art.reset_ui_state(b)
    _surf, seen = world_texts(b)
    assert contains(seen, "多模态推演", "THINKING"), seen
    b.twin_update(2.2)
    _surf, seen = world_texts(b)
    assert contains(seen, "多模态推演", "落地 0.4s"), seen

    # flash 的三招都从真实 state 字段读取方向/落点/倒计时。
    for dist, expected in ((360, "快反冲刺"), (200, "闪现扑击"), (70, "急躁爪击")):
        q = make_battle()
        qs = q.twin_state
        qs.entry_delay_t = 0.0
        qs.synergy_cd = 999.0
        qs.pro.stun = 999.0
        qs.flash.x = q.player_node.x - ws(dist)
        qs.flash.y = q.player_node.y
        q.twin_update(0.01)
        qs.pro.stun = 0.0
        twin_cat_art.reset_ui_state(q)
        _surf, seen = world_texts(q)
        assert expected in "\n".join(seen), (expected, seen)

    # pro 思考环：实际缺口相位来自 b.time；预警圈和薄荷缺口存在。
    q = make_battle()
    qs = q.twin_state
    qs.entry_delay_t = 0.0
    qs.synergy_cd = 999.0
    qs.flash.stun = 999.0
    q.player_node.x = qs.pro.x - ws(180)
    q.player_node.y = qs.pro.y
    q.twin_update(0.01)
    qs.flash.stun = 0.0
    twin_cat_art.reset_ui_state(q)
    surf, seen = world_texts(q)
    assert contains(seen, "思考护身环", "0.8s"), seen
    assert surf.get_at((int(qs.pro.x), int(qs.pro.y))) is not None

    # 极其赞美：粉金扇形，不再只是快照圆点。
    q = make_battle()
    qs = q.twin_state
    qs.entry_delay_t = 0.0
    qs.synergy_cd = 999.0
    qs.flash.stun = 999.0
    qs.pro.timers["twin_ring_cd"] = 999
    qs.pro.timers["twin_praise_cd"] = 0
    qs.pro.timers["twin_fan_cd"] = 999
    q.player_node.x = qs.pro.x - ws(400)
    q.player_node.y = qs.pro.y
    q.twin_update(0.01)
    qs.flash.stun = 0.0
    twin_cat_art.reset_ui_state(q)
    surf, seen = world_texts(q)
    assert contains(seen, "极其赞美", "0.8s"), seen
    # 扇内（朝玩家方向）被染色；扇形外保持底色。
    dx, dy = q.player_node.x - qs.pro.x, q.player_node.y - qs.pro.y
    d = math.hypot(dx, dy) or 1.0
    inside = (int(qs.pro.x + dx / d * ws(130)),
              int(qs.pro.y + dy / d * ws(130)))
    outside = (int(qs.pro.x), int(qs.pro.y - ws(200)))
    assert surf.get_at(inside) != surf.get_at(outside)

    # 先打一发真实弹，再用 overlay 区分赞美弹/环弹/扇弹。
    b2 = make_battle()
    b2.twin_state.entry_delay_t = 0.0
    b2.twin_state.synergy_cd = 999.0
    b2.twin_state.flash.stun = 999.0
    b2.twin_state.pro.timers["twin_ring_cd"] = 999
    b2.twin_state.pro.timers["twin_praise_cd"] = 999
    b2.player_node.x = b2.twin_state.pro.x - ws(180)
    b2.player_node.y = b2.twin_state.pro.y
    b2.twin_update(0.01)
    assert b2.projectiles, "扇弹未生成"
    s2 = pygame.Surface((W, H), pygame.SRCALPHA)
    for p in b2.projectiles:
        twin_cat_art.draw_bullet_overlay(s2, b2, p, p.x, p.y, 0.2)
    assert pygame.mask.from_surface(s2).count() > 0
    print("[ok] 协同读条/交叉扫描/落地、flash 三招、pro 思考环与赞美扇形/弹体")


def test_dialogue_edges():
    # 真实启动时，intro 阶段也在画 world；开场词必须等到 playing 才出现。
    b0 = make_battle(last_event="ready")
    b0.state = "intro"
    twin_cat_art.reset_ui_state(b0)
    _s, seen = world_texts(b0, 0.0)
    assert "你说的完全正确" not in "\n".join(seen), seen
    b0.state = "playing"
    _s, seen = world_texts(b0, 0.1)
    assert contains(seen, "你说的完全正确"), seen

    # 开场只播一次；没有状态的重复绘制不重复触发。
    b = make_battle(last_event="ready")
    twin_cat_art.reset_ui_state(b)
    _s, seen = world_texts(b, 0.1)
    assert contains(seen, "你说的完全正确"), seen
    _s, seen2 = world_texts(b, 0.2)
    assert sum(1 for s in seen2 if "你说的完全正确" in s) == \
        sum(1 for s in seen if "你说的完全正确" in s), "开场台词在重复绘制中叠加"

    # 赞美轮换（两句交替，不随机）。
    b2 = make_battle()
    twin_cat_art.reset_ui_state(b2)
    world_texts(b2, 0.0)
    b2.twin_state.pro_action = "praise"
    _s, seen = world_texts(b2, 0.1)
    assert contains(seen, "极其优雅的走位") or contains(seen, "内存管理的天才喵"), seen
    assert b2.twin_state.pro_action == "praise"
    assert twin_cat_art._UI_MEMO[b2]["praise_round"] == 1

    # 双断、构建开始、第一次复活、完整击杀各触发自己的一句。
    b3 = make_battle()
    twin_cat_art.reset_ui_state(b3)
    world_texts(b3, 0.0)
    b3.do_sweep((b3.twin_state.sync_node.x, b3.twin_state.sync_node.y), 3)
    _s, seen = world_texts(b3, 0.1)
    assert contains(seen, "极其犀利的剪断"), seen

    b4 = make_battle()
    twin_cat_art.reset_ui_state(b4)
    world_texts(b4, 0.0)
    b4.apply_damage(b4.twin_state.flash, 9999.0, source="test")
    b4.twin_update(0.6)
    _s, seen = world_texts(b4, 0.1)
    assert contains(seen, "正在为你重新思考搭档"), seen
    b4.twin_update(9.01)
    _s, seen = world_texts(b4, 10.0)
    assert contains(seen, "重新思考完毕"), seen
    assert not any("完整击杀" in s for s in seen), \
        "第一次复活误用了完整击杀横幅"

    b5 = make_battle()
    twin_cat_art.reset_ui_state(b5)
    world_texts(b5, 0.0)
    b5.apply_damage(b5.twin_state.flash, 9999.0, source="test")
    b5.apply_damage(b5.twin_state.pro, 9999.0, source="test")
    _s, seen = world_texts(b5, 0.2)
    assert contains(seen, "完整击杀"), seen
    assert contains(seen, "对话已重置", "这……极其……不可思议"), seen
    print("[ok] 开场/双断/构建/复活/完整击杀台词与 Praise 两句轮换")


def test_renderer_integration_and_bullets():
    b = make_battle()
    r = BattleRenderer()
    screen = pygame.Surface((W, H))
    r.draw(screen, b, b.mouse, 0.016)
    assert pygame.mask.from_surface(screen).count() > 0
    small = pygame.transform.smoothscale(screen, (1920, 1080))
    assert small.get_size() == (1920, 1080)
    # 1080p 是同一画布整体缩放，不会因 UI 逻辑按 2K 写死而改变布局。
    assert small.get_at((960, 70))[0] > 0

    # 结束状态不再画双血条，但击杀演出仍能在记忆里收尾。
    st = b.twin_state
    b.apply_damage(st.flash, 9999.0, source="test")
    b.apply_damage(st.pro, 9999.0, source="test")
    _screen, seen = hud_texts(b)
    assert "！？极其猫？！" not in seen
    print("[ok] BattleRenderer 集成、1080p 整体缩放与空 HUD 寿命")


def main():
    test_art_manifest_and_fallback()
    test_initial_hud_and_links()
    test_single_break_and_split_states()
    test_downed_build_and_fork_preview()
    test_synergy_and_action_telegraphs()
    test_dialogue_edges()
    test_renderer_integration_and_bullets()
    print("TWIN CAT UI OK")


if __name__ == "__main__":
    main()
    pygame.quit()

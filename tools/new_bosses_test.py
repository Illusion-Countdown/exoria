# -*- coding: utf-8 -*-
"""第二层全新双 Boss（九宫门禁·验证码主宰 & 毒舌刺头·Grok）战斗、演出与地图路由回归。"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame

from memory_run.const import W, H
from memory_run.content.level_catalog import (
    BOSS_LEVEL_CODES, CAPTCHA_BOSS_ID, CAPTCHA_BOSS_CODE,
    GROK_BOSS_ID, GROK_BOSS_CODE,
)
from memory_run.content.level_schema import load_levels, validate_level
from memory_run.content import expanded_maps as em
from memory_run.content.enemy_codex import entry_for_kind
from memory_run.core.cards import Card
from memory_run.run.runstate import RunState
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.boss_intro import BossIntroOverlay, detect_boss_id
from memory_run.ui.render_core import BattleRenderer


def _level(code):
    return next(lv for lv in load_levels() if lv.get("code") == code)


def test_levels_catalog_codex_and_layer2_maps():
    assert BOSS_LEVEL_CODES[CAPTCHA_BOSS_ID] == CAPTCHA_BOSS_CODE == "l2_boss_captcha"
    assert BOSS_LEVEL_CODES[GROK_BOSS_ID] == GROK_BOSS_CODE == "l2_boss_grok"
    for code in (CAPTCHA_BOSS_CODE, GROK_BOSS_CODE):
        lv = _level(code)
        assert not validate_level(lv), (code, validate_level(lv))
    assert entry_for_kind("CAPTCHA_BOSS") is not None
    assert entry_for_kind("GROK_BOSS") is not None
    # 第二层 5 张扩容地图均接入这两个全新区段 Boss
    for key in em.map_keys("application"):
        sk = em.load_skeleton("application", key)
        bosses = sorted([c for c in sk["commits"] if c.get("role") == "boss"],
                        key=lambda c: c["rank"])
        assert [b["boss"] for b in bosses] == [CAPTCHA_BOSS_ID, GROK_BOSS_ID], (key, bosses)
    print("[ok] 双新 Boss 关卡校验、图鉴与第二层 5 张地图路由全部通过")


def test_captcha_boss_mechanics_and_ui():
    lv = _level(CAPTCHA_BOSS_CODE)
    run = RunState(level=lv, deck_keys=["CUT", "CUT", "STRIKE"], seed=11)
    b = create_battle(run)
    b.state = "playing"
    b.intro_t = 0.0
    assert detect_boss_id(b) == "captcha_vault"
    st = b.captcha_state
    assert st.active and st.boss is not None and st.boss.hp == 620.0

    # 护盾期内减伤至 25%
    hp0 = st.boss.hp
    b.apply_damage(st.boss, 100.0, source="test")
    assert abs((hp0 - st.boss.hp) - 25.0) < 1e-4, hp0 - st.boss.hp

    # 触发挑战 → 剪断 2 条伪造链立刻破盾进入 1.65x 易伤
    b.captcha_update(2.5)
    assert st.challenge_active
    fake_edges = [e for e in list(b.graph.edges) if getattr(e, "captcha_fake", False)]
    assert len(fake_edges) == 2
    for e in fake_edges:
        assert b.cut_edge(e)
    assert not st.challenge_active and st.exposed_t >= 5.0
    hp1 = st.boss.hp
    b.apply_damage(st.boss, 100.0, source="test")
    assert abs((hp1 - st.boss.hp) - 165.0) < 1e-4, hp1 - st.boss.hp

    # 二阶段滑块校验：站入绿色校验圈签收破盾
    st.boss.hp = 200.0
    st.exposed_t = 0.0
    b.captcha_update(0.1)
    assert st.phase2 is True
    b.captcha_update(4.0)
    assert st.challenge_active
    b.player_node.x, b.player_node.y = st.zone_x, st.zone_y
    st.zone_vx = st.zone_vy = 0.0
    b.captcha_update(2.0)
    assert not st.challenge_active and st.exposed_t > 0.0

    # 渲染 + Cut-in 无报错
    surf = pygame.Surface((W, H))
    BattleRenderer().draw_world(surf, b, (0, 0), (0, 0))
    intro = BossIntroOverlay()
    assert intro.start("captcha_vault")
    intro.update(0.6)
    intro.draw(surf)
    print("[ok] 九宫门禁 · 验证码主宰（屏障/伪造链剪断/滑块绿圈签收/UI/出场演出）通过")


def test_grok_boss_mechanics_and_ui():
    lv = _level(GROK_BOSS_CODE)
    run = RunState(level=lv, deck_keys=["CUT", "CUT", "STRIKE"], seed=22)
    b = create_battle(run)
    b.state = "playing"
    b.intro_t = 0.0
    assert detect_boss_id(b) == "grok_rival"
    st = b.grok_state
    assert st.active and st.boss is not None and st.boss.hp == 740.0
    assert len(b.grok_caches()) == 2

    # 触发算力赌约，剪断 2 条浮游缓存链 → 过热宕机 + 1.6x 易伤 + 全额返 WORK + 超频 +2
    b.work_used = 5.0
    b.grok_update(4.5)
    assert st.wager_active
    cache_edges = [e for e in list(b.graph.edges) if getattr(e, "grok_cache_edge", False)]
    assert len(cache_edges) >= 2
    for e in cache_edges[:2]:
        assert b.cut_edge(e)
    assert not st.wager_active and st.overheat_t >= 4.5
    assert b.work_used == 0.0 and b.overclock_stacks >= 2
    hp0 = st.boss.hp
    b.apply_damage(st.boss, 100.0, source="test")
    assert abs((hp0 - st.boss.hp) - 160.0) < 1e-4, hp0 - st.boss.hp

    # 二阶段三卫星 + 渲染 + Cut-in
    st.boss.hp = 300.0
    st.overheat_t = 0.0
    b.grok_update(0.1)
    assert st.phase2 is True and len(b.grok_caches()) == 3
    surf = pygame.Surface((W, H))
    BattleRenderer().draw_world(surf, b, (0, 0), (0, 0))
    intro = BossIntroOverlay()
    assert intro.start("grok_rival")
    intro.update(0.6)
    intro.draw(surf)
    print("[ok] 毒舌刺头 · Grok（浮游缓存/算力赌约/过热宕机/P2 三卫星/UI/出场演出）通过")


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_levels_catalog_codex_and_layer2_maps()
    test_captcha_boss_mechanics_and_ui()
    test_grok_boss_mechanics_and_ui()
    print("NEW BOSSES OK")
    pygame.quit()


if __name__ == "__main__":
    main()

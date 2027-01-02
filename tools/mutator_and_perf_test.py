# -*- coding: utf-8 -*-
"""战场随机度、6 类普通关特殊玩法（战场异象）、特殊玩法正式关与肉鸽倍率成长回归。"""
import copy
import os
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame  # noqa: E402

pygame.init()
SCREEN = pygame.display.set_mode((2560, 1440))

from memory_run.battle.room_mutators import MUTATOR_KEYS  # noqa: E402
from memory_run.content.expanded_maps import LAYERS  # noqa: E402
from memory_run.content.level_schema import load_levels, validate_level  # noqa: E402
from memory_run.run.runstate import RunState  # noqa: E402
from memory_run.ui.battle_factory import create_battle  # noqa: E402
from memory_run.ui.render_core import BattleRenderer  # noqa: E402


LEVELS = {lv["code"]: lv for lv in load_levels()}


def _inp():
    return {"mvx": 0, "mvy": 0, "dash": False, "plan": False, "mouse": (960, 540)}


def test_randomness_across_seeds():
    # 同一个中段正式关，不同种子在阵型坐标、敌种或边数上必须产生显著差异
    lvl = LEVELS["l1_05_c7l"]
    sigs = set()
    for seed in range(1, 16):
        b = create_battle(RunState(seed=seed, level=lvl, deck_keys=["CUT", "STRIKE"]))
        sig = (
            tuple(sorted((n.kind, int(round(n.x / 20)), int(round(n.y / 20)))
                         for n in b.graph.hostiles())),
            len(b.graph.edges),
            (b.mutator_state or {}).get("kind"),
        )
        sigs.add(sig)
    assert len(sigs) >= 10, "expected high per-seed variety, got %d" % len(sigs)
    # 入门前两关不开启战场异象，且绝不刷出 unseen 高难怪
    for code in ("l1_01_c1l", "l1_02_c2l"):
        for seed in range(1, 10):
            b = create_battle(RunState(seed=seed, level=LEVELS[code], deck_keys=["CUT"]))
            assert b.mutator_state is None, (code, b.mutator_state)
            for n in b.graph.hostiles():
                assert n.kind not in ("SHORT", "MARKSMAN", "ALLOCATOR", "QUANTIZER")
    print("[ok] 战斗关跨种子高随机度 + 入门关保持纯净")


def test_all_six_mutators():
    base_lvl = copy.deepcopy(LEVELS["l1_06_c8l"])
    renderer = BattleRenderer()
    assert len(MUTATOR_KEYS) == 6 and "OVERLOAD_RIFT" in MUTATOR_KEYS
    for mkind in MUTATOR_KEYS:
        lv = copy.deepcopy(base_lvl)
        lv["mutator"] = mkind
        b = create_battle(RunState(seed=42, level=lv, deck_keys=["CUT", "SWEEP", "STRIKE"]))
        b.state = "playing"
        b.intro_t = 0.0
        st = b.mutator_state
        assert st is not None and st["kind"] == mkind
        # 推进到激活态
        for _ in range(160):
            b.update(1 / 60, _inp())
            if st["active"]:
                break
        assert st["active"], mkind

        if mkind == "VERIFY_BEACON":
            b.player_node.x, b.player_node.y = st["x"], st["y"]
            b.work_used = 4.0
            for _ in range(110):
                b.update(1 / 60, _inp())
                if st["triggers"] >= 1:
                    break
            assert st["triggers"] >= 1 and b.overclock_stacks >= 2 and b.work_used < 2.0
        elif mkind == "CACHE_RELAY":
            b.work_used = 3.0
            # 模拟划过中继金链引爆
            cx, cy = st["x"], st["y"]
            assert b.mutator_on_slash([(cx, cy - 120), (cx, cy + 120)]) is True
            assert st["triggers"] >= 1 and b.work_used <= 1.0
        elif mkind == "OVERCLOCK_PULSE":
            assert b.overclock_stacks >= 1 and st["triggers"] >= 1
        elif mkind == "QUALITY_STORM":
            # 圈外微降画质，圈内回血
            b.player_node.x, b.player_node.y = 100.0, 100.0
            for _ in range(30):
                b.update(1 / 60, _inp())
            assert b._mutator_q_pen > 0.0
            b.player_node.x, b.player_node.y = st["x"], st["y"]
            b.hp = b.run.hp = b.max_hp - 10.0
            for _ in range(30):
                b.update(1 / 60, _inp())
            assert b.hp > b.max_hp - 10.0
        elif mkind == "LASER_SWEEP":
            # 推进至扫屏阶段并站在安全缺口
            for _ in range(90):
                b.update(1 / 60, _inp())
                if st["phase"] == "sweep":
                    break
            assert st["phase"] == "sweep"
            if st["axis"] == "h":
                b.player_node.x, b.player_node.y = st["gap_center"], st["pos"]
            else:
                b.player_node.x, b.player_node.y = st["pos"], st["gap_center"]
            b.work_used = 2.0
            b.update(1 / 60, _inp())
            assert st["rewarded"] is True and b.overclock_stacks >= 1
        elif mkind == "OVERLOAD_RIFT":
            # 站在算力裂隙内：全伤害 ×2.0 且快速恢复工作内存
            b.player_node.x, b.player_node.y = st["x"], st["y"]
            b.work_used = 4.0
            for _ in range(25):
                b.update(1 / 60, _inp())
            assert st["progress"] == 1.0 and b.mutator_dmg_mult >= 1.64
            assert b.work_used < 3.5
            # 离开裂隙恢复 1.0 倍率
            b.player_node.x, b.player_node.y = 100.0, 100.0
            b.update(1 / 60, _inp())
            assert b.mutator_dmg_mult == 1.0

        # 确认渲染器可无报错绘制世界层 + HUD
        st["active"] = True
        renderer.draw(SCREEN, b, (900, 600), 1 / 60)
    print("[ok] 全部 6 类战场异象（含算力裂隙 ×2.0）机制与渲染通过")


def test_low_quality_render_fast():
    lv = LEVELS["l1_06_c8l"]
    b = create_battle(RunState(seed=7, level=lv, deck_keys=["CUT", "STRIKE", "LOSSY", "BITCRUSH"]))
    b.state = "playing"
    b.intro_t = 0.0
    for i in range(30):
        b.fx.add_parts(900 + i * 8, 600, (90, 220, 255), 2, 160, 1.0, 2.2)
    r = BattleRenderer()
    for _ in range(4):
        r.draw(SCREEN, b, (900, 600), 0.5)
    timings = {}
    for band_name, cap in (("b0", 100), ("b1", 65), ("b2", 35), ("b3", 15)):
        b.deck.rd_cap = cap
        r.draw(SCREEN, b, (900, 600), 1 / 60)
        t0 = time.perf_counter()
        for _ in range(10):
            r.draw(SCREEN, b, (900, 600), 1 / 60)
        timings[band_name] = (time.perf_counter() - t0) * 1000.0 / 10.0
    # 低画质绝不能比满画质翻倍卡顿（原先 band1 达 85ms）
    assert timings["b1"] < timings["b0"] * 1.65 + 10.0, timings
    assert timings["b2"] < timings["b0"] * 1.45 + 10.0, timings
    assert timings["b3"] < timings["b0"] * 1.45 + 10.0, timings
    print("[ok] 各画质档渲染耗时稳定: %s" % {k: round(v, 1) for k, v in timings.items()})


def test_splitter_thorns_no_reentrant_clone():
    """复现并回归：玩家带反伤护盾近身击杀 SPLITTER 时，绝不能重入 kill_node 无限叠加分裂体。"""
    lv = LEVELS["l1_09_c13l"]
    b = create_battle(RunState(seed=7, level=lv, deck_keys=["SHIELD", "STRIKE", "CUT"]))
    b.state = "playing"
    b.intro_t = 0.0
    sp = next(n for n in b.graph.hostiles() if n.kind == "SPLITTER")
    # 贴脸 + 开高额反伤护盾，触发分裂爆裂反伤
    b.player_node.x, b.player_node.y = sp.x + 10.0, sp.y
    b.player_shield = 120.0
    b.player_shield_t = 8.0
    b.shield_thorns = 28.0
    b.apply_damage(sp, 9999.0, source="strike")
    gen1 = [n for n in b.graph.hostiles() if n.alive and n.kind == "SPLITTER"]
    assert len(gen1) == 2 and all(n.data.get("split_gen") == 1 for n in gen1), len(gen1)
    # 贴脸再杀 1 代子体：全树最多只剩 1 个 1 代 + 2 个 2 代 = 3 个
    c1 = gen1[0]
    b.player_node.x, b.player_node.y = c1.x + 8.0, c1.y
    b.player_shield = 120.0
    b.shield_thorns = 28.0
    b.apply_damage(c1, 9999.0, source="strike")
    alive_sp = [n for n in b.graph.hostiles() if n.alive and n.kind == "SPLITTER"]
    assert len(alive_sp) == 3, len(alive_sp)
    print("[ok] SPLITTER 反伤护盾/重入死亡绝不重复分裂叠加")


def test_quality_formula_and_nonnegative_work():
    """验证网格满载/坏死重叠时 free_count 永不为负，且正常出牌不会无故掉到 0% 画质暴毙。"""
    lv = LEVELS["l1_05_c7l"]
    # 塞满 5×4=20 格网格（10 张 1×2 卡）+ 重叠坏死格
    run = RunState(seed=11, level=lv, deck_keys=["CUT"] * 10)
    assert run.deck.grid.free_count() == 0
    # 故意往已占格里加坏死格（模拟压缩/异常边界）：free_count 绝不能变负数
    run.deck.grid.dead.add((0, 0))
    run.deck.grid.dead.add((0, 1))
    assert run.deck.grid.free_count() >= 0
    b = create_battle(run)
    b.state = "playing"
    b.intro_t = 0.0
    # 满载健康牌组打出 4 费牌（半管 WORK）后，画质仍保持在安全区间，绝不掉成 0%
    b.deck.grid.dead.clear()
    b.work_used = 4.0
    assert b.quality() >= 50.0, b.quality()
    # 就算花满 8/8 WORK，也不应凭空 0% 归零暴毙
    b.work_used = float(b.work_cap())
    assert b.quality() >= 35.0, b.quality()
    # 负 work_used 自动归零
    b.work_used = -3.0
    b.update_work(0.1)
    assert b.work_used == 0.0
    print("[ok] 画质公式重平衡 + free_count/work_used 永不为负通过")


def test_special_gameplay_levels_and_roguelike_scaling():
    """验证 4 个非战斗特殊玩法正式关（弹幕生存/信标解密）、地图接入、Boss 血量成长及新数值体系。"""
    special_specs = (
        ("l1_14_laser_corridor", "BULLET_DODGE", 1),
        ("l1_15_relay_chain", "BEACON_PUZZLE", 1),
        ("l2_14_bullet_mirror", "BULLET_DODGE", 2),
        ("l2_15_rift_gauntlet", "BEACON_PUZZLE", 2),
    )
    all_map_codes = set()
    for layer in LAYERS.values():
        for seg_codes in layer.get("segment_levels", {}).values():
            all_map_codes.update(seg_codes)
    renderer = BattleRenderer()
    for code, expected_mode, expected_tier in special_specs:
        assert code in LEVELS, code
        assert code in all_map_codes, f"{code} not registered in expanded_maps"
        errs = validate_level(LEVELS[code])
        assert not errs, (code, errs)
        b = create_battle(RunState(seed=19, level=LEVELS[code], deck_keys=["CUT", "STRIKE", "SHIELD"]))
        trial = getattr(b, "special_trial", None)
        assert trial is not None and trial["mode"] == expected_mode and trial["tier"] == expected_tier
        assert len(b.graph.hostiles()) == 0, f"非战斗特殊关不应包含敌对怪: {code}"
        b.state = "playing"
        b.intro_t = 0.0
        b.update(1 / 60, _inp())
        assert b.state == "playing", f"特殊试炼不应在开局因 0 敌怪自动判胜: {code}"
        renderer.draw(SCREEN, b, (900, 600), 1 / 60)

        if expected_mode == "BULLET_DODGE":
            # 推进若干帧验证弹幕发射、绿球拾取缩减时间，以及倒计时归零自动通关
            for _ in range(90):
                b.update(1 / 60, _inp())
            assert len(b.projectiles) > 0, code
            # 刷出绿球并踩上去缩短 2.5s
            trial["orb"] = {"x": b.player_node.x, "y": b.player_node.y, "r": 50.0, "t_left": 5.0}
            t_before = trial["time_left"]
            b.update(1 / 60, _inp())
            assert trial["time_left"] <= t_before - 2.4 and trial["orbs_collected"] == 1
            # 倒计时归零 → 立即通关
            trial["time_left"] = 0.01
            b.update(0.05, _inp())
            assert b.state == "clear", (code, b.state)
        else:
            # BEACON_PUZZLE：按顺序点亮全部信标即可通关；先踩最后一个不应误过关
            beacons = trial["beacons"]
            last_b = beacons[-1]
            b.player_node.x, b.player_node.y = last_b["x"], last_b["y"]
            b.update(1 / 60, _inp())
            assert trial["next_idx"] == 0 and b.state == "playing"
            for bk in beacons:
                b.player_node.x, b.player_node.y = bk["x"], bk["y"]
                b.update(1 / 60, _inp())
            assert trial["completed"] is True and b.state == "clear", (code, b.state)

    # 验证双子猫在真实远征进度下正确吃 boss_hp_scale（不再被硬编码 520 覆盖）
    prog_run = RunState(seed=9, level=LEVELS["twin_cat_demo"], deck_keys=["CUT", "STRIKE"])
    prog_run.rooms_cleared = 8
    prog_run.bosses_cleared = 2
    b_twin = create_battle(prog_run)
    assert b_twin.twin_state.flash.max_hp >= 4000.0, b_twin.twin_state.flash.max_hp

    # 新数值体系：角色面板 + 战后成长 + 暴击判定 + 暴击特效 + 整备面板渲染
    from memory_run.run import battle_rewards as BR
    from memory_run.run import event_effects as EE
    from memory_run.ui.warehouse import WarehouseScene

    r_ds = RunState(seed=5, girl_id="deepseek", level=LEVELS["l1_01_c1l"], deck_keys=["CUT", "STRIKE"])
    r_cl = RunState(seed=5, girl_id="claude", level=LEVELS["l1_01_c1l"], deck_keys=["CUT", "STRIKE"])
    assert r_ds.base_atk == 18.0 and r_ds.base_crit_dmg == 1.75
    assert r_cl.base_atk == 20.0 and r_cl.base_crit_rate == 0.18

    # 早期两位数未暴击基准
    early_run = RunState(seed=5, level=LEVELS["l1_01_c1l"], deck_keys=["CUT", "STRIKE"])
    b_early = create_battle(early_run)
    target_e = b_early.graph.hostiles()[0]
    target_e.hp = target_e.max_hp = 5000.0
    b_early.apply_damage(target_e, 54.0, source="strike", can_crit=False)
    early_strike = 5000.0 - target_e.hp
    assert 35.0 <= early_strike <= 85.0, early_strike
    assert b_early.atk_scale() == 1.0 and b_early.protocol_amp() == 1.0

    # 不可暴击技能（如 CORRODE / test）即便 100% 暴击率也绝不触发暴击
    early_run.crit_rate_bonus = 1.0
    hp_c0 = target_e.hp
    b_early.apply_damage(target_e, 20.0, source="corrode")
    assert abs((hp_c0 - target_e.hp) - 20.0) < 1e-6 and b_early.battle_crit_count == 0
    # 可暴击技能（strike）满暴击时必暴击，且超过 100% 的暴击率溢出转为暴伤
    hp_c1 = target_e.hp
    b_early.apply_damage(target_e, 50.0, source="strike")
    assert b_early.battle_crit_count == 1
    assert (hp_c1 - target_e.hp) > 85.0

    # 战后永久成长 + 事件 atk/crit_rate/crit_dmg 生效
    late_run = RunState(seed=5, level=LEVELS["l2_08_c14l"],
                        deck_keys=["CUT", "STRIKE", "LOSSY", "SWEEP", "SHIELD"])
    for _ in range(10):
        BR.apply_settlement(late_run, BR.make_settlement("ANNIHILATE", "battle", hp_spent=0.0))
    for _ in range(2):
        BR.apply_settlement(late_run, BR.make_settlement("ANNIHILATE", "boss", hp_spent=5.0))
    BR.apply_settlement(late_run, BR.make_settlement("ANNIHILATE", "guardian", hp_spent=10.0, layer_index=0))
    log, errs = EE.apply_effects(late_run, [
        {"type": "atk", "delta": 6},
        {"type": "crit_rate", "delta": 10},
        {"type": "crit_dmg", "delta": 20},
    ])
    assert not errs and len(log) == 3, (log, errs)
    late_run.rooms_cleared = 14
    late_run.bosses_cleared = 3
    late_run.write_power_bonus = 12.0
    for c in late_run.deck.cards[:4]:
        c.up = True
    # 整备面板可无报错绘制全新 6 维角色战斗面板
    wh = WarehouseScene(late_run, girl_id="deepseek")
    wh.draw(SCREEN, 0.5, (1280, 720))

    b_late = create_battle(late_run)
    b_late.overclock_stacks = 5
    b_late.mutator_dmg_mult = 1.65
    target_l = b_late.graph.hostiles()[0]
    target_l.hp = target_l.max_hp = 99999.0
    # 实测非暴击与暴击伤害（不人为堆超额溢出暴击率）
    b_late.apply_damage(target_l, 68.0, source="strike", can_crit=False)
    late_strike_nocrit = 99999.0 - target_l.hp
    hp_a = target_l.hp
    b_late.apply_damage(target_l, 68.0, source="strike", can_crit=True, crit_rate_bonus=0.45)
    late_strike = hp_a - target_l.hp
    hp_mid = target_l.hp
    b_late.apply_damage(target_l, 155.0, source="lossy", can_crit=True, crit_rate_bonus=0.45)
    late_lossy = hp_mid - target_l.hp
    renderer.draw(SCREEN, b_late, (900, 600), 1 / 60)
    assert 350.0 <= late_strike_nocrit <= 1100.0, late_strike_nocrit
    assert 700.0 <= late_strike <= 2800.0, f"expected balanced late crit strike, got {late_strike}"
    assert 1500.0 <= late_lossy <= 6800.0, f"expected balanced late crit lossy, got {late_lossy}"
    print("[ok] 4 个特殊玩法正式关 + 新数值/暴击/战后成长/整备面板验证通过 "
          "(早期STRIKE=%.0f → 后期非暴=%.0f / 暴击STRIKE=%.0f / 暴击LOSSY=%.0f, ATK=%.0f, CRIT=%.0f%%/%.0f%%)"
          % (early_strike, late_strike_nocrit, late_strike, late_lossy,
             late_run.effective_atk(),
             late_run.effective_crit_rate() * 100.0,
             late_run.effective_crit_dmg() * 100.0))


def test_level_system_and_roguelike_dimensions():
    """验证统一 15 级基础属性等级体系、洗回次数 +1 维度及 6 枚探索/紫事件反转/高肉鸽构筑插件。"""
    from memory_run.run import plugin_runtime as pr
    from memory_run.run.runstate import STAT_LEVEL_MAX, STAT_LEVEL_DEFS
    from memory_run.run.runtime_flow import RuntimeSession
    from memory_run.run.shop import ShopSession
    from memory_run.run import event_effects as EE
    from memory_run.ui.warehouse import WarehouseScene

    # 1. 基础属性等级制（Lv.1 -> Lv.15 上限，固定步进）
    run = RunState(seed=21, level=LEVELS["l1_01_c1l"], deck_keys=["CUT", "STRIKE", "SHIELD"])
    assert all(run.stat_level(k) == 1 for k in STAT_LEVEL_DEFS)
    old_lv, new_lv, gained, msg = run.upgrade_stat_level("card_uses", 1)
    assert (old_lv, new_lv, gained) == (1, 2, 1) and "洗回次数" in msg
    assert run.effective_card_uses(2) == 3
    # 满级 Lv.15 封顶不越界
    run.upgrade_stat_level("atk", 99)
    assert run.stat_level("atk") == STAT_LEVEL_MAX
    _o, _n, g0, _m = run.upgrade_stat_level("atk", 1)
    assert g0 == 0
    # 战斗中洗回次数真实生效：部署的牌可用 3 次（默认 2 次 + 1）
    b = create_battle(run)
    card = b.deck.cards[0]
    assert b.plugin_card_max_uses(card) == 3

    # 2. 事件效果支持 card_uses 与 stat_level（含原子回滚）
    log, errs = EE.apply_effects(run, [
        {"type": "card_uses", "delta": 1},
        {"type": "stat_level", "stat": "work_regen", "delta": 2},
    ])
    assert not errs and len(log) == 2
    assert run.stat_level("card_uses") == 3 and run.stat_level("work_regen") == 3

    # 3. 探索/紫事件反转/商店折扣与免费刷新/洗回/暴击永动/碎片核芯 6 枚新插件
    r_meta = RunState(seed=33, level=LEVELS["l1_01_c1l"], deck_keys=["CUT", "STRIKE"])
    r_meta.plugin_capacity = 6
    assert pr.install_plugin(r_meta, "PLG_RARE_RADAR")["ok"]
    assert pr.install_plugin(r_meta, "PLG_VIP_COUPON")["ok"]
    assert pr.install_plugin(r_meta, "PLG_FATE_REVERSAL")["ok"]
    assert r_meta.event_rarity_bonus() == 2
    assert abs(r_meta.anomaly_crit_bonus() - 0.45) < 1e-6  # 0.10 + 0.35
    opt = {"anomaly_chance": 0.25, "anomaly_gain": [{"type": "shards", "delta": 10}]}
    assert abs(RuntimeSession.effective_anomaly_chance(r_meta, opt) - 0.70) < 1e-6
    shop = ShopSession(r_meta, None, "runtime", "黑市", segment=1)
    assert shop.rare_chance() >= 0.59  # 0.40 + 0.20
    assert shop.refresh_cost() == 0
    r_meta.shards = 0
    ok, _rmsg = shop.refresh()
    assert ok is True and r_meta.shards == 0  # 首次刷新免费！

    # 战斗新维度：PLG_CYCLE_ENGINE + PLG_CRIT_DYNAMO + PLG_SHARD_OVERLOAD
    r_b = RunState(seed=44, level=LEVELS["l1_01_c1l"], deck_keys=["CUT", "STRIKE"])
    r_b.plugin_capacity = 6
    r_b.shards = 25
    assert pr.install_plugin(r_b, "PLG_CYCLE_ENGINE")["ok"]
    assert pr.install_plugin(r_b, "PLG_CRIT_DYNAMO")["ok"]
    assert pr.install_plugin(r_b, "PLG_SHARD_OVERLOAD")["ok"]
    b2 = create_battle(r_b)
    b2.state = "playing"
    b2.intro_t = 0.0
    assert b2.plugin_card_max_uses(b2.deck.cards[0]) == 3  # PLG_CYCLE_ENGINE +1 洗回
    b2.work_used = 4.0
    t = b2.graph.hostiles()[0]
    t.hp = t.max_hp = 5000.0
    b2.apply_damage(t, 50.0, source="strike", can_crit=True, crit_rate_bonus=1.0)
    # 暴击永动芯：暴击触发返 0.6 WORK + 叠 1 层超频
    assert b2.overclock_stacks >= 1 and b2.work_used <= 3.45

    # 整备面板完整绘制（含 8 维 Lv.X/15 与探索加成）
    wh = WarehouseScene(r_meta, girl_id="deepseek")
    wh.draw(SCREEN, 0.2, (1280, 720))
    print("[ok] 15 级基础属性等级体系 + 洗回次数 + 6 枚高肉鸽维度插件验证通过")


def test_onboarding_bugfixes_and_qol():
    import tempfile
    from pathlib import Path
    from memory_run.content import content_pools as cp
    from memory_run.content import expanded_maps as em
    from memory_run.content.manual_catalog import entry_for_id
    from memory_run.run import mapsave
    from memory_run.run import plugin_runtime as pr
    from memory_run.run.mapstate import MapState
    from memory_run.run.runtime_flow import RuntimeSession
    from memory_run.ui import loss_popup, rich_text
    from memory_run.ui.app import App
    from memory_run.ui.warehouse import WarehouseScene

    # 1. 语义富文本高亮 + 新增规则手册词条 + 第 4 课局外速览
    spans = rich_text.split_rich_spans("按住【左键】剪断 STRONG 线，躲开坏死弹保护画质", (255, 255, 255))
    assert any(bold for _t, _c, bold in spans)
    for mid in ("NECRO_CELLS", "STAT_LEVELS", "LOSS_AND_SYNTH"):
        assert entry_for_id(mid) is not None, mid
    app_tut = App(headless=True)
    app_tut.start_tutorial_stage(3)
    app_tut.draw()
    assert app_tut.tutorial_ui.get("choices")

    # 2. 撕毁/移除弹窗绘制与套装合成触发 record_loss
    r_loss = RunState(seed=91, deck_keys=["CUT", "STRIKE"])
    for pid in ("PLG_INLINE_CACHE", "PLG_REDUNDANT_COPY", "PLG_PARITY_BIT"):
        assert pr.install_plugin(r_loss, pid)["ok"]
    notice = r_loss.pop_loss_notice()
    assert notice is not None and notice["kind"] == "synth"
    ui_pop = loss_popup.draw_loss_popup(SCREEN, notice, 0.3, queue_left=0)
    assert "confirm" in ui_pop

    # 3. PLG_MEMORY_COMPRESS 战中缩格后，战后完整恢复网格尺寸与被挤出的卡牌
    lv_norm = next(lv for lv in load_levels() if lv.get("code") == "l1_01_c1l")
    r_comp = RunState(level=lv_norm, seed=92, deck_keys=["CUT", "STRIKE", "SHIELD", "ECC", "HEAL"])
    for c in list(r_comp.deck.vault):
        if r_comp.deck.grid.auto_place(c):
            r_comp.deck.vault.remove(c)
    before_placed = len(r_comp.deck.grid.all_cards())
    before_dims = (r_comp.deck.grid.w, r_comp.deck.grid.h)
    assert pr.install_plugin(r_comp, "PLG_MEMORY_COMPRESS")["ok"]
    b_comp = create_battle(r_comp)
    assert b_comp.deck.grid.w * b_comp.deck.grid.h < before_dims[0] * before_dims[1]
    b_comp.plugin_end_battle()
    assert (r_comp.deck.grid.w, r_comp.deck.grid.h) == before_dims
    assert len(r_comp.deck.grid.all_cards()) == before_placed

    # 4. 自动巡航芯（PLG_UNATTENDED）真正接管移动且禁用冲刺
    r_auto = RunState(level=lv_norm, seed=93, deck_keys=["CUT"])
    assert pr.install_plugin(r_auto, "PLG_UNATTENDED")["ok"]
    b_auto = create_battle(r_auto)
    b_auto.state = "playing"
    b_auto.intro_t = 0.0
    y0 = b_auto.player_node.y
    for _ in range(15):
        b_auto.update_player(0.05, {"mvx": 0, "mvy": 0, "dash": True})
    assert abs(b_auto.player_node.y - y0) > 12.0, "自动巡航芯应自主移动"
    assert b_auto.dash_cd == 0.0, "自动巡航芯应禁用手动冲刺"

    # 5. PLG_MEM_DEFRAG 已改为自动触发（坏死格 >=2 自动修 2 格 + 20 盾）
    r_def = RunState(level=lv_norm, seed=94, deck_keys=["CUT"])
    assert pr.install_plugin(r_def, "PLG_MEM_DEFRAG")["ok"]
    r_def.deck.grid.dead.update({(3, 3), (3, 4)})
    b_def = create_battle(r_def)
    b_def.state = "playing"
    b_def.intro_t = 0.0
    b_def.plugin_tick(0.1)
    assert len(r_def.deck.grid.dead) == 0 and b_def.player_shield >= 20.0

    # 6. 事件未选前保存退出，读档后直接恢复该事件会话
    mdata = em.generate(17, "runtime")
    mstate = MapState(mdata)
    ev_id = cp.event_ids(layer="runtime")[0]
    ev_content = cp.get_event(ev_id)
    app_sv = App(headless=True)
    app_sv.run = RunState(seed=17, deck_keys=["CUT"])
    app_sv.map_state = mstate
    app_sv.runtime_session = RuntimeSession("c_ev", "event", ev_content, skip_dialogue=True)
    app_sv.state = "runtime_room"
    with tempfile.TemporaryDirectory() as tmpdir:
        p = Path(tmpdir) / "save.json"
        mapsave.save_session(
            mstate, seed=17, layer_index=0, run=mapsave.capture_run(app_sv.run),
            path=p, pending_room=app_sv.runtime_session.to_dict(),
        )
        app_ld = App(headless=True)
        assert app_ld.load_map_session(path=p)
        assert app_ld.state == "runtime_room" and app_ld.runtime_session is not None
        assert app_ld.runtime_session.commit_id == "c_ev"

    # 7. 指定坏死格精准修复 + 插件先入背包流（plugins_to_vault_first）
    r_rep = RunState(seed=95, deck_keys=["CUT"])
    r_rep.shards = 10
    r_rep.deck.grid.dead = {(0, 4), (3, 4)}
    wh = WarehouseScene(r_rep, girl_id="deepseek")
    wh.draw(SCREEN, 0.2, (1280, 720))
    assert wh.toggle_repair_mode() is True
    wh.draw(SCREEN, 0.2, (1280, 720))
    target_rect = next(rect for rect, rc in wh._dead_cell_rects if rc == (0, 4))
    wh.click(target_rect.center, 1)
    assert wh.last_repair_ok is True and (0, 4) not in r_rep.deck.grid.dead and (3, 4) in r_rep.deck.grid.dead

    r_vault = RunState(seed=96, deck_keys=["CUT"])
    r_vault.plugins_to_vault_first = True
    res_g = pr.grant_plugin(r_vault, plugin_id="PLG_RARE_RADAR")
    assert res_g["ok"] and res_g.get("vaulted") == "PLG_RARE_RADAR"
    assert "PLG_RARE_RADAR" in r_vault.plugin_vault and "PLG_RARE_RADAR" not in r_vault.plugins
    assert r_vault.needs_prep_redirect is True
    print("[ok] 新手引导/富文本/撕毁弹窗/缩格还原/自动巡航/自动修格/事件断点续存/指定修格/插件背包全量通过")


def main():
    test_randomness_across_seeds()
    test_all_six_mutators()
    test_low_quality_render_fast()
    test_splitter_thorns_no_reentrant_clone()
    test_quality_formula_and_nonnegative_work()
    test_special_gameplay_levels_and_roguelike_scaling()
    test_level_system_and_roguelike_dimensions()
    test_onboarding_bugfixes_and_qol()
    print("MUTATOR AND PERF OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

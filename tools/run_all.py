# -*- coding: utf-8 -*-
"""一键回归：只跑当前精简版仍然适用的测试。"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = [
    "architecture_test.py",
    "events_test.py",
    "feedback_test.py",
    "content_test.py",
    "discard_test.py",
    "discard_ui_test.py",
    "card_expansion_test.py",
    "card_content_test.py",
    "card_ui_test.py",
    "work_hud_test.py",
    "enemy_v06_test.py",
    "overdue_ui_test.py",
    "enemy_art_v06_test.py",
    "elite_art_v09_test.py",
    "enemy_fx_test.py",
    "enemy_batch01_test.py",
    "player_stun_test.py",
    "twin_cat_boss_test.py",
    "twin_cat_ui_test.py",
    "twin_cat_quality_ui_test.py",
    "new_bosses_test.py",
    "new_bosses_art_test.py",
    "mutator_and_perf_test.py",
    "application_enemies_test.py",
    "application_ui_test.py",
    "ad_group_art_test.py",
    "refstorm_test.py",
    "refstorm_ui_test.py",
    "final_boss_interface_test.py",
    "final_boss_ui_contract_test.py",
    "final_boss_art_test.py",
    "final_boss_feedback_test.py",
    "final_boss_ui_test.py",
    "final_boss_difficulty_test.py",
    "final_boss_p1_content_test.py",
    "flow_test.py",
    "entry_test.py",
    "entry_layout_test.py",
    "entry_intro_test.py",
    "formal_prep_test.py",
    "title_scene_test.py",
    "startup_scene_test.py",
    "enemy_codex_test.py",
    "level_editor_2k_test.py",
    "custom_level_test.py",
    "custom_battle_levels_test.py",
    "map_test.py",
    "map_runtime_test.py",
    "mapgen_test.py",
    "runtime_playtest_levels_test.py",
    "first_layer_route_test.py",
    "event_content_test.py",
    "event_runtime_test.py",
    "first_layer_rewards_test.py",
    "reward_targets_test.py",
    "reward_ui_350_test.py",
    "map_scene_test.py",
    "rooms_test.py",
    "audio_test.py",
    "audio_cue_test.py",
    "audio_quality_test.py",
    "deepseek_art_test.py",
    "deepseek_fx_test.py",
    "deepseek_movement_test.py",
    "deepseek_test.py",
    "claude_art_test.py",
    "claude_battle_test.py",
    "final_boss_p2_content_test.py",
    "final_boss_p3_content_test.py",
    "final_boss_battle_test.py",
    "special_card_content_test.py",
    "special_card_ui_test.py",
    "plugin_runtime_test.py",
    "plugin_battle_test.py",
    "plugin_content_test.py",
    "shop_rewind_jump_test.py",
    "ui_redesign_test.py",
    "guardian_notice_test.py",
    "objective_test.py",
    "objective_ui_test.py",
    "hardlink_ui_test.py",
    "layer_battle_levels_test.py",
    "battle_settlement_test.py",
    "map_variants_test.py",
    "expanded_maps_test.py",
    "formal_entry_integration_test.py",
    "tooltip_test.py",
    "overhaul_regression_test.py",
    "ref_merge_revert_test.py",
    "shop_anomaly_overhaul_test.py",
]


def main():
    env = dict(os.environ)
    env["SDL_VIDEODRIVER"] = "dummy"
    env["SDL_AUDIODRIVER"] = "dummy"
    env["PYTHONIOENCODING"] = "utf-8"
    failed = []
    for name in TESTS:
        path = ROOT / "tools" / name
        if not path.exists():
            print(f"[missing] {name}")
            failed.append(name)
            continue
        print(f"\n=== {name} ===", flush=True)
        proc = subprocess.run([sys.executable, str(path)],
                              cwd=str(ROOT), env=env)
        if proc.returncode != 0:
            failed.append(name)
            print(f"[FAIL] {name}", flush=True)
        else:
            print(f"[ok] {name}", flush=True)
    if failed:
        print("\nFAILED:", ", ".join(failed))
        return 1
    print("\nALL TESTS OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

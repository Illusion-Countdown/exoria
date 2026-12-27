# 正式入口接入取证（#312 / #333）

取证日期：2026-12-26。全部截图为 `App(headless=True).draw()` 实际输出的
2560×1440 画布，不是设计稿或另行绘制的示意图；流程数据见同目录
[`evidence.json`](evidence.json)。

## 实际路径

`入口（种子 #000001，第一层 · 盘山栈道） → 第一层守卫 twin_cat（正式关
twin_cat_guardian） → 守卫结算进入第二层 · 栈帧攀升 → 地图节点
l2_06_c10u「L2-6 · 关闭广告源」 → 弹窗广告组战斗`

第二层同一张地图的 8 个战斗槽固定包含 `l2_04_c8u`（弹窗风暴）与
`l2_06_c10u`（关闭广告源）；入口回归实际进入了这两场并检查了
`AD_SERVER / AD_LOADER / POPUP` 与 `ad_feed`（`l2_06` 另检 `ad_close`）。
第二层守卫仍为 `runtime_layer_boss → rt_07`（梁文峰）。

## 截图

1. [`01_formal_entry_seed_000001.png`](01_formal_entry_seed_000001.png) — 正式远征入口与第一层预览。
2. [`02_layer1_map_twin_cat_guardian_preview.png`](02_layer1_map_twin_cat_guardian_preview.png) — 第一层地图选中守卫，右侧预览显示正式关卡 `twin_cat_guardian`。
3. [`03_layer1_guardian_notice_twin_cat.png`](03_layer1_guardian_notice_twin_cat.png) — 层守卫入口确认，标题为「第一层守卫 · ！？极其猫？！」。
4. [`04_twin_cat_battle_from_formal_entry.png`](04_twin_cat_battle_from_formal_entry.png) — 确认后真实进入双子猫战斗：`TWIN_A`（flash）、`TWIN_B`（pro）与战斗层生成的 `TWIN_SYNC`（ROUTER）。
5. [`05_layer2_map_popup_level_preview.png`](05_layer2_map_popup_level_preview.png) — 双子猫守卫结算后进入第二层地图，选中 `l2_06_c10u`。
6. [`06_popup_ad_battle_l2_06_from_formal_entry.png`](06_popup_ad_battle_l2_06_from_formal_entry.png) — 正式入口第二层实际进入「关闭广告源」弹窗广告组战斗。

自动化回归：`tools/formal_entry_integration_test.py`（已加入 `tools/run_all.py`）。
取证脚本为临时脚本，不纳入仓库；截图只用于本 issue 回报。

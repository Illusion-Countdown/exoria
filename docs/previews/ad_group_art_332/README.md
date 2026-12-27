# 弹窗广告组正式图集接入（#332）

`AD_SERVER` / `AD_LOADER` / `POPUP` 已从程序化占位切换为 PR #347 交付的
`assets/enemies/v09/ad_group/ad_group.png` + `rects.json`。其余六个应用层 kind
不在本轮缩减范围内，继续保留原占位与缺帧回退。

这组截图不是独立美术预览：逐帧由真实 `App` 打开正式关卡 **L2-4 · 弹窗风暴**
（`l2_04_c8u`），通过真实 `battle.cut_edge()` 改变状态后调用 `App.draw()` 取得。
2K 为 2560×1440 全画布；1080p 为同一画布整体 0.75×。截图脚本只隐藏了开场
横幅、加载转场、toast 和当前瞄准预览，未改节点/边/状态的数值、绘制或 HUD。

| 场景 / 状态 | 2K | 1080p |
|---|---|---|
| 常态：AD_SERVER 未暴露，两个 AD_LOADER 都供能（feed），POPUP 有初始屏障→遮挡横杠（block） | [01_group_normal_block](01_group_normal_block.jpg) | [1080p](01_group_normal_block_1080p.jpg) |
| 同一条 ad_close 首剪被广告源屏障吸收；屏障已消耗但弹窗仍活，POPUP 横杠变叉号（close） | [02_popup_close_after_barrier](02_popup_close_after_barrier.jpg) | [1080p](02_popup_close_after_barrier_1080p.jpg) |
| 再剪已可关窗的 ad_close：POPUP 关闭、手牌恢复，AD_SERVER 进入 exposed（红芯开壳）+ 3.5s 暴露；两只 LOADER 仍 feed | [03_server_exposed_popup_closed](03_server_exposed_popup_closed.jpg) | [1080p](03_server_exposed_popup_closed_1080p.jpg) |
| 剪断一只 AD_LOADER 的 ad_feed：左 LOADER 回 loader 待机，右 LOADER 仍 feed；POPUP 仍为 block | [04_loader_feed_cut](04_loader_feed_cut.jpg) | [1080p](04_loader_feed_cut_1080p.jpg) |
| 真实 `battle.update()` 后两窗都在场（shield 30）；满载时 LOADER 仍以 alive ad_feed 保持 feed，不预报必刷 | [05_two_popups_after_spawn](05_two_popups_after_spawn.jpg) | [1080p](05_two_popups_after_spawn_1080p.jpg) |

## 读取与回退

- 新加载器在 `memory_run/ui/application_ui.py`：`_AD_GROUP_DIR` → `rects.json` /
  `ad_group.png`，按 `rect` 裁帧、`pivot` 定点、整帧缩到 `2r`（server 86 /
  exposed 86 / loader 58 / feed 58 / block 48 / close 48）。图集/元数据/单帧
  缺失、损坏或越界时，该 kind 自动退回原有程序化占位，不抛异常。
- 状态只读 A 侧已有字段：`AD_SERVER` 的 `data.exposed_t > 0` → exposed，否则
  server（只看暴露，不看 shield）；`AD_LOADER` 见存活 AD_SERVER→本节点
  `ad_feed` 入边 → feed，否则 loader；`POPUP` 有存活 `ad_close` 出边且按
  `cut_edge` 语义本次可剪（终点无未消耗 barrier、无未解除 cut_immune，且端点活）
  → close，否则 block。手牌遮挡仍由 `block_slot` 单独决定，索引 0 有效；关闭
  提示不代替点击/剪线，也不改数值或结算。
- 保留原悬停圈、`draw_overlays` 的护盾/暴露/遮挡槽状态、功能边标签、标记与
  血条；广告源放盾与易伤可同时表现。

## 回归

```powershell
python tools\application_ui_test.py       # APPLICATION UI OK
python tools\application_enemies_test.py  # APPLICATION ENEMIES OK
python tools\ad_group_art_test.py         # AD GROUP ART OK
python tools\run_all.py                   # ALL TESTS OK（75 个脚本）
```

`ad_group_art_test.py` 覆盖六帧像素尺寸/透明边、AD_SERVER 暴露只看 exposed_t、
LOADER feed 在满两窗时仍保持且断供回 loader、POPUP 的 barrier 首剪/消耗后换叉、
cut_immune/cast_stripped、无 ad_close 时回横杠、`block_slot=0` 仍遮挡、真实
`draw_node` 接管旧文字标签、整张图/单帧缺失时的占位回退与缓存重置。

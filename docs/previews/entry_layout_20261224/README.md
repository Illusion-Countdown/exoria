# 正式入口精简布局（2026-12-24）

- [改前 · 有存档](00_before_2k.jpg)
- [改后 · 无存档](01_no_save_2k.jpg)
- [改后 · 有存档](02_with_save_2k.jpg)
- [改后 · 1080p](03_with_save_1080p.jpg)

## 去掉的重复信息

- 左列 3 个大统计卡（25 COMMITS / 3 LANES / 2 区 BOSS）——地图本身已经能看出来。
- 右下 COMPOSITION 本局编成整块（6 个数字格 + 3 行注释 + STRUCTURE 结构读数）。
- 左列 3 行启动日志、`CAMPAIGN // FORMAL ENTRY`、`RUNTIME LAYER`、重复的引导问答和守卫长句。
- 地图头部的重复 `SEED`、`25 COMMITS · 3 LANES`、`BOSS A/B`、rank 数字和三段括号。
- 地图图例从两行压成一行；`继续上次远征` 的副标题从 `HEAD c1 · GOP 3 · DeepSeek` 收成 `DeepSeek · 已到 c1`。

## 现在的布局

- 左：标题 / 一句法则 → 种子 + 重掷 → 主操作（进入 / 继续 / 返回）→ 键位提示 → 本局目标（一句目标 + 一句 REF 次数）。
- 右上：放大的路线总览，只保留节点、路径、三段闸门分界、节点名和一行图例。
- 右下：一条横向自机横幅；大幅立绘 + 自机名 + 原有短台词 + 默认牌组，额外空间留给台词而不是数字。

功能键（`reroll` / `enter` / `continue` / `back`）和点击区域保持原 API。
测试：`python tools/entry_layout_test.py`、`python tools/entry_test.py`。

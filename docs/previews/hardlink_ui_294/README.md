# 引用图硬链外观优化（#294）

全部 2K 图为 2560×1440 全画布截图（`BattleRenderer` 的正式 2K 战场）；1080p 为同一张 2K 画布整体 0.75×，不重排 UI。程序化几何、颜色和动态都只读现有 `Edge.points()` / `Edge.flow` / `b.time` 与节点半径，不使用贴图，也不改引用关系或数值。

| 场景 | 2K | 1080p |
|---|---|---|
| **对比基准：main c478 旧外观**（`custom_08` 强/弱混排） | [00_before_main_custom08](00_before_main_custom08.jpg) | [1080p](00_before_main_custom08_1080p.jpg) |
| **改后**：硬链双轨 + 流动箭头，弱引用仍是细虚线 | [01_after_normal_mix](01_after_normal_mix.jpg) | [1080p](01_after_normal_mix_1080p.jpg) |
| GATE 锁边 · 金色硬链 + 中段锁（l1_08） | [02_gate_lock](02_gate_lock.jpg) | [1080p](02_gate_lock_1080p.jpg) |
| 应用层功能边 · AD_FEED/AD_CLOSE 仍为低对比虚线（l2_06） | [03_functional_weak_edges](03_functional_weak_edges.jpg) | [1080p](03_functional_weak_edges_1080p.jpg) |
| REFSTORM 引用层 · 保留橙色专属色（rt_08） | [04_refstorm_layers](04_refstorm_layers.jpg) | [1080p](04_refstorm_layers_1080p.jpg) |
| **hover** · 抬起整条硬链，中段出现白色菱形准星 | [05_hover_strong](05_hover_strong.jpg) | [1080p](05_hover_strong_1080p.jpg) |
| **选中** · 单剪 CUT 划中 `SCOPE→CYCLER.01`，金色包边 | [06_cut_target_selected](06_cut_target_selected.jpg) | [1080p](06_cut_target_selected_1080p.jpg) |
| **受击** · 剪断瞬间，中点小环 + 碎粒（原 spark 仍在） | [07_cut_hit_feedback](07_cut_hit_feedback.jpg) | [1080p](07_cut_hit_feedback_1080p.jpg) |
| 硬链卡 LINK · 玩家持有的 `held` 边（轨更亮、流光更快） | [08_link_held_edge](08_link_held_edge.jpg) | [1080p](08_link_held_edge_1080p.jpg) |
| BIND 役使 · 玩家持有的 STRONG 边转绿并保留 BIND 标签 | [09_bind_edge](09_bind_edge.jpg) | [1080p](09_bind_edge_1080p.jpg) |

## 外观设计

- **强引用（硬链）**：不再只画 3px 虚线 + 5px 小方点。现在是低亮 10px 承重带 + 5px 暗槽 + 两条相距 4.8px 的 2px 平行实轨。每边两枚沿 `b.time` 流动的短亮段带前向小三角，中点附近循环；源端加菱形插口，终点加双层面的大三角箭头。强度、方向、起点、终点在一眼内能读出来。
- **弱引用/普通边**：保留原来的稀疏短虚线、暗色和细箭头，不和硬链争视觉重量。hover 时也只点亮中点一小段 + 小菱形，不会把弱引用加粗成硬链；功能边（AD_FEED / AD_CLOSE 等）继续走原分支与标签。
- **状态**：`held`（玩家 LINK/窃取的 STRONG）轨色略亮、流光速度 0.33 而不是 0.22；GATE 锁边仍用 GOLD 并在中点挂锁；BIND 边仍转 GREEN 并保留 BIND 文本；REFSTORM 引用层仍是专属橙色；`final_boss` / twin / split 等既有接管边不碰。强引用仍排在弱引用之后画，节点与 HUD 的层次不变。
- **hover**：`b.hover_edge` 命中时增加外发光、亮轨和白色菱形准星（锁边/役使边保留自己的中段锁或文字，不叠菱形）。
- **选中**：`draw_aim` 的 CUT 目标高亮改为 `hardlink_ui.draw_target_overlay`：14px 金色柔光 + 3px 金边 + 两枚白芯箭头，只盖选中的边；原划线路径不变。
- **受击**：`BattleFx._edge_cut` 保留 A 的原有 spark / 闪屏 / 震屏，另由 `hardlink_ui.cut_feedback` 在原曲线中点再落一枚 25px 小环和 4 颗碎粒，让「剪到点上」可读；不改 `cut_edge` 的结果与任何事件字段。
- **纯程序化、只改表现**：新增 `memory_run/ui/hardlink_ui.py`，接管 `render_world.draw_edge` 的 STRONG 分支，弱引用 / 功能边继续走旧绘制；`render_world.draw_aim` 与 `battle_fx._edge_cut` 只替换视觉。无资源文件、无图片加载。全 36 关验证边状态绘制前后不变（单场景另断言节点与 `time` 不变）；同机 headless 20 帧完整 2K 绘制：main 391.6ms，改后 382.0ms（噪声内，无回退）。

## 测试

```powershell
python tools/hardlink_ui_test.py
python tools/run_all.py
```

`hardlink_ui_test.py` 覆盖：折线法线/弧长/退化输入；STRONG 与 WEAK 的到场像素量（硬链 3368 vs 弱引用 551）；hover 必须更亮但弱引用 hover 不能超过硬链；`b.hover_edge` / CUT 选中 overlay 真正接到 `draw_world` / `draw_aim`；GATE 金色 + 锁标志、BIND 绿、REFSTORM 橙、功能边不进硬链；剪中环的坐标/颜色；全部 36 个关卡绘制不报错（共 229 条硬链）且不改边状态。`python tools/run_all.py` → `ALL TESTS OK`（72 个脚本）。

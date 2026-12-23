# 主界面 / 整备页面改版定稿包（2026-12-23）

本包是重新整理后的唯一设计依据：**两层 × 5 种地图 × 4 种界面状态 = 40 张**，另含 **2 张整备页面（运行时层 / 应用层）**。运行时实现见本 PR 的 `ui/redesign.py`、`ui/map_redesign.py`、`ui/warehouse.py`。

## 地图设计稿总览

每张地图都有 `01_initial`（初始/未展开）、`02_preview_left`（左侧展开）、`03_preview_right`（右侧展开）、`04_preview_both`（左右同时展开）四张；地图等比例缩小，节点与必要标签保留。

### 第一层 · 运行时层

| 地图 | 说明 | 初始 | 预览左 | 预览右 | 预览左右 |
|---|---|---|---|---|---|
| 01 回响裂谷 | 两段折返回响带 | [图](previews/ui_redesign_final_20261223/maps/layer1_echo_gorge/01_initial.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_echo_gorge/02_preview_left.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_echo_gorge/03_preview_right.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_echo_gorge/04_preview_both.jpg) |
| 02 盘山栈道 | 斜向 S 形双栈道 | [图](previews/ui_redesign_final_20261223/maps/layer1_switchback/01_initial.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_switchback/02_preview_left.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_switchback/03_preview_right.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_switchback/04_preview_both.jpg) |
| 03 扇出珊瑚 | 中段扇出再收束 | [图](previews/ui_redesign_final_20261223/maps/layer1_fanout_coral/01_initial.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_fanout_coral/02_preview_left.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_fanout_coral/03_preview_right.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_fanout_coral/04_preview_both.jpg) |
| 04 双核浮岛 | 两团浮岛由中央窄桥连接 | [图](previews/ui_redesign_final_20261223/maps/layer1_twin_isles/01_initial.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_twin_isles/02_preview_left.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_twin_isles/03_preview_right.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_twin_isles/04_preview_both.jpg) |
| 05 环形空洞 | 上下双弧围出中空环 | [图](previews/ui_redesign_final_20261223/maps/layer1_hollow_ring/01_initial.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_hollow_ring/02_preview_left.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_hollow_ring/03_preview_right.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer1_hollow_ring/04_preview_both.jpg) |

### 第二层 · 应用层

| 地图 | 说明 | 初始 | 预览左 | 预览右 | 预览左右 |
|---|---|---|---|---|---|
| 01 双螺旋握手 | 双螺旋交织上行 | [图](previews/ui_redesign_final_20261223/maps/layer2_double_helix/01_initial.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_double_helix/02_preview_left.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_double_helix/03_preview_right.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_double_helix/04_preview_both.jpg) |
| 02 栈帧攀升 | 斜向阶梯抬升 | [图](previews/ui_redesign_final_20261223/maps/layer2_stack_ascent/01_initial.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_stack_ascent/02_preview_left.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_stack_ascent/03_preview_right.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_stack_ascent/04_preview_both.jpg) |
| 03 弹窗脉冲 | 对角带上两次脉冲鼓包 | [图](previews/ui_redesign_final_20261223/maps/layer2_popup_pulse/01_initial.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_popup_pulse/02_preview_left.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_popup_pulse/03_preview_right.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_popup_pulse/04_preview_both.jpg) |
| 04 缓存蜂巢 | 上下错位的蜂窝爬升 | [图](previews/ui_redesign_final_20261223/maps/layer2_cache_hive/01_initial.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_cache_hive/02_preview_left.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_cache_hive/03_preview_right.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_cache_hive/04_preview_both.jpg) |
| 05 双轨总线 | 两条并行总线由跨线桥相连 | [图](previews/ui_redesign_final_20261223/maps/layer2_dual_bus/01_initial.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_dual_bus/02_preview_left.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_dual_bus/03_preview_right.jpg) | [图](previews/ui_redesign_final_20261223/maps/layer2_dual_bus/04_preview_both.jpg) |

## 整备页面（顶部页签：整备 / LOADOUT）

[运行时层 · 整备页面](previews/ui_redesign_final_20261223/warehouse/runtime.jpg) ｜ [应用层 · 整备页面](previews/ui_redesign_final_20261223/warehouse/application.jpg)

- 顶部 HUD：左上碎片/回溯/跳跃已加宽，不重叠（`碎片 30` / `回溯 2 / 3` / `跳跃 1 / 2`）；右上仅两层。
- 左上内存网格（明显更大）：实际卡牌形状占格、坏死格、空闲格、占用账目；左下插件栏：2×2 四格 `4 / 4`，满额替换；中间大仓库：未入网格牌、选中详情与编入提示。
- 最右：**可爱 Chibi 风格**角色预览（游戏内 DeepSeek Chibi 帧 + 全息舞台）。
- 左下角从左到右：**返回 → 修复坏死格**（`2 碎片 / 格`、当前坏死格数）。

## 运行时实机截图

见 `docs/previews/ui_redesign_runtime_20261223/`：实际游戏 App 画布渲染的初始主界面、右侧事件展开、左侧图例展开、实际仓库页面（HUD 重叠已修，整备页签已改）。

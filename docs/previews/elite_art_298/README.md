# 三精英 v09 正式素材接入：状态与实战证据（#298）

#297 的三精英重绘现由 `memory_run/ui/enemy_art.py` 接入，素材来自已合入 main 的
`assets/enemies/v09/elites/elite.png` 与同目录 `rects.json`。`elite.png` 为 1536×1536 RGBA
九宫格，每帧 512×512，pivot `(256,256)` 对齐节点中心；整格长边缩放到 2r。旧 v06
`elite.png` 保留（WARD / CYCLER / GC_CORE 继续原样显示），只有 SPLITTER / GATE / LOH
优先读新图。

| 状态索引 | 帧 | 状态来源 | r / 2r | 可见宽×高（alpha≥128） |
|---|---|---|---|---:|
| 0 / 1 / 2 | SPLITTER 母体 → 双核 → 单核 | `n.data["split_gen"]` 0 / 1 / 2 | 43 / 32 / 23 → 86 / 64 / 46 | 82×84 / 58×51 / 30×37 |
| 3 / 4 / 5 | GATE 双锁 → 单锁 → 零锁 | 实际 `battle.gate_lock_count(n)` 2 / 1 / 0 | 43 → 86 | 67×79（三帧同框） |
| 6 / 7 / 8 | LOH 待机 → 重弹 → 齐射 | `n.data["loh_mode"]` None / heavy / burst | 75 → 150 | 144×130（三帧同框） |

状态索引与旧 `v06_elite_clip` 完全一致。取帧优先 `v09_elite_clip` → `_v09_elite_frame`；
新图缺文件、坏 rect 或坏索引时退回旧 v06 的 `elite[0..8]`，旧图也没有时才返回 False
交给原几何占位。新/旧帧各自缓存，缺图时不会把 v06 的帧或 None 写进 v09 缓存。
`draw_preview` / 选关页 / 编辑器 GATE 初始锁数预览自动走同一新图路径。

## 2K / 1080p 实战证据

全部 2K 图是从真实 `BattleRenderer.draw()` 全画布取得（2560×1440），不是拼图或模拟贴图；
1080p 为同一画布整体 0.75× 缩放一次。截图只清掉强杀产生的 `-9999` 漂浮字、闪屏/碎片粒子，
节点、HP、GEN/LOCK/PINNED、连接线、可切边与预警仍在真实绘制路径里。

| 证据 | 2K | 1080p |
|---|---|---|
| SPLITTER 母体（GEN0，1 个存活） | [01_splitter_gen0_mother](01_splitter_gen0_mother.jpg) | [1080p](01_splitter_gen0_mother_1080p.jpg) |
| SPLITTER GEN1 双核（杀死母体后恰好 2 个） | [02_splitter_gen1_two](02_splitter_gen1_two.jpg) | [1080p](02_splitter_gen1_two_1080p.jpg) |
| SPLITTER GEN2 单核（两个 GEN1 都死后恰好 4 个） | [03_splitter_gen2_four](03_splitter_gen2_four.jpg) | [1080p](03_splitter_gen2_four_1080p.jpg) |
| GATE 双锁：`LOCK 2/2 80%` | [04_gate_two_locks](04_gate_two_locks.jpg) | [1080p](04_gate_two_locks_1080p.jpg) |
| GATE 单锁：真实 `cut_edge` 剪掉一条锁边 → `LOCK 1/2 30%` | [05_gate_one_lock](05_gate_one_lock.jpg) | [1080p](05_gate_one_lock_1080p.jpg) |
| GATE 零锁：`LOCK 0/2 0%`，双灰环 + 亮绿描边 | [06_gate_zero_locks](06_gate_zero_locks.jpg) | [1080p](06_gate_zero_locks_1080p.jpg) |
| LOH 待机：`PINNED`，双炮口不亮 | [07_loh_idle](07_loh_idle.jpg) | [1080p](07_loh_idle_1080p.jpg) |
| LOH 重弹：左膛亮，真实 `update_loh` 进入 `heavy`（windup 0.7s） | [08_loh_heavy_windup](08_loh_heavy_windup.jpg) | [1080p](08_loh_heavy_windup_1080p.jpg) |
| LOH 齐射：右六管全亮，真实 `update_loh` 进入 `burst`（windup 0.9s），六灯 + 环形预警仍在 | [09_loh_burst_windup](09_loh_burst_windup.jpg) | [1080p](09_loh_burst_windup_1080p.jpg) |
| 受击闪白：`hit_flash=0.9` 仍叠在原 `_v06_blit` 上，不变更节点字段 | [10_hit_flash_splitter](10_hit_flash_splitter.jpg) | [1080p](10_hit_flash_splitter_1080p.jpg) |
| 缺图回退：临时把 v09 目录设为不可用并清缓存，LOH 自动退回 v06 旧精英帧 | [11_fallback_v06_loh](11_fallback_v06_loh.jpg) | [1080p](11_fallback_v06_loh_1080p.jpg) |

状态如何触发：

- **SPLITTER**：真实运行时关 `rt_04`。先对母体 `apply_damage(9999)`，只读查验存活 GEN1 = 2；
  再对两个 GEN1 各 `apply_damage(9999)`，查验存活 GEN2 = 4。与正常击杀分裂同一入口，不改节点/判定。
- **GATE**：真实运行时关 `rt_03` 初始双锁；第一次 `battle.cut_edge(lock_edge)` 后 `gate_lock_count=1` 且 gate 仍存活。
  `rt_03` 本身两条锁边剪完后 GATE 会被 GC 移除，因此 0 锁存活图用同一关卡的内存副本，额外加一条
  **非锁**强边 `WARD→GATE` 让 gate 在 0 锁时仍被引用——这是编辑器 `gate_locks` 允许的合法配置，
  只为取得 0 锁外观，不修改正式关卡文件。画面中 `LOCK 0/2 0%` 来自真实 `gate_lock_count`。
- **LOH**：真实运行时关 `rt_05`。把冷却字段置 0 后调用真实 `battle.update_loh(n, 0.001)`，分别进入
  `loh_mode="heavy"` / `"burst"` 与对应 `heavy_windup=0.7/0.9`，再截 windup 画面；不直接写 `loh_mode` 取图。
- **受击/回退**：受击只设既有 `hit_flash`；回退在截图进程内临时把 `_V09_ELITE_DIR` 指向不存在目录并
  `reset_v09_elite_cache()`，`finally` 还原——仓库与运行时代码默认路径未被修改。

## 回归

```powershell
python tools\elite_art_v09_test.py     # ELITE ART V09 OK
python tools\enemy_art_v06_test.py     # ENEMY ART V06 OK
python tools\enemy_v06_test.py         # ENEMY V06 OK
python tools\run_all.py                # ALL TESTS OK（79 个脚本）
```

`elite_art_v09_test.py` 覆盖：1536² RGBA 九帧、rect/order/pivot、与 D 交接表逐项一致的 alpha 边界和
2r 缩放、中心锚点；SPLITTER 代数 / GATE 2/1/0 真实锁数 / LOH idle/heavy/burst 的 `v09_elite_clip`
索引；九帧实际绘制彼此唯一、与旧 v06 帧不同；受击闪白；整目录缺失、越界 rect、坏索引 → 回退旧 v06；
v06 也缺 → 返回 False；恢复后缓存可重新命中新图；WARD/CYCLER/GC_CORE 仍读 v06。

实现仅改 `memory_run/ui/enemy_art.py`（v09 loader / 状态映射 / 回退）、`memory_run/ui/render_world.py`
（一行过时注释）、`tools/enemy_art_v06_test.py`（旧断言同步为 v09 优先+v06 回退索引）、
`tools/elite_art_v09_test.py`（新回归）与 `tools/run_all.py`（注册新回归）。不改 A 的碰撞、时序、
数值、事件或存档，不替换 v06 文件，不新增按键/资源条。

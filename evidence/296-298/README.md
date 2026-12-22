# #296 / #298 表现核验截图

这组图来自合并了 `fix/gate-editor-preview-296` 与 `fix/runner-facing-298` 的本地核验分支；
代码分支另开 PR。截图为 `App(headless=True)` 直接输出（2K 用 scale=1.0，1080p 用 scale=0.75），
没有后期改图。

## 敌人 17 帧 + 关键攻击状态

- [`enemy-states-2k.png`](enemy-states-2k.png)（2560×1440）
- [`enemy-states-1080p.png`](enemy-states-1080p.png)（1920×1080）

同一核验战斗配置，覆盖 RUNNER/BRUTE/MARKSMAN/SHORT 常态与预警帧、RUNNER 冲刺、BRUTE 蓄力与眩晕、
SPLITTER 0/1/2 代、GATE 2/1/0 锁、LOH 待机/重弹/齐射。节点名即抽样状态；GATE 帧由真实的锁边数驱动。
2K 截图用最近邻缩到 1920×1080 后，与原生 1080p 输出逐字节一致。

## 编辑器 GATE 场地预览

- [`editor-gate-preview-2k.png`](editor-gate-preview-2k.png)（2560×1440）
- [`editor-gate-preview-1080p.png`](editor-gate-preview-1080p.png)（1920×1080）

关卡里三个 GATE 的初始 `gate_locks` 数为 2/1/0；预览帧与标签同步，仍是同一套 2/1/0 图集帧。

## 梁文峰三阶段

- 标记： [`boss-phase1-mark-2k.png`](boss-phase1-mark-2k.png) / [`boss-phase1-mark-1080p.png`](boss-phase1-mark-1080p.png)
- 扫描： [`boss-phase2-sweep-2k.png`](boss-phase2-sweep-2k.png) / [`boss-phase2-sweep-1080p.png`](boss-phase2-sweep-1080p.png)
- 压缩： [`boss-phase3-compact-2k.png`](boss-phase3-compact-2k.png) / [`boss-phase3-compact-1080p.png`](boss-phase3-compact-1080p.png)

同样尺寸的 2K 画面缩到 1080p 后与原生 1080p 输出逐字节一致；梁文峰三阶段沿用现有参考高与衣摆锚点。

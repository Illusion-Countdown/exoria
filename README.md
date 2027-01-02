# EXORIA

> **中文完整名（启动页专用）**：《转生成AI娘后，本以为终于摆脱了数据结构，结果睁开眼睛就是一堆野指针和循环引用，明明连人机验证都让我这个AI通过了，凭什么守门的还说我没有访问权限啊？！》*~早知道就以管理员身份运行了！~*

**计算机世界题材 · 单人实时卡牌肉鸽 · pygame-ce · 原生 2560×1440**

[![CI](https://github.com/Illusion-Countdown/RE-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Illusion-Countdown/RE-AI/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![pygame-ce](https://img.shields.io/badge/pygame--ce-2.5%2B-green)
![License](https://img.shields.io/badge/license-MIT-yellow)

把卡牌塞进内存网格，留白就是工作内存；挥手剪断强引用，让整片对象连锁归零。

![EXORIA 归处标题页](screenshots/01_title.png)

> **快速查阅全部游戏内容**：[玩法机制总览 (`docs/GAMEPLAY_CURRENT_OVERVIEW.md`)](docs/GAMEPLAY_CURRENT_OVERVIEW.md) · [卡牌 / 插件 / 事件 / 敌人总图鉴 (`docs/catalog/`)](docs/catalog/README.md) · [世界观设定 (`docs/worldbuilding/`)](docs/worldbuilding/WORLD_OVERVIEW.md)

---

## 画面一览

| 实时引用图战斗 | 第一层 · 运行时层星图 | 第二层 · 应用层星图 |
|---|---|---|
| ![实时引用图战斗](screenshots/02_battle.png) | ![运行时层地图](screenshots/03_map_layer1.png) | ![应用层地图](screenshots/04_map_layer2.png) |

| 整备台与 15 级成长面板 | 林海黑市商店 | 三合一图鉴（敌人 / 卡牌 / 插件） |
|---|---|---|---|
| ![整备界面](screenshots/05_warehouse.png) | ![商店界面](screenshots/06_shop.png) | ![三合一图鉴](screenshots/07_codex.png) |

---

## 游戏简介

`EXORIA` 是一款以**梦幻计算机二次元世界**为背景的单人实时卡牌肉鸽游戏。你将化身 AI 娘穿梭于「运行时层」与「应用层」交织的林海星图，在高速弹幕走位与实时出牌之间，用数据结构的规则拆解整个系统：

- **引用图驱动的实时战斗**：敌人依靠青色 `STRONG` 强引用存活（紫色 `WEAK` 弱引用不计入存活）。挥手施放 `CUT` / `SWEEP` 剪断目标全部强引用入边，无论剩余血量多少都会立刻触发 **GC 垃圾回收** 并级联清空下游子节点；随时可穿插右键 `WRITE` 普攻补伤，且优先剪线 GC **不会产生坏死格**。
- **空间即资源的内存网格构筑**：随身内存页框从 `5×4` 起步（最高可扩至 `7×7`）。放进网格的卡牌组成战内牌堆，剩余健康空格则决定战斗中的工作内存（`WORK`）上限；支持 `R` 旋转排版、同名卡二合一免费合成 `++`、洗回次数成长、边缘拖拽回收与精准修复坏死格。
- **画质即资源**：工作内存占用、坏死格积累与特定敌人技能都会拉低画面渲染清晰度（`QUAL`）。画质低于 `75%` 时触发低画质增伤爆发，但画质归零持续过久会引发渲染崩溃——在清晰与失真之间走钢丝，正是本作独有的风险收益博弈。
- **双层 60 节点程序化 Git 分支远征**：每局按随机种子生成零交叉三主线分支地图，串联实时战斗、非战斗试炼、三色林海事件（天青奇遇 / 翠绿补给 / 绯紫高危异变逆转）、黑市商店、`MERGE` 跨线合桥、`REVERT` 单步回退、稀缺 `REF` 战中原地免死，以及随机轮换中 Boss 与两层固定守卫。

---

## 当前已实装内容总览

| 模块 | 已实装内容 |
|---|---|
| **林海远征（主模式）** | 两层完整 60 节点远征流程（第一层**运行时层** → 固定守卫 **Gemini · ！？极其猫？！** → 第二层**应用层** → 终局守卫 **深潜清算官 · 梁文峰** 三阶段清算）；每局程序化生成零交叉三主线分支地图，支持 `MERGE` 跨线合桥、`REVERT` 单步回退、`REF` 原地免死（开局自带 1 枚）、事件中途保存续玩与普通/终局胜利结算演出 |
| **自机角色** | 可选 **DeepSeek**（人类转生接管意识 · 专属特性「深度思考」小蓝鲸自动充能冲撞）与 **Claude**（原生 AI 娘同伴 · 专属特性「未完待续」连招续写副本） |
| **卡牌与四大构筑流派** | **24 张手牌**，覆盖**断链回收 / 超频直写 / 降质爆发 / 护盾控场**四大流派，全员实装 `++` 升级形态；开局 5 抽 3 选 2 自主起手，战内支持 3–5 张弧形手牌与洗回复用 |
| **全自动插件系统** | **35 枚插件芯片**（含四大流派联动芯、6 枚高肉鸽维度扩展芯，以及三件套自动合成神装 `守护进程`），全部战斗插件全自动触发；初始 3 槽可扩容，支持背包与插件栏自由拖拽及边缘回收 |
| **15 级成长体系** | 8 维基础属性统一采用 `Lv.15` 等级制成长（算力攻击 / 暴击率 / 暴击伤害 / 生命上限 / 算力上限 / 内存回复速度 / 移动速度 / 洗回次数），整备面板同步显示当前等级与生效数值 |
| **敌人、中 Boss 与试炼关** | **28 种图鉴敌人与守卫**；4 位中 Boss（引用风暴·溢出者 / 回收核心 / 九宫门禁·验证码主宰 / 毒舌刺头·Grok）每局随机分布到两层中 Boss 节点，并穿插躲避弹幕、信标解密等非战斗特殊试炼关 |
| **林海事件与黑市商店** | **44 篇 AVG 奇遇** + **18 个补给模板** + **6 个高危异变事件**（含 25%–30%+ 逆转暴击机制，化险为夷反爆顶级强化）；黑市商店初始 4 槽可扩至 8 槽，支持刷新补满货架、买后自动跳转整备台装配 |
| **新手教学、图鉴与设置** | **4 课独立 DeepSeek 新手教学层**（聚光灯分步实操 + 局外全流程图文速览卡）；**三合一图鉴**（敌人 / 卡牌 / 插件）、**16 词条渐进式《系统教学手册》**、统一「撕毁/移除」弹窗提示、以及支持音量/亮度/显示模式/冲刺键位自定义的**设置页** |

---

## 快速开始

### 运行环境

- Windows 10 / 11（主要开发与测试平台）
- Python 3.10+
- `pygame-ce` 2.5+

### 安装与启动

```bat
python -m pip install -r requirements.txt
python run.py
```

或直接双击仓库根目录的 `start.bat`（`gameStart.bat` 等效）。

### 启动参数

游戏采用原生 **2560×1440** 逻辑坐标基准；1080p 屏幕按 `0.75` 等比整画布缩放。

```bat
python run.py                                  # 默认全屏启动（F11 切换全屏/窗口）
python run.py --windowed                       # 2560×1440 窗口模式
python run.py --windowed --resolution 1080p    # 1920×1080 窗口模式
python run.py --editor                         # 打开内置关卡编辑器
python run.py --shots                          # 无头模式生成预览截图
```

---

## 基础操作

| 输入 | 作用 |
|---|---|
| `WASD` / 方向键 | 移动 |
| `E`（可在设置页改为 `Left Shift` / `Space`） | 朝鼠标方向无敌冲刺 |
| `鼠标左键`（拖拽 / 点击） | 划过引用线施放 `CUT`；拖放手牌到目标或战场释放；整备页拖拽排布卡牌与插件 |
| `鼠标右键` | `WRITE` 普攻（不消耗手牌与 `WORK`） |
| 按住 `鼠标中键` | 时间减速（消耗 `FOCUS`） |
| `1–5`（含小键盘） / 鼠标滚轮 / `Space` | 选中或切换手牌 |
| `G` | 弃牌重抽 |
| `Q` | Claude 专属：选中「续写」副本牌 |
| `R`（整备界面） | 旋转当前拖拽中的卡牌方向 |
| `H` | 打开《系统教学手册》与图鉴 |
| `F11` | 切换全屏 / 窗口模式 |
| `ESC` | 暂停菜单 / 栈式返回上一级 |

---

## 核心循环

```text
2.5D 归处标题页（角色切换 / 新手教学 / 三合一图鉴 / 设置）
  └── 初始 5 抽 3 选 2 → 双层 60 节点 Git 分支林海地图
        ├── 战斗节点 / 非战斗试炼 → 剪线 GC / 控画质 / 实时出牌 → 战后成长与整备
        ├── 林海事件（天青奇遇 / 翠绿补给 / 绯紫高危异变 / 黑市商店）
        └── 随机中 Boss（4 选轮换）→ 层守卫（Gemini 双子 → 终局守卫 梁文峰）
```

---

## 项目结构

```text
run.py                    游戏主入口
memory_run/
  core/                   引用图（Node/Edge/Graph）、卡牌定义、内存网格、手牌、终局契约
  content/                AI 娘、24 张卡牌、28 种敌人图鉴、35 枚插件、两层地图/事件/正式关卡、4 课新手教学
  run/                    局内状态、15 级成长、插件运行时、商店与调优、动态位置缩放、存档、图鉴与手册
  battle/                 实时战斗核心、输入、技能结算、GC、玩家与敌人 AI、中 Boss 与双守卫逻辑
  ui/                     2.5D 标题页、设置页、三合一图鉴、星图地图、AVG 对话、商店、整备台、战斗 HUD 与结算演出
  platform/               音频与底层平台支持
tools/                    90 项自动化回归（run_all.py）与内置关卡编辑器（level_editor.py）
docs/                     玩法总览、卡牌/插件/事件/敌人图鉴、世界观设定与视觉规范
```

### 延伸文档

- 玩法、机制与验收总览：[`docs/GAMEPLAY_CURRENT_OVERVIEW.md`](docs/GAMEPLAY_CURRENT_OVERVIEW.md)
- 全部文档索引：[`docs/README.md`](docs/README.md)
- 卡牌 / 插件 / 事件 / 敌人总图鉴：[`docs/catalog/README.md`](docs/catalog/README.md)
- 世界观简明概览：[`docs/worldbuilding/WORLD_OVERVIEW.md`](docs/worldbuilding/WORLD_OVERVIEW.md) · 完整设定：[`docs/worldbuilding/WORLDBUILDING.md`](docs/worldbuilding/WORLDBUILDING.md)
- 远征界面视觉规范：[`docs/UI_VISUAL_GUIDE.md`](docs/UI_VISUAL_GUIDE.md)

---

## 自动化测试

运行全量 90 项自动化回归测试（无头模式，无需图形界面）：

```bash
python tools/run_all.py
```

覆盖分层架构边界、事件总线、24 张卡牌 / 28 种敌人 / 35 枚插件与战斗结算、两层程序化分支地图、事件 / 补给 / 高危异变 / 商店原子事务、标题 / 教学 / 图鉴 / 整备 / 结算全链路 UX 回归。

---

## 参与贡献与许可证

- 贡献流程与行为准则请阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md) 与 [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md)。
- 本项目以 **MIT License** 开源，详见 [`LICENSE`](LICENSE)。

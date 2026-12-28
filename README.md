# EXORIA

> **中文完整名（启动页专用）**：《转生成AI娘后，本以为终于摆脱了数据结构，结果睁开眼睛就是一堆野指针和循环引用，明明连人机验证都让我这个AI通过了，凭什么守门的还说我没有访问权限啊？！》*~早知道就以管理员身份运行了！~*

**计算机世界题材 · 单人实时卡牌肉鸽 · pygame-ce · 原生 2560×1440**

[![CI](https://github.com/Illusion-Countdown/RE-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Illusion-Countdown/RE-AI/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![pygame-ce](https://img.shields.io/badge/pygame--ce-2.5%2B-green)
![License](https://img.shields.io/badge/license-MIT-yellow)

把卡牌塞进内存网格，留白就是工作内存；挥手剪断强引用，让整片对象连锁归零。

![入口](screenshots/01_entry.png)

> **快速查阅全部游戏内容**：[卡牌 / 插件 / 事件 / 敌人总图鉴 (`docs/catalog/`)](docs/catalog/README.md)

---

## 画面一览

| 初始 5 抽 3 选 2 | 第一层 · 运行时层 | 第二层 · 应用层 |
|---|---|---|
| ![初始选牌](screenshots/02_starter_draft.png) | ![运行时层地图](screenshots/03_map_layer1.png) | ![应用层地图](screenshots/04_map_layer2.png) |

| 整备与道具/插件仓 | 林海黑市商店 |
|---|---|
| ![整备界面](screenshots/05_warehouse.png) | ![商店界面](screenshots/06_shop.png) |

---

## 项目简介

`EXORIA` 是一款以**梦幻计算机二次元世界**为背景的单人实时卡牌肉鸽游戏：

- **引用图驱动的实时战斗**：`refcount` 统计 `STRONG` 强引用入边，归零立刻触发 GC 级联与冲击波；`CUT` 剪线、`LINK` 温和链接停火与 `WRITE` 普攻自由交织。
- **空间即资源的内存网格构筑**：随身内存页框从 `5×4` 起步（最高可扩至 `7×7`），卡牌占用的格数即其内存体积，剩余空格即战斗中的工作内存（Work）上限；支持 `R` 旋转排版、同名卡二合一免费合成 `++` 与冗余卡回收出售。
- **画质即资源**：系统负载、坏死格与主动降档会影响画面渲染清晰度与时间节奏。
- **两层 30 节点 Git 分支林海远征**：每次出发自动随机生成分支路线与遭遇，串联战斗、统一节点事件（奇遇 / 补给 / 惩罚 / 商店）、`MERGE` 分支合并（随机效应池 + 35% 合并冲突）、`REVERT` 单步撤销与层间固定守卫；开局自带 1 枚稀缺 `REF` 免死锚点。

---

## 当前已实现内容总览

| 模块 | 当前已实装状态 |
|---|---|
| **林海远征（主模式）** | 两层完整流程（第一层**运行时层** → 固定守卫 **Gemini 双子形态「极其猫 flash & pro」** → 第二层**应用层** → 固定守卫 **梁文峰 `rt_07` 三阶段清算**）；每层 5 种 30 节点地图布局变体，每局自动随机种子，支持 `MERGE` 跨线合并（随机效应池 + 35% 合并冲突）、`REVERT` 单步撤销、稀缺 `REF` 战中原地免死（开局送 1 枚）与中途存档续玩 |
| **独立新手教学层** | 独立于正式远征的 3 课 **DeepSeek 实战教学层**（首次启动弹窗引导 + 标题页随时重进），手把手演示剪线级联、工作内存出牌与坏格修复 |
| **自机角色** | 当前可选 **DeepSeek**（人类转生接管意识 · 专属特性「深度思考」小蓝鲸自动充能冲撞）与 **Claude**（原生 AI 娘同伴 · 专属特性「未完待续」P/C 连招续写副本） |
| **卡牌与手牌系统** | **16 张手牌**（11 基础牌 + 5 特殊牌），全部实装 `++` 升级形态；战斗内支持 **3–5 张弧形叠放手牌**（`1–5` / 小键盘选牌）与 WORK 不足提示 |
| **插件系统** | **29 枚插件**（28 枚可直接获取 + 守护进程套装合成结果 `SET_DAEMON`），初始 **3 槽**可扩容；支持在插件栏与仓库道具仓之间自由拖拽暂存、拖至屏幕边缘回收换碎片，以及战斗/地图运行层钩子 |
| **敌人与正式关卡** | **23 种公开敌人**（含运行时层普通/精英/小 Boss、应用层弹窗广告组等）+ 两层双守卫 Boss；17 张正式远征关卡 + 完整自定义关卡与内置编辑器 |
| **统一节点事件与商店** | 地图上常规事件（天青）、澄光补给（翠绿）与高危异变（绯紫，25%–30% 逆转暴击免代价爆发顶级强化）统一为菱形「林海事件」图标并防剧透；共 44 篇 AVG 奇遇、18 个补给模板、6 个高危异变事件；商店采用左侧放大字号 NPC 柜台 + 右侧全局统一外形（竖版卡牌 / 八角芯片插件 / 双切角协议胶囊）货架，初始 4 槽可扩至 8 槽，**刷新补满全部货架槽位**，底部支持一键栈式打开整备台 |
| **初始选牌与整备构筑** | 出发前进入独立奖励风格 **5 抽 3 选 2 初始构筑页**（基础牌池 `CUT / STRIKE / SHIELD / SWEEP / HEAL` 随机 3 张自选 2 张，不强制带 `CUT`）；整备界面仓库上限 **4 张**，`REF / MERGE / REVERT` 按件展示于随身道具仓，卡牌 / 插件 / 道具均支持拖至屏幕边缘红光区回收 |
| **图鉴、手册与体验** | **敌人图鉴**（按遭遇解锁）、**渐进式《系统教学手册》**（按遇收录机制，`H` 随时回看）、全场景 `ESC` 暂停/栈式返回（`ESC` 永不直接退出游戏）、层守卫 Boss 登场特写切入、去框化星图背景（一层冷蓝 / 二层暖暮绯紫）与分场景动效 |

完整世界观设定请参阅 [`docs/worldbuilding/WORLD_OVERVIEW.md`](docs/worldbuilding/WORLD_OVERVIEW.md) 与 [`docs/worldbuilding/WORLDBUILDING.md`](docs/worldbuilding/WORLDBUILDING.md)，全部卡牌 / 插件 / 事件 / 敌人总图鉴见 [`docs/catalog/`](docs/catalog/README.md)。

---

## 快速开始

### 运行环境

- Windows 10/11（主要测试与开发平台）
- Python 3.10+
- `pygame-ce` 2.5+

### 安装与启动

```bat
python -m pip install -r requirements.txt
python run.py
```

或直接双击 `start.bat`（`gameStart.bat` 等效）。

### 分辨率与窗口参数

游戏采用原生 **2560×1440** 逻辑坐标基准；1080p 屏幕按 `0.75` 等比整画布缩放。

```bat
python run.py                                  # 默认启动（F11 切换全屏/窗口）
python run.py --windowed                       # 2560×1440 窗口模式
python run.py --windowed --resolution 1080p    # 1920×1080 窗口模式
python run.py --editor                         # 直接打开关卡编辑器
python run.py --shots                          # 无头模式生成预览截图
```

音频设备排查快捷键：`F2` 播放测试和弦，`F3` 循环切换 Windows 音频输出设备。

---

## 基础操作

| 输入 | 作用 |
|---|---|
| `WASD` / 方向键 | 移动 |
| `E` | 朝鼠标方向冲刺 |
| `鼠标左键`（拖拽 / 点击） | 划过引用线施放 `CUT`；拖放手牌到目标或战场释放；整备页拖拽排布卡牌 |
| `鼠标右键` | `WRITE` 普攻（不耗卡） |
| 按住 `鼠标中键` | 时间减速（消耗 FOCUS） |
| `1–5`（含小键盘） / `Shift` / `Space` | 选中对应手牌 / 切换上、下一张手牌 |
| `Q` | Claude 专属：选中「续写」副本牌 |
| `R`（整备界面） | 旋转当前拖拽中的卡牌方向 |
| `H` | 打开《系统教学手册》 |
| `ESC` | 暂停菜单 / 返回上一级 |

---

## 核心循环

```text
标题 / 新手教学 → 林海远征入口 → Git 分支林海地图（30 节点 × 两层）
                                    ├── 战斗节点 → 抽牌 / 改引用图 / GC 级联 → 战后整备
                                    ├── 林海事件（奇遇 / 补给 / 惩罚 / 商店，随位置动态缩放）
                                    └── 层间固定守卫（第一层 Gemini 双子 → 第二层 梁文峰）
```

关键机制摘要：

- **引用与 GC**：`refcount` 仅计 `STRONG` 入边，归零立刻 GC 并释放范围冲击波（先清子节点可缩小冲击波）；`WEAK` 边不计 `refcount`。
- **内存网格与工作内存**：初始 `5×4` 页框，未占用的健康空格即工作内存上限（默认每 9 秒恢复 1 点，可通过商店系统调优、事件与插件进一步强化）。
- **整备构筑**：随时在地图左下角打开整备界面，拖拽排布卡牌、`R` 旋转方向、同名卡互拖免费合成 `++`、出售冗余旧牌或管理插件栏。

---

## 代码结构

```text
run.py                    游戏主入口
memory_run/
  core/                   引用图（Node/Edge/Graph）、卡牌、内存网格、手牌、最终契约
  content/                AI 娘、16 张卡牌、23 种敌人、26 枚插件、两层地图与事件/关卡数据、新手教学层
  run/                    局内状态、插件运行时、商店与系统调优、动态位置缩放、存档、图鉴与教学手册
  battle/                 实时战斗核心、输入、技能结算、GC、玩家与敌人 AI、双子与终局 Boss 逻辑
  ui/                     主状态机、入口、地图、AVG 对话与事件房、商店、整备仓库、战斗 HUD 与特效
  platform/               程序化音频合成
tools/                    85 项自动化回归（run_all.py）与内置关卡编辑器（level_editor.py）
docs/                     开发规范、世界观总设定（worldbuilding/）、玩法与关卡规划文档
```

文档索引：[`docs/README.md`](docs/README.md) · 开发与分层规范：[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) · 战斗事件契约：[`docs/BATTLE_EVENTS.md`](docs/BATTLE_EVENTS.md) · 协作规范：[`docs/COLLABORATION.md`](docs/COLLABORATION.md)

---

## 自动化测试

运行全量 85 项回归测试：

```bash
python tools/run_all.py
```

覆盖分层架构边界、事件总线、卡牌/敌人/插件内容与战斗结算、两层 30 节点地图生成、事件/奖励/惩罚与商店原子事务、入口/标题/教学/图鉴/悬浮提示与全链路 UX 回归。

---

## 参与贡献与许可证

- 贡献流程请阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md)、[`docs/COLLABORATION.md`](docs/COLLABORATION.md) 与 [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md)。
- 代码以 **MIT License** 发布，见 [`LICENSE`](LICENSE)。

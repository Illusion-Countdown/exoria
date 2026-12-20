# 悬垂：内存远征 / DANGLING RUN

**单人实时卡牌肉鸽 · pygame-ce · 原生 2560×1440 · 全程序化美术与音频**

[![CI](https://github.com/Illusion-Countdown/RE-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Illusion-Countdown/RE-AI/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![pygame-ce](https://img.shields.io/badge/pygame--ce-2.5%2B-green)
![License](https://img.shields.io/badge/license-MIT-yellow)

把卡组塞进网格，留白就是工作内存。剪断引用，让整片对象归零。

![战斗](screenshots/03_battle.png)

---

## 项目是什么

一个**算法题材的单人实时卡牌肉鸽原型**：

- 用 `refcount` 和引用图驱动战斗
- 卡牌是网格里的实体，占格数就是内存占用
- 画质是资源，剪线、放牌、坏死都会让画面逐步“渲染崩溃”
- 当前是**自定义关卡精简版**：16 张手牌（11 基础牌 + 5 特殊牌）、23 种敌人（含普通/精英/小BOSS 与应用层 v0.8 单位）、17 张可编辑关卡
- 关卡由 `tools/level_editor.py` 编辑，商店/整备代码保留但暂不接入口

当前阶段：**内容精简 / 自定义关卡 Alpha**。目标不是做完整商业游戏，而是把“引用图 + 卡牌 + 资源”的核心循环打磨到可玩、可扩展、可协作。

## 项目不是什么

- ❌ 不做联机 / 匹配 / 服务器
- ❌ 不做移动端 / Web 端 / 多平台商店
- ❌ 不引入外部商业素材
- ❌ 不追求 3A 演出或写实美术
- ❌ 不在当前阶段做 Mod 系统、创意工坊、账号系统

如果未来范围变化，会先更新 `ROADMAP.md` 和本 README。

---

## 现在能玩什么

> 当前只有自定义关卡，不是最终关卡；旧 5 区 18 战已经删除。

| 类别 | 内容 |
|---|---:|
| 自定义关卡 | 1 张示例，可继续添加 |
| 卡牌 | 16 张（基础 11 + 特殊 5），可重复、可不选 |
| 普通敌人 | 10 种 |
| 精英敌人 | 3 种 |
| Boss 实体 | 2 种（`GC_CORE` 可击杀；`REFSTORM` 引用风暴·溢出者为运行时 e7 内部区 Boss） |
| AI 娘 | 4 名设定，当前可选 DeepSeek / Claude |
| 商店/整备 | 代码保留，暂不接入口 |
| 振刀 | 已删除 |

完整内容表见 [`docs/CONTENT.md`](docs/CONTENT.md)。关卡编辑见 [`tools/level_editor.py`](tools/level_editor.py)。

---

## 快速开始

### 环境

- Windows 10/11（主要测试平台）
- Python 3.10+
- pygame-ce

### 安装与运行

```bat
python -m pip install -r requirements.txt
python run.py
```

或双击 `start.bat`（`gameStart.bat` 也保留，内容相同）。

默认无边框全屏（2K 屏 1:1，1080p 屏自动 0.75 等比）。窗口模式：

```bat
python run.py --windowed                      # 2560×1440 窗口
python run.py --windowed --resolution 1080p   # 1920×1080 窗口（0.75）
```

游戏使用原生 2560×1440 逻辑坐标；1080p 按 0.75 整画布等比缩放，角色和 UI 使用同一套高清源，不维护第二套布局。全屏按 16:9 等比缩放居中，两侧/上下留黑边，不拉伸；缩放使用最近邻。DeepSeek 的战斗角色逻辑高度 205px（1080p 下约 154px）。完整契约见 [`docs/2K_MIGRATION.md`](docs/2K_MIGRATION.md)。

无边框全屏是默认行为（`--fullscreen` 保留为兼容参数）：

```bat
python run.py
```

默认窗口模式，避免切换桌面分辨率影响其他窗口；F11 可随时切换。

无头生成截图：

```bat
python run.py --shots
```

### 关卡编辑

```bash
python run.py --editor
```

游戏内也可以从“选择自定义关卡”界面点“编辑当前关卡”，使用类似 Minecraft 的快捷栏和背包：

- `1-9` 选择快捷栏；
- `E` 打开敌人背包，点击一种敌人放进当前快捷栏；
- 左键放置，右键删除；
- `Tab` 切换放置/连边，`R` 切换 `STRONG/WEAK`；
- `[` / `]` 切换波次，顶部 `+波/-波` 新增/删除后续波次；
- `Ctrl+S` 保存。

也可以直接运行 `python tools/level_editor.py`。

如果音频设备异常：

- `F2`：播放测试和弦
- `F3`：循环切换 Windows 输出设备

---

## 操作

| 输入 | 作用 |
|---|---|
| WASD / 方向键 | 移动 |
| E | 朝鼠标方向冲刺 |
| SHIFT | 切换到上一张手牌（同 C） |
| 按住鼠标中键 | 时间减速，消耗 FOCUS |
| 1 / 2 / 3 | 选择对应手牌 |
| SHIFT | 切换到上一张手牌 |
| SPACE | 切换到下一张手牌 |
| 左键拖拽 | 按住手牌拖到边/对象/区域，松手使用；整备界面按住卡拖进网格 |
| 自身 / 修复卡 | 左键点击战场任意处释放（ECC、压缩等） |
| 鼠标左键划线 | CUT：按住划过引用线，松手剪断 |
| 右键 | WRITE：朝鼠标方向攻击，不耗卡 |
| ESC | 暂停 |

---

## 核心循环

```text
选关 → 自由选卡 → 进入战场 → 抽牌 → 用卡改图 → 引用归零 / GC 级联
                                      ↓
                                  清空敌人 → 结算
```

关键规则：

- `refcount` 只数 STRONG 入边；归零立刻 GC。
- WEAK 边不计 refcount；CUT 只对 STRONG 边生效。
- CUT 按住左键划路径，基础剪第 1 条边；SWEEP 可一次剪多条。
- 所有 GC 都会释放冲击波：当前子树越大、越深，范围越大；先清子节点能缩小冲击波。
- 手牌固定 3 张：初始抽 3 张，默认选中中间一张并进入瞄准。
- 每用 1 张抽 1 张，牌堆空后不再抽牌。
- 画质 = 资源：负载、工作内存、坏死格都会压低画质。
- 最低画质只保留约 11% 世界像素，HUD 保持清晰。
- 当前自定义关卡没有通关奖励；商店/整备代码保留，但暂不接入口。
- 振刀/`PARRY` 机制已删除。

---

## 代码结构

```text
run.py
memory_run/
  core/          Node / Edge / Graph / Card / Grid / Hand
  content/       AI 娘、卡牌、23 种敌人、自定义关卡 JSON
  run/           单局状态、经济/商店代码（暂不接入口）
  battle/        core / input / actions / gc / player / enemies
  ui/            app / render_* / screens / deckui / fx
  platform/      程序化音频
tools/           架构/关卡/流程/音频回归、level_editor
```

文档总索引：

- [`docs/README.md`](docs/README.md)

代码结构、文件所有权、分工与接口、事件总线：

- [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md)

战斗事件 payload 契约：

- [`docs/BATTLE_EVENTS.md`](docs/BATTLE_EVENTS.md)

多角色如何拆父/子 Issue、互相提需求、`@lead` 边界：

- [`docs/COLLABORATION.md`](docs/COLLABORATION.md)

新增功能如何提需求：

- [`docs/FEATURE_REQUESTS.md`](docs/FEATURE_REQUESTS.md)

---

## 测试

```bash
python tools/run_all.py
```

包含：

- 分层依赖检查
- 事件总线与战斗反馈
- 自定义关卡格式
- 标题 → 选关 → 选卡 → 战斗
- 示例关卡清场
- 音频与音效 cue

单独运行示例：

```bash
python tools/content_test.py
python tools/flow_test.py
python tools/rooms_test.py
python tools/level_editor.py --check
```

---

## 参与贡献

1. 先看 [`CONTRIBUTING.md`](CONTRIBUTING.md) 和 [`ROADMAP.md`](ROADMAP.md)。
2. 新功能先开 Issue；多角色需求按 [`docs/COLLABORATION.md`](docs/COLLABORATION.md) 拆父/子 Issue，不要直接写大 PR。
3. Bug 请附 `crash.log`、复现步骤、系统和 Python/pygame 版本。
4. PR 必须说明改了什么、怎么测、影响哪些文件。
5. 遵守 [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md)。

安全漏洞请走私密渠道，见 [`SECURITY.md`](SECURITY.md)。

---

## 路线图

当前与下一阶段目标见 [`ROADMAP.md`](ROADMAP.md)。

近期重点：

- 补齐内容校验、种子回归、性能基线
- 继续拆 `screens` / `runstate`，降低多人冲突
- 新区域、新卡、新敌人

---

## 许可证

代码以 **MIT License** 发布，见 [`LICENSE`](LICENSE)。

项目不使用外部商业图片/音频；所有美术与音效由代码生成。第三方库的许可证见依赖本身。

---

## 致谢

- `DANGLING`：引用图、几何怪物、标题/结局图的表现语言
- `asymptote`：程序化合成音频层与慢放思路
- pygame-ce 与所有贡献者

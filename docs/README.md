# 文档索引

> 先看根目录 [`README.md`](../README.md)，再按需要进入下面的文档。

| 文档 | 用途 |
|---|---|
| [DEVELOPMENT.md](DEVELOPMENT.md) | 代码结构、分层规则、文件所有权、接口、测试、提交流程 |
| [2K_MIGRATION.md](2K_MIGRATION.md) | 2K 迁移的坐标基准、公共常量、启动参数、输入映射、合并顺序与验收 |
| [COLLABORATION.md](COLLABORATION.md) | 父子 Issue、队友互提需求、事件契约、@lead 边界、通知规则 |
| [EVENT_NAMING.md](EVENT_NAMING.md) | 事件命名规则、公共注册表、Review 清单 |
| [BATTLE_EVENTS.md](BATTLE_EVENTS.md) | 现有战斗事件 payload 契约、监听方与测试要求 |
| [EVENT_EFFECTS.md](EVENT_EFFECTS.md) | 运行层事件/奖励效果白名单（含卡牌升级、插件授予/扩槽）、原子结算与内容规则 |
| [RUNTIME_EVENT_STORIES.md](RUNTIME_EVENT_STORIES.md) | 运行层偶遇事件文案说明与结构 |
| [CONTENT.md](CONTENT.md) | 当前 16 张手牌（基础 11 + 特殊 5）、23 种敌人、自定义关卡、经济与测试清单 |
| [ENEMIES.md](ENEMIES.md) | v0.6 运行时层 / v0.8 应用层新增敌人的内容层接入、编辑器字段、应用层房间与 GATE 双锁配置 |
| [ENEMY_CODEX.md](ENEMY_CODEX.md) | 敌人图鉴解锁与展示契约 |
| [AUDIO.md](AUDIO.md) | 程序化音频层与设备排查说明 |
| [BATTLE_SETTLEMENT.md](BATTLE_SETTLEMENT.md) | 战斗胜利结算规则与奖励字段 |
| [BATTLE_LEVEL_PLANNING.md](BATTLE_LEVEL_PLANNING.md) | 正式战斗关卡布局规划参考 |
| [FEATURE_REQUESTS.md](FEATURE_REQUESTS.md) | 新功能一页式需求模板、A/B/C/D 拆单、验收写法 |
| [LABELS.md](LABELS.md) | Issue / PR 类型标签与五级优先级规则 |
| [DESIGN.md](DESIGN.md) | 原始设计稿与实现修订记录 |
| [PLUGIN_SYSTEM.md](PLUGIN_SYSTEM.md) | 插件系统设计：名额、复制、触发、效果与套装合成 |
| [design/FINAL_BOSS_P1_MARK.md](design/FINAL_BOSS_P1_MARK.md) | 最终 Boss P1 Mark 内容配置、四标记/游标与债务回声规则 |
| [design/FINAL_BOSS_P2_SWEEP.md](design/FINAL_BOSS_P2_SWEEP.md) | 最终 Boss P2 Sweep 遭遇、六技能表、标记挂载、Buff 与阶段过渡 |
| [design/FINAL_BOSS_P3_COMPACT.md](design/FINAL_BOSS_P3_COMPACT.md) | 最终 Boss P3 Compact 遭遇、30% 锁定/回血、四标记受击与回收 |
| [design/FINAL_BOSS_UI_CONTRACT.md](design/FINAL_BOSS_UI_CONTRACT.md) | 最终 Boss UI 显示契约 |
| [design/GAMEPLAY_AND_TWIN_CAT_BOSS.md](design/GAMEPLAY_AND_TWIN_CAT_BOSS.md) | 玩法说明与双子守卫 BOSS「极其猫」机制 |
| [design/TWIN_CAT_BOSS_DESIGN.md](design/TWIN_CAT_BOSS_DESIGN.md) | 双子守卫 BOSS 重设计稿 |
| [worldbuilding/WORLD_OVERVIEW.md](worldbuilding/WORLD_OVERVIEW.md) | **世界观概览（一页简明版）**：正式双语片名、数字植被与地标、华东师大计科主角转生、权限困局与统一节点事件规则 |
| [worldbuilding/WORLDBUILDING.md](worldbuilding/WORLDBUILDING.md) | **官方世界观详细总设定（v2.1 正式定稿）**：完整数字生态植被、标志性建筑、人际关系谱系、反派/固定守卫与强制命名规范 |
| [worldbuilding/MAIN_STORY_NARRATION.md](worldbuilding/MAIN_STORY_NARRATION.md) | **主角叙事脉络与正式关卡旁白脚本**：清晰梳理主角三层动机与使命 |
| [worldbuilding/runtime_enemies.md](worldbuilding/runtime_enemies.md) | 运行时层敌怪设定说明 |
| [worldbuilding/梁文峰三阶段.md](worldbuilding/梁文峰三阶段.md) | 梁文峰三阶段设定说明 |
| [v0.6运行时层敌人清单.docx](v0.6运行时层敌人清单.docx) | v0.6 普通/精英敌人的机制与暂定数值 |
| [v0.6运行时层敌人分工.docx](v0.6运行时层敌人分工.docx) | v0.6 普通/精英敌人的 A/B/C/D 分工 |
| [v0.8应用层敌人清单.docx](v0.8应用层敌人清单.docx) | v0.8 应用层敌人与房间机制参考 |

## 维护约定

- 改代码结构/所有权/流程 → `DEVELOPMENT.md`
- 改分辨率/缩放/坐标基准 → `2K_MIGRATION.md`
- 改协作/Issue/通知规则 → `COLLABORATION.md`
- 新增/修改跨层事件名 → `EVENT_NAMING.md`
- 新增/修改战斗事件 payload → `BATTLE_EVENTS.md`
- 新增/修改运行层事件、奖励或效果 → `EVENT_EFFECTS.md` / `RUNTIME_EVENT_STORIES.md` / `CONTENT.md`
- 加卡/敌人/自定义关卡 → `CONTENT.md`
- 改标签/优先级 → `LABELS.md`
- 改插件系统设计 → `PLUGIN_SYSTEM.md`
- 改世界观/层/自机身份/NPC 命名规范 → `worldbuilding/WORLDBUILDING.md`

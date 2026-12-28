# EXORIA 美术资产补充与接入清单

> **统一原则**
> - **不需要重画**：卡牌卡面、插件芯片、UI 按钮（现有程序化矢量与玻璃 UI 已定型，2K/1080p 清晰度极佳）。
> - **画风基准**：对齐现有 `assets/deepseek/portrait.png` 与 `assets/claude/portrait.png`（二次元日系赛璐璐/轻厚涂，科技感与奇幻温馨感并重）。
> - **世界观基准**：参见 `docs/worldbuilding/WORLDBUILDING.md` —— 底层生物偏机械/抽象概念，中阶半具象，高阶（AI 娘 / 层守卫）为人形或萌娘形态。

---

## P0：最高优先级（做完立刻显著提升画面与代入感）

| 序号 | 资产名称 | 画面内容与风格描述 | 规格与格式 | 建议存放路径 | 代码接入位置 |
|---|---|---|---|---|---|
| **P0-1** | **商店店主立绘 · 巴菲**（缓冲区） | 帧率缓冲馆主理，温柔干练的吧台调饮师，带蓝/琥珀色流动数据流围裙或微光装饰；半身正面微侧 | `768×1024` 透明底 PNG | `assets/npcs/shop_bafei.png` | `memory_run/ui/shopui.py` `_draw_npc_counter()`（替换当前金色几何剪影舞台） |
| **P0-2** | **商店店主立绘 · 哈希**（哈希表） | 键值典藏师，神秘狡黠的典藏商气质，配饰含悬浮键值对铭牌/光丝钥匙串；半身立绘 | `768×1024` 透明底 PNG | `assets/npcs/shop_hash.png` | `memory_run/ui/shopui.py` `_draw_npc_counter()`（按 `session.npc["name"]` 自动匹配） |
| **P0-3** | **第一层守卫 Boss 登场特写 · Gemini 双子猫** | Flash（电光青）与 Pro（琥珀金）双子萌娘并肩压迫感半身特写，动态感强 | `1024×1024` 透明底 PNG | `assets/bosses/intro_twin_cat.png` | `memory_run/ui/boss_intro.py` `BossIntroCutIn`（替换当前放大的战斗小图） |
| **P0-4** | **第二层守卫 Boss 登场特写 · 梁文峰** | 终审官半身压迫感特写，正直冷峻、周身环绕金色/紫红 Mark-Sweep 审定光环 | `1024×1024` 透明底 PNG | `assets/bosses/intro_liang.png` | `memory_run/ui/boss_intro.py` `BossIntroCutIn` |

---

## P1：核心叙事与门面提升（丰富事件 AVG 与启动第一印象）

| 序号 | 资产名称 | 画面内容与风格描述 | 规格与格式 | 建议存放路径 | 代码接入位置 |
|---|---|---|---|---|---|
| **P1-1** | **启动封面主视觉图** | 横版主视觉：DeepSeek 元气/略带惊慌地面向漫天野指针与循环引用光丝；上方留出中文全名《转生成AI娘后……》排版空间 | `2560×1440` JPG/PNG | `assets/menu/splash_cover.jpg` | `memory_run/ui/app.py` `ev_boot` / 启动画面渲染 |
| **P1-2** | **事件 NPC · 迪巴格**（断点调试） | 断点巡检官，深蓝风衣 + 红色断点徽章/单边调试目镜，沉稳可靠 | `768×1024` 透明底 PNG | `assets/npcs/npc_dibage.png` | `memory_run/ui/runtime_rooms.py` `_draw_stage_characters()` |
| **P1-3** | **事件 NPC · 布隆**（布隆过滤器） | 概率星象师，星轨披肩 + 占卜棱镜，神秘优雅 | `768×1024` 透明底 PNG | `assets/npcs/npc_bloom.png` | `memory_run/ui/runtime_rooms.py` `_draw_stage_characters()` |
| **P1-4** | **事件 NPC · 阿帕**（热补丁） | 热更织码师，手持光丝缝针/便携终端，干练工匠感 | `768×1024` 透明底 PNG | `assets/npcs/npc_apa.png` | `memory_run/ui/runtime_rooms.py` `_draw_stage_characters()` |
| **P1-5** | **客串原生 AI 娘（Grok / MiniMax / Qwen）** | 延续 DeepSeek/Claude 的萌娘规格，各 1 张半身立绘（Grok 叛逆张扬 / MiniMax 商业精英 / Qwen 温润学者） | `768×1024` 透明底 PNG | `assets/npcs/ai_grok.png`<br>`assets/npcs/ai_minimax.png`<br>`assets/npcs/ai_qwen.png` | `memory_run/ui/runtime_rooms.py` + `memory_run/content/events/events.json` / `events_layer2.json` |

---

## P2：场景氛围与敌怪生态补强（锦上添花）

| 序号 | 资产名称 | 画面内容与风格描述 | 规格与格式 | 建议存放路径 | 代码接入位置 |
|---|---|---|---|---|---|
| **P2-1** | **事件 AVG 氛围底图（3~4 张）** | 低饱和度、带柔和景深虚化的横版场景图：① 林海分支栈道 ② 内存群岛夜景 ③ 帧率缓冲馆内景 ④ 红黑树小径 | `2560×1440` JPG | `assets/events/bg_wilds.jpg`<br>`assets/events/bg_memory.jpg`<br>`assets/events/bg_cafe.jpg`<br>`assets/events/bg_rbtree.jpg` | `memory_run/ui/runtime_rooms.py` 事件页底层背景 |
| **P2-2** | **区段小 Boss 特写 · 引用风暴（REFSTORM）** | 失控的发光引用光丝旋涡核心，高能量压迫感 | `1024×1024` 透明底 PNG | `assets/bosses/intro_refstorm.png` | `memory_run/ui/boss_intro.py` `BossIntroCutIn` |
| **P2-3** | **第二层应用怪外观升级（弹窗广告组等）** | 非人形计算机生物：霓虹悬浮广告牌、带关不掉 `×` 的折纸弹窗妖精等，突出与一层底层机械怪的生态差异 | 按现有 `v06 / v09` 图集规格（透明底 PNG） | `assets/enemies/` 对应图集目录 | `memory_run/ui/enemy_art_v06.py` / `memory_run/ui/application_ui.py` |
| **P2-4** | **战斗场地极淡无缝暗纹地板（2 张）** | 一层：冷蓝电路/星轨暗纹；二层：暖紫应用窗口网格暗纹。**必须极暗、低对比度**，绝不干扰弹幕和引用线可读性 | `512×512` 无缝平铺 PNG | `assets/maps/floor_runtime.png`<br>`assets/maps/floor_application.png` | `memory_run/ui/render_world.py` 战斗背景绘制 |

---

## 交付验收自检

1. **透明底与留白**：所有立绘 PNG 边缘干净无白边，人物主体居中偏下，脚部/腰部自然裁切，方便直接贴合舞台底线。
2. **亮暗控制**：场景底图与地板暗纹整体亮度偏低，不抢夺前景白色文字、青/金色引用线与敌方弹幕的对比度。
3. **接入验证**：每替换或新增一组素材后，运行 `python tools/run_all.py` 确认无加载报错即可。

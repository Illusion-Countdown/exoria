# -*- coding: utf-8 -*-
"""渐进式《系统教学手册》静态目录（仅纯数据，不依赖 battle / ui / run）。

设计原则（类原神式按遇收录）：
- 玩家首次接触某个新机制时，由运行时自动将其纳入手册并弹出非阻塞提示；
- 未遇到的机制不提前显示在手册列表中，避免剧透与信息过载；
- 已收录词条永久保存（save/manual.json），随时可通过暂停菜单或按 H 回看。
"""
from dataclasses import dataclass

MANUAL_VERSION = 1


@dataclass(frozen=True)
class ManualEntry:
    id: str
    title: str
    en: str
    category: str
    summary: str
    points: tuple
    keys: tuple
    diagram: str


MANUAL_ENTRIES = (
    ManualEntry(
        id="REFCOUNT_CUT",
        title="引用计数与剪断",
        en="REFCOUNT & CUT",
        category="核心战斗",
        summary="战场是一张实时内存引用图：敌人的存活依赖指向它的 STRONG 强引用边。",
        points=(
            "只有青色 STRONG 强引用边计入 refcount；紫色 WEAK 弱引用边不计入。",
            "选中「单剪」等剪线牌后，按住鼠标左键划过强引用边并松手即可剪断。",
            "当一名敌人的 STRONG 入边全部归零时，会立刻触发 GC 垃圾回收并将其清除。",
            "右键 WRITE 会朝鼠标方向发射写入攻击，不消耗手牌与工作内存。",
        ),
        keys=("左键划线  剪断强引用", "右键  WRITE 写入普攻", "1-5 / 滚轮  切换手牌"),
        diagram="refcount",
    ),
    ManualEntry(
        id="GC_CASCADE",
        title="垃圾回收与级联冲击波",
        en="GC CASCADE",
        category="核心战斗",
        summary="剪断上游核心节点的引用，可以让下游整片依赖子树一并归零回收。",
        points=(
            "任意节点被 GC 清除时，都会释放一次 GC 冲击波；子树越大越深，冲击波范围越广。",
            "若先清理外围子节点，可缩小后续主节点的冲击波威胁，灵活控制战场风险。",
            "部分重型目标（如大对象 LOH 或固定锚点）无法直接靠剪线清除，需要配合伤害或先解前置机制。",
        ),
        keys=("先断父引用  触发连锁 GC", "观察节点连线方向  预判冲击波"),
        diagram="gc",
    ),
    ManualEntry(
        id="MEMORY_WORK",
        title="随身页框阵列与工作内存",
        en="PAGE FRAME & WORK",
        category="内存资源",
        summary="AI 娘的指令封片编入随身页框阵列（内存网格），而覆满青蓝光苔的空闲页框实时析出战斗工作内存（WORK）。",
        points=(
            "每枚指令封片占据固定连续页框（1×1、1×2 等）；编入越满，留白越少，可用 WORK 越紧——留白本身即算力。",
            "打出指令封片会占用对应点数的 WORK，随后随系统时钟自动逐格释放恢复。",
            "坏死页（红色叉格）是碳化失活的页框，既不能装封片也不再析出 WORK；可用纠错码 ECC、黑市维修或阿帕热修恢复。",
        ),
        keys=("右侧 HUD  查看 WORK 与坏死页", "G 键  刷新前台寄存器重抽"),
        diagram="grid",
    ),
    ManualEntry(
        id="QUALITY_CRASH",
        title="画质资源与渲染崩溃",
        en="QUALITY & CRASH",
        category="内存资源",
        summary="画面清晰度本身就是你的战略资源：高负载、坏死格与特定敌人会持续拉低画质。",
        points=(
            "当前 WORK 占用越高、坏死格越多，战场画质越低，画面会逐步进入像素化降采样。",
            "画质低于 75% 时会触发低画质增伤加成（风险与输出并存）；但画质归零持续超过 0.8 秒将进入「渲染崩溃」并持续掉血。",
            "使用「纠错码 ECC」或控制 WORK 释放节奏，可以迅速把画质拉回安全区间。",
        ),
        keys=("右上 QUAL 条  监控当前画质", "ECC 纠错码  净化污染并修坏死格"),
        diagram="quality",
    ),
    ManualEntry(
        id="DASH_FOCUS",
        title="冲刺无敌与专注慢放",
        en="DASH & FOCUS",
        category="核心战斗",
        summary="面对密集弹幕与精准划线时机，善用冲刺与时间减速是存活的关键。",
        points=(
            "按 E 键朝鼠标方向短距离冲刺，冲刺瞬间附带短暂无敌帧，可用来穿过敌方弹幕。",
            "按住鼠标中键消耗右下角 FOCUS 条进入时间减速，方便从容观察引用线并精准划线剪断。",
            "移动（WASD / 方向键）在冲刺与慢放期间依然灵敏响应。",
        ),
        keys=("WASD / 方向键  移动", "E  向鼠标方向冲刺", "按住鼠标中键  时间减速"),
        diagram="dash",
    ),
    ManualEntry(
        id="MAP_GIT_NAV",
        title="Git 远征分支与节点",
        en="GIT BRANCH MAP",
        category="远征地图",
        summary="整场远征是一张 15 列 30 节点的 Git 提交分支图，你需要规划通往守卫的最佳路线。",
        points=(
            "拖动地图空白处或按住中键可自由平移，滚轮缩放，按 F 快速回到当前 HEAD 位置。",
            "节点包含：战斗、区段首领、偶遇事件、纯收益补给房、黑市商店、系统惩罚房与终点守卫。",
            "点击任意节点会在右侧以浮层展开详情（不会挤压地图），点击「进入」推进 HEAD。",
        ),
        keys=("左键/中键拖拽  平移地图", "滚轮  缩放", "F  聚焦当前 HEAD", "Tab  图例浮层"),
        diagram="map",
    ),
    ManualEntry(
        id="DECK_LOADOUT",
        title="整备、旋转装配与 ++ 合成",
        en="LOADOUT & MERGE++",
        category="整备进阶",
        summary="只有放进左侧内存网格且未落入坏死格的卡牌，才会在战斗中进入你的牌堆。",
        points=(
            "从右侧仓库拖动卡牌到左侧内存网格；拖拽过程中按 R 键可旋转 90° 贴合空位。",
            "将两张同名且未升级的卡牌互相拖到一起，或点击「合成 ++」，即可免费二合一升级为强力 ++ 形态！",
            "不需要的卡牌可以直接拖到仓库右上角「回收换碎片」区出售，精简牌组并回笼资金。",
        ),
        keys=("左键拖拽  装配/移出", "拖拽中按 R  旋转 90°", "同名互拖  免费合成 ++"),
        diagram="deck",
    ),
    ManualEntry(
        id="SHOP_RECYCLE",
        title="黑市商店、货架扩容与整备联动",
        en="BLACK MARKET",
        category="远征地图",
        summary="商店左侧为店主柜台，右侧陈列竖版卡牌、八角芯片插件与数据胶囊（调优强化/指令/稀缺 REF 锚点）。",
        points=(
            "每家商店初始刷新 4 格货架，最高可永久扩容至 8 格：累计在商店每成交 3 笔自动解锁 +1 格，也可直接打点店主或在事件中偶遇商人老板扩容。",
            "内存扩容、生命/算力/恢复/写入/移速强化及限购 REF 锚点均已并入商店随机商品池，按段位刷新。",
            "点击底部「打开整备界面」可直接跳转整备台进行拖拽排版、拖右上角卖卡换碎片、修复坏死格与免费合成 ++，完成后无缝返回商店。",
        ),
        keys=("点击货架商品  购买 / 替换插件", "底部按钮  刷新 / 打开整备界面", "左侧柜台  查看熟客进度 / 扩容货架"),
        diagram="shop",
    ),
    ManualEntry(
        id="MEMORY_EXPANSION",
        title="页框扩容与基础属性调优",
        en="MEMORY & TUNING",
        category="整备进阶",
        summary="开局拥有 5×4（20 格）内存网格，可通过商店「系统调优」、事件、补给房与 Boss 战持续扩容至 7×7（49 格）。",
        points=(
            "内存扩容优先向较短边扩展（5×4 → 5×5 → 6×5 → 6×6 → 7×6 → 7×7），既能装入更多卡牌，也能同步提高空闲工作内存上限。",
            "工作内存自然恢复较慢（初始 9.0 秒/点），建议结合商店「系统调优」定向强化 WORK 恢复、算力上限、生命与 WRITE 伤害。",
            "在整备界面手动拖拽摆放卡牌并按 R 旋转贴合空位；将两张同名未升级牌互拖或点「合成 ++」可免费升级。",
        ),
        keys=("商店底部  打开「系统调优」", "整备面板  手动拖拽摆放 / R 旋转"),
        diagram="memory",
    ),
    ManualEntry(
        id="EVENT_REWARD_PUNISH",
        title="林海事件：天青 / 翠绿 / 绯紫异变",
        en="EVENTS & ANOMALIES",
        category="远征地图",
        summary="地图上的常规事件、澄光补给与高危异变统一为菱形「林海事件」节点，以颜色区分风险与收益倾向。",
        points=(
            "天青信号（林海事件）：常规奇遇与原住民交互，部分选项带有不消耗资源的软条件门槛。",
            "翠绿信号（澄光事件）：高概率正向补给与成长强化，含自选目标时会展示统一竖卡/芯片画廊。",
            "绯紫信号（异变事件）：高风险高回报博弈！高危选项虽大概率承受系统代价，但有 25%–30% 概率触发「异变逆转」，免除代价并爆发顶级正面强化；同时保留稳妥止损项。",
        ),
        keys=("数字键 1-5 / 点击  选择", "Enter  确认", "Esc  返回上一层预览"),
        diagram="event",
    ),
    ManualEntry(
        id="PLUGINS_SETS",
        title="扩展晶核（插件）与守护进程套装",
        en="PLUGINS & DAEMON SET",
        category="整备进阶",
        summary="高阶 AI 娘天生具备开放式插件总线（初始 4 槽，最高 6 槽），可挂载各大工坊与机构铸造的扩展晶核。",
        points=(
            "四大制造源头：并行晶核工坊（黄仁勋）产算力超频系、容器温室（桑德）产内存空间系、契约书阁（达里奥）与时钟塔产安全运维系、林海黑市（哈希）产经济流转系。",
            "时间显影师「思奈普」的「复制」晶核会镜像紧邻其上游插槽的完整规则与代价，摆放顺位至关重要。",
            "集齐时钟塔与书阁三枚基础校验芯片（内联缓存 + 冗余副本 + 校验位），将在总线上自动共振熔合为仅占 1 槽的终极「守护进程」！",
        ),
        keys=("整备左侧下方  查看已装晶核", "悬停插件  查看制造源头与完整词条"),
        diagram="plugin",
    ),
    ManualEntry(
        id="REWIND_JUMP",
        title="Git 指令：MERGE 合并、REVERT 回退与 REF 免死",
        en="MERGE / REVERT / REF",
        category="远征地图",
        summary="改写 Git 路线与容错保底的三大稀缺指令：MERGE 跨线合并、REVERT 单步撤销、REF 原地免死。",
        points=(
            "REF 免死锚点（开局送 1 枚，上限 2 枚）：战中生命归零时自动原地抢救（回复 50% 生命 + 2.5 秒无敌 + 清空弹幕）；归零后再阵亡即结束本局退回城邦。",
            "MERGE 分支合并（开局送 1 次，上限 3 次）：任意已结算常规节点可向同区段同列或下一列未探索支线拉出金色合并线，必得 1 条随机合并效应（护盾 / 并行算力 / 碎片 / 热修 / 写入超频），但有 35% 概率伴生 1 条轻度合并冲突。",
            "REVERT 提交回退（上限 4 次，商店/事件获取）：仅撤销刚刚结算的最后 1 个节点并还原进房前状态（次数不返还，层守卫不可撤销）。",
        ),
        keys=("点击地图节点  右侧浮层发动 MERGE / REVERT", "顶部 HUD  实时查看 REF / MERGE / REVERT 余量"),
        diagram="rewind",
    ),
    ManualEntry(
        id="APP_LAYER",
        title="第二层：应用层特性",
        en="APPLICATION LAYER",
        category="远征地图",
        summary="击败第一层守卫后进入应用层，这里汇集了弹窗广告组、会话验证机制与全新高阶补给。",
        points=(
            "弹窗广告组：剪断金色供能线可让加载器停刷弹窗；剪断青色关闭线或击破弹窗可释放被锁住的手牌槽，并削盾破防广告源。",
            "第二层拥有独立的 16 个应用层事件与 8 个高阶补给模板（包含永久手牌上限 +1、复制卡牌、双卡升 ++ 等）。",
            "未走过的标记战斗节点可能会在最终守卫战中化作债务回声，合理平衡路线与成长。",
        ),
        keys=("剪金线  停刷弹窗", "剪青线  解锁被挡手牌槽"),
        diagram="applayer",
    ),
)

ENTRY_BY_ID = {e.id: e for e in MANUAL_ENTRIES}
ENTRY_INDEX = {e.id: i for i, e in enumerate(MANUAL_ENTRIES)}
CATEGORIES = ("核心战斗", "内存资源", "远征地图", "整备进阶")


def entry_for_id(entry_id):
    if not isinstance(entry_id, str):
        return None
    return ENTRY_BY_ID.get(entry_id.strip().upper())

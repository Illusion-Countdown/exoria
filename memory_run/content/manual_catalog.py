# -*- coding: utf-8 -*-
"""渐进式《系统教学手册》静态目录（仅纯数据，不依赖 battle / ui / run）。

设计原则（去黑箱、极简高亮、降低阅读压力）：
- 所有核心机制均有据可查，短句分点，零华丽辞藻；
- 配合 manual_ui / rich_text 自动对关键按键、红字危险与金色收益着色加粗；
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
        summary="敌人靠青色 STRONG 强引用存活；入边归零会瞬间触发 GC 回收清除。",
        points=(
            "只有青色 STRONG 强引用计入存活；紫色 WEAK 弱引用不计入。",
            "选中【单剪 CUT】后按住【左键】划过青线松手，即可剪断。",
            "【剪断】触发 GC 清除敌人不产生坏死格，永远是最优先的清怪方式。",
            "【右键】发射 WRITE 普攻补伤，不耗手牌与 WORK。",
        ),
        keys=("左键划线  剪断强引用", "右键  WRITE 普攻", "1-5 / 滚轮  切手牌"),
        diagram="refcount",
    ),
    ManualEntry(
        id="GC_CASCADE",
        title="级联 GC 与冲击波",
        en="GC CASCADE",
        category="核心战斗",
        summary="剪断上游父节点的 STRONG 边，下游整串子节点会一并 GC 清空。",
        points=(
            "GC 清除节点时会释放冲击波；同时回收的子树越大，冲击波范围越广。",
            "单次大级联（≥3 节点）冲击波打中玩家会扣血并烧毁 1 个坏死格，注意用【按 E】冲刺躲开。",
            "先清外围子节点可缩小冲击波；重型精英/Boss 需按图鉴提示先破机制。",
        ),
        keys=("先断上游青线  连锁清屏", "按 E 冲刺  躲大级联冲击波"),
        diagram="gc",
    ),
    ManualEntry(
        id="MEMORY_WORK",
        title="内存网格、WORK 与洗回次数",
        en="MEMORY & WORK",
        category="内存资源",
        summary="放进内存网格的牌才会进牌堆；剩下的空闲格决定你的 WORK 上限。",
        points=(
            "卡牌占格越多、空闲格越少，WORK 上限越低；整备时【按 R】旋转拼紧多留空格。",
            "出牌临时占用 WORK，随后按【内存回复】速度自动回充。",
            "每张放进内存的牌每战基础可用 2 次（用完自动洗回 1 次）；提升【洗回次数】可增至 3 次、4 次以上。",
            "战斗中按【G】可弃掉当前手牌立刻重抽。",
        ),
        keys=("左侧网格  看 WORK 与坏死格", "按 G  弃牌重抽"),
        diagram="grid",
    ),
    ManualEntry(
        id="NECRO_CELLS",
        title="坏死格产生机制与指定修复",
        en="DEAD CELLS & REPAIR",
        category="内存资源",
        summary="坏死格（红色叉格）只烧空闲格、绝不覆盖已放卡牌，但会跨场永久保留并压低 WORK 与画质。",
        points=(
            "【产生来源 ①】被 LEAK 发射的紫红带刺【坏死弹】打中（单场上限 3 格）或被 SHORT 自爆炸中。",
            "【产生来源 ②】硬用 WRITE / LOSSY 打死 Boss 或高血精英（优先【剪断】GC 就不烧格！）。",
            "【产生来源 ③】主动打 LOSSY 牌必烧 1 格；大级联冲击波（≥3 节点）命中烧 1 格；部分事件/MERGE 冲突代价。",
            "【修复方式】战斗中用【ECC】纠错码、无伤清场自动修 1 格、或在【整备】点「修复坏死格」后点击指定格子精准修复。",
        ),
        keys=("战中用 ECC  修格清污染", "整备点修格  点击指定坏死格"),
        diagram="necro",
    ),
    ManualEntry(
        id="QUALITY_CRASH",
        title="画质资源与渲染崩溃",
        en="QUALITY & CRASH",
        category="内存资源",
        summary="画质 QUAL 反映内存健康度：低画质给增伤，但归零会持续掉血。",
        points=(
            "当前 WORK 占用越高、坏死格越多、或被干扰怪/极其猫命中，画质都会下降并像素化。",
            "画质 <75% 触发【低画质增伤】（高风险高回报，适合降质爆发流）。",
            "【画质归零】持续超过 0.8 秒进入【渲染崩溃】，每秒持续掉血！",
            "停手等 WORK 回复或打出【ECC】可立刻净化污染、拉回画质。",
        ),
        keys=("右上 QUAL 条  实时看画质", "ECC  净化污染回画质"),
        diagram="quality",
    ),
    ManualEntry(
        id="DASH_FOCUS",
        title="冲刺无敌与专注慢放",
        en="DASH & FOCUS",
        category="核心战斗",
        summary="密集弹幕靠 E 冲刺穿过，复杂连线靠按住中键慢放从容下刀。",
        points=(
            "【WASD】/ 方向键移动；【按 E】向鼠标方向短距冲刺，附带短暂【无敌帧】可穿弹幕。",
            "【按住鼠标中键】消耗右下 FOCUS 条开启【时间减速】，方便看清引用线精准剪断。",
            "装备【自动巡航芯】时会接管移动自动避弹巡航，并禁用手动位移与冲刺。",
        ),
        keys=("WASD  移动", "E  冲刺无敌", "按住中键  慢放瞄准"),
        diagram="dash",
    ),
    ManualEntry(
        id="STAT_LEVELS",
        title="15 级基础属性与成长面板",
        en="LV.15 STAT SYSTEM",
        category="整备进阶",
        summary="所有基础属性统一采用【等级制（上限 Lv.15）】，每升 1 级固定成长。",
        points=(
            "8 项词条均以 Lv+1 提升：算力攻击(+4)、暴击率(+5%)、暴击伤害(+15%)、生命上限(+16)、算力上限(+2)、内存回复(+12%速)、移速(+12)、洗回次数(+1轮)。",
            "暴击率超过 100% 时，溢出部分自动转化为额外【暴击伤害】。",
            "打开【整备】右侧面板，可一眼查看每项词条的【当前等级 Lv.X/15 + 实际生效数值】。",
        ),
        keys=("整备右侧面板  看等级与实际数值", "商店调优 / 战后结算  提升属性等级"),
        diagram="levels",
    ),
    ManualEntry(
        id="MAP_GIT_NAV",
        title="Git 远征分支与节点",
        en="GIT BRANCH MAP",
        category="远征地图",
        summary="两层共 60 节点 Git 分支图：自由规划路线，迎战 4 位随机中 Boss 与层守卫。",
        points=(
            "拖拽空白平移地图、滚轮缩放、按 F 聚焦当前 HEAD；点击节点在右侧浮层查看详情。",
            "4 位中 Boss（引用风暴 / 回收核心 / 验证码主宰 / Grok）每局随机分配到一、二层 Boss 节点，按层动态调难。",
            "【未选完的事件】如果中途保存退出，下次读档会直接回到刚才的事件界面继续选择。",
        ),
        keys=("拖拽  平移地图", "滚轮  缩放", "F  回到 HEAD"),
        diagram="map",
    ),
    ManualEntry(
        id="DECK_LOADOUT",
        title="整备、插件背包与 ++ 合成",
        en="LOADOUT & MERGE++",
        category="整备进阶",
        summary="新获得的卡牌与插件统一先放进背包，领取后自动跳转整备台方便装配。",
        points=(
            "拖卡牌进左侧【内存网格】（拖拽时【按 R】旋转 90° 贴合空位）。",
            "两张同名未升级牌互拖（或点「合成 ++」）可免费二合一升级为强力【++】形态。",
            "新插件先存放在【插件背包】，拖入左侧【插件槽】才生效；不需要的牌或插件拖到屏幕边缘松手可卖出换碎片。",
            "点击「指定修复坏死格」后，直接点击网格里的任意【坏死格】即可精准修复。",
        ),
        keys=("左键拖拽  装配/换位", "按 R  旋转 90°", "同名互拖  免费合 ++"),
        diagram="deck",
    ),
    ManualEntry(
        id="SHOP_RECYCLE",
        title="黑市商店、货架扩容与整备联动",
        en="BLACK MARKET",
        category="远征地图",
        summary="商店出售卡牌、插件、Lv+1 属性调优与 REF/MERGE/REVERT 指令。",
        points=(
            "初始 4 格货架，最高扩至 8 格：每买 3 次自动解锁 +1 格，也可直接花碎片打点店主扩格。",
            "买完卡牌或插件后离开商店会自动打开【整备界面】并标出 NEW，提醒你及时装配。",
            "随时可点底部「打开整备界面」卖卡换碎片、修坏死格后再无缝回店继续买。",
        ),
        keys=("点击商品  购买", "刷新  重刷全部货架", "打开整备  整理牌组"),
        diagram="shop",
    ),
    ManualEntry(
        id="MEMORY_EXPANSION",
        title="页框扩容与基础属性调优",
        en="MEMORY & TUNING",
        category="整备进阶",
        summary="开局 5×4（20 格）内存，可持续扩容至最大 7×7（49 格）。",
        points=(
            "扩容优先加宽较短边（5×4 → 5×5 → 6×5 → 6×6 → 7×6 → 7×7），同时增加装牌空间与 WORK 上限。",
            "【内存回复】初始较慢，建议在商店调优或奖励中优先升级内存回复与洗回次数。",
        ),
        keys=("商店调优  扩容与 Lv+1 强化", "整备面板  精排留空格"),
        diagram="memory",
    ),
    ManualEntry(
        id="EVENT_REWARD_PUNISH",
        title="林海事件：青 / 绿 / 紫异变",
        en="EVENTS & ANOMALIES",
        category="远征地图",
        summary="菱形节点按颜色区分风险：天青=奇遇、翠绿=补给、绯紫=高危异变。",
        points=(
            "【天青事件】常规剧情与交易，部分带软条件门槛（达标不额外扣费）。",
            "【翠绿补给】纯正面收益（卡牌、插件、洗回次数、属性 Lv+1 等）。",
            "【绯紫异变】高危博弈！选高危项有 25%–30%（带逆命棱镜芯更高）触发【异变逆转】：免代价并爆发顶级奖励；也可稳妥止损。",
        ),
        keys=("1-5 / 点击  选择", "Enter  确认", "Esc  返回预览"),
        diagram="event",
    ),
    ManualEntry(
        id="PLUGINS_SETS",
        title="全自动插件、探索插件与套装合成",
        en="PLUGINS & DAEMON SET",
        category="整备进阶",
        summary="所有战斗插件均为【全自动触发】（无战中点击），新增局外探索/命运/经济插件拉高构筑上限。",
        points=(
            "除战斗增伤外，还有提升稀有事件概率（奇遇罗盘芯）、商店折上折免刷新（黑市特权芯）、提高紫事件逆转率（逆命棱镜芯）等维度。",
            "【复制插件】会照搬排在它前面那枚插件的全部效果和代价，注意拖动排序。",
            "将三件【守护进程套装】（普攻增幅芯 + 护盾扩容芯 + 暴击稳态芯）同时拖入插件槽，会自动合成为 1 格终极神装【守护进程】！",
        ),
        keys=("从插件背包拖入插件槽生效", "悬停插件  看触发条件与词条"),
        diagram="plugin",
    ),
    ManualEntry(
        id="LOSS_AND_SYNTH",
        title="卡牌/插件失去与撕毁提示",
        en="ITEM LOSS & SYNTHESIS",
        category="整备进阶",
        summary="任何卡牌、插件或道具被销毁、交出或合成消耗时，都会弹出醒目的【撕毁/移除弹窗】说明原因。",
        points=(
            "【常见移除原因】① 事件/惩罚房选项代价  ② 商店替换旧插件  ③ 凑齐 3 件套合成【守护进程】消耗原 3 件  ④ 整备拖到边缘主动卖出。",
            "若因【压缩缓存芯】在战斗中临时缩小内存，战后网格与越界卡牌会自动完整还原，不会丢失。",
        ),
        keys=("弹出撕毁窗  点确认或按 Enter/Space 继续",),
        diagram="loss",
    ),
    ManualEntry(
        id="REWIND_JUMP",
        title="Git 指令：REF 免死 / MERGE / REVERT",
        en="REF / MERGE / REVERT",
        category="远征地图",
        summary="三大稀缺指令：保命容错与改写地图路线。",
        points=(
            "【REF 免死锚点】（开局 1 枚，上限 2）：生命归零自动回 50% 血 + 2.5s 无敌 + 清弹幕；归零后再倒下即结束本局。",
            "【MERGE 分支合并】（开局 1 次，上限 3）：从已通关节点向相邻支线搭金桥，必得 1 条强化，35% 伴生轻度冲突。",
            "【REVERT 节点回退】（上限 4）：撤销刚刚完成的最后 1 个节点并还原进房前状态（层守卫不可撤销）。",
        ),
        keys=("点地图节点  右侧浮层用 MERGE/REVERT", "顶部栏  看余量"),
        diagram="rewind",
    ),
    ManualEntry(
        id="APP_LAYER",
        title="第二层：应用层特性",
        en="APPLICATION LAYER",
        category="远征地图",
        summary="击败第一层守卫进入应用层，直面弹窗广告组、高阶强化与最终守卫梁文峰。",
        points=(
            "【弹窗广告组】剪断【金线】停刷弹窗；剪断【青线】或击破弹窗解锁手牌并让广告源易伤。",
            "【债务回声】未走过的标记战斗节点会在梁文峰一阶段化作债务回声，合理规划路线。",
        ),
        keys=("剪金线  停刷弹窗", "剪青线  解锁手牌"),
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

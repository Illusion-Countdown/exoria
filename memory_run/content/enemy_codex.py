# -*- coding: utf-8 -*-
"""敌人图鉴的静态目录（Owner: C，契约见 #292）。

文案规范：极简、直白、一眼看懂机制与破解方法（配合 codex_ui 自动关键词高亮加粗）。
"""
from dataclasses import dataclass


CODEX_VERSION = 1


@dataclass(frozen=True)
class CodexEntry:
    kind: str
    name: str
    rank: str
    atlas_key: str
    intro: str
    response: str
    aliases: tuple = ()


CODEX_ENTRIES = (
    # ---------------------------------------------------------- 旧运行时层
    CodexEntry(
        "MINION", "游离小兵", "normal", "MINION",
        "基础远程怪：缓慢靠近并发射单发弹幕，依赖 STRONG 强引用存活。",
        "直接用 CUT 剪断青色 STRONG 线瞬间 GC 清除，或右键 WRITE 补刀。",
    ),
    CodexEntry(
        "PYLON", "强链塔架", "normal", "PYLON",
        "固定炮台：不会移动，持续朝你开火；回收核心在场时负责给 Boss 提供护盾保护。",
        "尽快 CUT 剪断强引用或集火拆掉；打回收核心时必须优先拆塔。",
    ),
    CodexEntry(
        "WARD", "契约盾卫", "normal", "WARD",
        "辅助怪：持续给最近同伴套护盾，大幅拖慢你的清怪速度。",
        "最高优先级目标！先 CUT 剪断它的 STRONG 线或集火秒掉，别让它反复续盾。",
    ),
    CodexEntry(
        "CYCLER", "双环精", "normal", "CYCLER",
        "循环引用怪：会周期性重新接回断裂的 STRONG 强引用。",
        "盯住它重连的时机连续 CUT 剪断整组强引用，或直接用高伤牌秒杀。",
    ),
    CodexEntry(
        "ALLOCATOR", "页框分配者", "normal", "ALLOCATOR",
        "召唤怪：待在后排不断生成新的游离小兵，越拖场面越乱。",
        "第一时间 CUT 断它的 STRONG 入边触发 GC（下游小兵一起清）或优先集火击杀。",
    ),
    CodexEntry(
        "QUANTIZER", "压码干扰灵", "normal", "QUANTIZER",
        "降质怪：每次攻击都会强制压低你的画质 QUAL，严重时诱发渲染崩溃。",
        "优先 CUT 或秒杀！若画质已被压低，立刻用 ECC 纠错码净化回升。",
    ),
    CodexEntry(
        "GC_CORE", "回收核心", "boss", "GC_CORE",
        "守卫核心 Boss：只要强链塔架还立着就自带高额减伤，半血且无塔时会再召三根塔架。",
        "先拆完三根强链塔架触发核心暴露窗口再全力输出！别指望一刀 CUT 直接秒它。",
    ),
    # ---------------------------------------------------------- v0.6 运行时层
    CodexEntry(
        "RUNNER", "死循环信使", "normal", "RUNNER",
        "它冲过去那一下，我连名字都没看清。高速贴脸突进的近战怪。",
        "高速追击后接突进撞击；用按 E 冲刺侧躲，趁它撞空硬直集火或直接 CUT 剪断 STRONG 入边。",
    ),
    CodexEntry(
        "BRUTE", "溢出重装体", "normal", "BRUTE",
        "重装冲锋怪：蓄力后直线高速冲撞，撞到墙壁会陷入短暂眩晕并附带易伤。",
        "侧移把它引去撞墙，趁撞墙眩晕易伤窗口爆发输出；也可直接 CUT 强引用清除。",
    ),
    CodexEntry(
        "MARKSMAN", "野指针狙击灵", "normal", "MARKSMAN",
        "远程狙击怪：原地拉出红色瞄准线锁定你，读条结束后瞬发高伤穿透激光。",
        "看准红线立刻横向走位或按 E 冲刺离开射线，趁蓄力前摇 CUT 剪线或击杀。",
    ),
    CodexEntry(
        "SHORT", "短路火花", "normal", "SHORT",
        "无引用自爆怪：高速贴脸闪烁自爆，炸中扣血并永久烧毁 1 个坏死格；没有 STRONG 线，CUT 无效！",
        "切勿等它贴脸！提前用 WRITE 或攻击牌远距离击杀取消自爆，来不及就按 E 冲刺拉远。",
    ),
    CodexEntry(
        "SPLITTER", "递归分裂体", "elite", "SPLITTER",
        "分裂精英：被击杀或被 CUT 都会按 1→2→4 分裂，不会移动但弹幕会越分越密。",
        "别盲目连续 CUT 一次放出 4 只！控制节奏逐批清掉，或用范围伤害牌一网打尽。",
    ),
    CodexEntry(
        "GATE", "双锁门兄弟", "elite", "GATE",
        "双锁重甲精英：2 把锁时减伤 80%，1 把锁减伤 30%，无锁不减伤（并非无敌）。",
        "优先用 CUT / SWEEP 剪断两条锁链解除减伤，再集火收割；爆发够高也可硬打。",
    ),
    CodexEntry(
        "LOH", "LOH 大对象", "elite", "LOH",
        "重型坦克精英：指向它的 STRONG 入边不可剪（但它连向别人的出边可剪）；释放重弹与带安全缺口的环形弹幕。",
        "无法靠剪入边秒杀，直接用高伤卡牌和暴击强杀！环形弹幕有固定缺口，放完后自带 2.6s 易伤窗口。",
    ),
    # ---------------------------------------------------------- 应用层
    CodexEntry(
        "AD_SERVER", "黑产广告源", "elite", "AD_SERVER",
        "幕后精英：自己不开火，通过金色供能线驱动加载器刷弹窗；场上每有 1 个弹窗就加 15 护盾。",
        "先剪断金线停掉加载器，再关弹窗！每关 1 个弹窗都会削 15 盾并让广告源进入 3.5s 易伤。",
    ),
    CodexEntry(
        "AD_LOADER", "弹窗加载器", "normal", "AD_LOADER",
        "供能单元：连着金色供能线时每 4 秒刷出 1 个流氓弹窗（场上上限 2 个）。",
        "直接 CUT 剪断金线或击破它即可停刷弹窗，已刷出的弹窗需单独关闭。",
    ),
    CodexEntry(
        "POPUP", "流氓弹窗", "normal", "POPUP",
        "干扰单位：存在期间会锁住 1 格手牌槽，并持续给广告源加护盾。",
        "用 CUT 剪断青色关闭线或直接打爆弹窗，立刻解锁手牌槽并破防广告源（有屏障就再剪一次）。",
    ),
    CodexEntry(
        "AUTH_GATE", "门禁网关", "elite", "AUTH_GATE",
        "验证精英：在人机验证完成前处于不可选状态，限时内必须打通验证链。",
        "按顺序先拆登录窗口，再 CUT 验证码即可让网关暴露（验证前只是不可选，暴露后直接秒杀）。",
    ),
    CodexEntry(
        "LOGIN", "登录窗口", "normal", "LOGIN",
        "前置节点：不攻击，但给验证码套着不可选的会话保护。",
        "最先 CUT 剪断它的会话线或击杀它，立刻解除验证码的保护。",
    ),
    CodexEntry(
        "CAPTCHA", "人机验证", "normal", "CAPTCHA",
        "验证节点：登录窗口在场时无法被选中，解除保护后只需剪 1 刀即可通关。",
        "先清登录窗口，再 CUT 剪断验证线或击杀它，立刻让门禁网关暴露破防。",
    ),
    CodexEntry(
        "REQUEST", "纸鹤封包", "normal", "REQUEST",
        "高速近战怪：追踪后突进撞击，类似死循环信使。",
        "横向走位或按 E 冲刺躲过突进，趁硬直反打或直接 CUT 剪断 STRONG 入边。",
    ),
    CodexEntry(
        "ENDPOINT", "云桥端点", "normal", "ENDPOINT",
        "固定炮台：原地持续发射弹幕压制走位。",
        "不会移动，尽早 CUT 强引用清除或远距离集火拔点。",
    ),
    CodexEntry(
        "WORKER", "协程工蜂", "normal", "WORKER",
        "基础远程怪：缓缓靠近并定时射击，通常成群挂载在引用链上。",
        "优先找上游青色 STRONG 边一刀 CUT 触发级联 GC 批量清理。",
    ),
    # ---------------------------------------------------------- 运行时/守卫 Boss
    CodexEntry(
        "REFSTORM", "引用风暴·溢出者", "boss", "REFSTORM",
        "高频弹幕中 Boss：不断生成引用锚给自己叠层（上限 4 层）；层数越高减伤和射速越强，满层喷出带 1 个缺口的环形风暴。",
        "疯狂 CUT 剪断连接它的引用锚！把引用层数清零会立刻触发 4 秒 1.5× 易伤暴露窗口，全力爆发；半血后攻势大幅提速。",
    ),
    CodexEntry(
        "TWIN_CAT", "Gemini · ！？极其猫？！", "boss", "TWIN_CAT",
        "第一层守卫双子（flash 游走远程 + pro 重压吸人）：共享复活机制，单独击杀一只会读条复活；全屏技能会剧烈拉低画质！",
        "优先 CUT 剪断 ROUTER 连向双子的路由链（可破协同减伤、净化画质并打断大招）；躲进安全区控好画质，尽量压低双猫血线一起收掉。",
        ("TWIN_A", "TWIN_B"),
    ),
    CodexEntry(
        "CAPTCHA_BOSS", "九宫门禁 · 验证码主宰", "boss", "CAPTCHA_BOSS",
        "机制中 Boss：默认覆盖 75% 减伤屏障，周期展开「人机核验」（1 个绿色校验圈 + 2 条红色伪造链），半血后校验圈会移动。",
        "校验期间【二选一破盾】：站进绿色校验圈 1.5s，或 CUT 剪断 2 条红色伪造链 → 立刻破盾并进入 5.5s 1.65× 易伤窗口！超时会锁手牌。",
    ),
    CodexEntry(
        "GROK_BOSS", "毒舌刺头 · Grok", "boss", "GROK_BOSS",
        "高速机动中 Boss：携带浮游缓存卫星高频突袭，周期开启 4.8s「算力赌约」并在半血后释放猩红斜切。",
        "开启【算力赌约】时立刻 CUT 剪断 2 条浮游缓存链 → 触发过热宕机（3.5s 眩晕 + 1.6× 易伤 + 回满 WORK）！二阶段用按 E 冲刺躲斜切。",
    ),
    CodexEntry(
        "RUNTIME_FINAL", "深潜清算官 · 梁文峰", "boss", "RUNTIME_FINAL",
        "第二层最终守卫（三阶段）：P1 召唤未清标记节点的债务回声；P2 强链追击 + 震地眩晕；P3 放出高速脉冲点射、边界扫描激光、三段余震与四枚寄存标记。",
        "P1 快速用 CUT 清债务回声与游标；P2 一看到 Boss 连线追击立刻 CUT 断链并躲震地；P3 穿过激光缺口、清掉四枚寄存标记并在弱点暴露时倾泻全部爆发！",
    ),
)


RANK_CN = {"normal": "普通", "elite": "精英", "boss": "首领"}

ENTRY_INDEX = {entry.kind: idx for idx, entry in enumerate(CODEX_ENTRIES)}

ENTRY_BY_KIND = {}
for _entry in CODEX_ENTRIES:
    for _kind in (_entry.kind,) + tuple(_entry.aliases):
        ENTRY_BY_KIND[_kind] = _entry


def entry_for_kind(kind):
    if not isinstance(kind, str):
        return None
    return ENTRY_BY_KIND.get(kind.strip().upper())


def canonical_kind(kind):
    entry = entry_for_kind(kind)
    return entry.kind if entry is not None else None


def entry_at(index):
    if isinstance(index, bool) or not isinstance(index, int):
        return None
    if 0 <= index < len(CODEX_ENTRIES):
        return CODEX_ENTRIES[index]
    return None


def rank_label(entry):
    return RANK_CN.get(entry.rank, entry.rank)

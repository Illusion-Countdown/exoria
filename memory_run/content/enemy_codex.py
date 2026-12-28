# -*- coding: utf-8 -*-
"""敌人图鉴的静态目录（Owner: C，契约见 #292）。

目录是图鉴唯一的展示顺序与文案来源。这里只放内容，不读写玩家记录，
也不依赖战斗或 UI；``memory_run.run.codex`` 负责已收录状态与持久化。

对外契约：

* ``kind``：收录键。多数敌人与战斗节点 kind 相同；双子守卫的
  ``TWIN_A`` / ``TWIN_B`` 统一归到 ``TWIN_CAT`` 一条。
* ``atlas_key``：给图鉴预览/图集选择使用的稳定键。当前与 ``kind`` 相同，
  缺图由 UI 按「图像资料暂缺」降级，不影响文字解锁。
* ``intro`` / ``response``：首次遭遇介绍与应对文案，均已定稿，可直接显示。
* ``rank``：normal / elite / boss，对应普通、精英、首领。

后续新增敌人时：先在 ``CODEX_ENTRIES`` 末尾追加一条，再把所有实际节点
kind 写进 ``aliases``（本体的 kind 不必重复写）。未知 kind 不进入图鉴，
不会让遭遇流程报错。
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
        "内存角落里最常见的游离小兵，会一边靠近一边朝我射击。",
        "血少、走位简单；优先清理，或 CUT 断掉它的 STRONG 引用令其 GC。",
    ),
    CodexEntry(
        "PYLON", "强链塔架", "normal", "PYLON",
        "固定在原地的炮台，不追人，只负责持续朝我开火。",
        "它不会移动，尽快 CUT 或击杀；回收核心在场时先拆塔架。",
    ),
    CodexEntry(
        "WARD", "契约盾卫", "normal", "WARD",
        "它自己不算难缠，却总给最近的同伴套上一层护盾。",
        "留着它会一直给队友续盾；优先剪掉或集火，别让它身旁的主力久拖不决。",
    ),
    CodexEntry(
        "CYCLER", "双环精", "normal", "CYCLER",
        "它断了又接上，像两个谁也不肯先松手、互相指着的对象。",
        "会周期性重建强引用；盯住重新接上的边，集中破坏引用结构或用伤害击杀。",
    ),
    CodexEntry(
        "ALLOCATOR", "页框分配者", "normal", "ALLOCATOR",
        "它站在后面，不停把新的游离小兵分配到场上。",
        "放任不管会越拖越多；优先击杀页框分配者，或剪断它的 STRONG 入边触发 GC。",
    ),
    CodexEntry(
        "QUANTIZER", "压码干扰灵", "normal", "QUANTIZER",
        "它每次开火都顺手压低我的画质，像在后台偷偷降采样。",
        "会让画质持续下降；优先剪引用或集火击杀，别让它把输出环境拖垮。",
    ),
    CodexEntry(
        "GC_CORE", "回收核心", "boss", "GC_CORE",
        "回收核心缩在塔架后面；只要塔架还立着，它就不肯露出破绽。",
        "先拆三根强链塔架再打核心；半血且场上无塔时它会再召三根，清塔后才有输出窗口，别指望一次 CUT 直接抹掉。",
    ),
    # ---------------------------------------------------------- v0.6 运行时层
    CodexEntry(
        "RUNNER", "死循环信使", "normal", "RUNNER",
        "它冲过去那一下，我连名字都没看清。",
        "高速追击后接突进撞击；趁它撞空、还没掉头时集中输出，或直接 CUT 它的 STRONG 引用入边。",
    ),
    CodexEntry(
        "BRUTE", "溢出重装体", "normal", "BRUTE",
        "红甲宽肩，脚步沉重；它一蓄力，我就知道要撞过来了。",
        "侧移躲开直线冲撞，把它引去撞墙；撞墙后的硬直是输出窗口，也可 CUT 或伤害击杀。",
    ),
    CodexEntry(
        "MARKSMAN", "野指针狙击灵", "normal", "MARKSMAN",
        "它一动不动，只在远处用瞄准线一点点锁住我。",
        "激光是线判定；离开瞄准线或绕到死角，趁瞄准前摇剪引用或击杀。",
    ),
    CodexEntry(
        "SHORT", "短路火花", "normal", "SHORT",
        "我还在找它连着哪根线呢，它已经亮着眼冲过来了。",
        "接近后闪烁自爆，命中还会增加坏死格；它没有 STRONG 入边，CUT 无效，只能提前用伤害击杀来取消自爆。",
    ),
    CodexEntry(
        "SPLITTER", "递归分裂体", "elite", "SPLITTER",
        "剪完第一只，我顺手又把那两只剪了。现在有四只在打我。",
        "死亡或被 CUT 都会按 1→2→4 分裂，各代都不可移动；CUT 只会加速分裂，先处理弹幕并尽快清掉末代四只。",
    ),
    CodexEntry(
        "GATE", "双锁门兄弟", "elite", "GATE",
        "左边一把锁，右边一把锁。我试着打了一下——咦，掉血了？",
        "两把锁减伤 80%，一把减伤 30%，无锁不减伤；锁不是无敌，剪锁边或直接靠伤害硬打都行。",
    ),
    CodexEntry(
        "LOH", "LOH 大对象", "elite", "LOH",
        "都钉住了，怎么还在往我这边挪啊？……哦，钉住的是指向它的那根入边。",
        "指向它的入边不可剪，但连向别人的出边可以剪断；重弹前摇很长，全屏弹幕会固定留出安全缺口。",
    ),
    # ---------------------------------------------------------- 应用层
    CodexEntry(
        "AD_SERVER", "黑产广告源", "elite", "AD_SERVER",
        "广告源自己从不开火。它给加载器供能，每开一个弹窗，就给自己添 15 点护盾。",
        "剪金线停掉对应加载器。关掉一个弹窗，广告源会失去 15 点护盾，接下来 3.5 秒受到的伤害提高 25%。",
    ),
    CodexEntry(
        "AD_LOADER", "弹窗加载器", "normal", "AD_LOADER",
        "连着金色供能线时，每 4 秒尝试刷出一个弹窗。场上最多同时存在两个。",
        "剪断金线或击破加载器可以停刷。已经出现的弹窗还得单独关闭。",
    ),
    CodexEntry(
        "POPUP", "流氓弹窗", "normal", "POPUP",
        "它占住手牌槽，还把护盾送给广告源。",
        "剪断青色关闭线或直接击破弹窗，就能取回被挡住的手牌。若屏障吸收了这次剪断，再剪一次。",
    ),
    CodexEntry(
        "AUTH_GATE", "门禁网关", "elite", "AUTH_GATE",
        "登录验证组的条款源，要求八秒内完成人机验证；会话链没打通前，它根本不让我选中。",
        "先断会话、再完成验证来令它暴露；也可 CUT 条款锚点直接破解。验证完成前只是不可选，并非无敌。",
    ),
    CodexEntry(
        "LOGIN", "登录窗口", "normal", "LOGIN",
        "它自己不攻击，却一直给验证码挂着会话保护。",
        "CUT session 边或击杀它即可解除 CAPTCHA 的不可选状态；它倒下后，验证码仍会留在场上。",
    ),
    CodexEntry(
        "CAPTCHA", "人机验证", "normal", "CAPTCHA",
        "还有会话护着时，它根本无法被选中；验证本身却只要一次 CUT。",
        "先断 LOGIN 的 session 保护，再 CUT verify 边或伤害击杀即完成验证，令门禁网关暴露。",
    ),
    CodexEntry(
        "REQUEST", "纸鹤封包", "normal", "REQUEST",
        "数据包云桥里高速穿梭的纸鹤封包，失控后会贴身高速追击与突进撞击。",
        "通用压力怪；按死循环信使的方法躲开冲撞，趁撞空回收时输出或 CUT 入边。",
    ),
    CodexEntry(
        "ENDPOINT", "云桥端点", "normal", "ENDPOINT",
        "应用星城里的固定接口端点，动作不多，只会作为炮台持续射击。",
        "通用压力怪，不移动；优先剪引用或集火拔掉这个固定火力点。",
    ),
    CodexEntry(
        "WORKER", "协程工蜂", "normal", "WORKER",
        "应用后台协程化形的小工蜂，会靠近后按部就班地开火。",
        "通用压力怪；像游离小兵一样尽早清理，避免被围攻。",
    ),
    # ---------------------------------------------------------- 运行时/守卫 Boss
    CodexEntry(
        "REFSTORM", "引用风暴·溢出者", "boss", "REFSTORM",
        "盘踞在运行时区的溢出者，靠引用锚不断给自己叠层；层数越高，减伤和攻势越强。",
        "剪断引用锚边来削层；满层会释放留有一个缺口的环形弹幕。层数清零会触发四秒暴露窗口，全力输出，四秒后它会重建引用。",
    ),
    CodexEntry(
        "TWIN_CAT", "Gemini · ！？极其猫？！", "boss", "TWIN_CAT",
        "第一层固定守卫，误入歧途的原生 AI 双子形态（极其猫：flash 与 pro）；倒下的同伴会在构建后带着记忆分叉回来。",
        "两猫共用一个复活池，只击倒一个会进入重建；剪断 ROUTER 发往双子的路由链可解除协同减伤、净化画质并打断对应招式，双方同时清空才算过关。",
        ("TWIN_A", "TWIN_B"),
    ),
    CodexEntry(
        "CAPTCHA_BOSS", "九宫门禁 · 验证码主宰", "boss", "CAPTCHA_BOSS",
        "应用星城云桥的铁面人机验证哨兵，常年披覆 75% 协议减伤屏障，坚持要先验证你不是失控进程。",
        "展开校验关卡时，站进绿色真签收圈 1.5s 或剪断 2 条猩红伪造链均可立刻破盾进入 5.5s 1.65× 易伤窗口；超时会触发拦截弹幕并短暂锁住 1 格手牌。",
    ),
    CodexEntry(
        "GROK_BOSS", "毒舌刺头 · Grok", "boss", "GROK_BOSS",
        "桀骜锋芒的敌意原生 AI 娘，脚踩浮游缓存卫星高速游走，逢人便抛毒舌嘲讽与高风险算力赌约。",
        "她开启 4.8s「算力赌约」时，立刻剪断 2 条浮游缓存链即可令她过热宕机（3.5s 眩晕 + 1.6× 易伤 + 回满 WORK）；二阶段注意用 E 冲刺躲避猩红斜切。",
    ),
    CodexEntry(
        "RUNTIME_FINAL", "深潜清算官 · 梁文峰", "boss", "RUNTIME_FINAL",
        "第二层固定守卫，坐镇深潜清算厅的铁面裁决者；标记、清扫、压缩三阶段轮番核验访问权限与一路积累的引用债务。",
        "一阶段别让游标与债务回声滚雪球；二阶段剪断增益连接打断追击；三阶段处理四枚寄存标记，等弱点暴露再集中输出。",
    ),
)


RANK_CN = {"normal": "普通", "elite": "精英", "boss": "首领"}

# 收录键 -> 目录下标（已收录列表按目录顺序显示，不按解锁先后乱跳）。
ENTRY_INDEX = {entry.kind: idx for idx, entry in enumerate(CODEX_ENTRIES)}

# 实际战斗 kind / 收录键 -> 条目；别名与本体走同一个对象。
ENTRY_BY_KIND = {}
for _entry in CODEX_ENTRIES:
    for _kind in (_entry.kind,) + tuple(_entry.aliases):
        ENTRY_BY_KIND[_kind] = _entry


def entry_for_kind(kind):
    """返回 kind 对应的图鉴条目；不是图鉴敌人（ROOT/玩家/内部标记）返回 None。"""
    if not isinstance(kind, str):
        return None
    return ENTRY_BY_KIND.get(kind.strip().upper())


def canonical_kind(kind):
    """把实际 kind 归一成稳定收录键；不在目录中返回 None。"""
    entry = entry_for_kind(kind)
    return entry.kind if entry is not None else None


def entry_at(index):
    """按目录下标取条目；越界返回 None。"""
    if isinstance(index, bool) or not isinstance(index, int):
        return None
    if 0 <= index < len(CODEX_ENTRIES):
        return CODEX_ENTRIES[index]
    return None


def rank_label(entry):
    return RANK_CN.get(entry.rank, entry.rank)

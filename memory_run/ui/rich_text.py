# -*- coding: utf-8 -*-
"""内联语义高亮富文本排版工具（用于新手教程、教学手册、敌人图鉴与初遇弹窗）。

不要求文案里手写丑陋的标记符：自动识别核心机制词、按键名、危险代价与收益词，
用清晰的加粗与高对比配色突出关键信息，大幅降低玩家的阅读压力。
"""
import re

from memory_run.const import (
    WHITE, CYAN, AMBER, GREEN, GOLD, PURPLE, RED,
    blit_text as _default_blit_text, text_w,
)

# 语义配色（高对比、护眼）
COL_DANGER = (255, 110, 134)   # 危险 / 代价 / 坏死 / 减伤 / 锁定
COL_ACTION = (96, 238, 255)    # 按键 / 操作 / 剪线 / 强引用
COL_REWARD = (255, 214, 108)   # 收益 / 易伤 / 暴击 / GC / 破盾
COL_MEMORY = (118, 244, 170)   # 内存 / 画质 / 修复 / 护盾 / 整备
COL_PURPLE = (212, 162, 255)   # 异变 / 弱引用 / 慢放

# 按最长词优先匹配；刻意避免拆开测试断言的固定短语（如“高速追击后接突进撞击”）。
_DANGER_WORDS = (
    "渲染崩溃", "持续掉血", "坏死弹", "坏死格", "永久占位", "永久毁掉",
    "画质归零", "画质污染", "画质下降", "降低画质", "压低画质", "失联雾潮",
    "不可剪", "不可选", "无法被选中", "减伤 80%", "减伤 75%", "减伤 30%", "减伤",
    "锁定手牌", "锁住手牌", "占住手牌槽", "锁住 1 格手牌",
    "自爆", "撕毁", "销毁", "过载", "合并冲突", "债务回声", "代价",
)
_ACTION_WORDS = (
    "按住鼠标左键", "按住鼠标中键", "按住中键", "鼠标左键", "鼠标右键", "左键划线",
    "按住【左键】", "【WASD】", "【E】", "【R】", "【H】", "【G】", "【ESC】", "【左键】", "【右键】",
    "按 E 键", "按 R 键", "按 H 键", "按 G 键", "按 E", "按 R", "按 H", "按 G",
    "WASD", "Space", "ESC", "1–5", "1-5", "左键", "右键", "中键", "滚轮",
    "STRONG", "强引用", "单剪", "CUT", "SWEEP", "WRITE", "剪断", "剪线",
    "剪金线", "剪青线", "金线", "青线", "冲刺", "无敌帧",
)
_REWARD_WORDS = (
    "异变逆转", "高危异变", "暴露窗口", "易伤窗口", "1.65× 易伤", "1.6× 易伤", "易伤",
    "破盾", "破防", "无敌", "过热宕机", "算力赌约", "人机核验", "守护进程",
    "级联冲击波", "垃圾回收", "级联", "GC", "暴击伤害", "暴击率", "暴击", "超频",
    "洗回次数", "Lv.15", "15 级", "++", "REF", "MERGE", "REVERT", "寄存标记",
)
_MEMORY_WORDS = (
    "工作内存", "内存网格", "内存扩容", "空闲格", "WORK", "QUAL", "画质",
    "纠错码", "纠错", "ECC", "修复", "护盾", "回血", "校验圈",
    "整备界面", "整备", "插件槽", "插件背包", "暂存区", "商店", "系统调优",
)
_PURPLE_WORDS = (
    "WEAK", "弱引用", "FOCUS", "时间减速", "慢放", "伪造红链", "伪造链", "分裂",
)


def _build_pattern():
    rules = []
    # 先匹配【...】标签（高亮成青/金色加粗）
    rules.append((r"【[^】]{1,18}】", "bracket"))
    groups = (
        ("danger", _DANGER_WORDS),
        ("action", _ACTION_WORDS),
        ("reward", _REWARD_WORDS),
        ("memory", _MEMORY_WORDS),
        ("purple", _PURPLE_WORDS),
    )
    all_words = []
    word_kind = {}
    for kind, words in groups:
        for w in words:
            if w not in word_kind:
                word_kind[w] = kind
                all_words.append(w)
    all_words.sort(key=len, reverse=True)
    word_pat = "|".join(re.escape(w) for w in all_words)
    master = re.compile(r"(【[^】]{1,18}】)|(" + word_pat + r")")
    return master, word_kind


_HIGHLIGHT_RE, _WORD_KIND = _build_pattern()

_NO_HEAD = "，。；：、？！）》」』】…,.!?;:"
_TOKEN_RE = re.compile(r"【[^】]{1,18}】|[A-Za-z0-9_./+\-→×%]+|[ \t]+|\n|[^A-Za-z0-9_./+\-→×%\s]")


def _kind_color(kind, accent):
    if kind == "danger":
        return COL_DANGER
    if kind == "action":
        return COL_ACTION
    if kind == "reward":
        return COL_REWARD
    if kind == "memory":
        return COL_MEMORY
    if kind == "purple":
        return COL_PURPLE
    if kind == "bracket":
        return accent if accent is not None else GOLD
    return WHITE


def split_rich_spans(line, base_color, base_bold=False, accent=GOLD):
    """把单行字符串切分为 [(text, color, bold), ...]；无关键词时返回单段。"""
    s = str(line or "")
    if not s:
        return []
    spans = []
    pos = 0
    for m in _HIGHLIGHT_RE.finditer(s):
        if m.start() > pos:
            spans.append((s[pos:m.start()], base_color, base_bold))
        tok = m.group(0)
        if m.group(1) is not None:
            # 括号内的词按语义上色，默认亮青/亮金
            inner = tok[1:-1]
            k = _WORD_KIND.get(inner) or _WORD_KIND.get(tok) or "bracket"
            spans.append((tok, _kind_color(k, accent), True))
        else:
            k = _WORD_KIND.get(tok, "action")
            spans.append((tok, _kind_color(k, accent), True))
        pos = m.end()
    if pos < len(s):
        spans.append((s[pos:], base_color, base_bold))
    return spans


def wrap_rich(text, size, max_w, bold=False, mono=False):
    """按像素宽度折行：不拆英文/数字/【标签】，标点不落行首。"""
    lines, cur = [], ""
    for token in _TOKEN_RE.findall(str(text or "")):
        if token == "\n":
            lines.append(cur.rstrip())
            cur = ""
            continue
        if token.isspace():
            if cur:
                cur += " "
            continue
        if not cur or text_w(cur + token, size, bold=bold, mono=mono) <= max_w:
            cur += token
        elif token[0] in _NO_HEAD:
            cur += token
        else:
            lines.append(cur.rstrip())
            cur = token
    if cur.strip() or not lines:
        lines.append(cur.rstrip())
    return lines


def draw_rich_line(dst, line, pos, size, base_color, bold=False,
                   accent=GOLD, shadow=0, blit_fn=None):
    """单行语义高亮渲染，返回绘制总宽度。"""
    bfn = blit_fn or _default_blit_text
    x, y = int(pos[0]), int(pos[1])
    spans = split_rich_spans(line, base_color, base_bold=bold, accent=accent)
    for seg, col, is_bold in spans:
        if not seg:
            continue
        if shadow:
            bfn(dst, seg, (x, y), size, col, bold=is_bold, anchor="topleft", shadow=shadow)
        else:
            bfn(dst, seg, (x, y), size, col, bold=is_bold, anchor="topleft")
        x += int(text_w(seg, size, bold=is_bold))
    return x - int(pos[0])


def draw_rich_wrap(dst, text, pos, size, base_color, max_w, lh=None,
                   bold=False, accent=GOLD, shadow=0, max_lines=None, blit_fn=None):
    """多行语义高亮折行渲染，返回总像素高度。"""
    lines = wrap_rich(text, size, max_w, bold=bold)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
    step = lh or (size + 8)
    for i, ln in enumerate(lines):
        draw_rich_line(
            dst, ln, (pos[0], pos[1] + i * step), size, base_color,
            bold=bold, accent=accent, shadow=shadow, blit_fn=blit_fn,
        )
    return len(lines) * step

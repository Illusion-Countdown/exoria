# -*- coding: utf-8 -*-
# 24 张卡牌分层卡池：涵盖四大构筑流派（断链回收 / 超频写入 / 画质压榨 / 契约控场）+ 5 张特殊大招。
_ALL_24 = [
    "CUT", "SWEEP", "SLICE", "MARK_NULL", "CASCADE_ECHO",
    "STRIKE", "COMPRESS", "MULTICAST", "OVERDRIVE",
    "ECC", "LOSSY", "BITCRUSH", "DEFRAG",
    "HEAL", "SHIELD", "REGEN", "CORRODE", "AEGIS_BASH", "STASIS_TRAP",
    "RECHARGE", "BIND", "OVERDUE", "FULL_GC", "TIMESTOP",
]

CARD_POOL_ZONE = {
    1: list(_ALL_24),
    2: list(_ALL_24),
    3: list(_ALL_24),
    4: list(_ALL_24),
    5: list(_ALL_24),
}

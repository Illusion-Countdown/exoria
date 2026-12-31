# -*- coding: utf-8 -*-
"""DeepSeek 战斗特效（#206）素材、sockets、事件与绘制回归。"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from memory_run import events
from memory_run.const import W, H
from memory_run.ui import deepseek_fx
from memory_run.ui import deepseek_art
from memory_run.ui.battle_factory import create_battle
from memory_run.ui.battle_fx import BattleFx
from memory_run.ui.deepseek_fx import DeepSeekFx
from memory_run.ui.fx import FX
from memory_run.ui.render_common import draw_girl
from memory_run.run.runstate import RunState
from memory_run.events import EventBus


def _view(pose="idle", index=0, flip=False, facing="left", height=139):
    return {
        "pose": pose, "index": index, "flip": flip,
        "height": height, "foot": (800.0, 900.0), "facing": facing,
        "hurt": False, "dead": False,
    }


def _count(surf):
    return pygame.mask.from_surface(surf).count()


def test_package():
    clips = deepseek_fx._meta().get("clips", {})
    assert set(clips) == {
        "write_muzzle", "write_trace", "write_hit", "card_pulse",
        "whale_ready", "whale_wake", "whale_hit",
    }
    assert deepseek_fx._clips_ready()
    for clip_id, meta in clips.items():
        assert meta.get("frames"), clip_id
        assert deepseek_fx._image(meta["file"]) is not None, meta["file"]
    # 每一帧都可以正常取出并绘制
    surf = pygame.Surface((512, 512), pygame.SRCALPHA)
    for clip_id, meta in clips.items():
        for i in range(len(meta["frames"])):
            sx, sy = deepseek_fx._scaled_frame(clip_id, i, .5, .5)
            assert sx is not None, (clip_id, i)
    print("[ok] 7 个 clip / 帧图加载")


def test_sockets():
    fx = FX()
    bus = EventBus(strict=True)
    m = DeepSeekFx(bus, fx, _Run("deepseek"))
    assert m.available and getattr(fx, "deepseek_fx", None) is m
    # D 的 idle 第 0 帧：枪口坐标按新图集验证。
    pos = m._socket("idle", 0, False, 139, (400.0, 500.0))
    scale = 139.0 / 287.0
    assert abs(pos[0] - (400.0 + (51 - 172) * scale)) < 0.05
    assert abs(pos[1] - (500.0 + (240 - 303) * scale)) < 0.05
    # 向右镜像时横向偏移取反。
    right = m._socket("idle", 0, True, 139, (400.0, 500.0))
    assert abs((right[0] - 400.0) + (pos[0] - 400.0)) < 0.05
    # 各帧的枪口跟随后坐。
    finger = m._socket("shoot", 2, False, 139, (400.0, 500.0))
    assert finger is not None
    for i in range(4):
        assert m._socket("shoot", i, False, 139, (400.0, 500.0)) is not None
    assert m._socket("shoot", 0, False, 139, (400.0, 500.0)) != finger
    print("[ok] sockets/镜像/指尖取帧")


def test_draw_girl_info():
    surf = pygame.Surface((512, 512), pygame.SRCALPHA)
    info = {}
    draw_girl(surf, 260, 360, 0.83, gid="deepseek", facing="left",
              moving=False, info=info)
    assert info.get("pose") == "idle", info
    assert info.get("index") is not None
    assert info.get("foot") and info.get("height")
    assert info.get("flip") is False
    print("[ok] draw_girl 产出当前 DeepSeek 帧信息")


class _Run:
    def __init__(self, girl_id="deepseek"):
        self.girl_id = girl_id


def test_events_and_draw():
    fx = FX()
    bus = EventBus(strict=True)
    m = DeepSeekFx(bus, fx, _Run("deepseek"))
    # 触发右键：枪口 + 弹道；目标在左侧，idle 枪口朝左 -> 可见。
    fx.time = 1.0
    bus.emit(events.BATTLE_WRITE, start=(800, 900), end=(300, 900))
    assert len(m.effects) == 2
    bus.emit(events.BATTLE_WRITE_HIT, start=(800, 900),
             end=(300, 900), hit=True)
    assert len(m.effects) == 3
    surf = pygame.Surface((W, H), pygame.SRCALPHA)
    fx.time = 1.05
    m.draw_over(surf, None, 0, 0, _view())
    assert _count(surf) > 0

    # 出牌指尖：143ms 之前不出现，之后出现；受击取消未播放的光。
    m.effects = []
    fx.time = 2.0
    bus.emit(events.BATTLE_CARD_CAST, player=None, card=None, work=0)
    assert len(m.effects) == 1 and m.effects[0]["clip"] == "card_pulse"
    surf2 = pygame.Surface((W, H), pygame.SRCALPHA)
    fx.time = 2.1
    m.draw_over(surf2, None, 0, 0, _view())
    assert _count(surf2) == 0, "card_pulse 还没到 delay"
    fx.time = 2.15
    m.draw_over(surf2, None, 0, 0, _view())
    assert _count(surf2) > 0

    m.effects = []
    fx.time = 3.0
    bus.emit(events.BATTLE_CARD_CAST, player=None, card=None, work=0)
    bus.emit(events.BATTLE_PLAYER_HURT, player=None, dmg=1)
    assert not [e for e in m.effects if e["clip"] == "card_pulse"]

    # 鲸鱼就绪 / 追击：ring + wake 走 under，hit 走 over。
    m.effects = []
    fx.time = 4.0
    bus.emit(events.BATTLE_DEEPSEEK_READY, player=None, t=4.0)
    bus.emit(events.BATTLE_DEEPSEEK_STRIKE, player=None, target=None,
             x=700, y=500, damage=24, t=4.0)
    under = pygame.Surface((W, H), pygame.SRCALPHA)
    fx.time = 4.1
    m.draw_under(under, None, (1200, 700), 110)
    assert _count(under) > 0
    over = pygame.Surface((W, H), pygame.SRCALPHA)
    fx.time = 4.2
    m.draw_over(over, None, 0, 0, _view())
    assert _count(over) > 0
    print("[ok] 事件触发/延迟/取消与 under/over 绘制")


def test_battle_fx_suppression():
    fx = FX()
    bus = EventBus(strict=True)
    BattleFx(bus, fx)
    DeepSeekFx(bus, fx, _Run("deepseek"))
    before = len(fx.sparks)
    bus.emit(events.BATTLE_WRITE, player=None, start=(800, 900),
             end=(300, 900))
    assert len(fx.sparks) == before, "DeepSeek 仍有通用电光"
    assert len(fx.deepseek_fx.effects) == 2

    # Claude 不创建管理器，仍走旧通用电光。
    fx2 = FX()
    bus2 = EventBus(strict=True)
    BattleFx(bus2, fx2)
    DeepSeekFx(bus2, fx2, _Run("claude"))
    assert not hasattr(fx2, "deepseek_fx")
    bus2.emit(events.BATTLE_WRITE, player=None, start=(800, 900),
              end=(300, 900))
    assert len(fx2.sparks) > 0
    print("[ok] DeepSeek 专用特效替换通用电光，Claude 保持旧路径")


def test_factory_wiring():
    level = {
        "code": "fx_test", "title": "fx_test", "cn": "fx_test",
        "zone": 0, "danger": 1, "boss": False,
        "nodes": [{"id": "scope", "kind": "ROOT", "p": [0.5, 0.08],
                   "name": "SCOPE"}],
        "edges": [],
    }
    run = RunState(level=level, deck_keys=[], girl_id="deepseek")
    b = create_battle(run)
    assert getattr(b.fx, "deepseek_fx", None) is not None
    print("[ok] create_battle 接线")


def main():
    pygame.init()
    pygame.display.set_mode((64, 64))
    test_package()
    test_sockets()
    test_draw_girl_info()
    test_events_and_draw()
    test_battle_fx_suppression()
    test_factory_wiring()
    pygame.quit()
    print("DEEPSEEK FX OK")


if __name__ == "__main__":
    main()

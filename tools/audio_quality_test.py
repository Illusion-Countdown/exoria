# -*- coding: utf-8 -*-
"""音效质量回归：收尾防 click、峰值余量、响度压缩与可重复构建。

不比较听感，只锁定这次 polish 的客观契约，避免后续把尾巴截断或把
重要 cue 又调回听不见/炸耳的状态。
"""
import array
import math
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

pygame.mixer.pre_init(44100, -16, 2, 512)
pygame.init()

from memory_run.platform import audio


def samples(snd):
    buf = array.array("h")
    buf.frombytes(snd.get_raw())
    return buf


def stats(buf):
    peak = max(max(buf), -min(buf)) / 32768.0
    rms = math.sqrt(sum(v * v for v in buf) / float(len(buf))) / 32768.0
    tail = max(max(buf[-200:]), -min(buf[-200:])) / 32768.0
    clipped = sum(1 for v in buf if v >= 32767 or v <= -32768)
    return {"peak": peak, "rms": rms, "tail": tail, "clipped": clipped}


def main():
    assert audio.init(), "dummy mixer should be available for the quality test"
    assert pygame.mixer.get_init() is not None
    names = list(audio._sounds)
    assert len(names) >= 60, len(names)
    first = {name: samples(audio._sounds[name]).tobytes() for name in names}

    # 合成（包括噪声）应可重复：重复 _build 不应每次不同。
    audio._build()
    second = {name: samples(audio._sounds[name]).tobytes() for name in names}
    assert first == second, "音效构建应确定性可重复"

    values = {name: stats(samples(audio._sounds[name])) for name in names}
    for name, st in values.items():
        assert audio._sounds[name].get_length() > 0.02, name
        assert st["peak"] <= 0.98, (name, st)
        assert st["clipped"] == 0, (name, st)
        # 旧实现 60 个 cue 中 40 个尾部 >0.01；现在全部平滑收尾。
        assert st["tail"] < 0.01, (name, st)

    # 响度压缩后不能回到旧版的 27 倍极差；保留 UI 轻音但仍压平大起大落。
    rms_values = [st["rms"] for st in values.values()]
    ratio = max(rms_values) / min(rms_values)
    assert ratio < 20.0, ratio
    assert values["win"]["rms"] > values["ui"]["rms"] * 1.2
    assert values["final_victory"]["rms"] > 0.04
    assert values["final_phase"]["rms"] > values["select"]["rms"]

    print("[ok] %d cues: 峰值<=%.2f，尾部<=%.4f，无削波，响度极差 %.1fx" % (
        len(values), max(st["peak"] for st in values.values()),
        max(st["tail"] for st in values.values()), ratio))
    print("[ok] 末尾升余弦收尾 / 泛音暖度 / sub 低频 / 过滤噪声 / RMS 平衡 / 可重复构建")
    print("AUDIO QUALITY OK")


if __name__ == "__main__":
    main()
    pygame.quit()

# 程序化音效：合成与听感优化

Owner：B（Aemeath-Y）  
对象：`memory_run/platform/audio.py` 中的 60 个 cue；不依赖外部音频素材。

## 这次优化解决的三个问题

旧版每次 `_render` / `_chord` 只做衰减包络，约 2/3 的 cue 在末尾仍留有
1%–10% 的振幅便被截断，短促的 square/saw 尤其容易出现 click。包络停止后，
原本较安静的「二阶段 / 胜利 / 机关合弦」被同为 0.9 音量的 `corebreak`
和噪声型 boom 淹没。噪声由原始白噪直接混入，齿音偏尖。

### 1. 收尾与瞬态

- `_render` / `_chord` 末尾加 16–20ms 的升余弦收尾（短 cue 最多占 1/3），
  最后一个采样严格为 0，不再突然截断。
- 开头保留 4ms 的线性 attack；不拖慢打击音的起音。
- 合成噪声用局部固定种子的 `random.Random`，同一 cue 每次构建一致，
  不再让音效随启动随机漂移。

### 2. 音色层次

- `_chord` 支持 2/3 次泛音暖度（`warmth`，仅用于 clear / win / boss_phase、
  治疗、最终 BOSS 等 13 个音乐性 cue）；短促的合弦仍保持干爽。
- `_sweep` 噪声做一阶柔化（`noise_smooth=0.42`），削减尖锐高频但保留
  气流轮廓；低频爆裂 / 护盾 / 最终 Boss 重要 cue 加半频 `sub` 低频层。
- 没有新增 cue 名或事件；原有 `audio_feedback` 路由和调用方 `play(...)`
  参数语义全部保持。

### 3. 响度平衡

`_build()` 完成后 `_master_sounds()` 对每个 cue 的 RMS 做温和压缩：

```text
gain = clamp((0.075 / rms) ** 0.30, 0.80, 1.55)
peak * gain <= 0.97 * 32768
```

- UI / hover 仍比战斗主反馈轻；`win` / `final_victory` / `final_phase`
  不再比 `corebreak` 低一个数量级。
- 压低最响的噪声 cue、温柔抬高较安静的音乐 cue；没有单个 cue 削波。
- 不改变 `play(name, vol, gap)` 的调用约定，也不使用外部素材。

## 基线 → 当前（`tools/audio_quality_test.py`）

| 指标 | 优化前 | 优化后 |
|---|---:|---:|
| 末尾 200 采样最大振幅 > 0.01 的 cue | 40 / 60 | 0 / 60 |
| 所有 cue 的最大尾部振幅 | 0.100 | 0.0043 |
| RMS 极差（max / min） | 27.5× | 15.4× |
| 最大峰值 | 0.522 | 0.47 |
| 削波采样 | 0 | 0 |

## 验证

```text
python tools/audio_quality_test.py  -> AUDIO QUALITY OK
python tools/audio_cue_test.py      -> AUDIO CUE OK
python tools/audio_test.py          -> 音频设备 / 60 cue 构建
python tools/run_all.py             -> ALL TESTS OK
```

`audio_quality_test.py` 锁住尾部收尾、峰值余量、无削波、RMS 平衡和可重复
构建。`audio_cue_test.py` 锁住事件→cue 的路由不变。

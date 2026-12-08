# Supplementary listening examples

This folder accompanies the manuscript *A Weighted Phase Interference Model for Pentatonic Melody
Synthesis: Quantum-Inspired Phase Accumulation*. It provides what a printed figure cannot: the
same four conditions as Figure 4 rendered as audio, three examples per condition instead of one,
plus the raw interference curve behind Table 5.

## Contents

```
supplementary/
├── melodies/                      12 examples: .mid (paper pipeline) + .wav (listening render)
│   ├── GT_P25.mid / .wav …        4 conditions × percentiles 25/50/75
│   └── manifest.json              sequence, MPN, MCS, fold, held-out piece, file names
├── corpus/zheng_sequences.json    the 30 pieces as pitch-class segments (14,222 transitions,
│                                  873 non-overlapping 16-note windows)
├── interference/
│   └── table5_interference_curve.csv   8-point hardware curve, three independent runs
├── make_examples.py               regenerates melodies/*.mid and manifest.json
└── tools/
    ├── midi2wav.swift             offline MIDI renderer (macOS AVAudioEngine, GS DLS bank)
    └── render_audio.py            batch render + per-note pitch verification
```

## How the examples were chosen (rule-based, not hand-picked)

Each condition is sorted by Note Progress Match (MPN) in ascending order and the example at
`idx = int(p/100 · n)` is taken for `p ∈ {25, 50, 75}`. With `n = 1500` for the three models the
middle example is index 750, i.e. rank 751 — **the same sample drawn as the median row of
that figure**; with `n = 873` for the corpus the middle example is window 437, also identical to
that figure. The P25/P75 pairs therefore bracket the median at the quartiles rather than at the
extremes, so no condition is represented by its best or worst output.

| Condition | Percentile | Rank | MPN (%) | MCS (%) | Held-out piece in that fold | Files |
|---|---|---|---|---|---|---|
| GT (corpus) | P25 | 219/873 | 75.05 | 31.25 | 17 春到湘江 | `GT_P25` |
| GT (corpus) | P50 | 437/873 | 81.67 | 50.00 | 15 幻想曲 | `GT_P50` |
| GT (corpus) | P75 | 655/873 | 87.25 | 25.00 | 29 雪山春晓 | `GT_P75` |
| WPIM | P25 | 376/1500 | 82.62 | 25.00 | 22 云裳诉 | `WPIM_P25` |
| WPIM | P50 | 751/1500 | 84.78 | 37.50 | 08 陈杏元落院 | `WPIM_P50` |
| WPIM | P75 | 1126/1500 | 87.84 | 50.00 | 04 寒鸦戏水 | `WPIM_P75` |
| BMA | P25 | 376/1500 | 74.49 | 31.25 | 07 陈杏元和番 | `BMA_P25` |
| BMA | P50 | 751/1500 | 78.35 | 25.00 | 03 月儿高 | `BMA_P50` |
| BMA | P75 | 1126/1500 | 82.42 | 37.50 | 02 高山流水（浙江筝曲） | `BMA_P75` |
| Rule-based | P25 | 376/1500 | 74.47 | 43.75 | 28 草原英雄小姐妹 | `Rule_P25` |
| Rule-based | P50 | 751/1500 | 78.77 | 56.25 | 21 云岭音画 | `Rule_P50` |
| Rule-based | P75 | 1126/1500 | 82.41 | 50.00 | 28 草原英雄小姐妹 | `Rule_P75` |

Pipeline settings are those of the leave-one-piece-out evaluation: W_base rebuilt from the 29
remaining pieces in each fold, φ bounded (`φ = π(1 − W_base/W_max)`), last note not forced to the
gong, seed `20261130 + 1000·(fold+1)`, 50 melodies per model per fold.

## Audio rendering

* Sound source: the GS DLS bank shipped with macOS, GM program 107 (Koto) — a plucked timbre
  appropriate to the guzheng corpus. No external soundfont or synthesiser is required.
* Format: 44.1 kHz mono, 16-bit PCM, ~10.3 s per example (16 notes at 120 BPM plus a 2 s tail).
* Note lengths in the audio render are 1.6 beats instead of the paper's 1.0 beat, so that the
  plucked decay rings through the next onset; pitch content is unchanged. The committed `.mid`
  files use the exact paper settings (tempo 120, uniform 1.0-beat notes, velocity 100).
* Peak normalised to −1 dBFS with a 30 ms fade-out.
* Every note of every file was verified by autocorrelation against the intended scale degree
  (16/16 notes per file). The check uses autocorrelation rather than an FFT peak because the
  plucked tone's 2nd and 3rd partials sit above the fundamental and mislead naive peak picking.

## Reproduce

```bash
cd supplementary
python make_examples.py --check      # recompute and compare with the committed manifest
python make_examples.py              # rewrite melodies/*.mid + manifest.json (byte-identical)

swiftc -O tools/midi2wav.swift -o tools/midi2wav   # macOS only
python tools/render_audio.py         # rewrite *.wav and verify all 192 notes
```

Both steps are deterministic: re-running them reproduces the committed files byte for byte.

## Interference curve (Table 5)

`interference/table5_interference_curve.csv` lists, for each of the eight phase settings,
`ideal_P0 = (1 + cos θ)/2`, the measured P(|0⟩) of both independent runs on `gd_qc1`
(1024 shots each), and the readout-corrected values. The averaged TVD is the mean of the
per-point `|p − q|`: for a binary outcome this equals the total-variation distance
`½(|p − q| + |(1−p) − (1−q)|)`, i.e. 0.0159, 0.0161 and 0.0242 for runs 1-3. Raw job records are in
`../hardware/results/`.

## 中文说明

本目录随稿提供四条件各 3 条旋律（共 12 条）的 MIDI 与音频，选取规则为“按 MPN 升序取 25/50/75
分位”，中位样本与代表旋律图（中文版图 4／英文版图 6）的中位行完全一致（GT 第 437/873 窗，各模型第 751/1500 条），非人工挑选。
音频由 macOS 内置 GS 音源离线渲染，逐音自相关核验音高，16/16 全部命中。`corpus/` 为 30 首曲目的
音级序列，`interference/` 为表 5 的 8 点曲线（两次独立运行）。

## Reproducing the main tables

`../reproduce/` holds the scripts that produce Tables 3, 4 and 6, together with their committed
outputs in `../reproduce/results/`. From that directory:

```bash
python zheng_wbase.py         # corpus -> w_base (14222 transitions)
python lopo_zheng.py          # Table 3
python diag_lsi_ablation.py   # Table 4
python diversity_zheng.py     # Table 6
```

`corpus/zheng_sequences.json` is the frozen input to all of them. It carries `transitions`
and `pseudo_transitions` per piece (corpus total 14,222 and 1,928, i.e. 13.6%). The MusicXML
transcriptions the sequences were extracted from are not redistributed; the extraction rule
itself is in `reproduce/zheng_extract.py`, which runs against a local copy of the scores.

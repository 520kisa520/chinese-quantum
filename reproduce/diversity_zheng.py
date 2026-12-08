#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""30 首古筝曲留一曲交叉验证口径下重算多样性与新颖性（GT n=873，与表3 lopo_zheng.json 同口径）。

与 diversity_lopo.py（6 首）同构，差异仅在语料与相位口径：
- 语料：30 首 MusicXML（调号切段 + 偏音过滤 + 同音合并），复用 lopo_zheng.piece_segments
- 相位：bounded（φ=π(1−W/Wmax)）、末音不强制归宫（force_last_gong=False），与表3 完全一致

多样性指标：
- lev：两两归一化编辑距离（60 对抽样）
- d4：distinct-4gram 比例
- overlap：生成序列与 GT 语料 16 音窗的完全重合率（新颖性）
- unique：唯一序列数（去重诊断）

输出 results/diversity_zheng.json
"""
from __future__ import annotations

import itertools
import json
import random
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "english_version"))

import comparison_experiment as CE  # noqa: E402
import WPIM  # noqa: E402
from lopo_zheng import (  # noqa: E402
    N_PER_FOLD,
    WINDOW,
    SEED,
    apply_w,
    count_transitions,
    normalise,
    piece_segments,
    windows_of_segments,
)


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] != b[j - 1]))
        prev = cur
    return prev[-1]


def pairwise_lev(seqs, length, pairs=60, seed=7):
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(seqs), size=min(pairs, len(seqs)), replace=False)
    sample = [list(seqs[i][:length]) for i in pick]
    return float(np.mean([lev(a, b) / length for a, b in itertools.combinations(sample, 2)]))


def distinct_ngram(seqs, n=4):
    gram, total = set(), 0
    for s in seqs:
        total += max(1, len(s) - n + 1)
        gram.update(tuple(s[i:i + n]) for i in range(len(s) - n + 1))
    return len(gram) / total, len(gram)


def novelty(seqs, gt, length=16):
    pool = set()
    for s in gt:
        pool.update(tuple(s[i:i + length]) for i in range(len(s) - length + 1))
    hit = tot = 0
    for s in seqs:
        for i in range(len(s) - length + 1):
            tot += 1
            hit += tuple(s[i:i + length]) in pool
    return (100.0 * hit / tot) if tot else 0.0


def main():
    pieces = piece_segments()
    names = sorted(pieces)
    acc = {"GT": [], "WPIM": [], "BMA": [], "Rule": []}

    for fi, held in enumerate(names):
        train = []
        for k in names:
            if k != held:
                train.extend(pieces[k])
        W = normalise(count_transitions(train))
        apply_w(W, phi_mode="bounded", force_last_gong=False)
        gt = windows_of_segments(pieces[held])
        if not gt:
            continue
        seed = SEED + 1000 * (fi + 1)
        np.random.seed(seed)
        random.seed(seed)
        WPIM.reset_grover_rng(seed)
        acc["GT"].extend(gt)
        acc["WPIM"].extend(WPIM.generate_melody_by_measures(4)[0] for _ in range(N_PER_FOLD))
        acc["BMA"].extend(CE.generate_native_bma_melody(WINDOW) for _ in range(N_PER_FOLD))
        acc["Rule"].extend(CE.generate_rule_based_melody(WINDOW) for _ in range(N_PER_FOLD))
        print(f"  折 {fi + 1:02d}/30  留出 {held:<22} GT 窗 {len(gt)}")

    out = {}
    print()
    print(f"{'':<7}{'n':>5}{'两两归一化编辑距离':>18}{'distinct-4gram':>16}{'与语料16音重合率':>17}")
    for k in ("GT", "WPIM", "BMA", "Rule"):
        v = acc[k]
        d4, ng = distinct_ngram(v)
        lv = pairwise_lev(v, 16)
        nov = novelty(v, acc["GT"]) if k != "GT" else float("nan")
        out[k] = {"n": len(v), "lev": lv, "d4": d4, "d4_types": ng,
                  "overlap_pct": None if k == "GT" else nov}
        print(f"{k:<7}{len(v):>5}{lv:>18.3f}{d4:>16.3f}"
              f"{('—' if k == 'GT' else f'{nov:.2f}'):>17}")

    # 唯一序列数（满分重复诊断）
    for k in ("WPIM", "BMA", "Rule"):
        out[k]["unique"] = len({tuple(s) for s in acc[k]})

    (HERE / "results" / "diversity_zheng.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf8")
    print("\nwritten results/diversity_zheng.json")


if __name__ == "__main__":
    main()

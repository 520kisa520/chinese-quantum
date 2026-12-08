#!/usr/bin/env python3
"""30 首全量语料下的机制消融（四条件），用于更新 4.2.3 / 4.3.3 的 LSI 数字。

与 ablation_phase.py 同构，差异：
  1. 语料 = 30 首 MusicXML（zheng_sequences.json，873 个 16 音窗）
  2. 相位 = bounded（φ=π(1−W/Wmax)，修复后口径）
  3. 末音不强制归宫（修复后口径）
四条件：full / no_phase / inst_phase / markov，各 300 条，长 16。
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CODE = HERE.parent  # repo root
SEQ = HERE.parent / "supplementary" / "corpus" / "zheng_sequences.json"
sys.path.insert(0, str(CODE / "english_version"))
sys.path.insert(0, str(HERE))

import comparison_experiment as CE  # noqa: E402
import WPIM  # noqa: E402
from lsi_bc import null_dist  # noqa: E402

N, L, SEED = 1000, 16, 20261130


def gt_windows():
    d = json.load(open(SEQ, encoding="utf-8"))
    out = []
    for k, v in d.items():
        for seg in v["segments_seq"]:
            out.extend([seg[i:i + L] for i in range(0, len(seg) - L + 1, L)])
    return out


def count_transitions(seqs):
    c = np.zeros((5, 5))
    for s in seqs:
        for a, b in zip(s, s[1:]):
            c[a, b] += 1
    return c


def normalise(c):
    row = c.sum(axis=1, keepdims=True)
    return np.divide(c, row, out=np.zeros_like(c), where=row > 0)


def generate(mode, W, phi, rng):
    S, Ph = [0], 0.0
    while len(S) < L:
        cur = S[-1]
        C = [j for j in range(5) if W[cur, j] > 0] or [cur]
        sc = []
        for k in C:
            w = W[cur, k]
            if mode == "markov":
                v = w
            else:
                if mode == "no_phase":
                    m = 1.0
                elif mode == "inst_phase":
                    m = 1.0 + np.cos(phi[cur, k])
                else:
                    m = 1.0 + np.cos(phi[cur, k] - Ph)
                step = WPIM.STEP_PREFERENCE.get(WPIM.calculate_distance(cur, k), 1.0)
                v = w * m * step
            sc.append(v)
        sc = np.array(sc, dtype=float)
        p = np.ones_like(sc) / len(sc) if sc.sum() <= 0 else sc / sc.sum()
        nx = int(rng.choice(C, p=p))
        S.append(nx)
        Ph = (Ph + phi[cur, nx]) % (2 * np.pi)
    return S


def main():
    gt = gt_windows()
    W = normalise(count_transitions(gt))
    wmax = float(W.max())
    phi = np.pi * (1.0 - W / wmax)
    CE.W_base = W

    print(f"30 首全量语料：GT n={len(gt)}，各条件 {N} 条\n")
    rng_lsi = np.random.default_rng(SEED)
    print(f"{'条件':<10}{'MCS':>8}{'MPN':>8}{'MIS':>7}{'LSI*':>9}{'p':>8}")
    res = {}

    def row(name, seqs):
        mcs = np.mean([CE.score_mcs(s) for s in seqs])
        mpn = np.mean([CE.score_mpn(s) for s in seqs])
        mis = np.mean([CE.score_mis(s) for s in seqs])
        raw = CE.compute_lsi(seqs)
        nulls = null_dist(seqs, rng_lsi, b=200)
        star = raw - float(np.mean(nulls))
        p = (1 + sum(1 for x in nulls if x >= raw)) / (len(nulls) + 1)
        print(f"{name:<10}{mcs:>8.2f}{mpn:>8.2f}{mis:>7.2f}{star:>+9.4f}{p:>8.4f}")
        return dict(mcs=mcs, mpn=mpn, mis=mis, lsi_raw=raw, lsi_star=star, p=p, n=len(seqs))

    res["GT"] = row("GT", gt)
    _offset = {"full": 1, "no_phase": 2, "inst_phase": 3, "markov": 4}
    for mode in ("full", "no_phase", "inst_phase", "markov"):
        rng = np.random.default_rng(SEED + _offset[mode])
        seqs = [generate(mode, W, phi, rng) for _ in range(N)]
        res[mode] = row(mode, seqs)

    dst = HERE / "results" / "lsi_ablation_30.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写入 {dst}")


if __name__ == "__main__":
    main()

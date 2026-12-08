#!/usr/bin/env python3
"""长程结构指数的偏差校正估计量。

背景
----
二阶条件互信息 I(s_t; s_{t−2} | s_{t−1}) 的插件估计量在小样本下显著上偏：同一批 BMA
序列，n=50 时报 0.079，n=300 时报 0.014，而 BMA 在构造上就是一阶过程，真值应为 0。
若不校正，「基线≈0、本文>0」的对比会被样本量与序列长度共同污染，甚至方向反转。

定义
----
LSI* = I_obs − E[ I_null ]，其中 I_null 由「对该条件自身拟合一阶马尔可夫链、再按同 n
同长度重采样」得到。这才是「超出二阶结构的量」的无偏口径，且对任意样本量可比。

同时给出 bootstrap 置信区间（对序列重采样，零假设期望固定）。

用法
----
    python reproduce/lsi_bc.py
"""
from __future__ import annotations

import itertools
import json
import random
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CODE = HERE.parent  # repo root
sys.path.insert(0, str(CODE / "english_version"))
sys.path.insert(0, str(HERE))

import comparison_experiment as CE  # noqa: E402
import WPIM  # noqa: E402

ALPHA = 0.5          # 一阶零假设的加性平滑（Jeffreys）
B_NULL = 200         # 每个条件生成多少组零假设副本（用于单侧 Monte-Carlo 检验）
B_BOOT = 1000
SEED = 20261130


def plugin_lsi(seqs):
    return CE.compute_lsi(seqs)


def fit_first_order(seqs):
    counts = np.full((5, 5), ALPHA)
    for s in seqs:
        for a, b in zip(s, s[1:]):
            counts[a, b] += 1
    return counts / counts.sum(axis=1, keepdims=True)


def sample_from(P, lengths, rng):
    out = []
    for L in lengths:
        s = [int(rng.integers(0, 5))]
        for _ in range(L - 1):
            s.append(int(rng.choice(5, p=P[s[-1]])))
        out.append(s)
    return out


def null_dist(seqs, rng, b=B_NULL):
    P = fit_first_order(seqs)
    lengths = [len(s) for s in seqs]
    return [plugin_lsi(sample_from(P, lengths, rng)) for _ in range(b)]


def excess(seqs, rng):
    obs = plugin_lsi(seqs)
    bias = null_mean(seqs, rng)
    return obs - bias, obs, bias


def bootstrap(seqs, bias, rng, b=B_BOOT):
    n = len(seqs)
    vals = []
    for _ in range(b):
        idx = rng.integers(0, n, n)
        vals.append(plugin_lsi([seqs[i] for i in idx]) - bias)
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def main():
    # 30 首语料口径：GT 取 16 音窗，消融四条件复用 diag_lsi_ablation.generate（闭式相位，
    # 不经 shots 采样，以便把散粒噪声排除在 LSI 估计之外）。
    from diag_lsi_ablation import gt_windows, count_transitions, normalise, generate

    rng = np.random.default_rng(SEED)
    gt = gt_windows()
    W = normalise(count_transitions(gt))
    phi = np.pi * (1.0 - W / float(W.max()))
    CE.W_base = W

    conds = {"GT": gt}
    for mode in ("full", "no_phase", "inst_phase", "markov"):
        r = np.random.default_rng(SEED)
        conds[mode] = [generate(mode, W, phi, r) for _ in range(300)]
    np.random.seed(SEED)
    random.seed(SEED)
    conds["BMA"] = [CE.generate_native_bma_melody(16) for _ in range(300)]
    conds["Rule"] = [CE.generate_rule_based_melody(16) for _ in range(300)]

    print()
    print("=" * 100)
    print(f"LSI 偏差校正估计   α={ALPHA}  零假设副本 B={B_NULL}   bootstrap B={B_BOOT}")
    print("=" * 100)
    print(f"{'条件':<12}{'n':>5}{'原始 I':>9}{'一阶期望':>10}{'LSI*':>9}{'单侧 p':>10}")
    out = {}
    for k, seqs in conds.items():
        obs = plugin_lsi(seqs)
        nulls = null_dist(seqs, rng)
        bias = float(np.mean(nulls))
        pval = (1 + sum(1 for v in nulls if v >= obs)) / (len(nulls) + 1)
        out[k] = {"n": len(seqs), "raw": obs, "null": bias, "lsi_star": obs - bias,
                  "p_one_sided": pval}
        print(f"{k:<12}{len(seqs):>5}{obs:>9.4f}{bias:>10.4f}{obs - bias:>9.4f}{pval:>10.4f}")

    print()
    print("关键对照（相对 markov 的增量，同一零假设）：")
    base = out["markov"]["lsi_star"]
    for k in ("no_phase", "inst_phase", "full"):
        print(f"  ΔLSI*({k:<10} − markov) = {out[k]['lsi_star'] - base:+.4f}")
    print(f"  LSI*(GT)      = {out['GT']['lsi_star']:.4f}")
    print(f"  LSI*(full)    = {out['full']['lsi_star']:.4f}")
    print(f"  full / GT     = {out['full']['lsi_star'] / out['GT']['lsi_star'] * 100:.1f}%")

    dst = HERE / "results" / "lsi_bc.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n结果已写入 {dst}")


if __name__ == "__main__":
    main()

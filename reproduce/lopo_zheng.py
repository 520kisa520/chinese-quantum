#!/usr/bin/env python3
"""30 首古筝曲留一曲交叉验证（Leave-One-Piece-Out），重算表3/表4。

与 lopo.py 同构，差异仅在语料：由 6 首 MIDI 换为 30 首 MusicXML（调号切段 + 偏音过滤 + 同音合并）。
每折留一首：其余 29 首重建 W，测试曲目各段切 16 音窗作 GT；三模型各生成 50 条。
"""
from __future__ import annotations
import json
import random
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

N_PER_FOLD = 50
WINDOW = 16
SEED = 20261130


def piece_segments():
    """30 首 → {stem: [seg1, seg2, ...]}（转调切段，段内为音级序列）。"""
    d = json.load(open(SEQ, encoding="utf-8"))
    return {k: v["segments_seq"] for k, v in d.items()}


def windows_of_segments(segs, size=WINDOW):
    """各段内切非重叠 16 音窗，合并。"""
    out = []
    for seg in segs:
        out.extend([seg[i:i + size] for i in range(0, len(seg) - size + 1, size)])
    return out


def apply_w(W, phi_mode="raw", force_last_gong=True):
    WPIM.W_base = W
    WPIM.PHI_MODE = phi_mode
    WPIM.phi_matrix = WPIM.set_phi_matrix(W)
    WPIM.FORCE_LAST_GONG = force_last_gong
    CE.W_base = W


def count_transitions(sequences):
    c = np.zeros((5, 5))
    for seq in sequences:
        for a, b in zip(seq, seq[1:]):
            c[a, b] += 1
    return c


def normalise(c):
    row = c.sum(axis=1, keepdims=True)
    return np.divide(c, row, out=np.zeros_like(c), where=row > 0)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--phi", choices=["raw", "bounded"], default="bounded")
    ap.add_argument("--last-gong", dest="last_gong", action="store_true", default=False)
    ap.add_argument("--out", default="lopo_zheng.json")
    args = ap.parse_args()

    pieces = piece_segments()
    names = sorted(pieces)
    print(f"配置：phi={args.phi} 末音归宫={args.last_gong}")
    print(f"参与留一验证的曲目 {len(names)} 首：")
    for n in names:
        w = windows_of_segments(pieces[n])
        print(f"  {n:<22} 段数={len(pieces[n]):<3} 16音窗={len(w)}")

    acc = {"GT": [], "WPIM": [], "BMA": [], "Rule": []}
    folds = []
    for fi, held in enumerate(names):
        train = []
        for k in names:
            if k != held:
                train.extend(pieces[k])
        W = normalise(count_transitions(train))
        apply_w(W, phi_mode=args.phi, force_last_gong=args.last_gong)
        gt = windows_of_segments(pieces[held])
        if not gt:
            continue
        fold_seed = SEED + 1000 * (fi + 1)
        np.random.seed(fold_seed)
        random.seed(fold_seed)
        WPIM.reset_grover_rng(fold_seed)
        gen = {
            "WPIM": [WPIM.generate_melody_by_measures(4)[0] for _ in range(N_PER_FOLD)],
            "BMA": [CE.generate_native_bma_melody(WINDOW) for _ in range(N_PER_FOLD)],
            "Rule": [CE.generate_rule_based_melody(WINDOW) for _ in range(N_PER_FOLD)],
        }
        row = {"held_out": held, "train_pieces": len(train), "gt_windows": len(gt)}
        acc["GT"].extend(gt)
        for k, v in gen.items():
            acc[k].extend(v)
            row[k] = {
                "MCS": float(np.mean([CE.score_mcs(s) for s in v])),
                "MPN": float(np.mean([CE.score_mpn(s) for s in v])),
            }
        row["GT_metrics"] = {
            "MCS": float(np.mean([CE.score_mcs(s) for s in gt])),
            "MPN": float(np.mean([CE.score_mpn(s) for s in gt])),
        }
        folds.append(row)
        print(f"  留出 {held:<22} GT窗={len(gt):<3} "
              f"GT(MPN={row['GT_metrics']['MPN']:.1f}) "
              f"WPIM(MPN={row['WPIM']['MPN']:.1f}) BMA({row['BMA']['MPN']:.1f})")

    print()
    print("=" * 96)
    print(f"合并后  GT n={len(acc['GT'])}   每模型 n={len(acc['WPIM'])}（30 折 × {N_PER_FOLD}）")
    print("=" * 96)
    from lsi_bc import null_dist
    rng_lsi = np.random.default_rng(SEED)
    print(f"{'':<8}{'MCS(%)':>17}{'MPN(%)':>17}{'MIS(半音)':>14}{'LSI*':>9}{'p':>8}")
    res = {}
    for k in ("GT", "WPIM", "BMA", "Rule"):
        v = acc[k]
        mcs = [CE.score_mcs(s) for s in v]
        mpn = [CE.score_mpn(s) for s in v]
        mis = [CE.score_mis(s) for s in v]
        raw = CE.compute_lsi(v)
        nulls = null_dist(v, rng_lsi)
        star = raw - float(np.mean(nulls))
        pval = (1 + sum(1 for x in nulls if x >= raw)) / (len(nulls) + 1)
        res[k] = {"MCS": (float(np.mean(mcs)), float(np.std(mcs, ddof=1))),
                  "MPN": (float(np.mean(mpn)), float(np.std(mpn, ddof=1))),
                  "MIS": (float(np.mean(mis)), float(np.std(mis, ddof=1))),
                  "LSI_raw": float(raw), "LSI_star": float(star), "p_one_sided": float(pval),
                  "n": len(v)}
        print(f"{k:<8}{res[k]['MCS'][0]:>9.2f}±{res[k]['MCS'][1]:<6.2f}"
              f"{res[k]['MPN'][0]:>9.2f}±{res[k]['MPN'][1]:<6.2f}"
              f"{res[k]['MIS'][0]:>8.2f}±{res[k]['MIS'][1]:<4.2f}"
              f"{star:>9.4f}{pval:>8.4f}")

    print()
    print("相对 GT 的 |Δ|（按表中两位小数计算，便于逐格复算）：")
    for k in ("WPIM", "BMA", "Rule"):
        print(f"  {k:<6}" + "  ".join(
            f"|Δ{m}|={abs(round(res[k][m][0], 2) - round(res['GT'][m][0], 2)):6.2f}" for m in ("MCS", "MPN", "MIS")))

    from scipy import stats as sps

    def cohen_d(a, b):
        a, b = np.asarray(a, float), np.asarray(b, float)
        sp = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
        return 0.0 if sp < 1e-12 else float((a.mean() - b.mean()) / sp)

    def hedge(a, b):
        return cohen_d(a, b) * (1 - 3 / (4 * (len(a) + len(b)) - 9))

    tests = []
    for m in ("MCS", "MPN", "MIS"):
        va = [getattr(CE, "score_" + {"MCS": "mcs", "MPN": "mpn", "MIS": "mis"}[m])(x) for x in acc["WPIM"]]
        for b in ("BMA", "Rule"):
            vb = [getattr(CE, "score_" + {"MCS": "mcs", "MPN": "mpn", "MIS": "mis"}[m])(x) for x in acc[b]]
            t, pv = sps.ttest_ind(va, vb, equal_var=False)
            na, nb = len(va), len(vb)
            sda, sdb = np.var(va, ddof=1), np.var(vb, ddof=1)
            df = (sda / na + sdb / nb) ** 2 / ((sda / na) ** 2 / (na - 1) + (sdb / nb) ** 2 / (nb - 1))
            tests.append([m, b, float(t), float(df), float(pv), cohen_d(va, vb), hedge(va, vb)])
    order = np.argsort([x[4] for x in tests])
    prev = 0.0
    for rank, i in enumerate(order):
        prev = max(prev, min(1.0, (len(tests) - rank) * tests[i][4]))
        tests[i].append(prev)
    print()
    print("WPIM vs 基线（Welch + Hedges g + Holm）")
    for m, b, t, df, pv, d, g, q in tests:
        print(f"  {m:<4} WPIM-{b:<5} d={d:+6.2f} g={g:+6.2f} t={t:+7.2f} df={df:6.1f} "
              f"p={pv:.2e} Holm={q:.2e}")

    dst = HERE / "results" / args.out
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps({"folds": folds, "pooled": res,
                               "tests": [dict(zip(("metric", "vs", "t", "df", "p", "d", "g", "holm"), x))
                                         for x in tests]}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\n结果已写入 {dst}")


if __name__ == "__main__":
    main()

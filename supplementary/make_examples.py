#!/usr/bin/env python3
"""Regenerate the listening examples (MIDI) reported with the paper.

Pipeline is identical to the leave-one-piece-out evaluation:
  * 30 pieces, one held out per fold, W_base rebuilt from the other 29;
  * phi = bounded, last note not forced to the gong;
  * 50 melodies per model per fold  ->  1500 per model, 873 GT windows;
  * example selection is rule-based: sort each condition by MPN ascending and take
    idx = int(p/100 * n) for p in (25, 50, 75).  For p = 50 this reproduces the
    median sample drawn in Figure 4 (GT: 437/873, each model: 751/1500).

Usage
    python supplementary/make_examples.py                 # write .mid + manifest.json
    python supplementary/make_examples.py --check         # verify against committed manifest

Audio (.wav) is rendered separately with macOS GS DLS synth (see README):
    supp_tools/midi2wav  (AVAudioEngine offline render, GM 107 Koto)
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "english_version"))

import comparison_experiment as CE  # noqa: E402
import WPIM  # noqa: E402

N_PER_FOLD = 50
WINDOW = 16
SEED = 20261130
PCTS = (25, 50, 75)
CONDS = ("GT", "WPIM", "BMA", "Rule")


def piece_segments(corpus: Path):
    d = json.loads(corpus.read_text(encoding="utf-8"))
    return {k: v["segments_seq"] for k, v in d.items()}


def windows_of_segments(segs, size=WINDOW):
    out = []
    for seg in segs:
        out.extend([seg[i:i + size] for i in range(0, len(seg) - size + 1, size)])
    return out


def count_transitions(sequences):
    c = np.zeros((5, 5))
    for seq in sequences:
        for a, b in zip(seq, seq[1:]):
            c[a, b] += 1
    return c


def normalise(c):
    row = c.sum(axis=1, keepdims=True)
    return np.divide(c, row, out=np.zeros_like(c), where=row > 0)


def apply_w(W):
    WPIM.W_base = W
    WPIM.PHI_MODE = "bounded"
    WPIM.phi_matrix = WPIM.set_phi_matrix(W)
    WPIM.FORCE_LAST_GONG = False
    CE.W_base = W


def collect(pieces):
    names = sorted(pieces)
    acc = {k: [] for k in CONDS}
    for fi, held in enumerate(names):
        train = []
        for k in names:
            if k != held:
                train.extend(pieces[k])
        apply_w(normalise(count_transitions(train)))

        fold_seed = SEED + 1000 * (fi + 1)
        np.random.seed(fold_seed)
        random.seed(fold_seed)
        WPIM.reset_grover_rng(fold_seed)

        for s in windows_of_segments(pieces[held]):
            acc["GT"].append((list(s), CE.score_mpn(s), CE.score_mcs(s), held, fi))
        for cond, seqs in (
            ("WPIM", [WPIM.generate_melody_by_measures(4)[0] for _ in range(N_PER_FOLD)]),
            ("BMA", [CE.generate_native_bma_melody(WINDOW) for _ in range(N_PER_FOLD)]),
            ("Rule", [CE.generate_rule_based_melody(WINDOW) for _ in range(N_PER_FOLD)]),
        ):
            for s in seqs:
                acc[cond].append((list(s), CE.score_mpn(s), CE.score_mcs(s), held, fi))
    return acc


def build_manifest(acc):
    manifest = {
        "selection_rule": "per condition, sort by MPN ascending, take idx=int(p/100*n) for p in [25,50,75]",
        "config": {"phi": "bounded", "force_last_gong": False, "N_PER_FOLD": N_PER_FOLD,
                   "window": WINDOW, "seed": SEED, "tempo_bpm": 120, "velocity": 100},
        "conditions": {},
    }
    for cond in CONDS:
        items = sorted(acc[cond], key=lambda x: x[1])
        n = len(items)
        rows = []
        for p in PCTS:
            idx = int(p / 100 * n)
            seq, mpn, mcs, held, fi = items[idx]
            stem = f"{cond}_P{p:02d}"
            rows.append({
                "file_stem": stem,
                "midi": f"{stem}.mid",
                "wav": f"{stem}.wav",
                "percentile": p,
                "rank_1based": idx + 1,
                "n": n,
                "mpn": round(float(mpn), 4),
                "mcs": round(float(mcs), 4),
                "held_out_piece": held,
                "fold": fi + 1,
                "sequence": seq,
            })
        manifest["conditions"][cond] = {"n": n, "examples": rows}
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=str(HERE / "corpus" / "zheng_sequences.json"))
    ap.add_argument("--out", default=str(HERE / "melodies"))
    ap.add_argument("--check", action="store_true", help="只校验，不写文件")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = build_manifest(collect(piece_segments(Path(args.corpus))))

    if args.check:
        committed = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["conditions"] == committed["conditions"], "manifest 与提交版本不一致"
        print("OK: 重算结果与已提交的 manifest.json 完全一致")
        return

    for cond, info in manifest["conditions"].items():
        for ex in info["examples"]:
            CE.export_midi(str(out / ex["midi"]), ex["sequence"], durations=[1.0] * len(ex["sequence"]))
            print(f"{ex['midi']:<12} MPN={ex['mpn']:6.2f} rank={ex['rank_1based']}/{ex['n']}  held-out={ex['held_out_piece']}")
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out/'manifest.json'}")


if __name__ == "__main__":
    main()

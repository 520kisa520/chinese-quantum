#!/usr/bin/env python3
"""用 30 首古筝曲重建 W_base（转移矩阵），并与六首旧矩阵对比。"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
SEQ = HERE.parent / "supplementary" / "corpus" / "zheng_sequences.json"

# 旧六首矩阵（W_LEGACY，用于对比）
W_LEGACY = np.array([
    [0.447, 0.065, 0.200, 0.048, 0.240],
    [0.172, 0.274, 0.125, 0.157, 0.272],
    [0.127, 0.076, 0.223, 0.254, 0.320],
    [0.164, 0.035, 0.220, 0.106, 0.475],
    [0.125, 0.053, 0.044, 0.041, 0.737],
])


def count_transitions(sequences):
    counts = np.zeros((5, 5))
    for seq in sequences:
        for a, b in zip(seq, seq[1:]):
            counts[a, b] += 1
    return counts


def normalise(counts):
    row = counts.sum(axis=1, keepdims=True)
    return np.divide(counts, row, out=np.zeros_like(counts), where=row > 0)


def main():
    d = json.load(open(SEQ, encoding="utf-8"))
    # 把所有段 flatten 成独立 sequence（转调点不跨段）
    seqs = []
    for stem, v in d.items():
        for seg in v["segments_seq"]:
            if len(seg) >= 2:
                seqs.append(seg)

    counts = count_transitions(seqs)
    W = normalise(counts)
    total = int(counts.sum())

    np.set_printoptions(precision=4, suppress=True)
    print(f"转移总数 = {total}")
    print("行和 =", counts.sum(axis=1).astype(int))
    print("\n30 首重建 W_base：")
    print(W)
    print("\n六首旧矩阵 W_LEGACY：")
    print(W_LEGACY)
    print("\n逐行 argmax：30首 =", W.argmax(axis=1), " 六首 =", W_LEGACY.argmax(axis=1))
    print("最大绝对差 =", np.abs(W - W_LEGACY).max().round(3))

    dst = HERE / "results" / "zheng_wbase.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps({
        "source": "古筝 MusicXML 30 首，调号切段 + 偏音过滤 + 同音合并",
        "pieces": len(d),
        "segments": len(seqs),
        "total_transitions": total,
        "counts": counts.astype(int).tolist(),
        "matrix": W.tolist(),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写入 {dst}")


if __name__ == "__main__":
    main()

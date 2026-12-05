#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结构先验的态制备线路：三级条件振幅编码。

本模块保留为 3.1.3 节的负面结果：二值/振幅编码构造无法表达五个合法音级之间的
偏好排序，故它不在逐音生成路径上，也不是 4.2.4 节真机执行的那条线路（那是单比特干涉单元）。

线路一律由国盾官方 SDK cqlib 的 Circuit 以原生门构建（ry / cry / cx / x），
导出的 QCIS 指令即平台执行对象，不经 Qiskit 构建、不经 Qiskit 编译。

线路结构（3 量子比特，比特序：QCIS 键最左为 q2、最右为 q0）
    第 1 级   无控制旋转 RY                   分配 q2 两分支的幅度          1 个门
    第 2 级   两个受 q2 控制的 CRY            细化 q2=0 / q2=1             2 个门
    第 3 级   三个受 q2q1 控制的 CCRY         细化 00 / 01 / 10            3 个门
五个合法态（000 001 010 011 100）不含 q2q1=11，该分支振幅为零、整支省略，
故第 3 级只有三个门而非四个。受控于 |0> 的分支以 X 共轭实现，本行共 5 对。

本模块不参与逐音生成的随机路径：它制备的是「结构先验」这一态，
用途是给出可制备性证据（制备精度与硬件保真度），见论文 4.2.4 节。
生成主路径的逐音决策见 WPIM.py。

用法（国盾环境）:
    python chinese_version/prior_prep.py
"""
from __future__ import annotations

import numpy as np
from cqlib import Circuit
from cqlib.simulator import StatevectorSimulator

LEGAL = ["000", "001", "010", "011", "100"]      # 宫 商 角 徵 羽
NAMES = ["宫", "商", "角", "徵", "羽"]


# ------------------------------------------------------------------ 原生门分解
def _ccry(c, c1, c2, t, theta):
    """无辅助比特的 CCRY(θ) = CR1(θ/2)·CX·CR2(−θ/2)·CX·CR2(θ/2)。"""
    c.cry(c1, t, theta / 2)
    c.cx(c1, c2)
    c.cry(c2, t, -theta / 2)
    c.cx(c1, c2)
    c.cry(c2, t, theta / 2)


def _with_ctrl0(c, zeros, fn):
    """把 fn 的作用限制在指定比特全为 |0> 的分支上（X 共轭）。"""
    for q in zeros:
        c.x(q)
    fn()
    for q in zeros:
        c.x(q)


# ------------------------------------------------------------------ 振幅编码
def prepare_state(c, probs, n=3):
    """把长度 2**n 的概率向量制备成态（逐层条件 RY，全用原生门）。

    索引 i 的二进制串最左为 q_{n-1}，与 QCIS 键一致。
    第 depth 层处理比特 q = n-1-depth：先按已定前缀取条件子空间，再把该子空间
    内 q=0 的份额映射为旋转角 theta = 2·arccos(sqrt(p0/p_sub))。
    """
    p = np.asarray(probs, dtype=float)
    p = p / p.sum()

    def sub(prefix, depth):
        if depth == n:
            return
        q = n - 1 - depth
        idx = [i for i in range(2 ** n)
               if all(((i >> (n - 1 - d)) & 1) == prefix[d] for d in range(depth))]
        tot = p[idx].sum()
        if tot <= 0:
            return
        zero = sum(p[i] for i in idx if ((i >> q) & 1) == 0)
        theta = 2.0 * np.arccos(np.sqrt(min(max(zero / tot, 0.0), 1.0)))

        def act():
            if depth == 0:
                c.ry(q, theta)
            elif depth == 1:
                c.cry(n - 1, q, theta)
            else:
                _ccry(c, n - 1, n - 2, q, theta)

        _with_ctrl0(c, [n - 1 - d for d in range(depth) if prefix[d] == 0], act)
        sub(prefix + [0], depth + 1)
        sub(prefix + [1], depth + 1)

    sub([], 0)
    return c


def build_prep(probs, n=3):
    """按五声合法态顺序给出 5 个概率，展开为 8 维后建线路。非法态振幅为 0。"""
    c = Circuit(n)
    full = np.zeros(2 ** n)
    for j, code in enumerate(LEGAL):
        full[int(code, 2)] = probs[j]
    prepare_state(c, full, n)
    return c


# ------------------------------------------------------------------ 读数与核验
def vec(c, n=3):
    v = np.zeros(2 ** n)
    for k, val in StatevectorSimulator(c).probs().items():
        v[int(k.replace(" ", ""), 2)] += float(val)
    return v


def p5(v8):
    w = np.array([v8[int(c, 2)] for c in LEGAL])
    return w / w.sum()


def tvd(a, b):
    """总变差距离 TVD(P,Q) = ½Σ|P−Q|，取值 0–1。"""
    return float(0.5 * np.abs(np.asarray(a) - np.asarray(b)).sum())


TWO_QUBIT = {"CRY", "CX", "CZ", "CCX"}


def qcis_stats(c):
    """导出 QCIS 指令并计数：逻辑门数、两比特门数、展开后指令数、深度。"""
    raw = c.qcis
    lines = [ln.strip() for ln in str(raw).splitlines() if ln.strip()]
    seq = list(c.instruction_sequence)
    return {
        "logical_gates": len(seq),
        "two_qubit_gates": sum(
            1 for g in seq if str(g.instruction).split("(")[0].upper() in TWO_QUBIT),
        "qcis_instructions": len(lines),
        "depth": c.depth(),
        "qcis": raw,
    }


def main():
    import WPIM

    W = np.asarray(WPIM.W_base, dtype=float)
    print("=" * 86)
    print("结构先验的态制备：三级条件振幅编码（cqlib 原生门 -> QCIS，不经 Qiskit）")
    print("=" * 86)

    print(f"\n{'行':<4}{'目标分布':<40}{'实测（合法态）':<40}{'TVD':>10}{'门/2q/指令/深':>16}")
    dev_max, ill_max, sizes = 0.0, 0.0, []
    for r in range(5):
        c = build_prep(W[r])
        v = vec(c)
        p = p5(v)
        st = qcis_stats(c)
        sizes.append(st)
        ill = 1.0 - sum(v[int(x, 2)] for x in LEGAL)
        ill_max = max(ill_max, ill)
        dev = tvd(p, W[r])
        dev_max = max(dev_max, dev)
        tgt = "[" + ", ".join(f"{x:.3f}" for x in W[r]) + "]"
        got = "[" + ", ".join(f"{x:.4f}" for x in p) + "]"
        size = f"{st['logical_gates']}/{st['two_qubit_gates']}/{st['qcis_instructions']}/{st['depth']}"
        print(f"{NAMES[r]:<4}{tgt:<40}{got:<40}{dev:>10.1e}{size:>16}")

    print(f"\n五行最大 TVD = {dev_max:.2e}")
    print(f"五行非法态残留最大值 = {ill_max:.2e}")

    # 表5 的口径：修订前基准矩阵第 0 行（硬件实测即此行的编码结果）
    legacy_row0 = np.array([0.447, 0.065, 0.200, 0.048, 0.240])
    c0 = build_prep(legacy_row0)
    st0 = qcis_stats(c0)
    print(f"\n复现表5 口径（修订前第 0 行 [0.447, 0.065, 0.200, 0.048, 0.240]）")
    print(f"  实测 = [" + ", ".join(f"{x:.4f}" for x in p5(vec(c0))) + f"]")
    print(f"  TVD = {tvd(p5(vec(c0)), legacy_row0):.2e}    "
          f"逻辑门 {st0['logical_gates']}，两比特门 {st0['two_qubit_gates']}，"
          f"QCIS 指令 {st0['qcis_instructions']}，深度 {st0['depth']}")

    print("\n说明：门数与 CX 数只由维度决定，角度仅改旋转参数，故任一行同构；"
          "\n      该制备线路若上真机，偏差只可能来自退相干而非编码结构（制备本身不在论文报告范围内）。")


if __name__ == "__main__":
    main()

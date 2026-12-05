#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""State preparation of the structural prior: three-level conditional amplitude encoding.

Kept as the negative result of Section 3.1.3: a binary/amplitude-encoded construction
cannot express a preference ordering among the five legal degrees, so this circuit is
NOT in the generation path and is NOT the circuit executed on hardware in Section 4.2.4.

Every circuit is built from native gates (ry / cry / cx / x) with the official
QuantumCTek SDK cqlib, and the exported QCIS instruction sequence is what the
platform executes. Neither construction nor transpilation goes through Qiskit.

Circuit structure (3 qubits; in the QCIS key the leftmost character is q2,
the rightmost is q0)
    Level 1   one uncontrolled RY            splits the amplitude between the two q2 branches      1 gate
    Level 2   two CRYs controlled by q2      refines q2 = 0 / q2 = 1                               2 gates
    Level 3   three CCRYs controlled by q2q1  refines 00 / 01 / 10                                 3 gates
None of the five legal states (000 001 010 011 100) has q2q1 = 11, so that
branch carries zero amplitude and is omitted entirely; hence three gates rather
than four at level 3. Branches controlled on |0> are realised by X conjugation,
five pairs per row.

This module is NOT on the stochastic path of note-by-note generation. It prepares
the structural prior as a quantum state, and its purpose is to provide
preparability evidence (preparation accuracy and hardware fidelity); see
Section 4.2.4. The note-by-note decision path lives in WPIM.py.

Usage (QuantumCTek environment):
    python english_version/prior_prep.py
"""
from __future__ import annotations

import numpy as np
from cqlib import Circuit
from cqlib.simulator import StatevectorSimulator

LEGAL = ["000", "001", "010", "011", "100"]      # Gong Shang Jue Zhi Yu
NAMES = ["Gong", "Shang", "Jue", "Zhi", "Yu"]


# ------------------------------------------------------------------ native decomposition
def _ccry(c, c1, c2, t, theta):
    """Ancilla-free CCRY(theta) = CR1(theta/2) . CX . CR2(-theta/2) . CX . CR2(theta/2)."""
    c.cry(c1, t, theta / 2)
    c.cx(c1, c2)
    c.cry(c2, t, -theta / 2)
    c.cx(c1, c2)
    c.cry(c2, t, theta / 2)


def _with_ctrl0(c, zeros, fn):
    """Restrict the action of fn to the branch where the given qubits are |0> (X conjugation)."""
    for q in zeros:
        c.x(q)
    fn()
    for q in zeros:
        c.x(q)


# ------------------------------------------------------------------ amplitude encoding
def prepare_state(c, probs, n=3):
    """Prepare a state from a probability vector of length 2**n (layer-wise conditional RY).

    Index i is read with the leftmost character as q_{n-1}, matching the QCIS key.
    At level `depth` the target qubit is q = n-1-depth: take the subspace fixed by
    the prefix already decided, then map the q = 0 share of that subspace to
    theta = 2 . arccos(sqrt(p0 / p_sub)).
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
    """Take 5 probabilities in pentatonic order, expand to 8 dimensions, build the circuit.

    Illegal states are given zero amplitude.
    """
    c = Circuit(n)
    full = np.zeros(2 ** n)
    for j, code in enumerate(LEGAL):
        full[int(code, 2)] = probs[j]
    prepare_state(c, full, n)
    return c


# ------------------------------------------------------------------ readout and checks
def vec(c, n=3):
    v = np.zeros(2 ** n)
    for k, val in StatevectorSimulator(c).probs().items():
        v[int(k.replace(" ", ""), 2)] += float(val)
    return v


def p5(v8):
    w = np.array([v8[int(c, 2)] for c in LEGAL])
    return w / w.sum()


def tvd(a, b):
    """Total variation distance TVD(P,Q) = 0.5 * sum|P-Q|, in [0, 1]."""
    return float(0.5 * np.abs(np.asarray(a) - np.asarray(b)).sum())


TWO_QUBIT = {"CRY", "CX", "CZ", "CCX"}


def qcis_stats(c):
    """Export QCIS and count: logical gates, two-qubit gates, instructions, depth."""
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
    print("=" * 88)
    print("State preparation of the structural prior: three-level conditional amplitude")
    print("encoding built with native cqlib gates and exported as QCIS (no Qiskit).")
    print("=" * 88)

    print(f"\n{'row':<6}{'target distribution':<40}{'measured (legal)':<40}{'TVD':>10}{'g/2q/qcis/d':>14}")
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
        print(f"{NAMES[r]:<6}{tgt:<40}{got:<40}{dev:>10.1e}{size:>14}")

    print(f"\nMax TVD over the five rows      = {dev_max:.2e}")
    print(f"Max leakage into illegal states = {ill_max:.2e}")

    # Row 0 of the pre-revision baseline matrix -- the row actually encoded on hardware (Table 5)
    legacy_row0 = np.array([0.447, 0.065, 0.200, 0.048, 0.240])
    c0 = build_prep(legacy_row0)
    st0 = qcis_stats(c0)
    print("\nReproducing the Table 5 setting (pre-revision row 0 [0.447, 0.065, 0.200, 0.048, 0.240])")
    print("  measured = [" + ", ".join(f"{x:.4f}" for x in p5(vec(c0))) + "]")
    print(f"  TVD = {tvd(p5(vec(c0)), legacy_row0):.2e}    "
          f"logical gates {st0['logical_gates']}, two-qubit gates {st0['two_qubit_gates']}, "
          f"QCIS instructions {st0['qcis_instructions']}, depth {st0['depth']}")

    print("\nNote: gate and CX counts are fixed by dimension only -- an angle changes the")
    print("      rotation parameter, not the structure, so every row is isomorphic. Any")
    print("      hardware deviation of this preparation would come from decoherence, not")
    print("      from the encoding; the preparation itself is not a reported result.")


if __name__ == "__main__":
    main()

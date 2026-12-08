 
"""
WPIM: pentatonic melody generation -- reference implementation for the paper.

Built on the Weighted Phase Interference Model (WPIM).
"""

import json
import numpy as np
from pathlib import Path
from midiutil import MIDIFile

# Every circuit is built with the QuantumCTek SDK cqlib and exported as QCIS;
# nothing is constructed or transpiled through Qiskit.
# Runtime: Python 3.10 with cqlib / numpy / matplotlib / pretty_midi / midiutil
# (see requirements.txt).


LEGAL_STATES = ["000", "001", "010", "011", "100"]
NOTE_NAMES = ["Gong", "Shang", "Jue", "Zhi", "Yu"]
NOTE_PITCHES = [60, 62, 64, 67, 69]

NOTE_PITCHES_ARRAY = np.array(NOTE_PITCHES)

def calculate_distance(i, j):
    """Semitone distance from scale degree i to scale degree j."""
    p_i = NOTE_PITCHES_ARRAY[i]
    p_j = NOTE_PITCHES_ARRAY[j]
    return min(abs(p_i - p_j), 12 - abs(p_i - p_j))

LEGAL_DISTANCES = {0, 2, 3, 4, 5, 7, 9}
D = {(i, j) for i in range(5) for j in range(5) if calculate_distance(i, j) in LEGAL_DISTANCES}

STEP_PREFERENCE = {
    0: 1.0,
    2: 1.3,
    3: 1.2,
    4: 1.0,
    5: 0.8,
    7: 0.6,
    9: 0.4,
}

NOTE_DURATION_PROBS = {
    0.25: 0.20,
    0.5:  0.35,
    1.0:  0.25,
    2.0:  0.12,
    4.0:  0.03,
    -1.0: 0.05,
}

# Transition counts. By default these are loaded from w_base.json in this directory:
# 30 guzheng pieces (MusicXML, split by key signature, non-pentatonic notes filtered,
# consecutive unisons merged), 13951 transitions in total. The generating script is
# reproduce/zheng_wbase.py. If the json is missing, the legacy six-piece matrix below is
# used instead. The diagonal is 0 because merging consecutive unisons folds a repeated
# note into one sustained event, not because it was zeroed by hand.
def _load_w_base_counts():
    try:
        p = Path(__file__).resolve().parent / "w_base.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        return np.array(data["counts"], dtype=float), int(data.get("total_transitions", 0))
    except Exception as exc:
        # A silent fallback hands the reproducer numbers that disagree with the
        # manuscript, so it must be loud.
        import sys as _sys
        print(f"[WARN] w_base.json could not be loaded ({exc}); falling back to the "
              "legacy six-piece matrix (1940 transitions). That calibration does NOT match "
              "Tables 3-4 and must not be used for reported results.",
              file=_sys.stderr)
        legacy = np.array([
            [  0,  75,  55,  50, 210],
            [173,   0, 117,  33,  23],
            [ 39, 190,   0, 137,  14],
            [ 60,  62, 186,   0, 134],
            [120,  19,  20, 223,   0],
        ])
        return legacy, 1940

W_BASE_COUNTS, W_BASE_TOTAL_TRANSITIONS = _load_w_base_counts()

W_base = W_BASE_COUNTS / W_BASE_COUNTS.sum(axis=1, keepdims=True)

# Phase encoding. 'bounded' is the calibration used in Section 4.1.4 and Tables 3-4:
# phi = pi * (1 - W / Wmax) in [0, pi], so M = 1 + cos(phi - Phi) increases
# monotonically with the preference W. 'raw' = 2*pi*W is the earlier scheme; its range
# spans pi, so cos flips sign on high-preference entries. No reported number uses it.
PHI_MODE = "bounded"
# Force the last note to Gong when True. The paper uses False: the final note falls
# out of the Eq. (19) distribution on its own. Setting True inflates MCS by about
# 3.8 points and is kept only for the legacy comparison; no reported number uses it.
FORCE_LAST_GONG = False

def set_phi_matrix(W):
    """Build the phase matrix according to PHI_MODE."""
    if PHI_MODE == "bounded":
        wmax = float(W.max())
        return np.pi * (1.0 - W / wmax) if wmax > 0 else np.zeros_like(W)
    return 2 * np.pi * W


# The module-level phase matrix must agree with PHI_MODE; otherwise calling generate_*
# directly would use the wrong calibration.
phi_matrix = set_phi_matrix(W_base)

def add_phase_flip(qc, code):
    """Flip the phase of one legal state (QCIS native gates: X / H / CCX lower to basis gates)."""
    flip_bits = [i for i, bit in enumerate(code[::-1]) if bit == '0']
    for q in flip_bits:
        qc.x(q)
    qc.h(2)
    qc.ccx(0, 1, 2)
    qc.h(2)
    for q in flip_bits:
        qc.x(q)
    return qc

def grover_oracle(qc, codes):
    for code in codes:
        add_phase_flip(qc, code)
    return qc

def grover_diffusion(qc):
    for q in range(3):
        qc.h(q)
    for q in range(3):
        qc.x(q)
    qc.h(2)
    qc.ccx(0, 1, 2)
    qc.h(2)
    for q in range(3):
        qc.x(q)
    for q in range(3):
        qc.h(q)
    return qc

def build_grover_circuit(iterations: int = 0):
    """Build the binary Grover prior circuit with cqlib; the result is a QCIS sequence.

    With the default iterations=0, Eq. (6) gives i = floor(0.993) = 0 for N = 8 and
    T = 5, so the circuit reduces to the uniform superposition prepared by H^(x3).
    That is the circuit-level form of Section 3.1.3: the structural prior carries no
    style information. Passing iterations > 0 only reproduces the r = 0..7 scan and is
    not used by the generation path.
    """
    from cqlib import Circuit

    qc = Circuit(3)
    for q in range(3):
        qc.h(q)
    for _ in range(int(iterations)):
        grover_oracle(qc, LEGAL_STATES)
        grover_diffusion(qc)
    return qc


# RNG for Grover sampling. The simulator seeds from system entropy by default, which makes
# P_struc differ between runs of the same script and breaks end-to-end reproducibility.
# A dedicated fixed-seed RNG keeps the per-melody sampling jitter while making a given
# script and seed reproduce exactly.
_GROVER_RNG = np.random.default_rng(2026)


def reset_grover_rng(seed: int = 2026) -> None:
    """Reset the Grover sampling RNG so external experiments can fix the seed."""
    global _GROVER_RNG
    _GROVER_RNG = np.random.default_rng(seed)


def run_global_grover(shots=1024):
    """Sampling entry point for the global structural prior: the QCIS path of cqlib.

    build_grover_circuit() builds the circuit with cqlib; the exported QCIS sequence is
    handed to the cqlib local full-amplitude simulator. Keys are 3-bit binary strings,
    matching the existing experiment scripts.
    """
    from cqlib.simulator import StatevectorSimulator

    qc = build_grover_circuit()
    qc.measure([0, 1, 2])
    seed = int(_GROVER_RNG.integers(0, 2 ** 31 - 1))
    cnt = StatevectorSimulator(qc).sample(shots=shots, rng_seed=seed)
    if isinstance(cnt, np.ndarray):          # some versions return a key list, one count each
        cnt = {str(k): 1 for k in cnt}
    out = {}
    for k, v in cnt.items():
        key = format(int(str(k).replace(" ", ""), 2), "03b")
        out[key] = out.get(key, 0) + v
    return out


# Backwards-compatible aliases
run_global_grover_qcis = run_global_grover
build_grover_circuit_qcis = build_grover_circuit


def export_grover_circuit_for_composer():
    """Export the QCIS sequence of the Grover prior circuit, ready to paste into the console."""
    qcis_str = build_grover_circuit().qcis
    print("Grover circuit QCIS sequence (paste directly into the QuantumCTek console):")
    print(qcis_str)
    return qcis_str

def export_grover_circuit_diagram(filename: str = "grover_circuit.txt", fold: int = 10) -> str:
    """Export the circuit diagram (QCIS text; use cqlib draw for a PNG)."""
    qc = build_grover_circuit()
    path = filename.replace(".png", ".txt") if filename.endswith(".png") else filename
    try:
        text = qc.draw()
    except Exception:
        text = qc.qcis
    with open(path, "w", encoding="utf-8") as f:
        f.write(str(text))
    print(f"Circuit diagram written: {path}")
    return path

def generate_note_durations(total_beats: float, num_notes: int) -> list[float]:
    """Build a duration sequence suited to Chinese pentatonic melody, holding total beats exact."""
    durations = []
    beats_per_measure = 4.0
    measures = int(total_beats / beats_per_measure)
    
    # Durations per measure: fill the positive beats first, then add rests
    for m in range(measures):
        measure_beats = 0.0
        measure_durations = []
        
        # Fill the measure with positive durations
        while measure_beats < beats_per_measure:
            remaining = beats_per_measure - measure_beats
            
            # If only a sliver is left, absorb it into the last note
            if remaining < 0.125:
                if len(measure_durations) == 0 or measure_durations[-1] >= 0:
                    measure_durations.append(remaining)
                break
            
            r = np.random.random()
            
            # Pick a duration (positive values only)
            if remaining >= 2.0 and r < 0.08:
                duration = 2.0
            elif remaining >= 1.5 and 0.08 <= r < 0.15:
                duration = 1.5
            elif remaining >= 1.0 and 0.15 <= r < 0.35:
                duration = 1.0
            elif remaining >= 0.75 and 0.35 <= r < 0.45:
                duration = 0.75
            elif remaining >= 0.5 and 0.45 <= r < 0.65:
                duration = 0.5
            elif remaining >= 0.375 and 0.65 <= r < 0.75:
                duration = 0.375
            elif remaining >= 0.25 and 0.75 <= r < 0.85:
                duration = 0.25
            elif remaining >= 0.25 and 0.85 <= r < 0.95:
                duration = 0.125  # thirty-second note
            else:
                duration = 0.5
            
            if duration > remaining:
                duration = remaining
            
            measure_durations.append(duration)
            measure_beats += duration
        
        durations.extend(measure_durations)
        
        # Once the measure is full, add rests (they do not consume beats)
        while len(measure_durations) < 5:  # at most five events per measure, rests included
            r = np.random.random()
            if r < 0.1:  # 10% chance of a rest
                durations.append(-1.0)
            else:
                break
    
    # Make the total beat count exact by rescaling
    current_total = sum(d for d in durations if d > 0)
    if abs(current_total - total_beats) > 0.01:
        # Rescale the positive durations proportionally
        scale = total_beats / current_total
        durations = [d * scale if d > 0 else d for d in durations]
    
    # Truncate when there are too many events, keeping positive durations first
    if len(durations) > num_notes:
        # Keep all positive durations first
        positive = [d for d in durations if d > 0]
        rest = [d for d in durations if d < 0]
        
        # Merge when the positive count still exceeds num_notes
        if len(positive) > num_notes:
            # Simple merge: fold adjacent pairs
            while len(positive) > num_notes:
                new_positive = []
                for i in range(0, len(positive) - 1, 2):
                    new_positive.append(positive[i] + positive[i + 1])
                if len(positive) % 2 == 1:
                    new_positive.append(positive[-1])
                positive = new_positive
        
        durations = positive + rest[:num_notes - len(positive)]
    
    # Pad with rests if there are too few events
    while len(durations) < num_notes:
        durations.append(-1.0)
    
    # Final calibration: the padding above changes the beat total, so rescale the positive
    # durations to exactly total_beats
    pos_total = sum(d for d in durations if d > 0)
    if pos_total > 0 and abs(pos_total - total_beats) > 1e-6:
        scale = total_beats / pos_total
        durations = [d * scale if d > 0 else d for d in durations]
    
    return durations


# Shots for the interference unit: shot noise scales as 1/sqrt(shots); the default 1024
# matches the Grover calibration.
INTERFERENCE_SHOTS = 1024

# RNG for the interference unit (fixed seed, so a given script and seed reproduce exactly)
_INTERFERENCE_RNG = np.random.default_rng(2026)


def reset_interference_rng(seed: int = 2026) -> None:
    """Reset the interference-unit RNG.

    Caveat: every reported number depends on this stream advancing continuously
    in a fixed order within one run. Calling it inside the generation loop (for
    example once per fold) rewrites the interference sample sequence, and the
    samples behind Tables 3, 4, 6 and the 12 supplementary melodies will no
    longer reproduce. Call it once before a run, or from a standalone
    verification script, and nowhere else.
    """
    global _INTERFERENCE_RNG
    _INTERFERENCE_RNG = np.random.default_rng(seed)


def interference_unit(theta, shots=None):
    """Single-qubit Mach-Zehnder interferometer: |0> -> H -> RZ(theta) -> H -> measure.

    Returns M = 2 * P(|0>). With no noise M = 1 + cos(theta), which is the WPIM phase
    modulation term; here it is obtained by sampling a quantum interference circuit, so
    shot noise decays as 1/sqrt(shots). This is where the quantum contribution actually
    lands: the phase-modulation layer is realised natively by the interference circuit
    rather than by a classical cos post-process.
    """
    from cqlib import Circuit
    from cqlib.simulator import StatevectorSimulator

    if shots is None:
        shots = INTERFERENCE_SHOTS
    qc = Circuit(1)
    qc.h(0)
    qc.rz(0, float(theta))
    qc.h(0)
    qc.measure([0])
    seed = int(_INTERFERENCE_RNG.integers(0, 2 ** 31 - 1))
    cnt = StatevectorSimulator(qc).sample(shots=shots, rng_seed=seed)
    p0 = cnt.get("0", 0) / shots
    return 2.0 * p0


def generate_melody_by_measures(num_measures: int = 4) -> tuple[list[int], list[float]]:
    """
    Generate a pentatonic melody measure by measure (4 beats per measure).
    """
    total_beats = num_measures * 4.0
    
    S = [0]
    Phi_t = 0.0
    
    # Quantum-assisted generation. With T = 5 > N/2 = 4 the binary Grover prior has an
    # optimal iteration count r = 0 by Eq. (6), so P_struc degenerates to a uniform
    # distribution; it cancels in the per-note normalisation and has no effect on the
    # result, hence its removal from the generation path (review point 5). The quantum
    # contribution now sits solely in the phase layer: M_t_k = 1 + cos(phi_k - Phi_t),
    # sampled natively by the single-qubit interference unit.
    
    beats_used = 0.0
    # S already holds the opening Gong, so the loop appends total_beats-1 more notes (16 total)
    while beats_used < total_beats - 1.0:
        current_pitch_index = S[-1]
        
        C_t = [j for j in range(5) if (current_pitch_index, j) in D]
        if not C_t:
            C_t = [current_pitch_index]
        
        scores = []
        for k in C_t:
            M_t_k = interference_unit(phi_matrix[current_pitch_index][k] - Phi_t)
            step_dist = calculate_distance(current_pitch_index, k)
            step_weight = STEP_PREFERENCE.get(step_dist, 1.0)
            
            score = W_base[current_pitch_index][k] * M_t_k * step_weight

            # The W_base diagonal is 0 because consecutive unisons were merged while counting,
            # so a repeated note already scores 0 and the generator never repeats a degree
            # (consistent with Section 3.2.2). No extra suppression is needed here.
            scores.append(score)
        
        scores = np.array(scores, dtype=float)
        if scores.sum() <= 0:
            probs = np.ones_like(scores) / len(scores)
        else:
            probs = scores / scores.sum()
        
        next_pitch_index = int(np.random.choice(C_t, p=probs))
        S.append(next_pitch_index)
        
        beats_used += 1.0
        Phi_t = (Phi_t + phi_matrix[S[-2]][next_pitch_index]) % (2 * np.pi)
    
    # Force the closing note to Gong (a final on the tonic)
    if FORCE_LAST_GONG and S[-1] != 0:
        S[-1] = 0
    
    # Regenerate durations so the total is exactly four measures
    durations = generate_note_durations(total_beats, len(S))
    
    return S, durations

def main(export_circuit: bool = False, export_diagram: bool = False):
    print("=" * 80)
    print("WPIM: pentatonic melody generation -- reference implementation")
    print("=" * 80)
    print("\n[System]")
    print("  Weighted Phase Interference Model (WPIM)")
    print("  Quantum contribution sits in the phase layer: |0> -> H -> RZ(theta) -> H -> M, M = 2*P(|0>)")
    print("  Binary Grover prior removed from the generation path (Section 3.1.3: r = 0, no amplification)")
    print("  Pentatonic degrees: Gong(0) Shang(1) Jue(2) Zhi(3) Yu(4)")
    
    if export_circuit:
        export_grover_circuit_for_composer()

    if export_diagram:
        export_grover_circuit_diagram(filename="grover_circuit.png", fold=10)
    
    num_measures = 4
    print(f"\n[Generation parameters]")
    print(f"  Measures: {num_measures} (4 beats each)")
    print(f"  Total beats: {num_measures * 4} in total")
    print(f"  Phase encoding: phi = pi*(1 - W/Wmax), PHI_MODE={PHI_MODE}")
    print(f"  Force final Gong: {'yes' if FORCE_LAST_GONG else 'no (falls out of Eq. 19)'}")
    print(f"  Interference shots: {INTERFERENCE_SHOTS} per candidate")
    
    positions, durations = generate_melody_by_measures(num_measures)
    
    print(f"\n[Result]")
    print(f"  Melody:")
    print(f"    {' '.join(NOTE_NAMES[p] for p in positions)}")
    print(f"  Degree indices:")
    print(f"    {positions}")
    print(f"  Measures: {len(positions) // 4 + (1 if len(positions) % 4 > 0 else 0)} in total")
    
    print(f"\n[Duration distribution]")
    duration_counts = {}
    for d in durations:
        duration_counts[d] = duration_counts.get(d, 0) + 1
    print(f"  Counts:")
    for dur in sorted(duration_counts.keys()):
        count = duration_counts[dur]
        pct = count / len(durations) * 100
        dur_name = "rest" if dur < 0 else f"{dur:.2f} beats"
        print(f"    {dur_name:12s}: {count:2d} entries ({pct:5.1f}%)")
    
    midi = MIDIFile(1)
    midi.addTempo(0, 0, 120)
    time_offset = 0.0
    for i, (p, dur) in enumerate(zip(positions, durations)):
        if dur > 0:
            midi.addNote(0, 0, NOTE_PITCHES[p], time_offset, dur, 100)
        time_offset += dur
    with open("pentatonic_melody.mid", "wb") as f:
        midi.writeFile(f)
    print(f"\n[Files]")
    print(f"  MIDI written: pentatonic_melody.mid")
    print(f"  Total length: {sum(durations):.2f} beats (about {sum(durations)/2:.1f} s at 120 BPM)")

    valid_count = sum(1 for i in range(len(positions)-1)
                      if calculate_distance(positions[i], positions[i+1]) in LEGAL_DISTANCES)

    print(f"\n[Musical analysis]")
    print(f"  Notes: {len(positions)}")
    print(f"  Legal steps: {valid_count}/{len(positions)-1}")
    print(f"  Legal-step ratio: {valid_count/(len(positions)-1)*100:.1f}%")
    
    step_distances = [calculate_distance(positions[i], positions[i+1]) for i in range(len(positions)-1)]
    print(f"\n[Step profile]")
    print(f"  Step-distance distribution:")
    for dist in sorted(LEGAL_DISTANCES):
        count = step_distances.count(dist)
        if count > 0:
            pct = count / len(step_distances) * 100
            desc = "unison" if dist == 0 else "small leap" if dist <= 3 else "large leap" if dist >= 7 else "medium leap"
            print(f"    {dist:2d} semitones ({desc:10s}): {count:2d} times ({pct:5.1f}%)")
    
    last_4 = positions[-4:]
    print(f"\n[Cadence]")
    print(f"  Last four notes: {' '.join(NOTE_NAMES[p] for p in last_4)}")
    if positions[-1] == 0:
        print(f"  Ends on Gong (the tonic): a complete cadence")
    else:
        print(f"  WARNING: does not end on Gong")
    
    print("=" * 80)

if __name__ == "__main__":
    main(export_circuit=False, export_diagram=False)

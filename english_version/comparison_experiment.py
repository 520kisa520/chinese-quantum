#!/usr/bin/env python3
"""
Comparison experiment: sample 4-measure melodies repeatedly and export MIDI plus
pitch-contour plots (demonstration script).

The reference (GT) uses the same corpus and the same windowing as the paper: the
873 non-overlapping 16-note windows cut from the 30-piece guzheng MusicXML corpus
(supplementary/corpus/zheng_sequences.json), i.e. the GT row of Table 3. The
leave-one-piece-out cross-validation and every reported statistic are produced by
the scripts under reproduce/:
    python reproduce/lopo_zheng.py            # Table 3 (873 windows, 30 folds x 50)
    python reproduce/diag_lsi_ablation.py     # Table 4 (ablation, full corpus x 1000)
    python reproduce/diversity_zheng.py       # Table 6 (diversity and novelty)

Models:
1. GT (Ground Truth): 873 non-overlapping 16-note windows of the 30 guzheng pieces
2. WPIM (Ours): the Weighted Phase Interference Model proposed here, with the
   phase sampled by the single-qubit interference unit
3. Native BMA: native quantum baseline (4 qubits, N = 16, r = 1)
4. Rule-based: traditional hard-rule baseline (uniform draw over legal
   candidates, no style prior)

Metrics:
- MCS: modal-centre stability (share of Gong and Zhi)
- MPN: row-normalised transition preference over W_base, non-unison transitions only
- MIS: mean interval size -- the mean circle distance between adjacent distinct
  degrees, in semitones
"""
import os
import sys
import json
import random
import numpy as np
import matplotlib.pyplot as plt
from midiutil import MIDIFile

# Add only this file's own directory to sys.path, so the English and Chinese copies
# stay independent of each other
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from WPIM import generate_melody_by_measures, W_base, NOTE_PITCHES, generate_note_durations
from BMA import generate_native_bma_melody
from RuleBased import generate_rule_based_melody


def generate_wpim_melody(length=16):
    """Generate a 4-measure WPIM melody with durations."""
    melody, durations = generate_melody_by_measures(num_measures=4)
    return melody, durations


def generate_native_bma_melody_with_durations(length=16):
    """Generate a 4-measure native-BMA melody with durations."""
    melody = generate_native_bma_melody(length=length)
    durations = generate_note_durations(total_beats=4.0 * 4.0, num_notes=len(melody))
    return melody, durations


def generate_rule_based_melody_with_durations(length=16):
    """Generate a 4-measure rule-based melody with durations."""
    melody = generate_rule_based_melody(length=length)
    durations = generate_note_durations(total_beats=4.0 * 4.0, num_notes=len(melody))
    return melody, durations

NOTE_NAMES = ["Gong", "Shang", "Jue", "Zhi", "Yu"]
NOTE_PITCHES_ARRAY = np.array(NOTE_PITCHES)
LEGAL_DISTANCES = {0, 2, 3, 4, 5, 7, 9}
D = {(i, j) for i in range(5) for j in range(5) if abs(NOTE_PITCHES_ARRAY[i] - NOTE_PITCHES_ARRAY[j]) in LEGAL_DISTANCES}
LEGAL_STATES = ["000", "001", "010", "011", "100"]
# Reference corpus: the 30 guzheng pieces (supplementary/corpus/zheng_sequences.json,
# 14,264 degree events in 42 segments, 873 non-overlapping 16-note windows). Same data
# and same windowing rule as reproduce/lopo_zheng.py.
SEQ_PATH = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '..', 'supplementary', 'corpus', 'zheng_sequences.json'))
GT_WINDOW = 16          # notes per window, matching the output length of the generators


def load_ground_truth_sequences(path=None):
    """Cut every non-overlapping 16-note window out of the 30-piece corpus (873 in total).

    The corpus was segmented at key changes, stripped of non-pentatonic pitches and had
    runs of equal degrees merged before it was stored, with degrees as 0 = Gong ... 4 = Yu.
    Windows are cut inside each segment only and never span a segment (no reading across a
    modulation), exactly as in windows_of_segments of reproduce/lopo_zheng.py. None of the
    three metrics looks at durations, so they are filled with the uniform value 1.0.
    """
    path = path or SEQ_PATH
    if not os.path.isfile(path):
        raise RuntimeError(f"GT corpus not found: {path}")

    windows = []
    with open(path, encoding="utf-8") as f:
        corpus = json.load(f)
    for piece in corpus.values():
        for seg in piece["segments_seq"]:
            for i in range(0, len(seg) - GT_WINDOW + 1, GT_WINDOW):
                windows.append((list(seg[i:i + GT_WINDOW]), [1.0] * GT_WINDOW))

    if not windows:
        raise RuntimeError(f"No {GT_WINDOW}-note window could be cut from {path}")
    return windows

random.seed(1234)
np.random.seed(1234)


def calculate_distance(i, j):
    """Semitone distance from degree i to degree j (kept identical to WPIM.py)."""
    p_i = NOTE_PITCHES_ARRAY[i]
    p_j = NOTE_PITCHES_ARRAY[j]
    return min(abs(p_i - p_j), 12 - abs(p_i - p_j))


def score_mcs(sequence):
    """Modal-centre stability: share of Gong (0) and Zhi (3) among all notes."""
    if len(sequence) == 0:
        return 0.0
    gong_zhi_count = sum(1 for note in sequence if note in [0, 3])
    return gong_zhi_count / len(sequence) * 100.0


def _non_unison_pairs(sequence):
    """Keep only genuine degree transitions (a != b).

    The W_base diagonal is 0, because consecutive unisons were merged during
    corpus preprocessing. A repeated note therefore has no transition weight to
    evaluate and is not an intervallic step. Counting unisons would score them 0
    on MPN (W = 0 is the row minimum) and 0 semitones on MIS, which penalises an
    action space that permits repetition rather than measuring preference
    consistency. MPN and MIS are therefore both computed over non-unison
    transitions.
    """
    return [(a, b) for a, b in zip(sequence, sequence[1:]) if a != b]


def score_mpn(sequence):
    """Transition preference: mean of row-wise min-max normalised W_base over legal steps."""
    pairs = _non_unison_pairs(sequence)
    if not pairs:
        return 0.0
    values = []
    for a, b in pairs:
        row = W_base[a]
        if row.max() == row.min():
            values.append(0.0)
            continue
        values.append((row[b] - row.min()) / (row.max() - row.min()))
    return float(np.mean(values) * 100.0)


def score_mis(sequence):
    """Mean interval size: mean circle distance between adjacent distinct degrees, in semitones."""
    pairs = _non_unison_pairs(sequence)
    if not pairs:
        return 0.0
    return float(np.mean([calculate_distance(a, b) for a, b in pairs]))


def evaluate_sequence(sequence):
    return {
        "MCS": score_mcs(sequence),
        "MPN": score_mpn(sequence),
        "MIS": score_mis(sequence),
    }


def compute_lsi(sequences):
    """Long-range structure index: second-order conditional mutual information
    I(s_t; s_{t-2} | s_{t-1}), in bits per note.

    A first-order process such as BMA or the rule-based baseline is 0 by
    construction, so this also serves as the zero-point calibration for bias.
    """
    counts = np.zeros((5, 5, 5))
    for seq in sequences:
        for t in range(2, len(seq)):
            counts[seq[t - 2], seq[t - 1], seq[t]] += 1.0
    total = counts.sum()
    if total <= 0:
        return 0.0
    marg_a = counts.sum(axis=(1, 2)) / total
    marg_b = counts.sum(axis=(0, 2)) / total
    marg_ab = counts.sum(axis=2) / total
    marg_bc = counts.sum(axis=0) / total
    value = 0.0
    for a in range(5):
        for b in range(5):
            if marg_ab[a, b] <= 0 or marg_b[b] <= 0:
                continue
            weight = marg_ab[a, b] / marg_b[b]
            for c in range(5):
                p_abc = counts[a, b, c] / total
                if p_abc <= 0:
                    continue
                value += p_abc * np.log2(p_abc * marg_b[b] / (marg_ab[a, b] * marg_bc[b, c]))
    return float(value)


def sample_ground_truth_sequences(count=None):
    """Return all non-overlapping 16-note windows.

    No random resampling: the sample size is the real window count, which avoids
    claims such as "n = 100" that do not match the data. The count argument is
    kept for backward compatibility only.
    """
    sequences = load_ground_truth_sequences()
    return sequences[:count] if count else sequences


def choose_representative_sequence(sequences):
    """Take the lower-median sample by ascending MPN (300 samples -> item 150).

    MPN measures how closely adjacent transitions track the W_base corpus prior
    and is the direct readout of the transition-preference half of the WPIM score
    "weight x phase". Choosing the representative this way follows the generative
    logic of the model and matches the README line about the median sample by MPN.
    """
    order = sorted(range(len(sequences)), key=lambda i: score_mpn(sequences[i]))
    return sequences[order[(len(order) - 1) // 2]]


def evaluate_ground_truth(count=None):
    sequences = [seq for seq, _ in sample_ground_truth_sequences(count)]
    summary = aggregate_results([evaluate_sequence(seq) for seq in sequences])
    summary["n"] = len(sequences)
    summary["LSI"] = compute_lsi(sequences)
    return summary


def generate_model_samples(generator, count=100, length=16, **kwargs):
    """Draw model samples, accepting either (sequence, durations) or a bare sequence."""
    sequences = []
    all_durations = []
    for _ in range(count):
        result = generator(length=length, **kwargs)
        if isinstance(result, tuple):
            seq, durations = result
            # Force the total to 4 measures (16 beats)
            # Reassign durations so each measure holds 4 beats
            total = sum(d for d in durations if d > 0)
            if abs(total - 16.0) > 0.01:
                # Rescale positive durations so the total is exactly 16
                scale = 16.0 / total
                durations = [d * scale if d > 0 else d for d in durations]
            sequences.append(seq)
            all_durations.append(durations)
        else:
            sequences.append(result)
            all_durations.append(None)
    
    metrics = [evaluate_sequence(seq) for seq in sequences]
    summary = aggregate_results(metrics)
    representative_seq = choose_representative_sequence(sequences)
    # Locate the representative sequence
    representative_idx = sequences.index(representative_seq)
    representative_durations = all_durations[representative_idx]
    return summary, representative_seq, representative_durations


def format_melody_example(sequence):
    groups = [" ".join(str(x) for x in sequence[i:i+4]) for i in range(0, len(sequence), 4)]
    return " | ".join(groups)


def export_midi(filename, sequence, durations=None):
    """Write a MIDI file, honouring durations and rests."""
    midi = MIDIFile(1)
    midi.addTempo(0, 0, 120)
    
    time_offset = 0.0
    for i, p in enumerate(sequence):
        dur = durations[i] if durations is not None else 1.0
        # A negative duration encodes a rest, so no note is added
        if dur > 0:
            midi.addNote(0, 0, NOTE_PITCHES[p], time_offset, dur, 100)
        time_offset += dur
    
    with open(filename, "wb") as f:
        midi.writeFile(f)
    return filename


def plot_pitch_contours(sequences, labels, filename="pitch_contours.png"):
    plt.figure(figsize=(10, 4))
    for seq, label in zip(sequences, labels):
        plt.plot(range(len(seq)), seq, marker='o', markersize=4, label=label)
    plt.yticks(range(5), NOTE_NAMES)
    plt.xlabel("Note position")
    plt.ylabel("Pitch degree")
    plt.title("Pitch contour comparison (16-note melodies)")
    plt.grid(True, linestyle=':', alpha=0.6)
    plt.legend(loc="upper left")
    plt.tight_layout()
    plt.savefig(filename, dpi=300)
    plt.close()
    return filename


def save_example_outputs(results, output_dir="example_outputs"):
    os.makedirs(output_dir, exist_ok=True)
    print("\n=== Example melodies ===")
    examples = []
    for name, item in results.items():
        if name == "GT (Ground Truth)":
            seq = item["example"]
            durs = item["durations"]
        else:
            seq = item["example"]
            durs = item["durations"]
        examples.append((name, seq, durs))
        print(f"{name}: {format_melody_example(seq)}")

    print("\n=== MIDI export ===")
    midi_files = []
    for name, seq, durs in examples:
        filename = os.path.join(output_dir, f"{name.replace(' ', '_').replace('(', '').replace(')', '')}_example.mid")
        export_midi(filename, seq, durations=durs)
        midi_files.append(filename)
        print(f"Exported: {filename}")

    contour_file = os.path.join(output_dir, "pitch_contour_comparison.png")
    plot_pitch_contours([seq for _, seq, _ in examples], [name for name, _, _ in examples], filename=contour_file)
    print(f"Pitch contour written: {contour_file}")
    return midi_files, contour_file


def aggregate_results(metrics_list):
    summary = {}
    for metric in ["MCS", "MPN", "MIS"]:
        values = [item[metric] for item in metrics_list]
        summary[metric] = {
            "mean": float(np.mean(values)),
            "std": float(np.std(values, ddof=1)) if len(values) > 1 else 0.0,
            "min": float(np.min(values)),
            "max": float(np.max(values)),
        }
    return summary


def run_model_experiment(generator, count=100, length=16, **kwargs):
    metrics_list = []
    for _ in range(count):
        seq = generator(length=length, **kwargs)
        metrics_list.append(evaluate_sequence(seq))
    return aggregate_results(metrics_list)


def format_summary(name, stats):
    return (
        f"{name:<18} "
        f"MCS={stats['MCS']['mean']:.2f}%±{stats['MCS']['std']:.2f} "
        f"MPN={stats['MPN']['mean']:.2f}%±{stats['MPN']['std']:.2f} "
        f"MIS={stats['MIS']['mean']:.2f}±{stats['MIS']['std']:.2f}"
    )


def main():
    print("=" * 88)
    print("Four models, three metrics (300 samples each; Table 3 uses 30 folds x 50)")
    print("=" * 88)
    print("Reference here: 16-note non-overlapping windows of the 30 guzheng pieces, "
          "the same definition as the GT row of Table 3.\n")

    count = 300
    results = {}
    print("Running: GT (Ground Truth)")
    gt_data = sample_ground_truth_sequences()
    gt_sequences = [seq for seq, _ in gt_data]
    gt_durations = [durs for _, durs in gt_data]
    gt_summary = aggregate_results([evaluate_sequence(seq) for seq in gt_sequences])
    results["GT (Ground Truth)"] = {
        "summary": gt_summary,
        "example": choose_representative_sequence(gt_sequences),
        "durations": gt_durations[gt_sequences.index(choose_representative_sequence(gt_sequences))],
    }
    print(f"  valid windows n={len(gt_sequences)}, LSI={compute_lsi(gt_sequences):.4f} bit/note")

    models = [
        ("WPIM (Ours)", generate_wpim_melody, {}),
        ("Native BMA", generate_native_bma_melody_with_durations, {}),
        ("Rule-based", generate_rule_based_melody_with_durations, {}),
    ]

    for name, generator, kwargs in models:
        print(f"Running: {name}")
        summary, representative, representative_durations = generate_model_samples(generator, count=count, **kwargs)
        results[name] = {
            "summary": summary,
            "example": representative,
            "durations": representative_durations,
        }

    print("\n=== Summary ===")
    for name, item in results.items():
        print(format_summary(name, item["summary"]))

    print("\n=== Deviation from the reference (absolute; smaller is closer to real music) ===")
    for name, item in results.items():
        stats = item["summary"]
        diff = {metric: stats[metric]["mean"] - gt_summary[metric]["mean"] for metric in ("MCS", "MPN", "MIS")}
        print(
            f"{name:<18} "
            f"ΔMCS={diff['MCS']:+7.2f} "
            f"ΔMPN={diff['MPN']:+7.2f} "
            f"ΔMIS={diff['MIS']:+7.2f}"
        )

    save_example_outputs(results)

    print("\nNotes:")
    print("- MCS = share of Gong + Zhi; the reference value is measured on the real pieces")
    print("- MPN = row-normalised transition preference over W_base (non-unison only), 0-100%")
    print("- MIS = mean circle distance between adjacent distinct degrees, semitones; lower is smoother")
    print("- LSI = I(s_t; s_{t-2} | s_{t-1}); see compute_lsi, 0 for first-order processes")


if __name__ == '__main__':
    main()

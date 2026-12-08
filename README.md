# Quantum-Inspired Pentatonic Melody Generation - Documentation

This file contains comprehensive documentation for the quantum-inspired pentatonic melody generation project, placed parallel to the LICENSE file as requested.

> **Status note.** This documentation matches the revised manuscript. The quantum
> side runs entirely on the QuantumCTek stack (`cqlib` building circuits, QCIS as
> the execution format, `gd_qc1` as the device); no step depends on Qiskit, and the
> repository contains no Qiskit code or environment. The binary Grover construction
> is kept only as a documented negative result (`prior_prep.py`).

## Project Overview

This project implements a novel approach to generating pentatonic melodies using quantum computing principles and Neo-Riemannian music theory adapted for traditional Chinese music.

## Key Features

- **Quantum-Inspired Algorithm**: The quantum contribution is a single-qubit interference unit (`|0> -> H -> RZ(theta) -> H`), executed with cqlib native gates and submitted as QCIS; its measured `M = 2*P(|0>)` modulates note-by-note sampling along an accumulated phase path. The binary Grover structural prior is a documented negative result (r = 0, no amplification) and is no longer in the generation path
- **Neo-Riemannian Theory Adaptation**: Adapts Western music theory concepts to Chinese pentatonic scales
- **Hardware-Verified Interference Unit**: Executed on the QuantumCTek superconducting device `gd_qc1` (qubit Q62); the eight-point interference fringe matches `(1+cos theta)/2` with uncorrected TVD 0.0159 and 0.0161 in two independent runs (visibility 0.919 / 0.917)
- **Dual-Language Support**: Available in both Chinese and English versions

## Directory Structure

```
chinese quantum/
├── LICENSE                    # MIT License
├── README.md                  # Project documentation
├── chinese_version/           # Chinese implementation
│   ├── README.md             # Chinese documentation
│   ├── WPIM.py               # Weighted Phase Interference Model (generation path)
│   ├── prior_prep.py         # Structural prior: three-level amplitude encoding -> QCIS
│   ├── BMA.py                # Native quantum baseline model
│   ├── RuleBased.py          # Traditional hard-rule method
│   ├── comparison_experiment.py  # Four models, four metrics comparison
│   ├── music_theory_analysis.md  # Music theory analysis
│   ├── example_outputs/      # Local output of the scripts (not committed)
│   ├── w_base.json          # Corpus transition counts (30 pieces, 14222 transitions)
│   └── requirements.txt      # Dependencies
└── english_version/          # English implementation
    ├── README.md             # English documentation
    ├── WPIM.py               # Weighted Phase Interference Model (generation path)
    ├── prior_prep.py         # Structural prior: three-level amplitude encoding -> QCIS
    ├── BMA.py                # Native quantum baseline model
    ├── RuleBased.py          # Traditional hard-rule method
    ├── comparison_experiment.py  # Four models, four metrics comparison
    ├── music_theory_analysis.md  # Music theory analysis
    ├── example_outputs/      # Local output of the scripts (not committed)
    ├── w_base.json           # Corpus transition counts
    └── requirements.txt      # Dependencies

supplementary/                # Listening examples: 12 MIDI + WAV (4 conditions x 3 percentiles),
│                             # corpus pitch sequences, Table 5 curve, reproduction scripts
hardware/                     # Section 4.2.4 / Table 5 reproduction (cqlib -> QCIS -> gd_qc1)
├── interferometry_gd_qc1.py  # Single-qubit interference unit, offline verify + live submit
├── README.md
└── results/                  # Archived job records and per-point probabilities (two runs)
```

## Core Components

### 1. WPIM.py (Weighted Phase Interference Model)
- Main melody generation algorithm
- Scores each legal successor as `W_base[cur][k] · M · step_pref`, with
  `M = 1 + cos(φ − Φ)` sampled from the single-qubit interference unit
  (`M = 2·P(|0>)`, 1024 shots) and `φ = π(1 − W_base/W_max)`, then samples from the
  normalised scores. The structural prior `P_struc` is not used: it is a documented
  negative result (Section 3.1.3)
- Carries the path-accumulated phase `Φ`, which is where long-range structure comes from

### 2. prior_prep.py (Structural Prior — negative result, not in the generation path)
- Builds the three-level conditional amplitude-encoding circuit with cqlib native gates
- Exports QCIS and reports preparation accuracy (TVD ≤ 3.4×10⁻¹⁶), gate count
  (20–28 logical gates, 11–17 of them two-qubit, 105–161 QCIS instructions)
- Kept to document why amplitude encoding cannot express preferences among legal
  degrees (Section 3.1.3). The circuit executed on hardware is the interference unit
  of Section 4.2.4, not this one

### 3. BMA.py (Native Quantum Baseline)
- Native quantum baseline model
- Uses quantum amplitude amplification (BMA) algorithm
- Baseline for quantum approach comparison

### 4. RuleBased.py
- Traditional hard-rule melody generation
- Classical approach comparison
- Uses pentatonic legal step movement rules

### 5. hardware/interferometry_gd_qc1.py
- Reproduces the Section 4.2.4 hardware result (Table 5) on `gd_qc1`, qubit Q62
- Circuit `|0> - H - RZ(theta) - H - M`, built with `cqlib`, submitted as QCIS
- `verify` recomputes Table 5 from the archived records offline — no credentials needed
- `submit` re-runs live; the login key is read from `CTEK_LOGIN_KEY` or `~/.ctek/key`
  and is never written into the repository

## Algorithm Details

### Note-by-Note Generation
1. Start on the tonic (Gong) with accumulated phase Φ = 0
2. Restrict each step to the legal successor set of the current degree (all five inside
   the pentatonic set, so the only effective constraint is degree legality)
3. Score each successor by corpus weight, step preference and the interference
   coefficient M (sampled from the single-qubit unit); repeats score 0 because the
   corpus matrix has a zero diagonal after merging tied notes
4. Sample from the normalised scores; accumulate the phase and repeat

### Why Grover Is Not Used
- The binary oracle marks the legal subspace and the diffusion operator reflects about
  the uniform superposition, so both are invariant under permutations *inside* the
  legal subspace. The five legal amplitudes stay strictly equal for every iteration
  count (max deviation under 2×10⁻¹⁵ for r = 0…7), and a binary Grover construction
  therefore cannot express a weighted prior
- Its compiled cost on `gd_qc1` (335 QCIS instructions, depth 132, 72 CX gates,
  estimated survival ≈ 43%) leaves it uninterpretable on current hardware
- Amplitude encoding cannot replace it either: it prepares a fixed distribution and
  cannot express a preference ordering among the five legal degrees

### Dual-Level Constraints
- **Level 1**: Ensures pentatonic scale validity
- **Level 2**: Optimizes melodic fluency and smoothness

### Neo-Riemannian Adaptation
- Adapts R/L/P operations for pentatonic scales
- Implements minimal movement principle
- Creates five-element circular pitch network

## Installation and Usage

### Prerequisites
- Python 3.10
- `cqlib` — the official QuantumCTek SDK (circuit construction, QCIS export, local statevector simulation)
- `numpy`, `matplotlib`, `midiutil`, `pretty_midi`, `pylatexenc`
- A QuantumCTek cloud account, only if you want to run on hardware; every statistic in
  the paper is produced by classical simulation

### Setup
```bash
# Clone repository
git clone [repository-url]
cd "chinese quantum"

# Choose language version
cd chinese_version  # or english_version

# Create virtual environment
python3 -m venv .venv-ctek
source .venv-ctek/bin/activate  # Linux/macOS
# or .venv-ctek\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt
```

### Running the Code
```bash
# Main melody generation
python WPIM.py

# Structural prior (negative result): amplitude encoding, prep accuracy, gate counts
python prior_prep.py

# Four models, four metrics comparison experiment
python comparison_experiment.py

# Individual algorithms
python BMA.py
python RuleBased.py
```

## Experimental Results

### Interference Unit (the quantum contribution)
- **Qubit count**: 1; gates H–RZ–H, depth 3, CX = 0; QCIS submitted directly through `cqlib`
- **Hardware (`gd_qc1`, Q62, 1024 shots)**: 8 phase points + 2 readout calibrations, two
  independent submissions; uncorrected TVD 0.0159 (run 1) and 0.0161 (run 2), visibility
  0.919 / 0.917. Readout matrices P(0|0) = 0.988, P(0|1) = 0.023 and 0.997 / 0.042.
- **Generation path**: `M` is sampled from the cqlib statevector simulator at 1024 shots
  (`interference_unit` in `WPIM.py`); Table 3/4 statistics are classically simulated, no row
  comes from hardware.

### Structural-prior circuit (diagnostic only, not used for generation)
- 3 qubits, binary oracle marking the five legal states. Sweeping r = 0…7 leaves the five
  legal amplitudes equal to within 2×10⁻¹⁵, so the optimal r = floor(0.993) = 0 and the prior
  carries no style information. Kept only to reproduce the negative result of Section 3.1.3
  (`prior_prep.py`).

### Four-model comparison (30 guzheng pieces, leave-one-piece-out)
- **GT (Ground Truth)**: 873 non-overlapping 16-note windows from 30 MusicXML pieces
- **WPIM (ours)** / **Native BMA** (4-qubit, N = 16, r = 1) / **Rule-based** (uniform over
  legal successors, no style prior)

Each fold rebuilds the weight matrix from the other 29 pieces; 30 folds × 50 samples give
n = 1500 per model.

| Condition | n | MCS (%) | MPN (%) | MIS (semitone) | LSI* (p) |
|---|---|---|---|---|---|
| GT reference | 873 | 42.92 ± 14.70 | 82.86 ± 7.36 | 3.32 ± 0.54 | 0.0686 (0.005) |
| WPIM (ours) | 1500 | 44.13 ± 7.62 | 85.50 ± 3.84 | 3.09 ± 0.29 | 0.0143 (0.005) |
| BMA | 1500 | 43.98 ± 11.91 | 78.85 ± 5.57 | 3.59 ± 0.37 | 0.0002 (0.323) |
| Rule-based | 1500 | 43.42 ± 12.17 | 78.76 ± 5.67 | 3.60 ± 0.38 | −0.0004 (0.821) |

Note on the unison convention: `W_base` has a zero diagonal (consecutive unisons are merged
during corpus preprocessing), so a unison repeat has no transfer weight to evaluate. BMA and
Rule-based sample from a candidate set that includes the current degree (unison 20.1% / 20.4%
of transitions), and under the old convention such repeats were scored 0 by MPN and 0 semitones
by MIS — which penalises an action space for allowing repeats rather than measuring preference
agreement. MPN and MIS now count non-unison transitions only; WPIM's numbers are unchanged,
while the baselines move from 64.26 / 63.78 to 78.85 / 78.76 (MPN) and from 2.89 / 2.88 to
3.59 / 3.60 (MIS).


### Evaluation Metrics
- **MCS**: Modal center stability (Gong + Zhi proportion)
- **MPN**: Melodic progression normativity — mean row-normalised preference of each **non-unison**
  transition under `W_base` (unison repeats excluded, see the note under the table)
- **MIS**: Mean interval size over **non-unison** transitions, using the circle-of-semitone distance
- **LSI***: Long-range structure index, bias-corrected; tests dependence beyond first-order transition statistics

### What the Numbers Do and Do Not Show
- **MPN**: WPIM 85.50 against an 82.86 reference (Δ 2.64); the baselines sit at 78.85 / 78.76
  (Δ 4.01 / 4.10), Hedges g = 1.39 / 1.39. Part of this gap is by construction, since the
  score multiplies in `W_base`; the informative part is that the reference itself scores high
  on a matrix it never contributed to. The 6.7-point gap is already net of the unison
  convention (counting unison repeats as zero used to push the baselines down to ~64).
- **MCS**: the three models fall in 43.42–44.13 against a 42.92 reference and are indistinguishable
  from one another (g = 0.015 / 0.069, Holm p = 0.690 / 0.115). Supporting evidence only.
- **MIS**: WPIM 3.09 lies below the reference (3.32) while the baselines (3.59 / 3.60) lie
  above it; the deviations are 0.23 / 0.27 / 0.28 semitones, i.e. of the same size, so this
  metric only locates WPIM on the smooth side of the reference and the baselines on the
  disjunct side. The difference from the baselines is significant (g = −1.51 / −1.52,
  Holm p < 1e-250). The ablation attributes the direction to the weight matrix and
  step-preference table, not to the phase layer.
- **LSI***: only WPIM and the reference clear zero (0.0143 and 0.0686, p = 0.005, the floor
  of a 200-permutation test); both baselines are indistinguishable from zero.

Ablation (full corpus, n = 1000 per condition; phase term taken as the closed form of
Eq. (14), i.e. the shot-noise-free limit): full model 43.93 / 85.15 / 3.10 / 0.0112;
no phase 44.79 / 85.36 / 3.10 / −0.0011; instantaneous phase 45.48 / 88.78 / 2.87 / −0.0001;
pure Markov 45.73 / 82.75 / 3.33 / 0.0003. The instantaneous-phase condition scores highest
on MPN by construction: `M = 1+cos(phi)` depends on the current weight only and sharpens the
weight distribution, while it loses all long-range structure.

Diversity (same LOPO setting): pairwise normalised Levenshtein distance 0.581 for WPIM
against 0.639 for the reference and 0.653 / 0.652 for the baselines; distinct-4-gram
ratio 0.016 against 0.028 and 0.032 / 0.032. No generated 16-note window appears
verbatim in the corpus (0.00%), so the output is not a copy — it is more regular
than real melodies, sitting between them and the high-randomness baselines.

### Experimental Design
- **Sample Size**: 1500 four-measure melodies per model (30 folds × 50)
- **Selection Method**: the median sample by MPN (item 751 of 1500), same rule for all models
- **Output**: MIDI files and pitch comparison charts
- **Environment**: Python 3.10 on an Intel i7-12700H; all statistics in the main tables are
  classically simulated, with fixed seeds

## Music Theory Integration

### Pentatonic Scale Mapping
| Node | Note | Numbered Notation | MIDI Pitch | Binary |
|------|------|-------------------|------------|--------|
| v0 | Gong (宫) | 1 | 60 (C4) | 000 |
| v1 | Shang (商) | 2 | 62 (D4) | 001 |
| v2 | Jue (角) | 3 | 64 (E4) | 010 |
| v3 | Zhi (徵) | 5 | 67 (G4) | 011 |
| v4 | Yu (羽) | 6 | 69 (A4) | 100 |

### Neo-Riemannian Operations
- **R-type**: Relative transformations
- **L-type**: Leading-tone transformations  
- **P-type**: Parallel transformations

## Output Files

### Generated Files
- `pentatonic_melody.mid` — melody produced by `WPIM.py`
- `example_outputs/*_example.mid`, `example_outputs/pitch_contour_comparison.png` — written by
  the scripts when you run them locally; they are not committed. The examples that ship with the
  repository are the ones in `supplementary/melodies/` (see below), which are reproducible from
  `supplementary/make_examples.py`.
- `supplementary/melodies/*.mid` / `*.wav` — 12 listening examples (GT, WPIM, BMA, Rule-based
  x P25/P50/P75). The P50 sample of each condition is the median row of Figure 6; the audio is
  rendered from the same sequences. See `supplementary/README.md` for the selection rule and the
  per-note pitch verification.

### Analysis Files
- `music_theory_analysis.md` - Detailed music theory
- `supplementary/` - Listening examples (MIDI + audio, 12 files) and reproduction scripts

## Future Development

### Planned Features
- Extended R/L/P theoretical framework
- Multi-scale support beyond pentatonic
- Real-time quantum hardware integration
- GUI interface for melody generation

### Research Directions
- Quantum advantage in music composition
- Cross-cultural music theory integration
- AI-assisted music generation

## Contributing

### Guidelines
1. Fork the repository
2. Create feature branch
3. Implement changes with tests
4. Submit pull request

### Code Style
- Follow PEP 8 guidelines
- Include docstrings for functions
- Add comments for quantum operations

## References

### Academic Papers
- [Paper information to be added]

### Quantum Computing
- `cqlib` — official QuantumCTek SDK for circuit construction, QCIS export and local simulation
- QCIS instruction set — the execution format accepted by the QuantumCTek cloud (device `gd_qc1`)

### Music Theory
- Neo-Riemannian Theory literature
- Chinese pentatonic scale research

## Support

### Issues and Questions
- GitHub Issues: Report bugs and feature requests
- Documentation: Check this file and READMEs
- Examples: See `supplementary/README.md`

### Contact
- [Contact information to be added]

---

*This documentation is maintained alongside the LICENSE file to provide comprehensive project information.*

# A Weighted Phase Interference Model for Pentatonic Melody Synthesis: Quantum-Inspired Phase Accumulation

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
![cqlib](https://img.shields.io/badge/cqlib-QuantumCTek-blueviolet.svg)

This project is the complete reproducible code implementation of the paper **"A Weighted Phase Interference Model for Pentatonic Melody Synthesis: Quantum-Inspired Phase Accumulation"**, aligned with the revised manuscript: the quantum side runs entirely on the QuantumCTek stack (`cqlib` builds the circuits, QCIS is the execution format, `gd_qc1` is the device), with neither construction nor transpilation through Qiskit.

## Project Overview

This paper proposes a pentatonic melody generation model completely driven by traditional Chinese music theory:

- **Theoretical Foundation**: Adapts the core ideas of Neo-Riemannian music theory (minimal movement principle) to the Chinese pentatonic composition system, constructing a five-element circular pitch network and defining R/L/P-type smooth progression rules
  - **Important Note**: The "R/L/P-type" here does not refer to the strict transformation operations between triads in Neo-Riemannian theory, but rather a melodic analogy of its "minimal movement principle" applied to the five-element ring structure of single-part melodies
- **Core Innovation**: Reframes the algorithmic task from "searching for a binary target state among legal degrees" to "probabilistic generation modulated by a path-accumulating phase". On the quantum side only the single-qubit interference unit of the phase-modulation layer is used (`|0⟩→H→RZ(θ)→H→M`, `M=2·P(|0⟩)`); the structural prior layer has been removed on the grounds established in Section 3.1.3
- **Experimental Results**: Under leave-one-piece-out cross validation on 30 guzheng pieces (873 GT windows, 1500 samples per model), melodic progression normativity reaches 85.50% (reference 82.86%, baselines 78.85%/78.76%); the long-range structure index LSI* is 0.0143 (p = 0.005, both baselines 0.0002/−0.0004 and indistinguishable from zero). Modal centre stability is 44.13% (reference 42.92%, indistinguishable from both baselines); mean interval size is 3.09 semitones (the 3.32 reference and the 3.59/3.60 baselines sit on either side of it, with deviations of comparable size); diversity is 0.581 against the reference 0.639. The paper does not claim across-the-board superiority; the contribution is framed as one attributable mechanism
- **Hardware Verification**: The single-qubit interference unit was executed on the QuantumCTek superconducting device `gd_qc1` (physical qubit Q62) at 8 phase points × 1024 shots: uncorrected TVD 0.0159/0.0161/0.0242, visibility 0.919/0.917/0.897, consistent across three independent submissions. The generation path itself runs on a classical statevector simulator

## Core Concepts

 1. **Five-Element Circular Pitch Network**: Transforms five main notes (Gong, Shang, Jue, Zhi, Yu) into nodes in a topological graph, with legal melodic progressions becoming node connections
 2. **Note-by-Note Generation Process**: Each step scores the legal successors of the current degree and samples from the normalised scores
 3. **Single-Qubit Interference Unit**: `M = 2·P(|0⟩)` is computed for each candidate by `|0⟩→H→RZ(θ)→H→M` with θ=φ(i,k)−Φ(t−1), depth 3 and CX=0; the generation path samples it with the cqlib statevector simulator, and the hardware run is reported in Section 4.2.4
 4. **Path-Accumulating Phase Interference**: Each candidate is scored as `W_base[cur][k] · M_t(k) · step_pref`, where `M_t(k)=2·P(|0⟩)` comes from the interference unit and `Φ` is accumulated along the path taken — this is where long-range structure comes from
 5. **Structured Melodic Walk**: Simulates real composers' creative process of "multi-directional parallel conception → rule-based filtering and optimization → final selection determination"

  Grover search is deliberately not used to solve for a weighted prior. With a 3-qubit encoding the pentatonic scale has 5 legal states, so T = 5 > N/2 = 4 and the optimal iteration count r = ⌊0.7854·√(N/T)⌋ = 0. Moreover the binary oracle and the diffusion operator are both invariant under permutations *inside* the legal subspace, so the five legal amplitudes stay strictly equal for any iteration count (scanning r = 0…7 gives a maximum deviation below 2×10⁻¹⁵). A binary construction therefore cannot express preferences among legal degrees — a structural limitation, not a tuning issue — and the structural prior has been removed from the generation path. The circuit now implements the phase-modulation coefficient, and no runtime advantage over classical computation is claimed.

## Requirements

- Python 3.10
- `cqlib` — the official QuantumCTek SDK (circuit construction, QCIS export, local statevector simulation)
- numpy
- matplotlib
- midiutil
- pylatexenc

Hardware execution additionally needs a QuantumCTek cloud account; every statistic in the main tables is produced by classical simulation.

## Quick Start

### 1. Create Virtual Environment

```bash
python3 -m venv .venv-ctek
source .venv-ctek/bin/activate  # Linux/macOS
# Or: .venv-ctek\Scripts\activate  # Windows
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run Main Program to Generate Melody

```bash
python WPIM.py
```

The program will output:
- The degree sequence generated in this run (Gong, Shang, Jue, Zhi, Yu) and its duration distribution
- Generated MIDI file `pentatonic_melody.mid`

### 4. Run Comparison Experiment

```bash
python comparison_experiment.py
```

Compare four models:
1. **GT (Ground Truth)**: 873 non-overlapping 16-note windows from 30 traditional guzheng pieces
2. **WPIM (Ours)**: Weighted Phase Interference Model proposed in this paper
3. **Native BMA**: Native quantum baseline, comparison object
4. **Rule-based**: Traditional hard-rule method

Evaluated using four professional metrics:
- **MCS**: Modal center stability (Gong + Zhi note proportion)
- **MPN**: Melodic progression normativity (mean row-normalised preference under `W_base`)
- **MIS**: Mean interval size (circle-of-semitone distance)
- **LSI\***: Long-range structure index (bias-corrected; tests dependence beyond first-order transition statistics)

Each model generates 1500 four-measure melodies (30 folds × 50 under leave-one-piece-out cross validation); the median sample by MPN (item 751) is exported as MIDI for contour comparison.

### 5. Run the Legacy Amplitude-Encoding Preparation (not in the generation path)

```bash
python prior_prep.py
```

`prior_prep.py` prepares a weighted distribution by three-level conditional amplitude encoding (TVD ≤ 3.4×10⁻¹⁶, 11–17 two-qubit gates, 105–161 QCIS instructions). The circuit is **kept only as a negative result**: it shows that neither binary Grover search nor amplitude encoding can express preferences among legal degrees, so it does not enter the generation path. The quantum device reported in Section 3.4.2 is the single-qubit interference unit; its hardware run is in Section 4.2.4.

## Project Structure

```
.
├── README.md                 # Project documentation
├── requirements.txt          # Dependencies list
├── WPIM.py                  # Main program: Weighted Phase Interference Model (generation path)
├── prior_prep.py            # Legacy: three-level amplitude-encoding preparation (negative result)
├── BMA.py                   # Native quantum baseline model
├── RuleBased.py             # Traditional hard-rule method
├── comparison_experiment.py # Comparison experiment: four models, four metrics
└── LICENSE                  # Open source license
```

## Version Notes

The current open-source version matches the revised manuscript:
- Implements the core algorithm framework and R/L/P-type adjacent progression rules (borrowing minimal movement principle from Neo-Riemannian theory)
- The quantum side of the generation path is the single-qubit interference unit (cqlib native gates, QCIS instructions, depth 3, CX = 0), with no step going through Qiskit. The structural prior was removed because r = 0 and because a binary construction cannot express preferences among legal degrees; the amplitude-encoding preparation in `prior_prep.py` and the binary Grover construction are both kept as negative results
- More complete R/L/P theoretical framework can be a future extension direction

## Model Parameters

| Parameter | Meaning | Default Value |
|-----------|---------|---------------|
| `num_measures` | Generated melody measures | 4 |
| `WINDOW` | Note events per melody | 16 |
| `shots` | Prior sampling count | 1024 |
| `tempo` | MIDI tempo (BPM) | 120 |
| `seed` | Seed for both sampling stages (prior and note-by-note) | fixed, results reproducible |

Pentatonic scale mapping (C major Gong mode):

| Node | Pentatonic Degree | Numbered Notation | MIDI Pitch | Binary Encoding |
|------|-------------------|-------------------|------------|-----------------|
| v0 | Gong | 1 | 60 (C4) | 000 |
| v1 | Shang | 2 | 62 (D4) | 001 |
| v2 | Jue | 3 | 64 (E4) | 010 |
| v3 | Zhi | 5 | 67 (G4) | 011 |
| v4 | Yu | 6 | 69 (A4) | 100 |

## Experimental Results Reference

`python WPIM.py` prints the degree sequence, the duration distribution and the MIDI export path for the current run; all random sources are seeded, so repeating the same command reproduces the result exactly.

Leave-one-piece-out cross validation (30 folds × 50 samples, n = 1500 per model; GT = 873 non-overlapping 16-note windows):

| Condition | n | MCS(%) | MPN(%) | MIS (semitones) | LSI\* (p) |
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


How to read it (matches Section 4.2.2: Welch t, Hedges g, Holm correction over six comparisons):

- **MPN**: ours 85.50 against an 82.86 reference (Δ 2.64); the baselines are 78.85 / 78.76 (Δ 4.01 / 4.10), Hedges g = 1.39 / 1.39. Part of this gap is by construction, since the score multiplies in `W_base`; what carries information is that the reference itself scores high on a matrix it never contributed to — i.e. the prior transfers. The 6.7-point gap is already net of the unison convention.
- **MCS**: the three models sit at 43.42–44.13 against a 42.92 reference and are indistinguishable from one another (g = 0.015 / 0.069, Holm p = 0.690 / 0.115); this metric is supporting evidence only.
- **MIS**: ours is 3.09, below the 3.32 reference, while the baselines (3.59 / 3.60) are above it; the deviations are 0.23 / 0.27 / 0.28 semitones, i.e. comparable, so the metric only places ours on the smooth side and the baselines on the disjunct side. The difference from the baselines is significant (g = −1.51 / −1.52). The ablation shows the direction comes from the weight matrix and step-preference table; the phase layer is nearly neutral.
- **LSI\***: only ours and the reference are significantly non-zero (0.0143 and 0.0686; p = 0.005 is the floor attainable with 200 permutations); both baselines are indistinguishable from zero.

Ablation (full corpus, n = 1000 per condition):

| Condition | Change | MCS / MPN / MIS / LSI\* |
|---|---|---|
| Full model | — | 43.93 / 85.15 / 3.10 / 0.0112 |
| No phase | phase term fixed at 1 | 44.79 / 85.36 / 3.10 / −0.0011 |
| Instantaneous phase | kept but not accumulated | 45.48 / 88.78 / 2.87 / −0.0001 |
| Pure Markov | weight matrix only | 45.73 / 82.75 / 3.33 / 0.0003 |

The causal chain is clean: removing the phase term, or keeping it without accumulation, collapses long-range structure to about zero (−0.0011 and −0.0001) against 0.0112 for the full model; and the full model's MPN (85.15) stays level with pure Markov (82.75), i.e. long-range structure costs almost nothing in transition fidelity.

Diversity (same LOPO setting): pairwise normalised edit distance 0.581 (reference 0.639, baselines 0.653 / 0.652); distinct-4-gram ratio 0.016 (reference 0.028); 16-note overlap with the corpus 0.00%, with 1499 distinct sequences among the 1500 samples (one repeat). The model is not copying, but its samples are more similar to each other — it sits on the normative side between real music and the high-randomness baselines. Note that the distinct-4-gram ratio depends on sample size, so GT (n = 873) and the generators (n = 1500) should not be compared head-on.

Hardware (QuantumCTek cloud `gd_qc1`, physical qubit Q62, single-qubit interference unit `|0⟩→H→RZ(θ)→H→M`, 8 phase points × 1024 shots, three independent submissions, the first two half an hour apart and the third six days later): uncorrected TVD 0.0159 / 0.0161 / 0.0242, visibility 0.919 / 0.917 / 0.897, with the largest deviation at θ = 2.356 (where the cosine slope is steepest). The spread is of the order of the shot-noise standard error at p = 0.5 (0.0156), so the residual comes from shot noise and readout drift rather than from a model mismatch. Readout-corrected values are given for reference only, since the readout matrix drifted between runs. This is evidence of implementability, not of performance.

## Citation

If you use this project in your research, please cite:

```
[Paper information to be added]
```

## License

MIT License - See [LICENSE](LICENSE) file for details

## Contact

Welcome to submit Issues and Pull Requests to improve the project.

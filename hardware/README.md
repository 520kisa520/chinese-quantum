# hardware/ — Section 4.2.4 (Table 5) reproduction

This directory reproduces the only hardware result in the paper: the single-qubit
interference unit executed on the QuantumCTek superconducting device `gd_qc1`
(qubit Q62). Everything is built with the QuantumCTek official SDK `cqlib` and
submitted as a QCIS instruction sequence. No Qiskit, no other quantum platform,
no transpiler.

## The circuit

```
|0> -- H -- RZ(theta) -- H -- M
```

Measuring gives `P(|0>) = (1 + cos theta) / 2`, which is the interference
coefficient `M = 1 + cos(phi - Phi)` of Eq. (14). The QCIS string actually
submitted is, for example:

```
H Q62
RZ Q62 0.7853981633974483
H Q62
M Q62
```

Depth 3, single qubit, no two-qubit gate (CX = 0).

## Offline check (no credentials, no network)

```
Q=python
$Q hardware/interferometry_gd_qc1.py verify
```

This reads the archived job records and per-point probabilities in `results/`,
recomputes TVD and visibility from scratch, prints Table 5, and cross-checks the
result against the stored summary. Expected output matches the manuscript:

| theta | theory | run 1 | run 2 |
|---|---|---|---|
| 0.000 | 1.0000 | 0.9941 | 0.9863 |
| 0.785 | 0.8536 | 0.8535 | 0.8408 |
| 1.571 | 0.5000 | 0.5098 | 0.5186 |
| 2.356 | 0.1464 | 0.1943 | 0.1602 |
| 3.142 | 0.0000 | 0.0420 | 0.0430 |
| 3.927 | 0.1464 | 0.1592 | 0.1377 |
| 4.712 | 0.5000 | 0.4951 | 0.5010 |
| 5.498 | 0.8536 | 0.8574 | 0.8711 |
| visibility | 1.000 | 0.919 | 0.917 |
| TVD | — | 0.0159 | 0.0161 |

`TVD = mean|measured - theory|` over the eight points; for a binary outcome this
is exactly `1/2 * sum|P - Q|` = `|p - q|`;
`visibility = (max - min) / (max + min)`.

## Live re-run

```
export CTEK_LOGIN_KEY='...'     # or write it to ~/.ctek/key
$Q hardware/interferometry_gd_qc1.py submit --points 8 --shots 1024
$Q hardware/interferometry_gd_qc1.py submit --dry-run   # print QCIS only
```

The account needs hardware permission for `gd_qc1`; the key is read from the
environment or `~/.ctek/key` and is never stored in the repository. Add
`--dry-run` to inspect the QCIS without submitting.

## Files

| File | Contents |
|---|---|
| `interferometry_gd_qc1.py` | circuit construction, submission, metrics, offline verification |
| `results/table5_run1.json` | archived probabilities, visibility and TVD for run 1 |
| `results/table5_run2.json` | same for run 2 (about half an hour later) |
| `results/jobs_run1.json` | per-job QCIS and query ids for run 1 |
| `results/jobs_run2.json` | same for run 2 |

## Scope

This is an implementability check, not a performance claim: a two-dimensional
state is exactly computable classically, so the quantum side has no advantage
here. Only one physical qubit was used; multi-qubit packaging and an end-to-end
run of the full generation loop on hardware have not been done. The phase
difference is computed classically and written into the RZ angle — the device
performs the interference and the measurement. The manuscript states all three
limits in Section 4.2.4.

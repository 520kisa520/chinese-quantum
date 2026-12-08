# Reproducing the main tables

This directory holds the scripts that produce Tables 3, 4 and 6 of the paper,
plus the result files they generate. All paths are relative to the repository
root, so the directory can be cloned and run anywhere.

```
reproduce/
├── zheng_wbase.py        # corpus (30 pieces) -> w_base.json        ~1 s
├── lopo_zheng.py         # Table 3, leave-one-piece-out CV
├── diag_lsi_ablation.py  # Table 4, mechanism ablation
├── diversity_zheng.py    # Table 6, diversity / novelty
├── lsi_bc.py             # bias-corrected LSI* null distribution (helper)
└── results/              # committed outputs of the runs below
```

## Commands

```bash
cd reproduce

# corpus -> weight matrix (14222 transitions)
python zheng_wbase.py

# Table 3: 873 windows, 30 folds x 50 melodies per condition
python lopo_zheng.py

# Table 4: full corpus, 1000 melodies per condition
python diag_lsi_ablation.py

# Table 6: diversity and novelty, same LOPO setting
python diversity_zheng.py
```

Each script writes its JSON into `results/`. The committed files are the exact
outputs used in the paper, so a rerun should reproduce them byte for byte.

## Inputs

- `../supplementary/corpus/zheng_sequences.json` — pitch-class sequences of the
  30 guzheng pieces (42 segments). This file is the **frozen input** for every
  script above.
- The MusicXML transcriptions the sequences were extracted from are **not
  redistributed** here, so the extraction step (`zheng_extract.py`, kept out of
  this directory) cannot be re-run from this repository alone. Its output is the
  JSON above, which is what all reported numbers are computed from.

## Environment

Python 3 with `numpy`; `lopo_zheng.py` also needs `scipy`. The generative path
loads `../chinese_version/WPIM.py` (imported here from `../english_version/`,
which is numerically identical) and requires the same dependencies as the main
package (`cqlib` for the state-vector sampler). See
`../chinese_version/requirements.txt`.

## Note on the ablation

`diag_lsi_ablation.py` evaluates the phase term in closed form (`1 + cos(phi - Phi)`)
rather than through 1024-shot sampling, so that shot noise is excluded from the
ablation. The main tables use the sampled coefficient. This difference is stated
in Section 4.2.3 of the paper.

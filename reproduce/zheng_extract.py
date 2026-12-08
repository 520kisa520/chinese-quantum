#!/usr/bin/env python3
"""Build supplementary/corpus/zheng_sequences.json from the 30 guzheng MusicXML scores.

This is step one of the corpus pipeline: it turns the scores into the degree
sequences that every later script consumes. Step two is reproduce/zheng_wbase.py,
which counts transitions in those sequences and writes w_base.json.

Voice selection (holds for all 30 pieces as measured):
  - drop voices/parts with fewer than MIN_NOTES notes (noise, cues);
  - main voice of a part = the surviving voice with the most notes (the melody
    is the dense line);
  - main part = the part whose main voice has the highest median pitch (the
    melody sits high; accompaniment can be denser but lower).

Normalisation: Gong = (fifths * 7) mod 12, cut into segments at each <key fifths>
change so that a modulation is never read across. Within a segment: grace notes,
chord repeats and rests are dropped, non-pentatonic pitches are dropped, and runs
of the same degree are merged (a long note is one event, not many transitions).

Projection is lossy in one specific way worth reporting. Removing a non-pentatonic
pitch can leave two retained notes adjacent that were not adjacent in the score;
the resulting transition is a pseudo-transition. The counts are stored per piece
so the number can be checked against the published JSON rather than taken on trust.

Usage
-----
    ZHENG_DIR=/path/to/MusicXML python reproduce/zheng_extract.py
    ZHENG_DIR=... python reproduce/zheng_extract.py --check   # compare, do not write

The scores themselves are not redistributed: only the derived degree sequences
are. --check therefore needs a local copy of the 30 .musicxml files, and the
default location assumes the working tree layout of the authors.
"""
from __future__ import annotations

import argparse
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import defaultdict

HERE = Path(__file__).resolve().parent
DEFAULT_ZHENG = HERE.parent / "supplementary" / "corpus" / "MusicXML"
OUT = HERE.parent / "supplementary" / "corpus" / "zheng_sequences.json"

STEP_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
DEG = {0: 0, 2: 1, 4: 2, 7: 3, 9: 4}
MIN_NOTES = 20


def zheng_dir() -> Path:
    d = Path(os.environ.get("ZHENG_DIR", DEFAULT_ZHENG))
    if not d.is_dir():
        raise SystemExit(
            f"MusicXML directory not found: {d}\n"
            "Set ZHENG_DIR to the folder holding the 30 .musicxml scores."
        )
    return d


def fifths_to_gong(fifths: int) -> int:
    return (fifths * 7) % 12


def note_midi(n):
    pitch = n.find("pitch")
    if pitch is None:
        return None
    step = pitch.find("step")
    octv = pitch.find("octave")
    if step is None or octv is None or step.text is None:
        return None
    alter = pitch.find("alter")
    a = int(alter.text) if alter is not None and alter.text else 0
    return STEP_PC[step.text] + a + (int(octv.text) + 1) * 12


def voice_midis(part):
    vm = defaultdict(list)
    for n in part.iter("note"):
        if n.find("chord") is not None or n.find("grace") is not None:
            continue
        midi = note_midi(n)
        if midi is None:
            continue
        v = n.find("voice")
        vm[v.text if v is not None and v.text else "1"].append(midi)
    return {k: v for k, v in vm.items() if len(v) >= MIN_NOTES}


def main_voice(part):
    vm = voice_midis(part)
    if not vm:
        return None
    return max(vm, key=lambda v: len(vm[v]))


def voice_median(part, voice):
    mids = sorted(voice_midis(part).get(voice, []))
    return mids[len(mids) // 2] if mids else -1


def select_part(root):
    parts = root.findall("part")
    best, best_med = None, -1
    for p in parts:
        v = main_voice(p)
        if v is None:
            continue
        med = voice_median(p, v)
        if med > best_med:
            best, best_med = p, med
    return best


def segments_by_key(part):
    """[(gong, [midi, ...])] cut at key changes, main voice only."""
    v = main_voice(part)
    if v is None:
        return []
    segs, cur_gong, cur = [], None, []
    for m in part.iter("measure"):
        attrs = m.find("attributes")
        if attrs is not None:
            key = attrs.find("key")
            fif = key.find("fifths") if key is not None else None
            if fif is not None and fif.text is not None:
                ng = fifths_to_gong(int(fif.text))
                if ng != cur_gong:
                    if cur:
                        segs.append((cur_gong, cur))
                        cur = []
                    cur_gong = ng
        for n in m.iter("note"):
            if n.find("chord") is not None or n.find("grace") is not None:
                continue
            midi = note_midi(n)
            if midi is None:
                continue
            vv = n.find("voice")
            vv = vv.text if vv is not None and vv.text else "1"
            if vv != v:
                continue
            cur.append(midi)
    if cur:
        segs.append((cur_gong, cur))
    return segs


def project(gong, notes):
    """Project one segment onto the pentatonic degrees.

    Returns (merged_degrees, n_transitions, n_pseudo_transitions).

    A transition of the merged sequence is a pseudo-transition when at least one
    projected-away pitch sits between the two retained notes in the score.
    """
    lab = []
    for midi in notes:
        d = (midi % 12 - gong) % 12
        lab.append(DEG[d] if d in DEG else None)

    merged, pos = [], []
    for i, d in enumerate(lab):
        if d is None:
            continue
        if not merged or merged[-1] != d:
            merged.append(d)
            pos.append(i)

    n_tr = n_ps = 0
    for k in range(len(merged) - 1):
        a, b = pos[k], pos[k + 1]
        n_tr += 1
        if any(lab[j] is None for j in range(a + 1, b)):
            n_ps += 1
    return merged, n_tr, n_ps


def extract(f):
    tree = ET.parse(str(f))
    root = tree.getroot()
    part = select_part(root)
    if part is None:
        return []
    out = []
    for gong, notes in segments_by_key(part):
        if gong is None:
            continue
        merged, n_tr, n_ps = project(gong, notes)
        if merged:
            out.append((merged, n_tr, n_ps))
    return out


def build():
    report = {}
    for f in sorted(zheng_dir().glob("*.musicxml")):
        rows = extract(f)
        seqs = [r[0] for r in rows]
        report[f.stem] = {
            "segments": len(seqs),
            "degrees_total": sum(len(s) for s in seqs),
            "degrees_per_seg": [len(s) for s in seqs],
            "transitions": sum(r[1] for r in rows),
            "pseudo_transitions": sum(r[2] for r in rows),
            "segments_seq": seqs,
        }
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="compare with the committed JSON instead of writing it")
    a = ap.parse_args()

    rep = build()
    tot_deg = sum(v["degrees_total"] for v in rep.values())
    tot_seg = sum(v["segments"] for v in rep.values())
    tot_tr = sum(v["transitions"] for v in rep.values())
    tot_ps = sum(v["pseudo_transitions"] for v in rep.values())

    for stem, v in rep.items():
        print(f"{stem:<26} 段={v['segments']:<3} 音级={v['degrees_total']:<6} "
              f"转移={v['transitions']:<6} 伪转移={v['pseudo_transitions']:<5} "
              f"各段={v['degrees_per_seg']}")
    print(f"\n合计 {len(rep)} 首 / {tot_seg} 段 / {tot_deg} 音级 / {tot_tr} 转移 / "
          f"{tot_ps} 伪转移 = {100 * tot_ps / tot_tr:.2f}%")

    if a.check:
        old = json.loads(OUT.read_text(encoding="utf-8"))
        same_seq = all(old.get(k, {}).get("segments_seq") == v["segments_seq"]
                       for k, v in rep.items()) and set(old) == set(rep)
        print(f"\n与已提交 JSON 的 segments_seq 一致：{same_seq}")
        raise SystemExit(0 if same_seq else 1)

    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写入 {OUT}")


if __name__ == "__main__":
    main()

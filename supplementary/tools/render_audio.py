#!/usr/bin/env python3
"""Render the 12 listening examples to WAV (macOS only) and verify the pitch content.

Build the renderer once:
    swiftc -O tools/midi2wav.swift -o tools/midi2wav
Then:
    python tools/render_audio.py

Rendering chain: AVAudioEngine manual-rendering (offline) -> AVAudioUnitSampler with the
system GS DLS bank, program 107 (Koto). No fluidsynth / timidity / soundfont download needed.
Note lengths in the audio render are 1.6 beats (slight overlap) so the plucked decay is
audible; the committed .mid files keep the paper's uniform 1.0-beat durations. Pitch content
is identical and is verified per note by autocorrelation.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SUP = HERE.parent
MEL = SUP / "melodies"
TOOL = HERE / "midi2wav"
NOTE_PITCHES = [60, 62, 64, 67, 69]  # gong shang jue zhi yu
TEMPO = 120
NOTE_PERIOD = 60.0 / TEMPO
AUDIO_NOTE_BEATS = 1.6
PROGRAM = 107  # GM Koto


def write_midi(path: Path, seq, dur_beats: float):
    from mido import Message, MetaMessage, MidiFile, MidiTrack, bpm2tempo

    mid = MidiFile(ticks_per_beat=480)
    tr = MidiTrack()
    mid.tracks.append(tr)
    tr.append(Message("program_change", program=PROGRAM, time=0))
    tr.append(MetaMessage("set_tempo", tempo=bpm2tempo(TEMPO), time=0))
    events = []
    for i, lvl in enumerate(seq):
        on, off = i * 480, i * 480 + int(round(dur_beats * 480))
        events.append((on, 1, "note_on", NOTE_PITCHES[lvl]))
        events.append((off, 0, "note_off", NOTE_PITCHES[lvl]))
    events.sort(key=lambda e: (e[0], e[1]))
    prev = 0
    for tick, _, kind, note in events:
        tr.append(Message(kind, note=note, velocity=100 if kind == "note_on" else 64, time=tick - prev))
        prev = tick
    mid.save(str(path))


def read_wav(p: Path):
    with wave.open(str(p)) as w:
        return w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64)


def write_wav(p: Path, sr: int, a: np.ndarray):
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.clip(a, -32768, 32767).astype(np.int16).tobytes())


def f0_autocorr(x: np.ndarray, sr: int) -> float:
    """Autocorrelation pitch estimate; plucked tones have 2nd/3rd partials above the fundamental."""
    x = x - x.mean()
    ac = np.correlate(x, x, "full")[len(x) - 1:]
    ac = ac / ac[0]
    lo, hi = int(sr / 700), int(sr / 140)
    seg = ac[lo:hi]
    thr = 0.85 * seg.max()
    k = lo + int(np.argmax(seg))
    for i in range(1, len(seg) - 1):
        if seg[i] > thr and seg[i] >= seg[i - 1] and seg[i] >= seg[i + 1]:
            k = lo + i
            break
    if 0 < k < len(ac) - 1:
        k = k + 0.5 * (ac[k - 1] - ac[k + 1]) / (ac[k - 1] - 2 * ac[k] + ac[k + 1])
    return sr / k


def main():
    if not TOOL.exists():
        raise SystemExit("build the renderer first: swiftc -O tools/midi2wav.swift -o tools/midi2wav")
    man = json.loads((MEL / "manifest.json").read_text(encoding="utf-8"))
    rows = []
    with tempfile.TemporaryDirectory() as td:
        for _, info in man["conditions"].items():
            for ex in info["examples"]:
                tmp_mid = Path(td) / (ex["file_stem"] + ".mid")
                write_midi(tmp_mid, ex["sequence"], AUDIO_NOTE_BEATS)
                wav = MEL / ex["wav"]
                r = subprocess.run([str(TOOL), str(tmp_mid), str(wav), str(PROGRAM), str(TEMPO), "2"],
                                   capture_output=True, text=True)
                if r.returncode != 0:
                    raise SystemExit(f"render failed for {ex['file_stem']}: {r.stderr}")

                sr, a = read_wav(wav)
                a = a / float(np.abs(a).max()) * (0.89 * 32767)
                n_fade = int(0.03 * sr)
                a[-n_fade:] *= np.linspace(1, 0, n_fade)
                write_wav(wav, sr, a)

                hits = 0
                for i, lvl in enumerate(ex["sequence"]):
                    s = int((i * NOTE_PERIOD + 0.10) * sr)
                    e = int((i * NOTE_PERIOD + 0.42) * sr)
                    midi = int(round(69 + 12 * np.log2(f0_autocorr(a[s:e], sr) / 440.0)))
                    hits += int(midi == NOTE_PITCHES[lvl])
                rows.append((ex["file_stem"], len(a) / sr, hits / len(ex["sequence"])))

    for stem, dur, ratio in rows:
        print(f"{stem:<12}{dur:>6.2f} s  pitch match {ratio*100:>3.0f}%")
    bad = [r[0] for r in rows if r[2] < 1.0]
    if bad:
        raise SystemExit(f"pitch mismatch: {bad}")
    print("all 12 files rendered, all notes verified")


if __name__ == "__main__":
    main()

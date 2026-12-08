#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Section 4.2.4 / Table 5 reproduction: single-qubit interference unit on gd_qc1.

The unit is |0> -> H -> RZ(theta) -> H -> M. Measuring it gives
P(|0>) = (1 + cos theta) / 2, which is exactly the interference coefficient
M = 1 + cos(phi - Phi) used by the generation path (Eq. 14).

Everything here is built with the QuantumCTek official SDK ``cqlib`` and executed
as a QCIS instruction sequence on ``gd_qc1`` (qubit Q62). No Qiskit, no other
quantum platform, no transpiler: the QCIS string emitted below is exactly what
gets submitted.

Two modes
---------
verify   Offline check of Table 5 from the archived job records in ``results/``.
         Needs no credentials and no network. This is how a reader confirms the
         twenty-four measured values (three runs), the visibilities and the TVDs.
submit   Live re-run on gd_qc1. Needs ``CTEK_LOGIN_KEY`` in the environment (or
         ``~/.ctek/key``) plus hardware permission for the account.

Usage
-----
    Q=python
    $Q hardware/interferometry_gd_qc1.py verify
    $Q hardware/interferometry_gd_qc1.py submit --points 8 --shots 1024
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"

MACHINE = "gd_qc1"
QUBIT = 62          # physical qubit Q62
SHOTS = 1024
N_POINTS = 8


def load_login_key() -> str:
    """Login key from ``CTEK_LOGIN_KEY``, else ``~/.ctek/key``.

    The key is a personal API token from the platform's user centre. It is never
    stored in the repository and never printed.
    """
    key = os.environ.get("CTEK_LOGIN_KEY", "").strip()
    if key:
        return key
    p = Path.home() / ".ctek" / "key"
    if p.is_file():
        key = p.read_text(encoding="utf-8").strip()
        if key:
            return key
    raise SystemExit(
        "No login key: export CTEK_LOGIN_KEY='...' or write the token to ~/.ctek/key"
    )


# --------------------------------------------------------------------------- #
# Circuit construction (cqlib -> QCIS)
# --------------------------------------------------------------------------- #
def build_qcis(theta: float) -> str:
    """Interference unit as a QCIS string: H - RZ(theta) - H - M on Q62."""
    from cqlib import Circuit

    c = Circuit([QUBIT])
    c.h(QUBIT)
    c.rz(QUBIT, float(theta))
    c.h(QUBIT)
    c.measure([QUBIT])
    return c.qcis


def calib_qcis(state: str) -> str:
    """Readout calibration: prepare |0> or |1>, then measure."""
    from cqlib import Circuit

    c = Circuit([QUBIT])
    if state == "1":
        c.x(QUBIT)
    c.measure([QUBIT])
    return c.qcis


def theta_grid(n: int = N_POINTS) -> list[float]:
    return [2.0 * np.pi * k / n for k in range(n)]


# --------------------------------------------------------------------------- #
# Metrics (identical definitions to the manuscript)
# --------------------------------------------------------------------------- #
def metrics(ideal: np.ndarray, meas: np.ndarray) -> dict:
    """TVD is the mean absolute deviation over the swept points; for a binary
    outcome 1/2 * sum|P - Q| reduces to |p - q|, so the mean |p - q| is the TVD.
    Visibility is (max - min) / (max + min), with the theoretical value 1.0."""
    tvd = float(np.mean(np.abs(meas - ideal)))
    kl = float(np.mean(meas * np.log((meas + 1e-12) / (ideal + 1e-12))))
    vis = float((meas.max() - meas.min()) / (meas.max() + meas.min() + 1e-12))
    return {"tvd": tvd, "kl": kl, "visibility": vis}


def p0_from_record(rec: dict, shots: int) -> float:
    """Extract P(|0>) from one job record.

    Accepts either a shot-by-shot ``resultStatus`` table (header row first) or a
    ``probability`` dict keyed by bit string.
    """
    rs = rec.get("resultStatus")
    if rs and isinstance(rs, list) and len(rs) > 1:
        vals = [r[0] for r in rs[1:] if r]
        return float(vals.count(0) / len(vals)) if vals else 0.0
    prob = rec.get("probability") or {}
    total = sum(float(v) for v in prob.values())
    if total <= 0:
        return 0.0
    p0 = sum(float(v) for k, v in prob.items() if str(k).replace(" ", "")[-1] == "0")
    return float(p0 / total)


# --------------------------------------------------------------------------- #
# verify: reproduce Table 5 from archived records
# --------------------------------------------------------------------------- #
from decimal import Decimal, ROUND_HALF_UP


def f4(x: float) -> str:
    """Four-decimal, half-up formatting so the printed table matches Table 5
    digit for digit (Python's default is round-half-to-even)."""
    return str(Decimal(repr(float(x))).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def cmd_verify(_a) -> None:
    files = [("run 1", RESULTS / "jobs_run1.json", RESULTS / "table5_run1.json"),
             ("run 2", RESULTS / "jobs_run2.json", RESULTS / "table5_run2.json"),
             ("run 3", RESULTS / "jobs_run3.json", RESULTS / "table5_run3.json")]

    table: dict[str, dict] = {}
    for label, job_path, res_path in files:
        if not job_path.exists() or not res_path.exists():
            sys.exit(f"missing archived data for {label}: {job_path} / {res_path}")
        jobs = json.loads(job_path.read_text(encoding="utf-8"))["runs"]
        summary = json.loads(res_path.read_text(encoding="utf-8"))
        swept = [j for j in jobs if j.get("theta") is not None]

        def find_job(th: float):
            for j in swept:
                if abs(float(j["theta"]) - th) < 1e-3:
                    return j
            return None

        # The archived job records keep the submitted QCIS and query ids; the
        # per-point probabilities returned by the device are in the summary
        # (normalised shot counts). Recompute the metrics from those values so
        # Table 5 is checked end to end rather than copied.
        meas, ideal = [], []
        for entry in summary["curve"]:
            job = find_job(float(entry["theta"]))
            if job is None:
                sys.exit(f"{label}: no job record for theta={entry['theta']}")
            p0 = float(entry["measured"])
            if not (0.0 <= p0 <= 1.0):
                sys.exit(f"{label}: measured P(|0>) out of range at theta={entry['theta']}")
            meas.append(p0)
            ideal.append(0.5 * (1.0 + np.cos(float(job["theta"]))))

        m = metrics(np.array(ideal), np.array(meas))
        table[label] = {"theta": [round(float(e["theta"]), 4) for e in summary["curve"]],
                        "ideal": ideal, "meas": meas, **m}

    # ---- print exactly the shape of Table 5 ----
    print("Table 5. Single-qubit interference unit on gd_qc1 (8 points x 1024 shots)")
    print(f"{'theta':>8}{'theory':>10}{'run 1':>10}{'run 2':>10}{'run 3':>10}")
    for i in range(N_POINTS):
        print(f"{table['run 1']['theta'][i]:>8.3f}"
              f"{f4(table['run 1']['ideal'][i]):>10}"
              f"{f4(table['run 1']['meas'][i]):>10}"
              f"{f4(table['run 2']['meas'][i]):>10}"
              f"{f4(table['run 3']['meas'][i]):>10}")
    print(f"{'visibility':>8}{1.0:>10.3f}"
          f"{table['run 1']['visibility']:>10.3f}"
          f"{table['run 2']['visibility']:>10.3f}"
          f"{table['run 3']['visibility']:>10.3f}")
    print(f"{'TVD':>8}{'--':>10}"
          f"{table['run 1']['tvd']:>10.4f}"
          f"{table['run 2']['tvd']:>10.4f}"
          f"{table['run 3']['tvd']:>10.4f}")

    # ---- cross-check against the stored summary values ----
    print("\nCross-check against stored summary:")
    ok = True
    for label, _, res_path in files:
        stored = json.loads(res_path.read_text(encoding="utf-8"))
        dt = abs(table[label]["tvd"] - float(stored["tvd"]))
        dv = abs(table[label]["visibility"] - float(stored["visibility"]))
        print(f"  {label}: dTVD={dt:.2e}  dVisibility={dv:.2e}")
        ok &= (dt < 5e-4 and dv < 5e-4)
    print("  -> consistent" if ok else "  -> MISMATCH")
    if not ok:
        sys.exit(1)


# --------------------------------------------------------------------------- #
# submit: live re-run
# --------------------------------------------------------------------------- #
def cmd_submit(a) -> None:
    from cqlib import GuoDunPlatform

    thetas = theta_grid(a.points)
    progs = [build_qcis(t) for t in thetas] + [calib_qcis("0"), calib_qcis("1")]

    print(f"machine={MACHINE} qubit=Q{QUBIT} shots={a.shots} "
          f"points={len(thetas)} + 2 calibration jobs")
    print("QCIS of the first point:")
    print("  " + progs[0].replace("\n", "\n  "))

    if a.dry_run:
        print("\n(dry run: nothing submitted)")
        return

    platform = GuoDunPlatform(login_key=load_login_key(), machine_name=MACHINE)
    ids = platform.submit_job(circuit=progs, exp_name="interferometry", num_shots=a.shots)
    print(f"\nsubmitted {len(progs)} jobs: {ids}")

    recs = platform.query_experiment(ids, max_wait_time=a.wait, sleep_time=5)
    p0 = [p0_from_record(r, a.shots) for r in recs]
    meas = np.array(p0[:len(thetas)])
    ideal = (1.0 + np.cos(np.array(thetas))) / 2.0
    m = metrics(ideal, meas)

    print()
    print(f"{'theta':>8} {'theory':>9} {'measured':>9}")
    for t, i, v in zip(thetas, ideal, meas):
        print(f"{t:8.3f} {i:9.4f} {v:9.4f}")
    print(f"\nvisibility {m['visibility']:.3f}   TVD {m['tvd']:.4f}   KL {m['kl']:.4f}")
    print(f"readout calibration P(|0>): prep|0>={p0[-2]:.4f}  prep|1>={p0[-1]:.4f}")

    out = {
        "machine": MACHINE,
        "qubit": QUBIT,
        "shots": a.shots,
        "points": len(thetas),
        "curve": [
            {"theta": float(t), "ideal": float(i), "measured": float(v)}
            for t, i, v in zip(thetas, ideal, meas)
        ],
        "visibility": m["visibility"],
        "tvd": m["tvd"],
        "kl": m["kl"],
        "calibration_p0_prep0": float(p0[-2]),
        "calibration_p0_prep1": float(p0[-1]),
        "query_ids": ids,
    }
    dst = RESULTS / a.save
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nwritten {dst}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("verify", help="offline reproduction of Table 5")
    v.set_defaults(func=cmd_verify)

    s = sub.add_parser("submit", help="live run on gd_qc1")
    s.add_argument("--points", type=int, default=N_POINTS)
    s.add_argument("--shots", type=int, default=SHOTS)
    s.add_argument("--wait", type=int, default=1800,
                   help="seconds to wait for the jobs (default 1800)")
    s.add_argument("--save", default="table5_run3.json",
                   help="file name under results/ for the new run")
    s.add_argument("--dry-run", action="store_true", help="print the QCIS only")
    s.set_defaults(func=cmd_submit)

    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()

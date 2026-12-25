#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Test the simulator on a transistor that was really made: Berkeley's 0.35 um baseline, run 161.

    python3 -m physics.berkeley

Uses their published recipe (berkeley.json) and changes nothing to fit. Currents are per um of gate width.
"""

from __future__ import annotations

import contextlib
import json
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from physics.doping import DEPTH_NM, HERE, SIGN, body, element, implanted, listed
from physics.transistor import Transistor, threshold

RECIPE = json.loads((HERE / "berkeley.json").read_text(encoding="utf-8"))


def junction_um(kind: str, recipe: dict = RECIPE) -> float:
    """Depth where the source and drain doping falls to the well's."""
    steps = listed(recipe["transistors"][kind]["source_drain"])
    net = body(kind, recipe) * SIGN[element(recipe["implants"][steps[0]])] + sum(implanted(s, kind, recipe)[0] for s in steps)
    return float(DEPTH_NM[np.argmax(net < 0)]) / 1000


def measure(kind: str, gate_um: float, recipe: dict = RECIPE) -> dict:
    with open(os.devnull, "w") as quiet, contextlib.redirect_stdout(quiet):
        saved = os.dup(1)
        os.dup2(quiet.fileno(), 1)
        try:
            t = Transistor(kind, gate_um, recipe)
            t.move("drain", 0.05)
            sweep, low = [round(0.1 * k, 2) for k in range(21)], []
            for v in sweep:
                t.move("gate", v)
                low.append(t.current())
            out = {"threshold_v": threshold(sweep, low, 0.05), "linear_2v": low[-1]}
            t.threshold = out["threshold_v"]
            t.move("drain", 3.3)
            for v in (2, 3, 4):
                t.move("gate", float(v))
                out[f"drive_{v}v"] = t.current()
        except Exception as e:  # DEVSIM's own error type cannot be passed between processes
            raise RuntimeError(f"{kind} {gate_um} um: {type(e).__name__}: {e}") from None
        finally:
            os.dup2(saved, 1)
    return out


def main() -> int:
    kinds = ("NMOS", "PMOS")
    with ProcessPoolExecutor(6, max_tasks_per_child=1) as pool:
        jobs = {(k, g): pool.submit(measure, k, g) for k in kinds for g in (0.4, 1.0, 2.0)}
        got = {name: j.result() for name, j in jobs.items()}
    for k in kinds:
        real = RECIPE["measured"][k]
        ours = {**got[k, 0.4], "long_drive_3v": got[k, 1.0]["drive_3v"], "threshold_2um_v": got[k, 2.0]["threshold_v"], "junction_um": junction_um(k)}
        print(f"\n{k:<18}{'Measured':>10}{'Simulated':>11}{'Ratio':>7}")
        for name, value in real.items():
            print(f"{name:<18}{value:>10.4g}{ours[name]:>11.3g}{ours[name] / value:>7.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

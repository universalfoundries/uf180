#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Test the simulator on a real 0.18 um process with 1.8 V and 3.3 V transistors, from a published thesis.

    python3 -m physics.rit

rit.json holds the recipe and says which parts are our guesses. Measured values are averages of about 1,400 tests.
Nothing is tuned to fit. So far the simulator fails this test: see README.md.
"""

from __future__ import annotations

import copy
import json
from concurrent.futures import ProcessPoolExecutor

from physics.doping import HERE
from physics.transistor import summary

RECIPE = json.loads((HERE / "rit.json").read_text(encoding="utf-8"))
KINDS = ("NMOS", "PMOS")


def varied(tilt: int | None = 30, celsius: float = 700, seconds: float = 3600, ramp: float = 0.1, damage: float = 0.25) -> dict:
    out = copy.deepcopy(RECIPE)
    out["damage_strength"] = damage
    if tilt:
        for pocket in ("HNHALO", "NHALO", "PHALO"):
            out["implants"][pocket]["tilt_deg"] = tilt
    for a in out["anneals"]:
        if "nitride" in a["name"]:
            a.update(celsius=celsius, seconds=seconds, ramp_c_per_s=ramp)
    return out


def cases() -> dict[str, dict]:
    """The thesis gives neither the angle of the pocket implants nor the heat of the spacer step, so we try several."""
    return {
        "Pockets not angled": varied(tilt=None),
        "Pockets at 30 degrees": varied(),
        "and spacer at 780 C": varied(celsius=780, seconds=1800, ramp=0.2),
        "and a fast 1000 C anneal first": varied(celsius=1000, seconds=5, ramp=50),
        "and no damage effect": varied(damage=0.0),
    }


def main() -> int:
    with ProcessPoolExecutor(10, max_tasks_per_child=1) as pool:
        jobs = {(volts, kind, name): pool.submit(summary, kind, d["gate_um"], {**recipe, **d})
                for volts, d in RECIPE["devices"].items() for kind in KINDS for name, recipe in cases().items()}
        for volts, d in RECIPE["devices"].items():
            for kind in KINDS:
                real = d["measured"][kind]
                print(f"\n{volts} {kind}, {d['gate_um']} um gate{'':<8}{'Turns on, V':>12}{'uA/um':>8}{'pA/um off':>12}{'Breaks down, V':>16}")
                print(f"{'Measured':<32}{real['threshold_v']:>12.2f}{real['drive_ua_per_um']:>8}")
                for name in cases():
                    try:
                        x = jobs[volts, kind, name].result()
                        print(f"{name:<32}{x['threshold_v']:>12.2f}{x['drive_ua_per_um']:>8.0f}{x['leak_pa_per_um']:>12.3g}{x['breakdown_v']:>16}", flush=True)
                    except RuntimeError as e:
                        print(f"{name:<32}{e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

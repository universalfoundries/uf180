#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run every implant in recipe.json, berkeley.json and rit.json through lindhard, an open ion-implant simulator, and save where the ions stop.

    python3 -m physics.implant /path/to/lindhard

lindhard (MIT): https://github.com/2AMLogic/lindhard. We used commit 31c4eba. The saved profiles are in
physics/profiles.json, so you only need this after changing an ion, an energy or a screen oxide.

Boron uses the Kr-C potential, the Lindhard screening length and 1.46 times Lindhard-Scharff stopping,
which lindhard's validation page finds within 3% of six measured ranges (1 to 20 keV, in amorphous silicon).
Its defaults put boron 24 to 36% too deep. We have no such check for phosphorus, arsenic or higher energies.

Doses of 1e14 per cm2 and up wreck the crystal as they go in, which stops ions running down its channels.
lindhard does not follow that damage here, so we treat silicon as already disordered for those implants.
"""

from __future__ import annotations

import csv
import json
import math
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROFILES = HERE / "profiles.json"
CRYSTAL = """[[crystal]]
layers = [1]
preset = "Si"
normal = [0, 0, 1]
reference = [0, 1, 0]"""
BORON_IN_BF2 = 11.009 / 49.006
IONS = 20000
BIN_NM = 4.0
BINS = 500


INPUT = """[beam]
ion = "{ion}"
energy_ev = {ev}
tilt_deg = {tilt}
azimuth_deg = 22.0
{mass}
[materials.SiO2]
density_g_cm3 = 2.2
elements = [ {{ symbol = "Si", atom_fraction = 1.0 }}, {{ symbol = "O", atom_fraction = 2.0, e_d_ev = 20.0, e_s_ev = 2.0 }} ]
[target]
substrate = "Si"
[[target.layers]]
material = "SiO2"
thickness_nm = {screen}
{crystal}
[physics]
stopping = "lindhard-scharff"
free_path = "constant"
primary_cutoff_ev = 5.0
recoil_cutoff_ev = 2.0
follow_recoils = false
{physics}
[physics.energies.Si]
e_d_ev = 15.0
{tables}
[run]
ions = {ions}
seed = 1
[tally]
depth_bin_nm = {bin}
depth_bins = {bins}
"""


def boron_table() -> str:
    """1.46 times the Lindhard-Scharff electronic stopping of boron in silicon."""
    z1, z2, mass = 5, 14, 11.009
    base = 19.15 * z1 ** (1 / 6) * z1 * z2 / (z1 ** (2 / 3) + z2 ** (2 / 3)) ** 1.5
    energies = [4e5 ** (i / 80) for i in range(81)]
    values = [1.46 * base * math.sqrt(e / 1000 / mass / 24.98) for e in energies]  # velocity in Bohr velocities
    return "\n".join([
        'provenance = "1.46 times Lindhard-Scharff (Phys. Rev. 124, 128 (1961)); factor from Wittmaack and Mutzke (2017)"',
        f"ion_z = {z1}", f"ion_mass_amu = {mass}", f"target_z = {z2}", f"energy_ev = {energies}", f"stopping_ev_1e15_cm2 = {values}", ""])


def simulate(lindhard: str, implant: dict) -> dict:
    """Where the ions stop below the silicon surface: per cm of depth, for one ion per cm2."""
    boron = implant["ion"] in ("B", "BF2")
    ev = implant["kev"] * 1000 * (BORON_IN_BF2 if implant["ion"] == "BF2" else 1)
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        (work / "boron.toml").write_text(boron_table())
        (work / "in.toml").write_text(INPUT.format(
            ion="B" if boron else implant["ion"], ev=float(ev), mass="mass_amu = 11.009" if boron else "", screen=float(implant["screen_nm"]), tilt=float(implant.get("tilt_deg", 7)),
            crystal=CRYSTAL if implant["crystal"] else "",
            physics='potential = "kr-c"\nscreening_length = "lindhard"' if boron else 'potential = "zbl"',
            tables='[stopping]\ntables = ["boron.toml"]' if boron else "", ions=IONS, bin=BIN_NM, bins=BINS))
        subprocess.run([lindhard, "run", "in.toml", "--out", "out", "--threads", "2"], cwd=work, check=True, capture_output=True, text=True)
        rows = list(csv.DictReader((work / "out/depth_profile.csv").open()))
        ranges = json.loads((work / "out/summary.json").read_text())["results"]["range"]
    skip = round(implant["screen_nm"] / BIN_NM)
    per_cm = [int(r["stopped_primaries"]) / IONS / (BIN_NM * 1e-7) for r in rows][skip:]
    while per_cm and per_cm[-1] == 0:
        per_cm.pop()
    return {"bin_nm": BIN_NM, "sideways_nm": round(ranges["lateral_z"]["std_dev_nm"], 1), "per_cm": [float(f"{v:.4g}") for v in per_cm]}


def key(implant: dict) -> str:
    """Dose is not part of it: profiles are for one ion per cm2."""
    tilt = f", tilted {implant['tilt_deg']} degrees" if "tilt_deg" in implant else ""
    return f"{implant['ion']} {implant['kev']} keV through {implant['screen_nm']} nm{tilt}"


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    from physics.rit import cases  # not at the top, because it needs the profiles
    implants = {key(i): i for i in [*json.loads((HERE / "berkeley.json").read_text())["implants"].values(),
                                 *(i for case in cases().values() for i in case["implants"].values()),
                                 *json.loads((HERE / "recipe.json").read_text())["implants"].values()]}
    with ThreadPoolExecutor(8) as pool:
        profiles = dict(zip(implants, pool.map(lambda i: simulate(sys.argv[1], i), implants.values())))
    PROFILES.write_text(json.dumps(profiles, indent=1) + "\n")
    for name, p in profiles.items():
        depth = [(i + 0.5) * p["bin_nm"] for i in range(len(p["per_cm"]))]
        total = sum(p["per_cm"])
        print(f"{name:<32} average depth {sum(x * c for x, c in zip(depth, p['per_cm'])) / total:5.0f} nm, {total * p['bin_nm'] * 1e-7:4.0%} of ions reach the silicon")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

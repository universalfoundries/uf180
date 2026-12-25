# SPDX-License-Identifier: Apache-2.0
"""Turn implants and anneals into doping. Dopants spread with textbook constant diffusivities.

Left out: the extra spreading that implant damage and high doping cause, and dopant lost into the oxide.
Damage makes boron in particular spread further than this, so expect real junctions to be deeper.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
RECIPE = json.loads((HERE / "recipe.json").read_text(encoding="utf-8"))
STAGES = ["threshold", "extension", "source_drain"]
# Intrinsic diffusivity: prefactor in cm2/s, activation energy in eV (standard textbook values)
DIFFUSIVITY = {"B": (0.76, 3.46), "P": (3.85, 3.66), "As": (22.9, 4.1)}
SIGN = {"B": -1, "P": 1, "As": 1}
STEP_NM = 2.0
DEPTH_NM = np.arange(0.5, 1000) * STEP_NM


def element(implant: dict) -> str:
    return "B" if implant["ion"] == "BF2" else implant["ion"]


def spread_cm2(ion: str, stage: str, recipe: dict = RECIPE) -> float:
    """Diffusivity times time, added over every anneal at or after this stage."""
    d0, ea = DIFFUSIVITY[ion]
    return sum(d0 * math.exp(-ea / (8.617e-5 * (a["celsius"] + 273.15))) * a["seconds"]
               for a in recipe["anneals"] if STAGES.index(a["after"]) >= STAGES.index(stage))


def diffuse(profile: np.ndarray, dt_cm2: float) -> np.ndarray:
    """Spread a depth profile. Nothing crosses the surface."""
    if dt_cm2 <= 0:
        return profile
    sigma = math.sqrt(2 * dt_cm2) * 1e7
    mirrored = np.concatenate([profile[::-1], profile])
    reach = int(5 * sigma / STEP_NM) + 1
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) * STEP_NM / sigma) ** 2)
    return np.convolve(mirrored, kernel / kernel.sum(), mode="same")[len(profile):]


def implanted(step: str, recipe: dict = RECIPE) -> tuple[np.ndarray, float]:
    """Dopant per cm3 against depth after all anneals, and its sideways spread in nm."""
    profiles = json.loads((HERE / "profiles.json").read_text(encoding="utf-8"))
    i = recipe["implants"][step]
    p = profiles[f"{i['ion']} {i['kev']} keV through {i['screen_nm']} nm"]
    depth = (np.arange(len(p["per_cm"])) + 0.5) * p["bin_nm"]
    dt = spread_cm2(element(i), i["stage"], recipe)
    out = diffuse(i["dose"] * np.interp(DEPTH_NM, depth, p["per_cm"], right=0.0), dt)
    return out, math.hypot(p["sideways_nm"], math.sqrt(2 * dt) * 1e7)


def body(kind: str, recipe: dict = RECIPE) -> np.ndarray:
    """Net doping under the gate: positive for n-type, negative for p-type."""
    net = np.full(len(DEPTH_NM), -recipe["starting_boron_per_cm3"])
    for step in recipe["transistors"][kind]["well"]:
        net = net + SIGN[element(recipe["implants"][step])] * implanted(step, recipe)[0]
    return net


def cross_section(kind: str, gate_um: float, recipe: dict = RECIPE):
    """Net doping as a function of position. x is 0 in the middle of the gate; y is depth. Both in cm."""
    t = recipe["transistors"][kind]
    base = body(kind, recipe)
    regions = []
    for step, edge in ((t["extension"], gate_um / 2), (t["source_drain"], gate_um / 2 + recipe["spacer_nm"] / 1000)):
        profile, sideways = implanted(step, recipe)
        regions.append((SIGN[element(recipe["implants"][step])] * profile, edge * 1e-4, sideways * 1e-7))

    def net(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        out = np.interp(y * 1e7, DEPTH_NM, base)
        for profile, edge, sideways in regions:
            inside = np.array([0.5 * (1 + math.erf(v)) for v in (np.abs(x) - edge) / (math.sqrt(2) * sideways)])
            out = out + np.interp(y * 1e7, DEPTH_NM, profile) * inside
        return out

    return net

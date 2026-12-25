# SPDX-License-Identifier: Apache-2.0
"""Turn implants and anneals into doping.

Dopants spread with textbook constant diffusivities, plus the extra caused by implant damage (see damage.py).
We assume the damage acts equally everywhere in the transistor, including under the gate.
Dopants also spread faster where there are many of them, as charged defects become common and the dopants' own
electric field pushes them apart. Each implant is treated alone, so one does not speed up another.
Left out: dopant lost into the oxide.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from physics.damage import extra_spread_cm2, load

HERE = Path(__file__).resolve().parent
RECIPE = json.loads((HERE / "recipe.json").read_text(encoding="utf-8"))
PROFILES = json.loads((HERE / "profiles.json").read_text(encoding="utf-8"))
STAGES = ["well", "threshold", "extension", "source_drain"]
# Intrinsic diffusivity: prefactor in cm2/s, activation energy in eV (standard textbook values)
DIFFUSIVITY = {"B": (0.76, 3.46), "P": (3.85, 3.66), "As": (22.9, 4.1)}
# The same diffusivity split by the charge of the defects that help: neutral, one, two (R. B. Fair's values, as in textbooks)
CHARGED = {"B": ((0.037, 3.46), (0.76, 3.46)), "P": ((3.85, 3.66), (4.44, 4.0), (44.2, 4.37)), "As": ((0.066, 3.44), (12.0, 4.05))}
MOST_ACTIVE = {"B": 2e20, "P": 4e20, "As": 3e20}  # per cm3 near 1050 C, rounded. Dopant above this sits still in clusters
SIGN = {"B": -1, "P": 1, "As": 1}
STEP_NM = 2.0
DEPTH_NM = np.arange(0.5, 1000) * STEP_NM


def element(implant: dict) -> str:
    return "B" if implant["ion"] == "BF2" else implant["ion"]


def diffusivity(ion: str, kelvin: float) -> float:
    d0, ea = DIFFUSIVITY[ion]
    return d0 * math.exp(-ea / (8.617e-5 * kelvin))


def profile(step: str, recipe: dict) -> dict:
    i = recipe["implants"][step]
    return PROFILES[f"{i['ion']} {i['kev']} keV through {i['screen_nm']} nm"]


def listed(steps: str | list[str]) -> list[str]:
    """An extension or source and drain can take one implant or several."""
    return [steps] if isinstance(steps, str) else steps


def damage(kind: str, stage: str, recipe: dict) -> float:
    """Implant damage waiting for the first anneal after this stage, as dose times depth."""
    t = recipe["transistors"][kind]
    out = []
    for step in (x for x in [*t["well"], *listed(t["extension"]), *listed(t["source_drain"])] if recipe["implants"][x]["stage"] == stage):
        per_cm = np.array(profile(step, recipe)["per_cm"])
        depth = (np.arange(len(per_cm)) + 0.5) * profile(step, recipe)["bin_nm"]
        out.append((recipe["implants"][step]["dose"], float((depth * per_cm).sum() / per_cm.sum())))
    return load(out)


def spreads(ion: str, stage: str, kind: str, recipe: dict = RECIPE) -> list[tuple[float, float]]:
    """(temperature in kelvin, diffusivity times time) for every anneal at or after this stage, at low doping."""
    out, healed = [], set()
    for a in recipe["anneals"]:
        if STAGES.index(a["after"]) >= STAGES.index(stage):
            total = diffusivity(ion, a["celsius"] + 273.15) * a["seconds"]
            if a["after"] not in healed:
                total += extra_spread_cm2(ion, diffusivity, damage(kind, a["after"], recipe), a["celsius"], a["seconds"],
                                          a["ramp_c_per_s"], recipe["damage_strength"])
            healed.add(a["after"])
            out.append((a["celsius"] + 273.15, total))
    return out


def spread_cm2(ion: str, stage: str, kind: str, recipe: dict = RECIPE) -> float:
    return sum(dt for _, dt in spreads(ion, stage, kind, recipe))


def speed_up(ion: str, conc: np.ndarray, kelvin: float) -> np.ndarray:
    """How many times faster dopant spreads at this concentration than at low doping."""
    ni = 3.87e16 * kelvin ** 1.5 * math.exp(-0.605 / (8.617e-5 * kelvin))
    active = np.minimum(conc, MOST_ACTIVE[ion])
    root = np.sqrt(active ** 2 + 4 * ni ** 2)
    ratio = (active + root) / 2 / ni  # carriers against the normal number at this temperature
    parts = [d0 * math.exp(-ea / (8.617e-5 * kelvin)) for d0, ea in CHARGED[ion]]
    rate = sum(d * ratio ** k for k, d in enumerate(parts)) / sum(parts)
    return np.where(conc > MOST_ACTIVE[ion], 0.0, rate * (1 + active / root))


def diffuse_fast(start: np.ndarray, ion: str, steps: list[tuple[float, float]], pieces: int = 40) -> np.ndarray:
    """Spread a depth profile, faster where it is dense. Implicit steps, and nothing crosses the surface."""
    c, h2 = start.copy(), (STEP_NM * 1e-7) ** 2
    for kelvin, dt in steps:
        for _ in range(pieces):
            d = speed_up(ion, c, kelvin)
            between = (d[1:] + d[:-1]) / 2 * dt / pieces / h2
            left, right = np.concatenate([[0], between]), np.concatenate([between, [0]])
            c = tridiagonal(-left, 1 + left + right, -right, c)
    return c


def tridiagonal(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> np.ndarray:
    a, b, c, d = a.tolist(), b.tolist(), c.tolist(), d.tolist()
    for i in range(1, len(d)):
        w = a[i] / b[i - 1]
        b[i] -= w * c[i - 1]
        d[i] -= w * d[i - 1]
    d[-1] /= b[-1]
    for i in range(len(d) - 2, -1, -1):
        d[i] = (d[i] - c[i] * d[i + 1]) / b[i]
    return np.array(d)


def diffuse(start: np.ndarray, dt_cm2: float) -> np.ndarray:
    """Spread a depth profile. Nothing crosses the surface."""
    if dt_cm2 <= 0:
        return start
    sigma = math.sqrt(2 * dt_cm2) * 1e7
    mirrored = np.concatenate([start[::-1], start])
    reach = min(int(5 * sigma / STEP_NM) + 1, len(start) - 1)
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) * STEP_NM / sigma) ** 2)
    return np.convolve(mirrored, kernel / kernel.sum(), mode="same")[len(start):]


def implanted(step: str, kind: str, recipe: dict = RECIPE) -> tuple[np.ndarray, float]:
    """Dopant per cm3 against depth after all anneals, and its sideways spread in nm."""
    i, p = recipe["implants"][step], profile(step, recipe)
    depth = (np.arange(len(p["per_cm"])) + 0.5) * p["bin_nm"]
    start, ion = i["dose"] * np.interp(DEPTH_NM, depth, p["per_cm"], right=0.0), element(i)
    dt = spread_cm2(ion, i["stage"], kind, recipe)
    out = diffuse(start, dt)
    if out.max() > 1e18:  # below this the speed-up is negligible
        slow, out = reach_nm(out), diffuse_fast(start, ion, spreads(ion, i["stage"], kind, recipe))
        dt *= max(1.0, (reach_nm(out) - reach_nm(start)) / max(slow - reach_nm(start), 1.0)) ** 2  # sideways, by the same factor
    return out, math.hypot(p["sideways_nm"], math.sqrt(2 * dt) * 1e7)


def reach_nm(conc: np.ndarray, level: float = 1e18) -> float:
    """Deepest point where a profile is above this concentration."""
    return float(DEPTH_NM[np.nonzero(conc > level)[0][-1]])


def body(kind: str, recipe: dict = RECIPE) -> np.ndarray:
    """Net doping under the gate: positive for n-type, negative for p-type."""
    net = np.full(len(DEPTH_NM), -recipe["starting_boron_per_cm3"])
    for step in recipe["transistors"][kind]["well"]:
        net = net + SIGN[element(recipe["implants"][step])] * implanted(step, kind, recipe)[0]
    return net


def cross_section(kind: str, gate_um: float, recipe: dict = RECIPE):
    """Net doping as a function of position. x is 0 in the middle of the gate; y is depth. Both in cm."""
    t = recipe["transistors"][kind]
    base = body(kind, recipe)
    regions = []
    edges = [(s, gate_um / 2) for s in listed(t["extension"])] + [(s, gate_um / 2 + recipe["spacer_nm"] / 1000) for s in listed(t["source_drain"])]
    for step, edge in edges:
        added, sideways = implanted(step, kind, recipe)
        regions.append((SIGN[element(recipe["implants"][step])] * added, edge * 1e-4, sideways * 1e-7))

    def net(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        out = np.interp(y * 1e7, DEPTH_NM, base)
        for added, edge, sideways in regions:
            inside = np.array([0.5 * (1 + math.erf(v)) for v in (np.abs(x) - edge) / (math.sqrt(2) * sideways)])
            out = out + np.interp(y * 1e7, DEPTH_NM, added) * inside
        return out

    return net

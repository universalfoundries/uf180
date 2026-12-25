#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Simulate a 3.3 V transistor's current in 2D with DEVSIM, an open device simulator.

    python3 -m physics.transistor            the 0.28 um transistors, about a minute
    python3 -m physics.transistor --check    the same, and fail if they differ from results.json
    python3 -m physics.transistor --save     every gate length, and update results.json

Needs numpy and devsim. The mobility is simple on purpose: a doping-dependent bulk value, capped by the
measured "universal" surface mobility for the gate's average field, and slowed at high field along the channel.
Not included: impact ionization while on, heating, quantum effects, poly depletion, or contact resistance.
The oxide thickness is the electrical one, which already covers part of the last two gate effects.
"""

from __future__ import annotations

import contextlib
import hashlib
import math
import os
import sys
import json
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # we run one process per transistor instead

import numpy as np

from physics.breakdown import Map
from physics.doping import HERE, RECIPE, cross_section

EPS0, EPS_SI, EPS_OX, Q, VT = 8.854e-14, 11.7, 3.9, 1.602e-19, 0.02585
POLY = 0.56  # n+ or p+ gate, in volts from mid-gap
SD_UM, DEEP_UM = 0.35, 1.6  # length of source and drain beyond the gate, and simulated depth
VDD = 3.3
FEWEST_CARRIERS = 1e10  # per cm3. Smaller densities are rounding noise next to 1e20; the drain current is checked separately
LENGTHS_UM = [0.22, 0.25, 0.28, 0.35, 0.5, 1.0, 10.0]
# Bulk mobility: lowest, highest, reference doping, power. Surface mobility: highest, reference field in MV/cm, power.
BULK = {"NMOS": (68.5, 1414.0, 9.2e16, 0.711), "PMOS": (44.9, 470.5, 2.23e17, 0.719)}
SURFACE = {"NMOS": (670.0, 0.67, 1.6), "PMOS": (160.0, 0.7, 1.0)}
# Saturation speed at the surface in cm/s, and sharpness. Speeds from Hu, Modern Semiconductor Devices, chapter 6
FASTEST = {"NMOS": (8e6, 2.0), "PMOS": (6e6, 1.0)}


class Transistor:
    def __init__(self, kind: str, gate_um: float, recipe: dict = RECIPE, coarse: float = 1.5) -> None:
        import devsim
        from devsim.python_packages import simple_physics as sp
        from devsim.python_packages.model_create import CreateSolution

        self.ds, self.sp, self.kind, self.sign = devsim, sp, kind, 1 if kind == "NMOS" else -1
        self.threshold = 0.7  # a first guess, for the surface mobility
        self.tox = recipe["gate_oxide_nm"] * 1e-7
        self.mesh(gate_um * 1e-4, coarse, recipe.get("source_um", SD_UM))
        ds, dev = devsim, "mos"
        x, y = (np.array(ds.get_node_model_values(device=dev, region="si", name=n)) for n in "xy")
        net = cross_section(kind, gate_um, recipe)(x, y)
        ds.node_solution(device=dev, region="si", name="NetDoping")
        ds.set_node_values(device=dev, region="si", name="NetDoping", values=net.tolist())
        sp.SetSiliconParameters(dev, "si", 300)
        ds.set_parameter(device=dev, region="si", name="Permittivity", value=EPS_SI * EPS0)
        sp.SetOxideParameters(dev, "ox", 300)
        for r in ("si", "ox"):
            CreateSolution(dev, r, "Potential")
        sp.CreateSiliconPotentialOnly(dev, "si")
        sp.CreateOxidePotentialOnly(dev, "ox")
        self.bias = {"source": 0.0, "drain": 0.0, "body": 0.0, "gate": 0.0}
        for c in ("source", "drain", "body"):
            ds.set_parameter(device=dev, name=sp.GetContactBiasName(c), value=0.0)
            sp.CreateSiliconPotentialOnlyContact(dev, "si", c)
        self.set("gate", 0.0)
        sp.CreateOxideContact(dev, "ox", "gate")
        sp.CreateSiliconOxideInterface(dev, "si_ox")
        ds.solve(type="dc", absolute_error=1.0, relative_error=1e-10, maximum_iterations=60)
        for name, start in (("Electrons", "IntrinsicElectrons"), ("Holes", "IntrinsicHoles")):
            CreateSolution(dev, "si", name)
            ds.set_node_values(device=dev, region="si", name=name, init_from=start)
        ds.edge_from_node_model(device=dev, region="si", node_model="NetDoping")
        ends = [np.abs(np.array(ds.get_edge_model_values(device=dev, region="si", name=f"NetDoping@n{k}"))) for k in (0, 1)]
        doping = np.sqrt(ends[0] * ends[1])
        self.bulk = {k: lo + (hi - lo) / (1 + (doping / ref) ** a) for k, (lo, hi, ref, a) in BULK.items()}
        self.unit_x = np.abs(np.array(ds.get_edge_model_values(device=dev, region="si", name="unitx")))
        for name, k in (("mu_e", "NMOS"), ("mu_h", "PMOS")):
            ds.edge_solution(device=dev, region="si", name=name)
            ds.set_edge_values(device=dev, region="si", name=name, values=self.bulk[k].tolist())
        sp.CreateSiliconDriftDiffusion(dev, "si", "mu_e", "mu_h")
        for c in ("source", "drain", "body"):
            sp.CreateSiliconDriftDiffusionAtContact(dev, "si", c)
        self.solve()
        self.net = net

    def mesh(self, gate: float, coarse: float, source_um: float) -> None:
        ds, half, um, nm = self.ds, gate / 2, 1e-4, 1e-7
        end = half + source_um * um
        ds.create_2d_mesh(mesh="m")

        def line(axis: str, pos: float, step: float) -> None:
            ds.add_2d_mesh_line(mesh="m", dir=axis, pos=pos, ps=step * coarse)

        middle = max(5 * nm, gate / 40)
        for side in (-1, 1):
            for pos, step in ((end + 0.01 * um, 10 * nm), (end, 20 * nm), (half + 0.12 * um, 10 * nm), (half, 3 * nm)):
                line("x", side * pos, step)
        line("x", 0.0, middle)
        for pos, step in ((-self.tox - 0.01 * um, 10 * nm), (-self.tox, self.tox / 4), (0.0, 0.3 * nm), (10 * nm, 1.5 * nm),
                          (100 * nm, 8 * nm), (400 * nm, 30 * nm), (DEEP_UM * um, 150 * nm), (DEEP_UM * um + 0.01 * um, 10 * nm)):
            line("y", pos, step)
        ds.add_2d_region(mesh="m", material="Air", region="air")
        ds.add_2d_region(mesh="m", material="Silicon", region="si", xl=-end, xh=end, yl=0.0, yh=DEEP_UM * um)
        ds.add_2d_region(mesh="m", material="Oxide", region="ox", xl=-half, xh=half, yl=-self.tox, yh=0.0)
        ds.add_2d_interface(mesh="m", name="si_ox", region0="si", region1="ox")
        near = 1e-10
        for name, region, xl, xh, y in (("gate", "ox", -half, half, -self.tox), ("source", "si", -end, -end + 0.15 * um, 0.0),
                                        ("drain", "si", end - 0.15 * um, end, 0.0), ("body", "si", -end, end, DEEP_UM * um)):
            ds.add_2d_contact(mesh="m", name=name, region=region, xl=xl, xh=xh, yl=y, yh=y, bloat=near, material="metal")
        ds.finalize_mesh(mesh="m")
        ds.create_device(mesh="m", device="mos")

    def set(self, contact: str, volts: float) -> None:
        """Voltages are given as for an NMOS; a PMOS gets them reversed."""
        self.bias[contact] = volts
        value = self.sign * (volts + (POLY if contact == "gate" else 0.0))
        self.ds.set_parameter(device="mos", name=self.sp.GetContactBiasName(contact), value=value)

    def values(self) -> dict:
        return {n: np.array(self.ds.get_node_model_values(device="mos", region="si", name=n)) for n in ("Potential", "Electrons", "Holes")}

    def solve(self) -> None:
        """Newton's method, one step at a time. DEVSIM's own test fails on rounding noise where there are almost no carriers."""
        start = now = self.values()
        oxide = self.ds.get_node_model_values(device="mos", region="ox", name="Potential")
        for _ in range(40):
            before = now
            try:
                self.ds.solve(type="dc", absolute_error=1e35, relative_error=1e35, maximum_iterations=1)
            except self.ds.error:
                break
            now = self.values()
            if not all(np.isfinite(v).all() for v in now.values()):
                break
            moved = np.max(np.abs(now["Potential"] - before["Potential"]))
            carriers = max(np.max(np.abs(now[c] - before[c]) / np.maximum(before[c], FEWEST_CARRIERS)) for c in ("Electrons", "Holes"))
            if moved < 1e-9 and carriers < 1e-4:
                return
        for name, values in start.items():
            self.ds.set_node_values(device="mos", region="si", name=name, values=values.tolist())
        self.ds.set_node_values(device="mos", region="ox", name="Potential", values=list(oxide))
        raise RuntimeError("no solution")

    def update_mobility(self) -> None:
        """Recompute mobility from the present fields, moving halfway each time so that it settles."""
        field = np.abs(np.array(self.ds.get_edge_model_values(device="mos", region="si", name="ElectricField"))) * self.unit_x
        across = max(self.bias["gate"] + self.threshold, 0.1) / (6 * self.tox) / 1e6  # MV/cm
        for name, k in (("mu_e", "NMOS"), ("mu_h", "PMOS")):
            top, ref, power = SURFACE[k]
            low = np.minimum(self.bulk[k], top / (1 + (across / ref) ** power))
            speed, sharp = FASTEST[k]
            new = low / (1 + (low * field / speed) ** sharp) ** (1 / sharp)
            old = np.array(self.ds.get_edge_model_values(device="mos", region="si", name=name))
            new = np.sqrt(new * old)
            self.ds.set_edge_values(device="mos", region="si", name=name, values=new.tolist())

    def move(self, contact: str, volts: float, step: float = 0.2) -> None:
        """Change one voltage in steps the solver can follow."""
        while abs(self.bias[contact] - volts) > 1e-9:
            old, now = self.bias[contact], self.bias[contact]
            now += math.copysign(min(step, abs(volts - now)), volts - now)
            self.set(contact, now)
            try:
                self.solve()
                self.update_mobility()
            except RuntimeError:
                self.set(contact, old)
                step /= 2
                if step < 1e-3:
                    raise RuntimeError(f"no solution near {contact} = {now:.2f} V") from None

    def current(self) -> float:
        """Drain current in uA per um of width, after the mobility has settled."""
        last = 0.0
        for _ in range(25):
            self.update_mobility()
            self.solve()
            now = sum(self.ds.get_contact_current(device="mos", contact="drain", equation=e) for e in (self.sp.ece_name, self.sp.hce_name))
            if abs(now - last) <= 3e-3 * abs(now) + 1e-11:  # A per cm, which is 0.001 pA per um
                return abs(now) * 1e-4 * 1e6
            last = now
        raise RuntimeError("the current did not settle")


    def breakdown(self) -> float:
        """Drain voltage where the drain junction breaks down with the gate off. See breakdown.py."""
        x, y = (np.array(self.ds.get_node_model_values(device="mos", region="si", name=n)) for n in "xy")
        volts, before = self.bias["drain"], (0.0, 0.0)
        while volts < 20:
            self.move("drain", volts, 0.5)
            size = Map(x, y, self.values()["Potential"]).worst()[0]
            if size >= 1:
                return round(before[0] + (volts - before[0]) * (1 - before[1]) / (size - before[1]), 1)
            before, volts = (volts, size), volts + 0.5
        return 20.0


def threshold(gate: list[float], current: list[float], drain: float) -> float:
    """Gate voltage where the steepest tangent of the low-drain curve meets zero, less half the drain voltage."""
    v, i = np.array(gate), np.array(current)
    slope = np.gradient(i, v)
    k = int(np.argmax(slope))
    return float(v[k] - i[k] / slope[k] - drain / 2)


def summary(kind: str, gate_um: float, recipe: dict = RECIPE, coarse: float = 1.5) -> dict:
    """Threshold, drive current and leakage of one transistor. A finer mesh (coarse = 1) is about three times slower."""
    with open(os.devnull, "w") as quiet, contextlib.redirect_stdout(quiet):
        saved = os.dup(1)
        os.dup2(quiet.fileno(), 1)
        try:
            t = Transistor(kind, gate_um, recipe, coarse)
            t.move("drain", 0.05)
            sweep = [round(0.1 * k, 2) for k in range(0, 18)]
            low = []
            for v in sweep:
                t.move("gate", v)
                low.append(t.current())
            vt = t.threshold = threshold(sweep, low, 0.05)
            supply = recipe.get("supply_v", VDD)
            t.move("gate", supply)
            t.move("drain", supply)
            drive = t.current()
            t.move("gate", 0.0)
            leak = t.current()
            broken = t.breakdown()
        except Exception as e:  # DEVSIM's own error type cannot be passed between processes
            raise RuntimeError(f"{kind} {gate_um} um: {type(e).__name__}: {e}") from None
        finally:
            os.dup2(saved, 1)
    return {"kind": kind, "gate_um": gate_um, "damage_strength": recipe["damage_strength"], "threshold_v": round(vt, 3), "drive_ua_per_um": round(drive, 1), "leak_pa_per_um": round(leak * 1e6, 2), "breakdown_v": broken}


def inputs() -> str:
    """Identifies the recipe and implant profiles that a result came from."""
    return hashlib.sha256((HERE / "recipe.json").read_bytes() + (HERE / "profiles.json").read_bytes()).hexdigest()


def main() -> int:
    option = " ".join(sys.argv[1:])
    if option not in ("", "--check", "--save"):
        print(__doc__)
        return 2
    cases = [(k, 0.28, RECIPE["damage_strength"]) for k in ("NMOS", "PMOS")]
    if option == "--save":
        cases = [(k, g, RECIPE["damage_strength"]) for g in LENGTHS_UM for k in ("NMOS", "PMOS")]
        cases += [(k, 0.28, d) for d in (0.0, 1.0) for k in ("NMOS", "PMOS")]  # no damage effect, and the full published one
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 1) * 2 // 3), max_tasks_per_child=1) as pool:
        results = [j.result() for j in [pool.submit(summary, k, g, {**RECIPE, "damage_strength": d}) for k, g, d in cases]]
    for r in results:
        print(f"{r['kind']} {r['gate_um']} um, damage {r['damage_strength']}: threshold {r['threshold_v']:.2f} V, drive {r['drive_ua_per_um']:.0f} uA/um, leakage {r['leak_pa_per_um']:g} pA/um, breaks down at {r['breakdown_v']:.1f} V")
    if option == "--save":
        (HERE / "results.json").write_text(json.dumps({"inputs_sha256": inputs(), "transistors": results}, indent=1) + "\n", encoding="utf-8")
    if option == "--check":
        saved = {(r["kind"], r["gate_um"], r["damage_strength"]): r for r in json.loads((HERE / "results.json").read_text(encoding="utf-8"))["transistors"]}
        for r in results:
            s = saved[r["kind"], r["gate_um"], r["damage_strength"]]
            if abs(r["threshold_v"] - s["threshold_v"]) > 0.01 or abs(r["drive_ua_per_um"] / s["drive_ua_per_um"] - 1) > 0.02:
                print(f"{r['kind']} does not match results.json: {s}")
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

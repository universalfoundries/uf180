# SPDX-License-Identifier: Apache-2.0
import json
import math
import unittest

import numpy as np

from physics.breakdown import Map, flat_junction_volts
from physics.damage import MOST_CLUSTERED, STRENGTH, boost, extra_spread_cm2, lifetime_s, load
from physics.berkeley import RECIPE as BERKELEY, junction_um
from physics.doping import DEPTH_NM, HERE, RECIPE, STEP_NM, body, cross_section, diffuse, diffuse_fast, diffusivity, implanted, listed, speed_up, spread_2d, spread_cm2, sweep
from physics.implant import key
from physics.rit import cases
from physics.transistor import inputs, threshold

RESULTS = json.loads((HERE / "results.json").read_text(encoding="utf-8"))


class DopingTests(unittest.TestCase):
    def test_every_implant_has_a_profile(self) -> None:
        profiles = json.loads((HERE / "profiles.json").read_text(encoding="utf-8"))
        self.assertEqual({key(i) for r in (RECIPE, BERKELEY, *cases().values()) for i in r["implants"].values()}, set(profiles))

    def test_diffusion_keeps_the_dose_and_spreads_as_it_should(self) -> None:
        start = np.where(DEPTH_NM // STEP_NM == 250, 1.0, 0.0)
        end = diffuse(start, 1e-11)
        self.assertAlmostEqual(end.sum(), 1.0, places=5)
        middle = (DEPTH_NM * end).sum()
        self.assertAlmostEqual(math.sqrt(((DEPTH_NM - middle) ** 2 * end).sum()), math.sqrt(2e-11) * 1e7, delta=0.3)

    def test_nothing_leaves_through_the_surface(self) -> None:
        start = np.where(DEPTH_NM < 10, 1.0, 0.0)
        self.assertAlmostEqual(diffuse(start, 1e-11).sum(), start.sum(), places=5)

    def test_almost_all_of_each_dose_reaches_the_silicon(self) -> None:
        for kind, step in ((k, s) for k, t in RECIPE["transistors"].items() for s in [*t["well"], *listed(t["extension"]), *listed(t["source_drain"])]):
            implant = RECIPE["implants"][step]
            kept = implanted(step, kind)[0].sum() * STEP_NM * 1e-7 / implant["dose"]
            self.assertTrue(0.7 < kept <= 1.01, f"{step} {kept}")

    def test_earlier_steps_see_more_anneals(self) -> None:
        self.assertGreater(spread_cm2("B", "threshold", "NMOS"), spread_cm2("B", "extension", "NMOS"))
        self.assertGreater(spread_cm2("B", "extension", "NMOS"), spread_cm2("B", "source_drain", "NMOS"))

    def test_the_transistor_has_the_right_types_in_the_right_places(self) -> None:
        for kind, sign in (("NMOS", 1), ("PMOS", -1)):
            net = cross_section(kind, 0.28)(np.array([0.0, 0.4e-4, -0.4e-4]), np.array([5e-7] * 3))
            self.assertLess(net[0] * sign, 0)
            self.assertGreater(net[1] * sign, 1e19)
            self.assertAlmostEqual(net[1] / net[2], 1.0)
            self.assertTrue((body(kind)[:300] * sign < 0).all())


class HighDopingTests(unittest.TestCase):
    def test_no_speed_up_at_low_doping(self) -> None:
        start = 1e17 * np.exp(-((DEPTH_NM - 100) / 20) ** 2)
        slow, fast = diffuse(start, 1e-12), diffuse_fast(start, "B", [(1323.0, 1e-12)])
        self.assertLess(np.abs(slow - fast).max() / slow.max(), 0.01)
        self.assertAlmostEqual(fast.sum() / start.sum(), 1.0, places=6)

    def test_dense_dopant_moves_faster_until_it_clusters(self) -> None:
        for ion in ("B", "P", "As"):
            low, high, stuck = speed_up(ion, np.array([1e16, 1e20, 1e21]), 1323.0)
            self.assertAlmostEqual(low, 1.0, delta=0.01)
            self.assertGreater(high, 3)
            self.assertEqual(stuck, 0.0)

    def test_two_dimensions_agree_with_one_far_from_the_gate(self) -> None:
        recipe = {**RECIPE, "transistors": {"NMOS": {**RECIPE["transistors"]["NMOS"], "source_drain": ["NSDI2"]}}}
        _, y, added = spread_2d("NMOS", 0.28, recipe)
        alone = sum(np.interp(y, DEPTH_NM, implanted(s, "NMOS", recipe)[0]) for s in ("NLDDI", "NSDI2"))
        self.assertAlmostEqual(added[:, -1].sum() / alone.sum(), 1, delta=0.03)
        deep = lambda c: y[np.nonzero(c > 1e18)[0][-1]]
        self.assertAlmostEqual(deep(added[:, -1]), deep(alone), delta=12)

    def test_a_sweep_keeps_the_dose_and_follows_the_field(self) -> None:
        conc = np.zeros((60, 3))
        conc[30] = 1e19
        flat, push = np.ones_like(conc), np.exp(np.linspace(1, 0, 60))[:, None] * np.ones((1, 3))
        still, pushed = (sweep(conc, 1e-12 * flat, p, 5e-7) for p in (flat, push))
        middle = lambda c: (np.arange(60) * c[:, 0]).sum() / c[:, 0].sum()
        for c in (still, pushed):
            self.assertAlmostEqual(c.sum() / conc.sum(), 1.0, places=6)
        self.assertAlmostEqual(middle(still), 30, delta=0.1)
        self.assertGreater(middle(pushed), 30.01)

    def test_berkeley_junctions(self) -> None:
        """Measured on run 161. We allow 25%."""
        for kind, real in BERKELEY["measured"].items():
            if kind != "_note":
                self.assertAlmostEqual(junction_um(kind) / real["junction_um"], 1, delta=0.25)


class DamageTests(unittest.TestCase):
    """Against Stolk et al., J. Appl. Phys. 81, 6031 (1997)."""

    def test_clusters_last_as_long_as_measured(self) -> None:
        self.assertAlmostEqual(lifetime_s(815 + 273.15, 5e13 * 62), 42, delta=1)
        self.assertAlmostEqual(lifetime_s(670 + 273.15, 5e13 * 62) / 14600, 1, delta=0.02)

    def test_boost(self) -> None:
        self.assertAlmostEqual(boost(1073.15), 4000, delta=1)
        self.assertAlmostEqual(boost(1273.15), 400, delta=1)

    def test_predicts_the_measured_boron_profile(self) -> None:
        """30 keV boron, 1.5e14 per cm2, 35 minutes at 800 C: the tail moved about 70 nm."""
        p = json.loads((HERE.parent / "tests" / "boron_30kev.json").read_text(encoding="utf-8"))
        depth = (np.arange(len(p["per_cm"])) + 0.5) * p["bin_nm"]
        start = 1.5e14 * np.interp(DEPTH_NM, depth, p["per_cm"], right=0.0)
        average = float((DEPTH_NM * start).sum() / start.sum())
        extra = extra_spread_cm2("B", diffusivity, load([(1.5e14, average)]), 800, 2100, 50, STRENGTH)
        end = diffuse(start, extra + diffusivity("B", 1073.15) * 2100)
        moved = DEPTH_NM[np.nonzero(end > 1e17)[0][-1]] - DEPTH_NM[np.nonzero(start > 1e17)[0][-1]]
        self.assertTrue(55 < moved < 90, moved)

    def test_short_anneals_stop_early_and_no_damage_means_no_extra(self) -> None:
        def extra(load_: float, seconds: float) -> float:
            return extra_spread_cm2("B", diffusivity, load_, 800, seconds, 50)
        self.assertEqual(extra(0.0, 100), 0.0)
        self.assertLess(extra(5e15, 10), extra(5e15, 100))
        self.assertAlmostEqual(extra(5e15, 1e5) / extra(5e15, 1e6), 1.0)
        self.assertAlmostEqual(load([(10 * MOST_CLUSTERED, 50)]), load([(MOST_CLUSTERED, 50)]))


class BreakdownTests(unittest.TestCase):
    def test_plain_junctions(self) -> None:
        """Within 30% of the usual textbook fit, 60 V at 1e16 per cm3 with a -3/4 power."""
        for doping in (1e15, 1e16, 1e17):
            self.assertAlmostEqual(flat_junction_volts(doping) / (60 * (doping / 1e16) ** -0.75), 1, delta=0.31)

    def test_field_lines_agree_with_the_plain_junction(self) -> None:
        """The same junction drawn on a grid must break down at the same voltage."""
        doping, volts = 1e17, flat_junction_volts(1e17)
        curve = 1.602e-19 * doping / (11.7 * 8.854e-14)
        width = math.sqrt(2 * volts / curve)
        x, y = (a.ravel() for a in np.meshgrid(np.linspace(0, 1.5 * width, 400), np.linspace(0, 2e-5, 5), indexing="ij"))
        potential = curve / 2 * np.minimum(x, width) * (2 * width - np.minimum(x, width))
        self.assertAlmostEqual(Map(x, y, potential).worst()[0], 1.0, delta=0.04)


class ResultTests(unittest.TestCase):
    def test_results_belong_to_this_recipe(self) -> None:
        self.assertEqual(RESULTS["inputs_sha256"], inputs(), "run: python3 -m physics.transistor --save")

    def test_threshold_method(self) -> None:
        gate = [k / 10 for k in range(18)]
        self.assertAlmostEqual(threshold(gate, [max(0.0, v - 0.6) for v in gate], 0.05), 0.575, places=3)

    def test_main_results_are_near_target(self) -> None:
        for r in RESULTS["transistors"]:
            if r["gate_um"] == 0.28 and r["damage_strength"] == RECIPE["damage_strength"]:
                self.assertGreater(r["breakdown_v"], RECIPE["targets"][r["kind"]]["breakdown_v"] - 0.3)
                self.assertAlmostEqual(r["threshold_v"], abs(RECIPE["targets"][r["kind"]]["threshold_v"]), delta=0.02)


if __name__ == "__main__":
    unittest.main()

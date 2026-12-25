# SPDX-License-Identifier: Apache-2.0
import json
import math
import unittest

import numpy as np

from physics.doping import DEPTH_NM, HERE, RECIPE, STEP_NM, body, cross_section, diffuse, implanted, spread_cm2
from physics.implant import key
from physics.transistor import inputs, threshold

RESULTS = json.loads((HERE / "results.json").read_text(encoding="utf-8"))


class DopingTests(unittest.TestCase):
    def test_every_implant_has_a_profile(self) -> None:
        profiles = json.loads((HERE / "profiles.json").read_text(encoding="utf-8"))
        self.assertEqual({key(i) for i in RECIPE["implants"].values()}, set(profiles))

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
        for step, implant in RECIPE["implants"].items():
            kept = implanted(step)[0].sum() * STEP_NM * 1e-7 / implant["dose"]
            self.assertTrue(0.7 < kept <= 1.01, f"{step} {kept}")

    def test_earlier_steps_see_more_anneals(self) -> None:
        self.assertGreater(spread_cm2("B", "threshold"), spread_cm2("B", "extension"))
        self.assertGreater(spread_cm2("B", "extension"), spread_cm2("B", "source_drain"))

    def test_the_transistor_has_the_right_types_in_the_right_places(self) -> None:
        for kind, sign in (("NMOS", 1), ("PMOS", -1)):
            net = cross_section(kind, 0.28)(np.array([0.0, 0.4e-4, -0.4e-4]), np.array([5e-7] * 3))
            self.assertLess(net[0] * sign, 0)
            self.assertGreater(net[1] * sign, 1e19)
            self.assertAlmostEqual(net[1] / net[2], 1.0)
            self.assertTrue((body(kind)[:300] * sign < 0).all())


class ResultTests(unittest.TestCase):
    def test_results_belong_to_this_recipe(self) -> None:
        self.assertEqual(RESULTS["inputs_sha256"], inputs(), "run: python3 -m physics.transistor --save")

    def test_threshold_method(self) -> None:
        gate = [k / 10 for k in range(18)]
        self.assertAlmostEqual(threshold(gate, [max(0.0, v - 0.6) for v in gate], 0.05), 0.575, places=3)

    def test_thresholds_are_near_target(self) -> None:
        for r in RESULTS["transistors"]:
            if r["gate_um"] == 0.28:
                self.assertAlmostEqual(r["threshold_v"], abs(RECIPE["targets"][r["kind"]]["threshold_v"]), delta=0.02)


if __name__ == "__main__":
    unittest.main()

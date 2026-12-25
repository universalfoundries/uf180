# SPDX-License-Identifier: Apache-2.0
import unittest

import klayout.db as kdb

from tools.make_docs import DOC, page
from uf180.drc import BOOK, RULES, check
from uf180.example import Shapes, draw, inverter


def broken(shapes: Shapes) -> str:
    return " ".join(check(*draw(shapes)))


def change(layer: str, nth: int, **sides: float) -> Shapes:
    """The example with some sides of one shape moved."""
    out, seen = [], -1
    for name, box in inverter():
        seen += name == layer
        if name == layer and seen == nth:
            box = tuple(round(v + sides.get(k, 0), 4) for k, v in zip(("left", "bottom", "right", "top"), box))
            seen = 999
        out.append((name, box))
    return out


class RuleBookTests(unittest.TestCase):
    def test_no_number_is_looser_than_gf180mcu(self) -> None:
        for name, rule in BOOK["rules"].items():
            for theirs, value in rule["gf180mcu"].items():
                with self.subTest(rule=name, gf180mcu=theirs):
                    limit = rule.get("limit", "min")
                    if limit == "exact":
                        self.assertEqual(rule["value"], value)
                    elif limit == "max":
                        self.assertLessEqual(rule["value"], value)
                    else:
                        self.assertGreaterEqual(rule["value"], value)

    def test_every_value_is_on_the_grid(self) -> None:
        for name, value in RULES.items():
            if not name.endswith((".area", ".hole")):
                self.assertAlmostEqual(value / RULES["grid"], round(value / RULES["grid"]), msg=name)

    def test_rules_page_is_current(self) -> None:
        self.assertEqual(DOC.read_text(encoding="utf-8"), page(), "run python3 -m tools.make_docs")


class CheckerTests(unittest.TestCase):
    def test_example_passes(self) -> None:
        self.assertEqual(broken(inverter()), "")

    def test_mistakes_are_caught(self) -> None:
        cases = {
            "gate.length": change("poly", 0, right=-0.03),
            "gate.end_cap": change("poly", 0, bottom=0.01),
            "gate.source_drain": change("active", 1, left=0.3, right=0),
            "nwell.over_p_active": change("nwell", 0, bottom=0.005),
            "nwell.over_n_tap": change("nwell", 0, top=-0.005),
            "implant.over_gate": change("nplus", 0, bottom=0.005),
            "implant.to_other_active": change("pplus", 0, top=0.15),
            "contact.size": change("contact", 0, right=0.005),
            "contact.to_gate": change("contact", 2, left=0.005, right=0.005),
            "contact.metal_end": change("metal1", 6, top=-0.27),
            "metal1.space": change("metal1", 6, right=0.02),
            "via.size": change("via1", 0, top=-0.005),
            "via.metal_end": change("metal3", 0, left=0.1),
            "metal.area": change("metal2", 0, top=-0.01),
            "metal5.area": change("metal5", 0, right=-0.005),
        }
        for rule, shapes in cases.items():
            with self.subTest(rule=rule):
                self.assertIn(rule, broken(shapes))

    def test_corner_to_corner_errors_count(self) -> None:
        shapes = [("metal1", (0.0, 0.0, 1.0, 1.0)), ("metal1", (1.16, 1.16, 2.0, 2.0))]
        self.assertIn("metal1.space", broken(shapes))

    def test_missing_tap_is_caught(self) -> None:
        self.assertIn("tap.distance", broken([s for s in inverter() if s != ("active", (-0.08, 4.37, 1.08, 4.73))]))

    def test_unknown_layers_are_rejected(self) -> None:
        layout, top = draw(inverter())
        top.shapes(layout.layer(55, 0)).insert(kdb.DBox(0, 0, 1, 1))  # GF180MCU's 5 V marker
        self.assertIn("55/0", " ".join(check(layout, top)))

    def test_off_grid_and_slanted_shapes_are_rejected(self) -> None:
        layout, top = kdb.Layout(), None
        layout.dbu = 0.001
        top = layout.create_cell("bad")
        top.shapes(layout.layer(34, 0)).insert(kdb.DBox(0, 0, 1.001, 1))
        self.assertIn("grid", " ".join(check(layout, top)))
        slanted = kdb.Layout()
        slanted.dbu = 0.005
        cell = slanted.create_cell("bad")
        cell.shapes(slanted.layer(34, 0)).insert(kdb.DPolygon([kdb.DPoint(0, 0), kdb.DPoint(2, 2), kdb.DPoint(2, 0)]))
        self.assertIn("grid", " ".join(check(slanted, cell)))


if __name__ == "__main__":
    unittest.main()

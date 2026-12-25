# SPDX-License-Identifier: Apache-2.0
"""A 3.3 V inverter with well and substrate ties, drawn at many of the rule limits, with vias up to metal 5.

    python3 -m uf180.example inverter.gds
"""

from __future__ import annotations

import sys

import klayout.db as kdb

from uf180.drc import LAYERS, RULES

Box = tuple[float, float, float, float]
Shapes = list[tuple[str, Box]]

VIA_X, MID = 0.92, 2.0


def square(layer: str, x: float, y: float, size: float) -> tuple[str, Box]:
    h = size / 2
    return layer, (x - h, y - h, x + h, y + h)


def inverter() -> Shapes:
    contact, via = RULES["contact.size"], RULES["via.size"]
    shapes: Shapes = [
        ("nwell", (-0.51, 2.15, 1.51, 4.85)),
        ("active", (-0.08, -0.25, 1.08, 0.11)),  # substrate tie
        ("active", (-0.08, 0.50, 1.08, 1.42)),  # NMOS
        ("active", (-0.08, 2.58, 1.08, 3.98)),  # PMOS
        ("active", (-0.08, 4.37, 1.08, 4.73)),  # well tie
        ("pplus", (-0.24, -0.41, 1.24, 0.27)), ("nplus", (-0.24, 0.27, 1.24, MID)),
        ("pplus", (-0.24, MID, 1.24, 4.21)), ("nplus", (-0.24, 4.21, 1.24, 4.89)),
        ("poly", (0.36, 0.28, 0.64, 4.20)), ("poly", (0.26, 1.82, 0.62, 2.18)),
        ("metal1", (-0.10, -0.30, 1.10, 0.16)), ("metal1", (-0.10, 4.32, 1.10, 4.78)),  # ground and power
        ("metal1", (-0.015, 0.0, 0.215, 1.37)), ("metal1", (-0.015, 2.63, 0.215, 4.48)),
        ("metal1", (0.785, 0.53, 1.015, 3.93)), ("metal1", (0.79, 1.81, 1.05, 2.19)),  # output
        ("metal1", (0.325, 1.685, 0.555, 2.315)),  # input
        ("metal2", (VIA_X - 0.14, MID - 0.26, VIA_X + 0.14, MID + 0.26)),
        ("metal3", (VIA_X - 0.26, MID - 0.14, VIA_X + 0.26, MID + 0.14)),
        ("metal4", (VIA_X - 0.14, MID - 0.26, VIA_X + 0.14, MID + 0.26)),
        ("metal5", (VIA_X - 0.375, MID - 0.375, VIA_X + 0.375, MID + 0.375)),
        square("contact", 0.44, MID, contact),
    ]
    shapes += [square("contact", x, y, contact) for x in (0.10, 0.90) for y in (-0.07, 0.70, 1.20, 2.80, 3.28, 3.76, 4.55)]
    shapes += [square(f"via{i}", VIA_X, MID, via) for i in range(1, 5)]
    return shapes


def draw(shapes: Shapes, name: str = "inverter") -> tuple[kdb.Layout, kdb.Cell]:
    layout = kdb.Layout()
    layout.dbu = RULES["grid"]
    top = layout.create_cell(name)
    place(layout, top, shapes)
    return layout, top


def place(layout: kdb.Layout, cell: kdb.Cell, shapes: Shapes, x: float = 0, y: float = 0) -> None:
    for layer, (x0, y0, x1, y1) in shapes:
        if x1 > x0 and y1 > y0:
            cell.shapes(layout.layer(*LAYERS[layer])).insert(kdb.DBox(x0 + x, y0 + y, x1 + x, y1 + y))


if __name__ == "__main__":
    draw(inverter())[0].write(sys.argv[1])

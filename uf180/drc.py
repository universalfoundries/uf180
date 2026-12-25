# SPDX-License-Identifier: Apache-2.0
"""Check a layout against the UF180 3.3 V design rules.

Rules are written to be at least as strict as GF180MCU's: where GF180MCU has several cases, this uses the
strictest, and it rejects any layer it does not know. Needs only the klayout Python module.

    python3 -m uf180.drc layout.gds
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path

import klayout.db as kdb

BOOK = json.loads(Path(__file__).with_name("rules.json").read_text(encoding="utf-8"))
LAYERS: dict[str, tuple[int, int]] = {k: tuple(v) for k, v in BOOK["layers"].items()}
RULES: dict[str, float] = {k: v["value"] for k, v in BOOK["rules"].items()}
STACK = [("via1", "metal1", "metal2"), ("via2", "metal2", "metal3"), ("via3", "metal3", "metal4"), ("via4", "metal4", "metal5")]
WIDE = 10.0  # um
EUCLID = kdb.Region.Euclidian
Found = Iterator[tuple[str, kdb.Region]]


class Checker:
    def __init__(self, layout: kdb.Layout, top: kdb.Cell) -> None:
        self.dbu = layout.dbu
        self.unknown = []
        known = set(LAYERS.values())
        self.layer = {k: kdb.Region() for k in LAYERS}
        for i in layout.layer_indexes():
            info = layout.get_info(i)
            shapes = kdb.Region(top.begin_shapes_rec(i))
            if (info.layer, info.datatype) not in known and not shapes.is_empty():
                self.unknown.append((f"{info.layer}/{info.datatype}", shapes))
        for name, (number, kind) in LAYERS.items():
            index = layout.find_layer(number, kind)
            if index is not None:
                self.layer[name] = kdb.Region(top.begin_shapes_rec(index)).merged()

    def n(self, rule: str) -> int:
        """A rule's value in database units. Errors are kept as extents(1), because corner-to-corner ones have no area."""
        return round(RULES[rule] / self.dbu)

    def area(self, rule: str) -> int:
        return round(RULES[rule] / self.dbu**2)

    def around(self, inner: kdb.Region, outer: kdb.Region, rule: str) -> kdb.Region:
        """Where outer does not reach far enough past inner."""
        return inner.sized(self.n(rule)) - outer

    def apart(self, a: kdb.Region, b: kdb.Region, rule: str) -> kdb.Region:
        """Where a and b are too close."""
        return a.sized(self.n(rule)) & b

    def shape(self, r: kdb.Region, name: str, *, area: str = "", hole: str = "", width: str = "", space: str = "") -> Found:
        for rule, found in ((width, r.width_check(self.n(width), False, EUCLID) if width else None),
                            (space, r.space_check(self.n(space), False, EUCLID) if space else None)):
            if rule:
                yield f"{rule} [{name}]", found.extents(1)
        if area:
            yield f"{area} [{name}]", r.with_area(0, self.area(area), False)
        if hole:
            yield f"{hole} [{name}]", r.holes().with_area(0, self.area(hole), False)

    def cuts(self, r: kdb.Region, name: str, kind: str) -> Found:
        """Contacts and vias: exact size, spacing, and wider spacing in big arrays."""
        size = self.n(f"{kind}.size")
        yield f"{kind}.size [{name}]", kdb.Region([p for p in r.each() if not p.is_box() or p.bbox().width() != size or p.bbox().height() != size])
        yield f"{kind}.space [{name}]", r.space_check(self.n(f"{kind}.space"), False, EUCLID).extents(1)
        gap, bad = self.n(f"{kind}.array_space"), kdb.Region()
        for group in r.sized((gap - 1) // 2 + (gap - 1) % 2).merged().each():
            least = 4 * size + 3 * self.n(f"{kind}.space")
            if min(group.bbox().width(), group.bbox().height()) >= least and (r & kdb.Region(group)).count() >= 16:
                bad += kdb.Region(group)
        yield f"{kind}.array_space [{name}]", bad

    def covered(self, cuts: kdb.Region, metal: kdb.Region, side: str, end: str) -> kdb.Region:
        """Cuts the metal does not surround: a little on two opposite sides, more on the other two."""
        s, e = self.n(side), self.n(end)
        bad = kdb.Region()
        for p in cuts.each():
            box = p.bbox()
            if all(not (kdb.Region(box.enlarged(x, y)) - metal).is_empty() for x, y in ((s, e), (e, s))):
                bad.insert(p)
        return bad

    def gates(self, gate: kdb.Region, active: kdb.Region, poly: kdb.Region) -> Found:
        """Every gate is a plain rectangle that crosses the active completely."""
        shape, length = kdb.Region(), kdb.Region()
        overhang, cap = kdb.Region(), kdb.Region()
        border = active.edges()
        for p in gate.each():
            box = p.bbox()
            across, along = (kdb.Edges([kdb.Edge(box.left, y, box.right, y) for y in (box.bottom, box.top)]),
                             kdb.Edges([kdb.Edge(x, box.bottom, x, box.top) for x in (box.left, box.right)]))
            ends = [(e & border).length() == e.length() for e in (across, along)]
            inside = [(e & border).length() == 0 for e in (across, along)]
            if not p.is_box() or not (ends[0] and inside[1] or ends[1] and inside[0]):
                shape.insert(p)
                continue
            if ends[0]:
                size, channel, reach = box.width(), (self.n("gate.source_drain"), 0), (0, self.n("gate.end_cap"))
            else:
                size, channel, reach = box.height(), (0, self.n("gate.source_drain")), (self.n("gate.end_cap"), 0)
            if size < self.n("gate.length"):
                length.insert(p)
            overhang += kdb.Region(box.enlarged(*channel)) - active
            cap += kdb.Region(box.enlarged(*reach)) - poly
        yield "gate.length [must be a rectangle crossing the active]", shape
        yield "gate.length", length
        yield "gate.source_drain", overhang
        yield "gate.end_cap", cap

    def front_end(self) -> Found:
        active, well, poly, nplus, pplus = (self.layer[k] for k in ("active", "nwell", "poly", "nplus", "pplus"))
        gate = active & poly
        kinds = {"N": (active.interacting(nplus), nplus, pplus), "P": (active.interacting(pplus), pplus, nplus)}
        yield from self.shape(active, "active", width="active.width", space="active.space", area="active.area", hole="active.hole")
        yield "active.space [each active must be all N+ or all P+]", (active - nplus - pplus) + (nplus & pplus) + active.interacting(nplus).interacting(pplus & active)
        yield from self.shape(well, "nwell", width="nwell.width", space="nwell.space")
        yield "nwell.over_p_active [active may not cross the well edge]", active.interacting(well.edges())
        n_active, p_active = kinds["N"][0], kinds["P"][0]
        n_tap, p_mos = n_active & well, p_active & well
        n_mos, p_tap = n_active - well, p_active - well
        yield "nwell.over_p_active", self.around(p_mos, well, "nwell.over_p_active")
        yield "nwell.over_n_tap", self.around(n_tap, well, "nwell.over_n_tap")
        yield "nwell.to_n_active", self.apart(n_mos, well, "nwell.to_n_active")
        yield "nwell.to_p_tap", self.apart(p_tap, well, "nwell.to_p_tap")
        yield "gate.length [no gates on taps]", (n_tap + p_tap) & poly
        reach = self.n("tap.distance")
        outside = kdb.Region((active.bbox() + well.bbox()).enlarged(2 * reach, 2 * reach)) - well
        for mos, tap, room in ((p_mos, n_tap, well), (n_mos, p_tap, outside)):
            near = tap.sized_inside(room, False, reach, 50, 2) if not tap.is_empty() else kdb.Region()
            yield "tap.distance", mos - near
        yield from self.gates(gate, active, poly)
        yield from self.shape(poly, "poly", width="poly.width", space="poly.space")
        yield "poly.to_active", poly.separation_check(active, self.n("poly.to_active"), False, EUCLID).extents(1)
        yield "gate.end_cap [poly edge beside an active edge]", active.enclosed_check(poly, self.n("gate.end_cap"), False, EUCLID).extents(1)
        for name, (own, implant, other) in kinds.items():
            yield from self.shape(implant, f"{name}+", width="implant.width", space="implant.space", area="implant.area", hole="implant.hole")
            mine = gate & own
            yield f"implant.over_active [{name}]", self.around(own, implant, "implant.over_active")
            yield f"implant.over_gate [{name}]", self.around(mine, implant, "implant.over_gate")
            yield f"implant.to_other_active [{name}]", self.apart(own, other, "implant.to_other_active")
            yield f"implant.to_other_gate [{name}]", other.interacting(poly & mine.sized(self.n("implant.to_other_gate")))  # even touching counts

    def contacts(self) -> Found:
        contact, active, poly = (self.layer[k] for k in ("contact", "active", "poly"))
        yield from self.cuts(contact, "contact", "contact")
        on_poly, on_active = contact.inside(poly - active), contact.inside(active - poly)
        yield "contact.poly_around [contact must sit on poly or on active, not both]", contact - on_poly - on_active
        yield "contact.poly_around", self.around(on_poly, poly, "contact.poly_around")
        yield "contact.active_around", self.around(on_active, active, "contact.active_around")
        yield "contact.to_gate", self.apart(on_active, poly, "contact.to_gate")
        yield "contact.to_active", self.apart(on_poly, active, "contact.to_active")
        yield "contact.metal_end", self.covered(contact, self.layer["metal1"], "contact.metal_side", "contact.metal_end")

    def wiring(self) -> Found:
        for i in range(1, 6):
            name = f"metal{i}"
            own = name if i in (1, 5) else "metal"
            metal, group = self.layer[name], "metal5" if i == 5 else "metal"
            yield from self.shape(metal, name, width=f"{own}.width", space=f"{own}.space", area=f"{group}.area")
            half = round(WIDE / 2 / self.dbu)
            wide = metal.sized(-half).sized(half)
            yield f"{group}.wide_space [{name}]", metal.separation_check(wide, self.n(f"{group}.wide_space"), False, EUCLID).extents(1)
        for via, below, above in STACK:
            yield from self.cuts(self.layer[via], via, "via")
            for metal in (below, above):
                side = "via.metal1_side" if metal == "metal1" else "via.metal_side"
                yield f"via.metal_end [{via} in {metal}]", self.covered(self.layer[via], self.layer[metal], side, "via.metal_end")

    def shapes_and_grid(self) -> Found:
        for name, r in self.unknown:
            yield f"layer {name} is not part of UF180 yet", r
        step = self.n("grid")
        for name, r in self.layer.items():
            yield f"grid [{name}]", r.grid_check(step, step).extents(1) + r.non_rectilinear()

    def run(self) -> dict[str, kdb.Region]:
        """Broken rules, and where."""
        found: dict[str, kdb.Region] = {}
        for part in (self.shapes_and_grid, self.front_end, self.contacts, self.wiring):
            for rule, where in part():
                if not where.is_empty():
                    found[rule] = found.get(rule, kdb.Region()) + where
        return found


def check(layout: kdb.Layout, top: kdb.Cell | None = None) -> dict[str, kdb.Region]:
    return Checker(layout, top or layout.top_cell()).run()


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    layout = kdb.Layout()
    layout.read(sys.argv[1])
    broken = check(layout)
    for rule, where in sorted(broken.items()):
        print(f"{rule}: {where.count()}, first near {kdb.CplxTrans(layout.dbu) * where.bbox().center()} um")
    print(f"{len(broken)} rules broken" if broken else "Passes the UF180 3.3 V rules. Density and antenna rules are not checked.")
    return int(bool(broken))


if __name__ == "__main__":
    raise SystemExit(main())

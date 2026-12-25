#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Look for a layout that UF180 passes and GF180MCU's own rule deck rejects.

Damages the example inverter at random, thousands of times. Every copy that UF180 passes goes to GF180MCU's
deck, which must find nothing wrong. The copies UF180 rejects go there too, to show which of its rules the
damage can break at all. A clean result is evidence, not proof.

    python3 tools/fuzz_against_gf180mcu.py <rule_decks folder> [copies] [seed]

Set KLAYOUT to the klayout program. The deck is GF180MCU's, in the pinned version named in uf180/rules.json.
"""

from __future__ import annotations

import os
import random
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import klayout.db as kdb  # noqa: E402
import klayout.rdb as rdb  # noqa: E402

from uf180.drc import LAYERS, check  # noqa: E402
from uf180.example import Shapes, draw, inverter, place  # noqa: E402

PITCH = 60.0  # um between copies, beyond the reach of any rule
SKIP = ("antenna", "density", "main", "layers_def", "tail", "dummy_metal")
DRAWN = [k for k in LAYERS if "label" not in k and k != "outline"]
BATCH = 250


def damage(shapes: Shapes, rng: random.Random) -> Shapes:
    """One to three small random changes, on the 0.005 um grid."""
    out = list(shapes)
    for _ in range(rng.choice((1, 1, 2, 3))):
        i = rng.randrange(len(out))
        layer, box = out[i]
        step = rng.choice((1, 1, 2, 3, 5, 8, 12, 20, 30, 50)) * rng.choice((-1, 1)) * 0.005
        kind = rng.random()
        if kind < 0.45:  # move one edge
            side = rng.randrange(4)
            box = tuple(round(v + step, 4) if k == side else v for k, v in enumerate(box))
            out[i] = (layer, box)
        elif kind < 0.75:  # move the whole shape
            axis = rng.randrange(2)
            out[i] = (layer, tuple(round(v + step, 4) if k % 2 == axis else v for k, v in enumerate(box)))
        elif kind < 0.79:  # add an array of contacts or vias, away from the cell
            out += array(rng)
        elif kind < 0.82:  # add a ring
            out += ring(rng)
        elif kind < 0.92:  # add a rectangle
            x, y = rng.randrange(-160, 340) * 0.005, rng.randrange(-100, 1040) * 0.005
            w, h = (rng.choice((0.2, 0.22, 0.23, 0.26, 0.28, 0.3, 0.44, 0.6, 1.0, 2.0, 11.0)) for _ in range(2))
            out.append((rng.choice(DRAWN), (round(x, 4), round(y, 4), round(x + w, 4), round(y + h, 4))))
        else:
            del out[i]
    return out


def rounded(layer: str, *box: float) -> tuple[str, tuple]:
    return layer, tuple(round(v, 4) for v in box)


def array(rng: random.Random) -> Shapes:
    """Contacts on active, or vias, in a well covered block, with spacing near the limits."""
    kind = rng.choice(("contact", "via1", "via2", "via3", "via4"))
    size, gap = (0.22, rng.choice((0.25, 0.275, 0.28, 0.3))) if kind == "contact" else (0.26, rng.choice((0.26, 0.3, 0.355, 0.36)))
    nx, ny, x, y = rng.randint(1, 6), rng.randint(1, 6), 8.0, 8.0
    w, h = nx * size + (nx - 1) * gap, ny * size + (ny - 1) * gap
    around = [("active", 0.07), ("pplus", 0.23), ("metal1", 0.06)] if kind == "contact" else [(f"metal{int(kind[3]) + k}", 0.25) for k in (0, 1)]
    out = [rounded(layer, x - m, y - m, x + w + m, y + h + m) for layer, m in around]
    return out + [rounded(kind, x + i * (size + gap), y + j * (size + gap), x + i * (size + gap) + size, y + j * (size + gap) + size) for i in range(nx) for j in range(ny)]


def ring(rng: random.Random) -> Shapes:
    """A square ring, with a hole near the smallest allowed, or a very wide plate with a neighbor."""
    x = y = 20.0
    if rng.random() < 0.5:
        layer, t, a = rng.choice(("active", "nplus", "pplus", "metal1", "metal3")), 0.5, rng.choice((0.4, 0.5, 0.51, 0.52, 0.59, 0.6))
        out = [rounded(layer, x, y, x + a + 2 * t, y + t), rounded(layer, x, y + a + t, x + a + 2 * t, y + a + 2 * t),
               rounded(layer, x, y, x + t, y + a + 2 * t), rounded(layer, x + a + t, y, x + a + 2 * t, y + a + 2 * t)]
        return out + ([rounded("pplus", x - 0.3, y - 0.3, x + a + 1.3, y + a + 1.3)] if layer == "active" else [])
    layer, gap, w = f"metal{rng.randint(1, 5)}", rng.choice((0.28, 0.295, 0.3, 0.46, 0.595, 0.6)), rng.choice((9.9, 10.0, 10.005, 12.0))
    return [rounded(layer, x, y, x + w, y + w), rounded(layer, x + w + gap, y, x + w + gap + 0.6, y + 2)]


def deck(rules: Path, work: Path) -> Path:
    parts = [rules / "main.drc", *(f for f in sorted(rules.glob("*.drc")) if not f.name.startswith(SKIP) and "_split" not in f.name and "slot" not in f.name), rules / "tail.drc"]
    (work / "layers_def.drc").write_text((rules / "layers_def.drc").read_text())
    (work / "full.drc").write_text("\n".join(p.read_text() for p in parts))
    return work / "full.drc"


def gf180mcu(copies: list[Shapes], rules: Path) -> set[str]:
    """GF180MCU rules broken anywhere in these copies. The deck loses some errors' positions, so we cannot ask which copy."""
    if not copies:
        return set()
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        script = deck(rules, work)
        layout, top = draw([])
        for i, shapes in enumerate(copies):
            place(layout, top, shapes, i * PITCH)
        layout.write(str(work / "in.gds"))
        flags = {"input": work / "in.gds", "report": work / "out.lyrdb", "topcell": top.name, "feol": "true", "beol": "true", "offgrid": "true",
                 "conn_drc": "true", "density": "false", "split_deep": "false", "slow_via": "false", "run_mode": "flat", "metal_top": "11K",
                 "mim_option": "B", "metal_level": "5LM", "table_name": "main", "thr": "1"}
        args = [os.environ.get("KLAYOUT", "klayout"), "-b", "-r", str(script), *(a for k, v in flags.items() for a in ("-rd", f"{k}={v}"))]
        subprocess.run(args, cwd=work, check=True, capture_output=True)
        report = rdb.ReportDatabase("")
        report.load(str(work / "out.lyrdb"))
        if sum(1 for _ in report.each_category()) < 600:
            raise RuntimeError("The GF180MCU deck ran too few rules")
        return {report.category_by_id(item.category_id()).name() for item in report.each_item()}


def guilty(copies: list[Shapes], rules: Path) -> list[tuple[set[str], Shapes]]:
    """The copies GF180MCU rejects, found by halving."""
    broken = gf180mcu(copies, rules)
    if not broken or len(copies) == 1:
        return [(broken, copies[0])] if broken else []
    half = len(copies) // 2
    return guilty(copies[:half], rules) + guilty(copies[half:], rules)


def batch(seed: int, size: int, rules: Path) -> tuple[int, set[str], list[tuple[set[str], Shapes]]]:
    rng = random.Random(seed)
    passed, rejected = [], []
    for _ in range(size):
        shapes = damage(inverter(), rng)
        (rejected if check(*draw(shapes)) else passed).append(shapes)
    return len(passed), gf180mcu(rejected, rules), guilty(passed, rules)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    rules, copies, seed = Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 5000, int(sys.argv[3]) if len(sys.argv) > 3 else 0
    clean = gf180mcu([inverter()], rules) | set(check(*draw(inverter())))
    if clean:
        print("The example itself fails:", *sorted(clean))
        return 1
    batches = max(1, copies // BATCH)
    passed, seen, looser = 0, set(), []
    with ProcessPoolExecutor() as pool:
        for n, broken, bad in pool.map(batch, range(seed, seed + batches), [BATCH] * batches, [rules] * batches):
            passed, seen, looser = passed + n, seen | broken, looser + bad
    print(f"{batches * BATCH:,} damaged layouts. UF180 passes {passed:,}, and GF180MCU rejects {len(looser)} of those (must be 0).")
    print(f"{len(seen)} GF180MCU rules were broken by layouts UF180 rejects: {' '.join(sorted(seen))}")
    for broken, shapes in looser[:12]:
        print("LOOSER:", *sorted(broken), "| changed:", *(x for x in shapes if x not in inverter()), "| removed:", *(x for x in inverter() if x not in shapes))
    if looser:
        print("Missed, by rule:", dict(Counter(r for b, _ in looser for r in b).most_common(20)))
    return int(bool(looser))


if __name__ == "__main__":
    raise SystemExit(main())

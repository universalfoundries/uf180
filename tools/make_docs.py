# SPDX-License-Identifier: Apache-2.0
"""Write docs/rules.md from uf180/rules.json.  python3 -m tools.make_docs"""

from __future__ import annotations

from pathlib import Path

from uf180.drc import BOOK

DOC = Path(__file__).resolve().parent.parent / "docs" / "rules.md"
LIMITS = {"min": "at least", "max": "at most", "exact": "exactly"}


def page() -> str:
    out = ["# UF180 3.3 V Design Rules", "",
           "> **Preview, version " + BOOK["_meta"]["version"] + ".** Universal Foundries cannot make chips yet. Made from [`uf180/rules.json`](../uf180/rules.json) by `tools/make_docs.py`; edit that file, not this page.", "",
           "Lengths are in µm and areas in µm². The last column names the GF180MCU rules each one covers, with their values.", "",
           "| Rule | Limit | What it means | GF180MCU |", "|---|---|---|---|"]
    for name, r in BOOK["rules"].items():
        theirs = ", ".join(f"{k} {v:g}" for k, v in r["gf180mcu"].items())
        out.append(f"| `{name}` | {LIMITS[r.get('limit', 'min')]} {r['value']:g} | {r['text']} | {theirs} |")
    out += ["", "## Not covered yet", "", *(f"- {x}" for x in BOOK["not_covered"]), "", "## Layers", "", "| Layer | GDS number |", "|---|---|",
            *(f"| `{k}` | {a}/{b} |" for k, (a, b) in BOOK["layers"].items()), "", "These are GF180MCU's layer numbers, so a UF180 layout opens in its tools unchanged.", ""]
    return "\n".join(out)


if __name__ == "__main__":
    DOC.write_text(page(), encoding="utf-8")

# UF180 3.3 V Design Rules

> **Preview, version 0.1-draft.** Universal Foundries cannot make chips yet. Made from [`uf180/rules.json`](../uf180/rules.json) by `tools/make_docs.py`; edit that file, not this page.

Lengths are in µm and areas in µm². The last column names the GF180MCU rules each one covers, with their values.

| Rule | Limit | What it means | GF180MCU |
|---|---|---|---|
| `grid` | at least 0.005 | Every corner sits on this grid, and every edge is horizontal or vertical | OFFGRID 0.005 |
| `active.width` | at least 0.22 | Active width | DF.1a_LV 0.22, DF.2a_LV 0.22 |
| `active.space` | at least 0.28 | Active spacing. N and P active may not touch | DF.3a_LV 0.28 |
| `active.area` | at least 0.2025 | Smallest active area | DF.9 0.2025 |
| `active.hole` | at least 0.26 | Smallest area enclosed by active | DF.10 0.26 |
| `nwell.width` | at least 0.86 | N-well width | NW.1a_LV 0.86 |
| `nwell.space` | at least 1.4 | N-well spacing, always as if at different voltages | NW.2a_LV 0.6, NW.2b_LV 1.4 |
| `nwell.over_p_active` | at least 0.43 | N-well beyond P active | DF.4c_LV 0.43 |
| `nwell.over_n_tap` | at least 0.12 | N-well beyond N tap | DF.4d_LV 0.12 |
| `nwell.to_n_active` | at least 0.43 | N-well to N active outside it | DF.16_LV 0.43 |
| `nwell.to_p_tap` | at least 0.12 | N-well to P tap outside it | DF.17_LV 0.12 |
| `tap.distance` | at most 10 | Farthest any transistor active may be from a tap in the same well | DF.13_LV 20, DF.14_LV 20 |
| `gate.length` | at least 0.28 | Gate length. Gates are plain rectangles | PL.2_LV 0.28 |
| `gate.source_drain` | at least 0.24 | Active beyond the gate on both sides | DF.6_LV 0.24 |
| `gate.end_cap` | at least 0.22 | Poly beyond active at both ends of the gate. No other poly edge may run level with an active edge, within this distance | PL.4_LV 0.22 |
| `poly.width` | at least 0.18 | Poly width | PL.1_LV 0.18 |
| `poly.space` | at least 0.24 | Poly spacing | PL.3a 0.24 |
| `poly.to_active` | at least 0.1 | Poly outside active to active | PL.5a_LV 0.1, PL.5b_LV 0.1 |
| `implant.width` | at least 0.4 | N+ and P+ width | NP.1 0.4, PP.1 0.4 |
| `implant.space` | at least 0.4 | N+ to N+, and P+ to P+. N+ and P+ may touch but not overlap | NP.2 0.4, PP.2 0.4 |
| `implant.area` | at least 0.35 | Smallest N+ or P+ area | NP.8a 0.35, PP.8a 0.35 |
| `implant.hole` | at least 0.35 | Smallest area enclosed by N+ or P+ | NP.8b 0.35, PP.8b 0.35 |
| `implant.over_active` | at least 0.16 | N+ or P+ beyond its active | NP.5b 0.16, PP.5b 0.16, NP.5di 0.16, NP.5dii 0.02, PP.5di 0.02, PP.5dii 0.16 |
| `implant.over_gate` | at least 0.23 | N+ or P+ beyond its gates | NP.5a 0.23, PP.5a 0.23 |
| `implant.to_other_active` | at least 0.16 | N+ to P active, and P+ to N active | NP.3a 0.16, NP.3ci 0.16, NP.3cii 0.08, PP.3a 0.16, PP.3ci 0.08, PP.3cii 0.16 |
| `implant.to_other_gate` | at least 0.32 | How far along a gate's poly the other implant is kept away | NP.12 0.32, PP.12 0.32 |
| `contact.size` | exactly 0.22 | Contact size, exactly | CO.1 0.22 |
| `contact.space` | at least 0.25 | Contact spacing | CO.2a 0.25 |
| `contact.array_space` | at least 0.28 | Contact spacing in arrays of 4 by 4 or more | CO.2b 0.28 |
| `contact.poly_around` | at least 0.07 | Poly around a contact | CO.3 0.07 |
| `contact.active_around` | at least 0.07 | Active around a contact | CO.4 0.07 |
| `contact.to_gate` | at least 0.15 | Contact on active to poly | CO.7 0.15 |
| `contact.to_active` | at least 0.17 | Contact on poly to active | CO.8 0.17 |
| `contact.metal_side` | at least 0.005 | Metal 1 around a contact, on two opposite sides | CO.6 0.005 |
| `contact.metal_end` | at least 0.06 | Metal 1 around a contact, on the other two sides | CO.6a 0.06, CO.6b 0.06 |
| `via.size` | exactly 0.26 | Via size, exactly | V1.1 0.26, V2.1 0.26, V3.1 0.26, V4.1 0.26 |
| `via.space` | at least 0.26 | Via spacing | V1.2a 0.26, V2.2a 0.26, V3.2a 0.26, V4.2a 0.26 |
| `via.array_space` | at least 0.36 | Via spacing in arrays of 4 by 4 or more | V1.2b 0.36, V2.2b 0.36, V3.2b 0.36, V4.2b 0.36 |
| `via.metal1_side` | at least 0 | Metal 1 around a via, on two opposite sides | V1.3a 0 |
| `via.metal_side` | at least 0.01 | Other metals around a via, on two opposite sides | V1.4a 0.01, V2.3b 0.01, V2.4a 0.01, V3.3b 0.01, V3.4a 0.01, V4.3b 0.01, V4.4a 0.01 |
| `via.metal_end` | at least 0.06 | Any metal around a via, on the other two sides | V1.3c 0.06, V1.3d 0.06, V1.4b 0.06, V1.4c 0.06, V2.3c 0.06, V2.4b 0.06, V3.3c 0.06, V3.4b 0.06, V4.3c 0.06, V4.4b 0.06 |
| `metal1.width` | at least 0.23 | Metal 1 width | M1.1 0.23 |
| `metal1.space` | at least 0.23 | Metal 1 spacing | M1.2a 0.23 |
| `metal.width` | at least 0.28 | Metal 2, 3 and 4 width | M2.1 0.28, M3.1 0.28, M4.1 0.28 |
| `metal.space` | at least 0.28 | Metal 2, 3 and 4 spacing | M2.2a 0.28, M3.2a 0.28, M4.2a 0.28 |
| `metal.wide_space` | at least 0.3 | Spacing to metal 1 to 4 wider than 10 um both ways | M1.2b 0.3, M2.2b 0.3, M3.2b 0.3, M4.2b 0.3 |
| `metal.area` | at least 0.1444 | Smallest metal 1 to 4 area | M1.3 0.1444, M2.3 0.1444, M3.3 0.1444, M4.3 0.1444 |
| `metal5.width` | at least 0.44 | Metal 5 width | MT.1 0.44, M5.1 0.28 |
| `metal5.space` | at least 0.46 | Metal 5 spacing | MT.2a 0.46, M5.2a 0.28 |
| `metal5.wide_space` | at least 0.6 | Spacing to metal 5 wider than 10 um both ways | MT.2b 0.6, M5.2b 0.3 |
| `metal5.area` | at least 0.5625 | Smallest metal 5 area | MT.4 0.5625, M5.3 0.1444 |

## Not covered yet

- Metal density and antenna rules, which need a whole chip
- Pads, resistors, capacitors, protection devices, deep N-well and every voltage except 3.3 V. Their layers are rejected

## Layers

| Layer | GDS number |
|---|---|
| `active` | 22/0 |
| `nwell` | 21/0 |
| `poly` | 30/0 |
| `pplus` | 31/0 |
| `nplus` | 32/0 |
| `contact` | 33/0 |
| `metal1` | 34/0 |
| `via1` | 35/0 |
| `metal2` | 36/0 |
| `via2` | 38/0 |
| `metal3` | 42/0 |
| `via3` | 40/0 |
| `metal4` | 46/0 |
| `via4` | 41/0 |
| `metal5` | 81/0 |
| `metal1_label` | 34/10 |
| `metal2_label` | 36/10 |
| `metal3_label` | 42/10 |
| `metal4_label` | 46/10 |
| `metal5_label` | 81/10 |
| `outline` | 0/0 |

These are GF180MCU's layer numbers, so a UF180 layout opens in its tools unchanged.

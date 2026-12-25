# UF180

**UF180 will be the open design kit for [Universal Foundries'](https://github.com/universalfoundries/universalfoundries) planned 180 nm process.**

> **This is an early preview.** Universal Foundries cannot make chips yet. The numbers here are targets, not measurements from our own wafers. GlobalFoundries and SkyWater are not involved.

## The idea

**A 3.3 V layout that passes UF180's rules should also pass GF180MCU's.** So you could design for UF180 now, and have the chip made on a GF180MCU shuttle until our own fab exists.

This covers the layout rules below. A real chip also needs pads, density and antenna checks, which UF180 does not have yet.

## What works today

| Part | Status |
|---|---|
| [3.3 V design rules](docs/rules.md) | First draft |
| Rule checker, in Python | Works on small layouts |
| Comparison with GF180MCU's own checker | See below |
| [Simulated 3.3 V transistors](physics/README.md) | Turn-on and breakdown voltages are close to target. But the simulator came close on only one of the two real processes we tested, so do not trust these yet |
| Transistor models for circuit design, logic cells, tool setup files | Not started. See the [plan](docs/scope.md) |

## Try it

```bash
pip install klayout
python3 -m uf180.example inverter.gds   # draw a small inverter
python3 -m uf180.drc inverter.gds       # check it
python3 -m unittest tests.test_rules
```

## How we test the promise

[`tools/fuzz_against_gf180mcu.py`](tools/fuzz_against_gf180mcu.py) damages the example inverter at random, and sends every copy UF180 passes to GF180MCU's rule deck. If the deck finds anything wrong, our promise is broken.

**Latest result (25 December 2026):** 240,000 damaged layouts. UF180 passed 38,020 of them, and GF180MCU's deck rejected none of those. The layouts UF180 rejected broke 123 different GF180MCU rules, so the damage was varied.

Earlier runs did find problems: two gaps in our rules and a bug in our checker, all now fixed.

This is good evidence, not proof. All the layouts start from one small cell, and we test against one version of GF180MCU's rules.

To run it you need KLayout and GF180MCU's rule files:

```bash
git clone https://github.com/wafer-space/gf180mcu
git -C gf180mcu checkout ac7d8696de96a4d708e768b607ae37f02207a354
export KLAYOUT=/path/to/klayout
python3 tools/fuzz_against_gf180mcu.py gf180mcu/gf180mcuD/libs.tech/klayout/tech/drc/rule_decks 20000
```

## License

Apache 2.0. See [NOTICE](NOTICE) for what we built on.

Most of this repository was written by AI and has not been checked by a process or design-kit engineer. If you see a mistake, please open an issue.

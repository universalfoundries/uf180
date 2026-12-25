# Simulating Our 3.3 V Transistors

> **Everything here is simulated.** The recipe has never been run on a wafer, and no process engineer has checked it. It was written by AI. Do not use it to make chips.

**The question:** could a simple recipe give 3.3 V transistors close to GF180MCU's? If so, designs made for one should behave much the same on the other.

## What we found

At the shortest gate, 0.28 µm:

| | | Target | Simulated |
|---|---|---:|---:|
| **NMOS** | Turns on at | 0.63 V | 0.62 V |
| | Current when fully on, µA/µm | 510 | 550 |
| | Breaks down at | 7 V | 6.9 V |
| | Leakage when off, pA/µm | – | 0.2 |
| **PMOS** | Turns on at | −0.73 V | −0.71 V |
| | Current when fully on, µA/µm | 250 | 210 |
| | Breaks down at | 6.5 V | 6.8 V |
| | Leakage when off, pA/µm | – | 0.01 |

**Do not trust these to better than about 0.15 V, or 45% for current.** That is how far off the same simulator was on a real transistor, below.

- **The turn-on voltages match because we chose two implant doses to make them match.** The currents were not tuned.
- **Our first recipe would have failed.** Its deep source and drain came from a process with a spacer three times wider. Once we modeled how dopants spread at high doping, boron crept under the gate and the PMOS shorted out. We now use shallower implants from published 0.18–0.25 µm processes.
- **PMOS is still the risk.** If implant damage were four times as strong as we think, its leakage would rise from 0.01 to about 1,000 pA/µm:

| At 0.28 µm | No damage effect | Our estimate | Four times stronger |
|---|---:|---:|---:|
| NMOS turns on at | 0.65 V | 0.62 V | 0.56 V |
| PMOS turns on at | −0.72 V | −0.71 V | −0.53 V |
| NMOS breaks down at | 6.6 V | 6.9 V | 7.1 V |
| PMOS breaks down at | 7.1 V | 6.8 V | 7.2 V |

## Testing it on a real transistor

Berkeley published [the full recipe and measurements](https://nanolab.berkeley.edu/public/process/baseline/reports/baselinerptIV.pdf) for its 0.35 µm baseline, run 161. We simulated that recipe without tuning anything to fit. For a 0.4 µm gate:

| | NMOS measured | Simulated | PMOS measured | Simulated |
|---|---:|---:|---:|---:|
| Turns on at, V | 0.67 | 0.77 | −0.57 | −0.60 |
| Source and drain depth, µm | 0.25 | 0.21 | 0.26 | 0.29 |
| Current at a 3 V gate, µA/µm | 266 | 381 | 133 | 181 |
| The same with a 1 µm gate | 134 | 195 | 52 | 65 |
| Current at low drain voltage, µA/µm | 9.3 | 20.8 | 4.2 | 7.5 |

- **We overstate Berkeley's current by about 25–45%, and by about double at low drain voltage.** The error is similar in long transistors, so most of it is probably in the channel and not at its ends.
- **Part of it is Berkeley's gate.** Its doping was too light, which weakened the gate by a measured 12%. Allowing for that leaves us 7–24% too high at a 3 V gate, but puts the turn-on voltage 0.1 V further off. Berkeley's own simulations were too high as well.
- **Against GF180MCU's models we are not too high.** For a 10 µm gate we get 29 and 6.7 µA/µm, and its models give 35 and 6.8. So one comparison says we are high, and the other says about right or low.
- **This test led to two changes:** spreading that speeds up at high doping, and [published speed limits](https://www.chu.berkeley.edu/wp-content/uploads/2020/01/Chenming-Hu_ch6-1.pdf) for carriers at the surface.

Berkeley's currents are read from its plots by eye. Run `python3 -m physics.berkeley` to repeat this.

Targets are GF180MCU's published typical values. We measured its public models with the same method, and got 0.63 V and 507 µA/µm for NMOS, and −0.72 V and 250 for PMOS.

## How it works

1. **[`recipe.json`](recipe.json)** lists the implants, anneals and oxide thickness. Each has a source: a published process, our simulation, or a guess. The implants from patents are used here only for simulation, and we have not done a legal check.
2. **[`implant.py`](implant.py)** finds where the implanted atoms stop, using [lindhard](https://github.com/2AMLogic/lindhard).
3. **[`doping.py`](doping.py)** spreads them out during the anneals. **[`damage.py`](damage.py)** adds the extra spreading from implant damage.
4. **[`transistor.py`](transistor.py)** finds the current in two dimensions, using [DEVSIM](https://devsim.org).
5. **[`breakdown.py`](breakdown.py)** finds the voltage where the drain gives way.
6. **[`berkeley.py`](berkeley.py)** tests all of it on Berkeley's transistor.

```bash
pip install numpy devsim scipy-openblas32
python3 -m physics.transistor          # the two transistors above
python3 -m physics.transistor --save   # every gate length, into results.json
```

The first simulation takes under a minute on a fast desktop. You need lindhard only if you change an implant's atom, energy or oxide.

## What we checked

- **Implant depth.** lindhard's usual settings put boron 24–36% too deep, by its own tests. We use other settings, which its authors found within 3% of six measurements from 1 to 20 keV. We have no check for phosphorus, arsenic, or our deeper boron.
- **Spreading from damage.** The model and its numbers come from [Stolk and others (1997)](https://doi.org/10.1063/1.364452). We set its strength from one measurement in that paper, then predicted another. For boron at 800 °C, we get about 75 nm of movement. They measured about 70.
- **Breakdown.** For plain junctions, our method lands within about 30% of the usual textbook fit.
- **Grid.** A finer grid changes currents by less than 1% and breakdown by less than 0.1 V.

## What is missing

- **The parasitic bipolar transistor.** It can lower breakdown, above all in short NMOS and when the gate is on. So treat our breakdown voltages as upper estimates.
- **Uneven damage.** We assume it acts equally under the gate and beside it. A two-dimensional process simulator would do better, but only measurements would tell us if it was right.
- **Contact resistance, quantum effects and gate depletion.** Most of these lower the current.
- **Boron passing through the gate oxide,** dopant lost into the oxide (which could explain part of our turn-on error), and the oxide's own lifetime.
- **Slow and fast versions,** temperature, noise and capacitance.

**These results are not a model you can design with.** For that, use GF180MCU's published 3.3 V models for now.

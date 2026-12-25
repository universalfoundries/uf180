# Simulating Our 3.3 V Transistors

> **Everything here is simulated.** The recipe has never been run on a wafer, and no process engineer has checked it. It was written by AI. Do not use it to make chips.

**The question:** could a simple recipe give 3.3 V transistors close to GF180MCU's? If so, designs made for one should behave much the same on the other.

## What we found

At the shortest gate, 0.28 µm:

| | | Target | Simulated |
|---|---|---:|---:|
| **NMOS** | Turns on at | 0.63 V | 0.63 V |
| | Current when fully on, µA/µm | 510 | 480–670 |
| | Breaks down at | 7 V | 6.8 V |
| | Leakage when off, pA/µm | – | 0.2 |
| **PMOS** | Turns on at | −0.73 V | −0.74 V |
| | Current when fully on, µA/µm | 250 | 200–220 |
| | Breaks down at | 6.5 V | 6.5 V |
| | Leakage when off, pA/µm | – | 0.01 |

- **The turn-on voltages match because we chose two implant doses to make them match.** That shows such doses exist. It does not predict what a real wafer would do.
- **We changed the drain to stop it breaking down too early.** With the implants Berkeley used beside the gate, breakdown was only 6.1 V for NMOS and 6.2 V for PMOS. Five times lighter implants there raised both.
- **The currents were not tuned.** They depend on how fast carriers can move under the gate at high field, which we do not know well. The high end uses the usual top speeds for bulk silicon. The low end uses 6.5 million cm/s, our guess at a slow surface.
- **Long transistors, where top speed matters little, agree better.** At 10 µm we get 29 and 6.8 µA/µm. GF180MCU's models give 35 and 6.8.
- **Implant damage matters, but not hugely.** It makes boron and phosphorus spread faster during the first anneals. Here is what happens if that effect is absent, or four times as strong as we think:

| At 0.28 µm | No effect | Our estimate | Four times stronger |
|---|---:|---:|---:|
| NMOS turns on at | 0.66 V | 0.63 V | 0.56 V |
| PMOS turns on at | −0.76 V | −0.74 V | −0.66 V |
| NMOS breaks down at | 6.7 V | 6.8 V | 6.9 V |
| PMOS breaks down at | 6.3 V | 6.5 V | 6.8 V |

- **Implant doses need tight control.** A 5% error in the last dose moves the turn-on voltage by about 0.02 V.

Targets are GF180MCU's published typical values. We measured its public models with the same method, and got 0.63 V and 507 µA/µm for NMOS, and −0.72 V and 250 for PMOS.

## How it works

1. **[`recipe.json`](recipe.json)** lists the implants, anneals and oxide thickness. Each has a source: [Berkeley's published process](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2012/EECS-2012-118.html), our simulation, or a guess.
2. **[`implant.py`](implant.py)** finds where the implanted atoms stop, using [lindhard](https://github.com/2AMLogic/lindhard).
3. **[`doping.py`](doping.py)** spreads them out during the anneals. **[`damage.py`](damage.py)** adds the extra spreading from implant damage.
4. **[`transistor.py`](transistor.py)** finds the current in two dimensions, using [DEVSIM](https://devsim.org).
5. **[`breakdown.py`](breakdown.py)** finds the voltage where the drain gives way.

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
- **Boron passing through the gate oxide,** dopant lost into it, and the oxide's own lifetime.
- **Slow and fast versions,** temperature, noise and capacitance.

**These results are not a model you can design with.** For that, use GF180MCU's published 3.3 V models for now.

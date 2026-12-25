# Simulating Our 3.3 V Transistors

> **Everything here is simulated.** The recipe has never been run on a wafer, and no process engineer has checked it. It was written by AI. Do not use it to make chips.

**The question:** could a simple recipe give 3.3 V transistors close to GF180MCU's? If so, designs made for one should behave much the same on the other.

## What we found

At the shortest gate, 0.28 µm:

| | | Target | Simulated |
|---|---|---:|---:|
| **NMOS** | Turns on at | 0.63 V | 0.63 V |
| | Current when fully on, µA/µm | 510 | 510–720 |
| | Leakage when off, pA/µm | – | 0.2 |
| **PMOS** | Turns on at | −0.73 V | −0.72 V |
| | Current when fully on, µA/µm | 250 | 210–230 |
| | Leakage when off, pA/µm | – | 0.01 |

- **The turn-on voltages match because we chose two implant doses to make them match.** That shows such doses exist. It does not predict what a real wafer would do.
- **The currents were not tuned, so they are the real test.** They depend on how fast carriers can move under the gate at high field, which we do not know well. The high end uses the usual top speeds for bulk silicon. The low end uses 6.5 million cm/s, our guess at a slow surface.
- **Long transistors, where top speed matters little, agree better.** At 10 µm we get 30 and 6.9 µA/µm. GF180MCU's models give 35 and 6.8.
- **Shorter gates still work in simulation.** At 0.22 µm the NMOS turns on only 0.03 V earlier, though it leaks 15 times more. We have not simulated breakdown, which could rule them out.
- **Implant doses need tight control.** A 5% error in the last dose moves the turn-on voltage by about 0.02 V.

Targets are GF180MCU's published typical values. We measured its public models with the same method, and got 0.63 V and 507 µA/µm for NMOS, and −0.72 V and 250 for PMOS.

## How it works

1. **[`recipe.json`](recipe.json)** lists the implants, anneals and oxide thickness. Each has a source: [Berkeley's published process](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2012/EECS-2012-118.html), our simulation, or a guess.
2. **[`implant.py`](implant.py)** finds where the implanted atoms stop, using [lindhard](https://github.com/2AMLogic/lindhard).
3. **[`doping.py`](doping.py)** spreads them out during the anneals.
4. **[`transistor.py`](transistor.py)** finds the current in two dimensions, using [DEVSIM](https://devsim.org).

```bash
pip install numpy devsim
python3 -m physics.transistor          # the two transistors above
python3 -m physics.transistor --save   # every gate length, into results.json
```

The first simulation takes about half a minute on a fast desktop. On Linux, DEVSIM also needs a maths library: `sudo apt-get install libopenblas0 liblapack3`. You need lindhard only if you change an implant's atom, energy or oxide.

## What we checked

- **Implant depth.** lindhard's usual settings put boron 24–36% too deep, by its own tests. We use other settings, which its authors found within 3% of six measurements from 1 to 20 keV. We have no check for phosphorus, arsenic, or our deeper boron.
- **Grid.** Halving the grid spacing changes currents by less than 1%.

## What is missing

- **Extra spreading from implant damage.** Real junctions will be deeper than ours, boron most of all. This could change short transistors a lot, so it is the next thing to add.
- **Breakdown.** We cannot yet say these survive 3.3 V with margin. GF180MCU's targets are 7 V for NMOS and 6.5 V for PMOS.
- **Contact resistance, quantum effects and gate depletion.** Most of these lower the current.
- **Boron passing through the gate oxide,** and dopant lost into it.
- **Slow and fast versions,** temperature, noise and capacitance.

**These results are not a model you can design with.** For that, use GF180MCU's published 3.3 V models for now.

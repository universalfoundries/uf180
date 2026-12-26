# What UF180 Will Cover

> **Draft, open to comment.** Plans here may change.

## What we take from each

| From | What | Why |
|---|---|---|
| GF180MCU | 3.3 V transistors, wiring rules, layer numbers, resistors, protection devices | Closest to our planned process, and gives a way to make chips now |
| SKY130 | How it organizes its files, and its approach to 1.8 V cells and 20 V transistors | GF180MCU's public kit has no 1.8 V transistors |
| Ours | [Process steps](https://github.com/universalfoundries/universalfoundries/blob/main/docs/process-flow.md), and later measurements | So people can see how the process works, not just use it |

We cannot simply mix their numbers. SKY130's 1.8 V transistors are shorter than ours will be, and use a different kind of PMOS gate, so its models would not describe ours.

## Devices

| Device | Shortest gate, µm | Version | Where its numbers come from | Label |
|---|---:|---|---|---|
| 3.3 V NMOS and PMOS | 0.28 | 0.1 | GF180MCU's published models | Target |
| Resistors, diodes, capacitors | – | 0.1 | GF180MCU's published models | Target |
| 1.8 V NMOS and PMOS | 0.18 | 0.2 | Not simulation alone: [our simulator failed](../physics/README.md) on a real 0.18 µm process | None yet |
| 5 and 6 V NMOS and PMOS | 0.50–0.70 | 0.2 | GF180MCU's published models, except the turn-on voltage | Target |
| 10 V NMOS and PMOS | 0.60 | 0.2 | GF180MCU's published values, except the turn-on voltage | Target |
| 3.3 V gate with a stretched drain, 5–10 V | To be found | Experiment | Simulation, then test chips | None yet |
| 20 V transistors | To be found | Later | SKY130 as a guide | None yet |

**One turn-on voltage for 5, 6 and 10 V.** These transistors share a well and a gate oxide, so we aim for 0.77 V for all the NMOS and −0.92 V for all the PMOS. GF180MCU uses a different value for each. So above 3.3 V, a design made for one will not behave quite the same on the other. [Why](https://github.com/universalfoundries/universalfoundries/blob/main/docs/first-experiment.md#what-we-learned-before-spending-anything).

Every number will be labeled **target**, **simulated** or **measured on our wafers**. Nothing gets the last label until we have wafers.

## Version 0.1

**Goal:** take a small 3.3 V digital design from source code to a finished layout with free tools.

- [x] Draft 3.3 V design rules, compared with GF180MCU's
- [x] A first [simulation](../physics/README.md) of our own 3.3 V transistors
- [ ] 3.3 V transistor models, with slow and fast versions
- [ ] About 30 logic cells, drawn for 3.3 V transistors
- [ ] Setup files for KLayout, Magic, Netgen, ngspice, Yosys and OpenROAD
- [ ] One example design that passes every check

**Why new cells:** GF180MCU's public logic cells use 5 V transistors, which are slow at 3.3 V.

**Left out at first:** memory, pads, 1.8 V, higher voltages, and any promise about speed or yield.

## How the rules stay simple

- **One value per rule.** Where GF180MCU has several cases, we take the strictest.
- **Straight shapes only.** Every edge is horizontal or vertical, and every gate is a rectangle.
- **N and P areas may not touch,** which removes a whole family of special cases.
- **Anything unknown is rejected,** including layers for devices we do not support yet.

This costs some area. For example, ties to power and ground can sit 0.07 µm closer to the transistors under GF180MCU's rules in some layouts.

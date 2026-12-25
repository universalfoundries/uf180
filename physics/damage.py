# SPDX-License-Identifier: Apache-2.0
"""Extra spreading caused by implant damage ("transient enhanced diffusion").

Each implanted ion leaves about one spare silicon atom behind. These gather in clusters, which then dissolve
over seconds to hours. Until they are gone, boron and phosphorus spread hundreds to thousands of times faster.

The model and its numbers come from Stolk et al., J. Appl. Phys. 81, 6031 (1997), section VII B:
- spare atoms during that time: about 4000 times the normal number at 800 C and 400 at 1000 C
- time to dissolve: 42 s at 815 C for 5e13 ions per cm2 of 40 keV silicon (14600 s at 670 C),
  in proportion to the dose and to how deep the ions went
Measured spreading was weaker than those figures suggest. In the same paper, boron at 790 C showed a boost of
about 200 averaged over 10 minutes, against about 800 from this model. STRENGTH corrects for that.
"""

from __future__ import annotations

import math

BOLTZMANN = 8.617e-5
LIFETIME_EV, REFERENCE_S, REFERENCE_K = 3.57, 42.0, 815 + 273.15
REFERENCE_DOSE, REFERENCE_DEPTH_NM = 5e13, 62.0  # 40 keV silicon; the depth is from lindhard
BOOST_1000C, BOOST_800C = 400.0, 4000.0
MOST_CLUSTERED = 1e14  # per cm2. Above this, larger and more stable loops form instead
STRENGTH = 0.25
# How much of each dopant's movement needs spare silicon atoms. Arsenic also moves by vacancies.
USES_SPARE_ATOMS = {"B": 1.0, "P": 1.0, "As": 0.4}


def boost(kelvin: float) -> float:
    """How many times more spare atoms than normal, while clusters last."""
    ev = BOLTZMANN * math.log(BOOST_800C / BOOST_1000C) / (1 / 1073.15 - 1 / 1273.15)
    return BOOST_1000C * math.exp(ev / BOLTZMANN * (1 / kelvin - 1 / 1273.15))


def lifetime_s(kelvin: float, dose_times_depth: float) -> float:
    """Time for the clusters to dissolve. dose_times_depth is in ions per cm2 times nm."""
    relative = dose_times_depth / (REFERENCE_DOSE * REFERENCE_DEPTH_NM)
    return relative * REFERENCE_S * math.exp(LIFETIME_EV / BOLTZMANN * (1 / kelvin - 1 / REFERENCE_K))


def load(implants: list[tuple[float, float]]) -> float:
    """Total dose times depth for (dose per cm2, average depth in nm), limited to what clusters can hold."""
    dose = sum(d for d, _ in implants)
    return sum(d * x for d, x in implants) * min(1.0, MOST_CLUSTERED / dose) if dose else 0.0


def extra_spread_cm2(ion: str, diffusivity, dose_times_depth: float, celsius: float, seconds: float,
                     ramp_c_per_s: float, strength: float = STRENGTH) -> float:
    """Extra diffusivity times time from one anneal, counting the ramp up from 600 C."""
    left, total, now, step = 1.0, 0.0, 600.0, 1.0
    if dose_times_depth <= 0:
        return 0.0
    hold = 0.0
    while left > 0 and hold < seconds:
        kelvin = now + 273.15
        life = lifetime_s(kelvin, dose_times_depth)
        dt = min(step / ramp_c_per_s, left * life) if now < celsius else min(left * life, seconds - hold)
        total += USES_SPARE_ATOMS[ion] * strength * boost(kelvin) * diffusivity(ion, kelvin) * dt
        left -= dt / life
        if now < celsius:
            now = min(celsius, now + step)
        else:
            hold += dt
        if left < 1e-9:
            break
    return total

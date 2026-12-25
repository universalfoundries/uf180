# SPDX-License-Identifier: Apache-2.0
"""Find the voltage where the drain junction breaks down.

At high field, one carrier knocks others loose, and those do the same. Breakdown is where this keeps itself going:
the "ionization integral" along some field line reaches 1. We follow field lines through the simulated transistor.

Left out: the transistor's own parasitic bipolar transistor, which can lower breakdown, above all in short NMOS
and when the gate is on. So treat the result as an upper estimate. The gate oxide's own limit is not checked.

Rates: Van Overstraeten and de Man (1970) low-field values, as listed in arXiv:2211.16543, table 3.
"""

from __future__ import annotations

import numpy as np

ELECTRONS, HOLES = (7.03e5, 1.231e6), (1.582e6, 2.036e6)  # per cm, V per cm
STEP_CM = 5e-8


def rate(field: np.ndarray, carrier: tuple[float, float]) -> np.ndarray:
    return carrier[0] * np.exp(-carrier[1] / np.maximum(np.abs(field), 1e3))


def integral(field: np.ndarray, step_cm: float) -> float:
    """Ionization integral along one path, listed from low to high potential, which is the way electrons move."""
    n, p = rate(field, ELECTRONS), rate(field, HOLES)
    return float(np.sum(n * np.exp(-np.cumsum(n - p) * step_cm)) * step_cm)


class Map:
    """Potential on a grid of x and y positions in cm."""

    def __init__(self, x: np.ndarray, y: np.ndarray, potential: np.ndarray) -> None:
        self.x, self.x_at = np.unique(np.round(x, 12), return_inverse=True)
        self.y, self.y_at = np.unique(np.round(y, 12), return_inverse=True)
        grid = np.zeros((len(self.x), len(self.y)))
        if grid.size != len(potential):
            raise ValueError("the mesh is not a grid")
        grid[self.x_at, self.y_at] = potential
        self.up_x, self.up_y = np.gradient(grid, self.x, self.y)  # points to higher potential

    def slope(self, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        i = np.clip(np.searchsorted(self.x, x) - 1, 0, len(self.x) - 2)
        j = np.clip(np.searchsorted(self.y, y) - 1, 0, len(self.y) - 2)
        a = np.clip((x - self.x[i]) / (self.x[i + 1] - self.x[i]), 0, 1)
        b = np.clip((y - self.y[j]) / (self.y[j + 1] - self.y[j]), 0, 1)
        return tuple((1 - a) * (1 - b) * g[i, j] + a * (1 - b) * g[i + 1, j] + (1 - a) * b * g[i, j + 1] + a * b * g[i + 1, j + 1]
                     for g in (self.up_x, self.up_y))

    def worst(self) -> tuple[float, float, float]:
        """Largest integral over field lines through the strongest-field points, and where that line starts, in um."""
        size = np.hypot(self.up_x, self.up_y)
        # The strongest point in each row of the grid, so that we try the surface, the corner and the flat bottom
        i = np.argmax(size, axis=0)
        x0, y0 = self.x[i], self.y.copy()
        i2 = np.argmax(size, axis=1)
        x0, y0 = np.concatenate([x0, self.x]), np.concatenate([y0, self.y[i2]])
        lines = []
        for way in (-1, 1):
            x, y, out = x0.copy(), y0.copy(), []
            for _ in range(4000):
                gx, gy = self.slope(x, y)
                field = np.hypot(gx, gy)
                inside = (x >= self.x[0]) & (x <= self.x[-1]) & (y >= 0) & (y <= self.y[-1])
                field = np.where(inside, field, 0.0)
                out.append(field)
                if field.max() < 5e4:
                    break
                x = x + way * STEP_CM * gx / np.maximum(field, 1.0) * inside
                y = y + way * STEP_CM * gy / np.maximum(field, 1.0) * inside
            lines.append(np.array(out))
        whole = np.concatenate([lines[0][:0:-1], lines[1]])
        n, p = rate(whole, ELECTRONS), rate(whole, HOLES)
        each = np.sum(n * np.exp(-np.cumsum(n - p, axis=0) * STEP_CM), axis=0) * STEP_CM
        k = int(np.argmax(each))
        return float(each[k]), float(x0[k] * 1e4), float(y0[k] * 1e4)


def flat_junction_volts(doping: float) -> float:
    """Breakdown of a plain one-sided junction, to compare with textbooks."""
    slope = 1.602e-19 * doping / (11.7 * 8.854e-14)
    low, high = 1e5, 2e6
    for _ in range(50):
        peak = (low + high) / 2
        depth = np.linspace(0, peak / slope, 4001)
        if integral(peak - slope * depth, depth[1]) > 1:
            high = peak
        else:
            low = peak
    return peak * peak / slope / 2

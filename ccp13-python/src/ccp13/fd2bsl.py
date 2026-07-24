"""Python implementation of FD2BSL."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import UnivariateSpline

from .exceptions import ConfigurationError
from .geometry import reciprocal_radius
from .models import BSLDataset, IntensityTable


@dataclass(slots=True)
class FD2BSLConfig:
    pixels: int = 128
    rasters: int | None = None
    resolution_min: float = 0.0
    resolution_max: float | None = None
    sigma_cutoff: float = 1.5
    output_sigma: bool = False
    radius_min: float = 0.0
    radius_max: float | None = None
    tension: float = 1.0


def fd2bsl(table: IntensityTable, config: FD2BSLConfig) -> BSLDataset:
    """Interpolate integrated intensities onto one raster per layer line."""

    if config.pixels < 2:
        raise ConfigurationError("pixels must be at least two")
    if not len(table):
        raise ConfigurationError("intensity table is empty")
    dstar = reciprocal_radius(
        table.cell, table.h, table.k, table.layer, table.radius, table.mode
    )
    dmax = float(np.max(dstar)) if config.resolution_max is None else config.resolution_max
    rmax = float(np.max(table.radius)) if config.radius_max is None else config.radius_max
    if rmax <= config.radius_min:
        raise ConfigurationError("radius_max must exceed radius_min")

    layers = np.arange(int(table.layer.min()), int(table.layer.max()) + 1)
    if config.rasters is not None:
        layers = layers[: config.rasters]
    grid = np.linspace(config.radius_min, rmax, config.pixels)
    output = np.zeros((len(layers), config.pixels), dtype=np.float32)

    valid = (
        (table.sigma > 0)
        & (table.intensity > 0)
        & (table.intensity / table.sigma > config.sigma_cutoff)
        & (dstar > config.resolution_min)
        & (dstar < dmax)
    )
    for row, layer in enumerate(layers):
        selected = np.flatnonzero(valid & (table.layer == layer))
        if not selected.size:
            continue
        x = table.radius[selected]
        y = (
            np.sqrt(table.sigma[selected] ** 2 / np.maximum(table.multiplicity[selected], 1))
            if config.output_sigma
            else table.intensity[selected] / np.maximum(table.multiplicity[selected], 1)
        )
        order = np.argsort(x)
        x, y = x[order], y[order]
        unique, inverse = np.unique(x, return_inverse=True)
        if unique.size != x.size:
            totals = np.bincount(inverse, weights=y)
            counts = np.bincount(inverse)
            x, y = unique, totals / counts
        inside = (grid >= x[0]) & (grid <= x[-1])
        if x.size == 1:
            output[row, np.argmin(np.abs(grid - x[0]))] = np.float32(y[0])
        elif x.size == 2:
            output[row, inside] = np.interp(grid[inside], x, y).astype(np.float32)
        else:
            spline = UnivariateSpline(x, y, s=0, k=min(3, x.size - 1))
            output[row, inside] = spline(grid[inside]).astype(np.float32)

    return BSLDataset(
        output,
        "FD2BSL Python output",
        f"R={config.radius_min:.9g} step={(rmax-config.radius_min)/(config.pixels-1):.9g}",
        {"layers": layers.tolist(), "radius": grid.tolist()},
    )


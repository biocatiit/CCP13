"""Python implementation of FDSCALE."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
from numpy.typing import NDArray

from .exceptions import ConfigurationError, NumericalError
from .geometry import reciprocal_radius
from .models import IntensityTable


@dataclass(slots=True)
class FDScaleConfig:
    method: str = "common"
    bins: int = 1
    resolution_min: float = 0.0
    resolution_max: float | None = None
    sigma_scale: float = 3.0
    sigma_output: float = 1.5
    merge: bool = False


@dataclass(slots=True)
class ScaleResult:
    tables: list[IntensityTable]
    scale_factors: NDArray[np.float64]
    temperature_factors: NDArray[np.float64]
    scale_errors: NDArray[np.float64]
    temperature_errors: NDArray[np.float64]
    rsym: float | None = None
    merged: IntensityTable | None = None


def _valid(table: IntensityTable, dstar: NDArray[np.float64], cfg: FDScaleConfig) -> NDArray[np.bool_]:
    upper = np.inf if cfg.resolution_max is None else cfg.resolution_max
    return (
        (table.sigma > 0)
        & (dstar >= cfg.resolution_min)
        & (dstar <= upper)
        & (table.intensity / table.sigma >= cfg.sigma_scale)
    )


def _matches(a: IntensityTable, ai: int, b: IntensityTable) -> NDArray[np.int64]:
    tolerance = max(a.delta_r, b.delta_r) / 2 if a.mode == "bragg" else min(
        value for value in (a.delta_r, b.delta_r) if value > 0
    ) / 2 if a.delta_r > 0 and b.delta_r > 0 else 1e-8
    return np.flatnonzero(
        (b.layer == a.layer[ai]) & (np.abs(b.radius - a.radius[ai]) < tolerance)
    )


def fdscale(tables: Sequence[IntensityTable], config: FDScaleConfig) -> ScaleResult:
    """Scale compatible intensity tables and optionally merge reflections."""

    if not tables:
        raise ConfigurationError("at least one intensity table is required")
    if config.bins < 1 or config.bins > 20:
        raise ConfigurationError("bins must be between 1 and 20")
    mode = config.method.lower()
    if mode not in {"common", "sums", "rsym"}:
        raise ConfigurationError("method must be common, sums, or rsym")
    if any(table.mode != tables[0].mode for table in tables):
        raise ConfigurationError("all inputs must have the same data mode")

    dstars = [
        reciprocal_radius(t.cell, t.h, t.k, t.layer, t.radius, t.mode) for t in tables
    ]
    if config.resolution_max is None:
        upper = max(float(d.max()) for d in dstars)
        config = FDScaleConfig(
            mode, config.bins, config.resolution_min, upper,
            config.sigma_scale, config.sigma_output, config.merge
        )
    assert config.resolution_max is not None
    valid = [_valid(t, d, config) for t, d in zip(tables, dstars, strict=True)]
    count = len(tables)
    factors = np.ones(count)
    temperatures = np.zeros(count)
    factor_errors = np.zeros(count)
    temperature_errors = np.zeros(count)
    rsym: float | None = None

    if mode == "sums":
        edges = np.linspace(config.resolution_min, config.resolution_max, config.bins + 1)
        means = np.full((count, config.bins), np.nan)
        errors = np.full_like(means, np.nan)
        for file_index, (table, dstar, keep) in enumerate(zip(tables, dstars, valid, strict=True)):
            bins = np.clip(np.digitize(dstar, edges) - 1, 0, config.bins - 1)
            for bin_index in range(config.bins):
                idx = keep & (bins == bin_index)
                if np.any(idx):
                    means[file_index, bin_index] = np.mean(table.intensity[idx])
                    errors[file_index, bin_index] = np.sqrt(np.mean(table.sigma[idx] ** 2))
        for file_index in range(1, count):
            ok = np.isfinite(means[0]) & np.isfinite(means[file_index]) & (means[file_index] > 0)
            if not np.any(ok):
                raise NumericalError(f"no shared resolution bins for input {file_index + 1}")
            if np.count_nonzero(ok) == 1:
                factors[file_index] = means[0, ok][0] / means[file_index, ok][0]
            else:
                centers = (edges[:-1] + edges[1:]) / 2
                y = np.log(means[0, ok] / means[file_index, ok])
                design = np.column_stack((np.ones(np.count_nonzero(ok)), centers[ok] ** 2 / 2))
                solution, _, _, _ = np.linalg.lstsq(design, y, rcond=None)
                factors[file_index] = np.exp(solution[0])
                temperatures[file_index] = solution[1]
    else:
        numerator = denominator = 0.0
        rs_num = rs_den = 0.0
        for i, table in enumerate(tables):
            for raw_n in np.flatnonzero(valid[i]):
                n = int(raw_n)
                group: list[tuple[int, int]] = [(i, n)]
                for j in range(i + 1, count):
                    for m in _matches(table, n, tables[j]):
                        if valid[j][m]:
                            group.append((j, int(m)))
                if len(group) < 2:
                    continue
                values = np.array([tables[j].intensity[m] for j, m in group])
                if mode == "rsym":
                    mean = values.mean()
                    rs_num += np.abs(values - mean).sum()
                    rs_den += values.sum()
                for left in range(len(group) - 1):
                    i1, n1 = group[left]
                    for right in range(left + 1, len(group)):
                        i2, n2 = group[right]
                        a, b = tables[i1], tables[i2]
                        rel = a.sigma[n1] / a.intensity[n1] + b.sigma[n2] / b.intensity[n2]
                        gap = i2 - i1
                        numerator += gap * np.log(a.intensity[n1] / b.intensity[n2]) / rel**2
                        denominator += (gap / rel) ** 2
        if mode == "common":
            if denominator == 0:
                raise NumericalError("no common reflections passed the scale cutoff")
            step = np.exp(numerator / denominator)
            factors = step ** np.arange(count)
            factor_errors[:] = step / np.sqrt(denominator)
        elif rs_den:
            rsym = rs_num / rs_den

    scaled: list[IntensityTable] = []
    for index, (table, dstar) in enumerate(zip(tables, dstars, strict=True)):
        correction = factors[index] * np.exp(temperatures[index] * dstar**2 / 2)
        out = table.take(np.arange(len(table)))
        out.intensity = table.intensity * correction
        out.sigma = table.sigma * correction
        scaled.append(out)

    merged = _merge(scaled, config) if config.merge else None
    return ScaleResult(
        scaled, factors, temperatures, factor_errors, temperature_errors, rsym, merged
    )


def _merge(tables: Sequence[IntensityTable], config: FDScaleConfig) -> IntensityTable:
    used: set[tuple[int, int]] = set()
    output: list[list[float]] = []
    for i, table in enumerate(tables):
        for n in range(len(table)):
            if (i, n) in used or table.sigma[n] <= 0:
                continue
            group = [(i, n)]
            used.add((i, n))
            for j in range(i + 1, len(tables)):
                for m in _matches(table, n, tables[j]):
                    if (j, int(m)) not in used and tables[j].sigma[m] > 0:
                        group.append((j, int(m)))
                        used.add((j, int(m)))
            values = np.array([tables[j].intensity[m] for j, m in group])
            sigmas = np.array([tables[j].sigma[m] for j, m in group])
            weights = 1 / sigmas**2
            intensity = float(np.sum(values * weights) / np.sum(weights))
            sigma = float(1 / np.sqrt(np.sum(weights)))
            output.append([
                table.h[n], table.k[n], table.layer[n], table.radius[n],
                table.multiplicity[n], intensity, sigma
            ])
    data = np.asarray(output)
    if not data.size:
        return IntensityTable.empty()
    return IntensityTable(
        data[:, 0].astype(int), data[:, 1].astype(int), data[:, 2].astype(int),
        data[:, 3], data[:, 4].astype(int), data[:, 5], data[:, 6],
        tables[0].mode, tables[0].cell, tables[0].delta_r
    )

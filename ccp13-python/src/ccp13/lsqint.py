"""Headless Python implementation of the LSQINT integration workflow."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray
from scipy import ndimage, optimize

from .exceptions import ConfigurationError, NumericalError
from .models import BSLDataset, INVALID_PIXEL, IntensityTable


@dataclass(slots=True)
class Reflection:
    h: int
    k: int
    layer: int
    radius: float
    multiplicity: int = 1


@dataclass(slots=True)
class LSQINTConfig:
    mode: str = "bragg"
    cell: tuple[float, ...] = ()
    reflections: list[Reflection] = field(default_factory=list)
    radius_min: float | None = None
    radius_max: float | None = None
    layer_min: int | None = None
    layer_max: int | None = None
    radial_width: float = 1.5
    axial_width: float = 1.5
    profile_shape: float = 2.0
    background: str = "none"
    background_window: tuple[int, int] = (10, 10)
    background_passes: int = 2
    solver: str = "least_squares"
    maximum_entropy_iterations: int = 100
    nonnegative: bool = False
    set_negative_zero: bool = False
    calculate_image: bool = True
    refine: bool = False
    refinement_iterations: int = 20
    refinement_tolerance: float = 0.01
    delta_r: float = 0.0


@dataclass(slots=True)
class LSQINTResult:
    intensities: IntensityTable
    calculated: BSLDataset | None
    background: BSLDataset | None
    r_factor: float
    covariance: NDArray[np.float64]
    parameters: dict[str, float]
    log: list[str]


def _background(image: np.ndarray, mask: np.ndarray, config: LSQINTConfig) -> np.ndarray:
    mode = config.background.lower()
    if mode == "none":
        return np.zeros_like(image)
    filled = np.where(mask, np.nan, image)
    median = np.nanmedian(filled)
    filled = np.where(np.isfinite(filled), filled, median)
    xwid, ywid = config.background_window
    size = (2 * ywid + 1, 2 * xwid + 1)
    if mode in {"window", "roving"}:
        result = ndimage.percentile_filter(filled, percentile=25, size=size, mode="nearest")
        for _ in range(max(config.background_passes - 1, 0)):
            result = ndimage.percentile_filter(result, percentile=25, size=size, mode="nearest")
        return result
    if mode in {"lfit", "inclined"}:
        return ndimage.uniform_filter(filled, size=size, mode="nearest")
    if mode in {"global", "csym"}:
        # These terms are fitted simultaneously with peak profiles below.
        return np.zeros_like(image)
    raise ConfigurationError(f"unsupported background mode: {config.background}")


def _pixel_positions(dataset: BSLDataset, reflections: list[Reflection]) -> tuple[np.ndarray, np.ndarray]:
    metadata = dataset.metadata
    x_min = float(metadata.get("x_min", 0.0))
    x_step = float(metadata.get("x_step", 1.0))
    y_min = float(metadata.get("y_min", 0.0))
    y_step = float(metadata.get("y_step", 1.0))
    if x_step == 0 or y_step == 0:
        raise ConfigurationError("input reciprocal-coordinate steps cannot be zero")
    x = np.array([(item.radius - x_min) / x_step for item in reflections])
    y = np.array([(item.layer - y_min) / y_step for item in reflections])
    return x, y


def _profile_matrix(
    shape: tuple[int, int],
    x: np.ndarray,
    y: np.ndarray,
    radial_width: float,
    axial_width: float,
    exponent: float,
) -> np.ndarray:
    yy, xx = np.indices(shape, dtype=float)
    columns: list[np.ndarray] = []
    cutoff = 5.0
    for x0, y0 in zip(x, y, strict=True):
        scaled = ((xx - x0) / radial_width) ** 2 + ((yy - y0) / axial_width) ** 2
        profile = np.exp(-0.5 * np.power(scaled, max(exponent, 0.25) / 2))
        profile[scaled > cutoff**2] = 0
        total = profile.sum()
        columns.append((profile / total if total > 0 else profile).ravel())
    return np.column_stack(columns) if columns else np.empty((shape[0] * shape[1], 0))


def _solve(matrix: np.ndarray, observed: np.ndarray, config: LSQINTConfig) -> tuple[np.ndarray, np.ndarray]:
    if matrix.shape[1] == 0:
        raise ConfigurationError("no reflections are inside the selected limits")
    if config.solver == "least_squares":
        if config.nonnegative:
            solution = optimize.lsq_linear(matrix, observed, bounds=(0, np.inf)).x
        else:
            solution, _, _, _ = np.linalg.lstsq(matrix, observed, rcond=None)
    elif config.solver in {"maximum_entropy", "maxent"}:
        initial = np.maximum(np.linalg.lstsq(matrix, observed, rcond=None)[0], 1e-12)
        scale = max(float(np.linalg.norm(observed) ** 2), 1.0)

        def objective(values: np.ndarray) -> tuple[float, np.ndarray]:
            residual = matrix @ values - observed
            entropy = np.sum(values * np.log(np.maximum(values, 1e-30)))
            value = 0.5 * np.dot(residual, residual) / scale + 1e-4 * entropy
            gradient = matrix.T @ residual / scale + 1e-4 * (
                np.log(np.maximum(values, 1e-30)) + 1
            )
            return float(value), gradient

        fitted = optimize.minimize(
            objective,
            initial,
            jac=True,
            bounds=[(1e-30, None)] * len(initial),
            method="L-BFGS-B",
            options={"maxiter": config.maximum_entropy_iterations},
        )
        if not fitted.success and fitted.status != 1:
            raise NumericalError(f"maximum-entropy fit failed: {fitted.message}")
        solution = fitted.x
    else:
        raise ConfigurationError("solver must be least_squares or maximum_entropy")
    normal = matrix.T @ matrix
    covariance = np.linalg.pinv(normal)
    return solution, covariance


def lsqint(
    dataset: BSLDataset,
    config: LSQINTConfig,
    sigma: BSLDataset | None = None,
) -> LSQINTResult:
    """Fit normalized peak profiles to a reciprocal-space image."""

    if config.mode not in {"bragg", "continuous"}:
        raise ConfigurationError("mode must be bragg or continuous")
    if not config.reflections:
        raise ConfigurationError("LSQINT requires predicted reflections")
    if sigma is not None and sigma.data.shape != dataset.data.shape:
        raise ConfigurationError("sigma image dimensions must match input")
    reflections = [
        item
        for item in config.reflections
        if (config.radius_min is None or item.radius >= config.radius_min)
        and (config.radius_max is None or item.radius <= config.radius_max)
        and (config.layer_min is None or item.layer >= config.layer_min)
        and (config.layer_max is None or item.layer <= config.layer_max)
    ]
    x, y = _pixel_positions(dataset, reflections)
    inside = (
        (x >= 0) & (x < dataset.pixels) & (y >= 0) & (y < dataset.rasters)
    )
    reflections = [item for item, keep in zip(reflections, inside, strict=True) if keep]
    x, y = x[inside], y[inside]
    matrix = _profile_matrix(
        (dataset.rasters, dataset.pixels),
        x,
        y,
        config.radial_width,
        config.axial_width,
        config.profile_shape,
    )
    frame = dataset.data[0].astype(float)
    invalid = dataset.invalid_mask[0]
    background = _background(frame, invalid, config)
    observed = (frame - background).ravel()
    valid = ~invalid.ravel()
    weights = np.ones(np.count_nonzero(valid))
    if sigma is not None:
        sigma_values = sigma.data[0].ravel()[valid]
        weights = np.divide(1.0, sigma_values, out=np.zeros_like(sigma_values), where=sigma_values > 0)
    weighted_matrix = matrix[valid] * weights[:, None]
    weighted_observed = observed[valid] * weights

    if config.refine:
        initial = np.array([config.radial_width, config.axial_width])

        def refine_widths(widths: np.ndarray) -> float:
            trial = _profile_matrix(
                frame.shape, x, y, widths[0], widths[1], config.profile_shape
            )
            values, _ = _solve(trial[valid] * weights[:, None], weighted_observed, config)
            return float(np.linalg.norm(trial[valid] @ values - observed[valid]))

        refined = optimize.minimize(
            refine_widths,
            initial,
            method="Nelder-Mead",
            options={
                "maxiter": config.refinement_iterations,
                "xatol": config.refinement_tolerance,
                "fatol": config.refinement_tolerance,
            },
        )
        radial_width, axial_width = refined.x
        matrix = _profile_matrix(
            frame.shape, x, y, radial_width, axial_width, config.profile_shape
        )
        weighted_matrix = matrix[valid] * weights[:, None]
    else:
        radial_width, axial_width = config.radial_width, config.axial_width

    if config.background.lower() in {"global", "csym"} and config.solver == "least_squares":
        yy, xx = np.indices(frame.shape, dtype=float)
        xnorm = (xx - xx.mean()) / max(float(np.ptp(xx)), 1)
        ynorm = (yy - yy.mean()) / max(float(np.ptp(yy)), 1)
        background_matrix = np.column_stack(
            (
                np.ones(frame.size),
                xnorm.ravel(),
                ynorm.ravel(),
                (xnorm**2).ravel(),
                (xnorm * ynorm).ravel(),
                (ynorm**2).ravel(),
            )
        )
        combined = np.column_stack((matrix[valid], background_matrix[valid]))
        weighted_combined = combined * weights[:, None]
        if config.nonnegative:
            lower = np.concatenate((np.zeros(matrix.shape[1]), np.full(6, -np.inf)))
            upper = np.full(matrix.shape[1] + 6, np.inf)
            fitted = optimize.lsq_linear(
                weighted_combined, weighted_observed, bounds=(lower, upper)
            ).x
        else:
            fitted, _, _, _ = np.linalg.lstsq(
                weighted_combined, weighted_observed, rcond=None
            )
        values = fitted[: matrix.shape[1]]
        background = (background_matrix @ fitted[matrix.shape[1] :]).reshape(frame.shape)
        covariance = np.asarray(np.linalg.pinv(weighted_combined.T @ weighted_combined)[
            : matrix.shape[1], : matrix.shape[1]
        ], dtype=np.float64)
    else:
        values, covariance = _solve(weighted_matrix, weighted_observed, config)
    if config.set_negative_zero:
        values = np.maximum(values, 0)
    predicted_signal = (matrix @ values).reshape(frame.shape)
    observed_signal = (frame - background).ravel()
    residual = observed_signal[valid] - predicted_signal.ravel()[valid]
    dof = max(np.count_nonzero(valid) - len(values), 1)
    residual_variance = float(np.dot(residual, residual) / dof)
    errors = np.sqrt(np.maximum(np.diag(covariance) * residual_variance, 0))
    denominator = np.dot(observed_signal[valid], observed_signal[valid])
    r_factor = float(np.sqrt(np.dot(residual, residual) / denominator)) if denominator else 0.0
    calculated_data = predicted_signal + background
    calculated_data[invalid] = INVALID_PIXEL
    background_out = background.copy()
    background_out[invalid] = INVALID_PIXEL

    intensities = IntensityTable(
        np.array([r.h for r in reflections]),
        np.array([r.k for r in reflections]),
        np.array([r.layer for r in reflections]),
        np.array([r.radius for r in reflections]),
        np.array([r.multiplicity for r in reflections]),
        values,
        errors,
        config.mode,
        config.cell,
        config.delta_r,
    )
    calculated = (
        BSLDataset(calculated_data.astype(np.float32), "LSQINT calculated image", dataset.title2, dict(dataset.metadata))
        if config.calculate_image
        else None
    )
    background_dataset = BSLDataset(
        background_out.astype(np.float32), "LSQINT background", dataset.title2, dict(dataset.metadata)
    )
    log = [
        f"reflections={len(reflections)}",
        f"solver={config.solver}",
        f"background={config.background}",
        f"r_factor={r_factor:.9g}",
    ]
    return LSQINTResult(
        intensities,
        calculated,
        background_dataset,
        r_factor,
        covariance,
        {"radial_width": float(radial_width), "axial_width": float(axial_width)},
        log,
    )

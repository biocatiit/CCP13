"""Python implementation of FTOREC detector-to-reciprocal remapping."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import griddata

from .exceptions import ConfigurationError
from .models import BSLDataset, INVALID_PIXEL


@dataclass(slots=True)
class FTORECConfig:
    distance: float
    centre_x: float = 256.0
    centre_y: float = 256.0
    wavelength: float = 1.5418
    bins_r: int = 256
    bins_z: int = 256
    coordinate_mode: str = "cartesian"
    mapping_mode: str = "interpolate"
    d_min: float = 0.0
    d_max: float = 0.5
    r_min: float = 0.0
    z_min: float = 0.0
    sigma_min: float = 0.0
    sigma_max: float = 90.0
    step_r: float | None = None
    step_z: float | None = None
    pixel_ratio: float = 1.0
    tilt: float = 0.0
    rotation_x: float = 0.0
    rotation_y: float = 0.0
    rotation_z: float = 0.0
    backstop_r: float = 0.0
    backstop_z: float = 0.0
    maximum: float = 1.0e16
    output_standard_deviation: bool = False
    emulsion_absorption: float = 0.0
    base_absorption: float = 0.0
    paper_absorption: float = 0.0
    preceding_films: int = 0
    preceding_papers: int = 0


@dataclass(slots=True)
class FTORECResult:
    reciprocal: BSLDataset
    standard_deviation: BSLDataset | None
    counts: np.ndarray
    rejected: dict[str, int]


def _rotation(config: FTORECConfig) -> np.ndarray:
    x, y, z = np.deg2rad((config.rotation_x, config.rotation_y, config.rotation_z))
    cx, sx, cy, sy, cz, sz = np.cos(x), np.sin(x), np.cos(y), np.sin(y), np.cos(z), np.sin(z)
    return np.array(
        [
            [cz * cy, cz * sy * sx + sz * cx, -cz * sy * cx + sz * sx],
            [-sz * cy, -sz * sy * sx + cz * cx, sz * sy * cx + cz * sx],
            [sy, -cy * sx, cy * cx],
        ]
    )


def _coordinates(dataset: BSLDataset, config: FTORECConfig) -> tuple[np.ndarray, ...]:
    yy, xx = np.indices((dataset.rasters, dataset.pixels), dtype=float)
    u = config.pixel_ratio * (xx + 1 - config.centre_x - 0.5)
    v = yy + 1 - config.centre_y - 0.5
    norm = np.sqrt(config.distance**2 + u**2 + v**2)
    detector = np.stack((np.full_like(u, config.distance) / norm, u / norm, v / norm))
    rotated = np.einsum("ij,jkl->ikl", _rotation(config), detector)
    temp = np.maximum(0.0, 1.0 - rotated[0])
    d2 = 2 * temp / config.wavelength**2
    dstar = np.sqrt(d2)
    tilt = np.deg2rad(-config.tilt)
    zcoord = (np.sin(tilt) * temp + np.cos(tilt) * rotated[2]) / config.wavelength
    rcoord = np.copysign(np.sqrt(np.maximum(0.0, d2 - zcoord**2)), u)
    if config.r_min >= 0:
        rcoord = np.abs(rcoord)
    if config.z_min >= 0:
        zcoord = np.abs(zcoord)
    sigma = np.arctan2(rcoord, zcoord)
    return u, v, rcoord, zcoord, dstar, sigma


def _correction(config: FTORECConfig, u: np.ndarray, v: np.ndarray, dstar: np.ndarray) -> np.ndarray:
    secp = np.sqrt(config.distance**2 + u**2 + v**2) / config.distance
    cos2t = 1 - 0.5 * config.wavelength**2 * dstar**2
    polarization = 0.5 + 0.5 * cos2t
    if config.emulsion_absorption > 0:
        c0 = (1 - np.exp(-config.emulsion_absorption)) * (
            1 + np.exp(-config.emulsion_absorption - config.base_absorption)
        )
        attenuation = (
            config.preceding_papers * config.paper_absorption
            + config.preceding_films
            * (2 * config.emulsion_absorption + config.base_absorption)
        )
        ct = (1 - np.exp(-config.emulsion_absorption * secp)) * (
            1
            + np.exp(
                -(config.emulsion_absorption + config.base_absorption) * secp
            )
        )
        film = c0 * np.exp(attenuation * (secp - 1)) / ct
    else:
        film = 1.0
    return secp**3 * film / polarization


def ftorec(dataset: BSLDataset, config: FTORECConfig) -> FTORECResult:
    """Remap detector images to ``(R,Z)`` or ``(d*,sigma)`` coordinates."""

    if config.distance <= 0 or config.wavelength <= 0:
        raise ConfigurationError("distance and wavelength must be positive")
    if not 1 <= config.bins_r <= 1250 or not 1 <= config.bins_z <= 1250:
        raise ConfigurationError("reciprocal-space bins must be between 1 and 1250")
    if config.coordinate_mode not in {"cartesian", "polar"}:
        raise ConfigurationError("coordinate_mode must be cartesian or polar")
    if config.mapping_mode not in {"average", "interpolate"}:
        raise ConfigurationError("mapping_mode must be average or interpolate")

    u, v, rcoord, zcoord, dstar, sigma = _coordinates(dataset, config)
    correction = _correction(config, u, v, dstar)
    if config.coordinate_mode == "polar":
        xcoord, ycoord = dstar, sigma
        xmin, ymin = config.d_min, np.deg2rad(config.sigma_min)
        xmax, ymax = config.d_max, np.deg2rad(config.sigma_max)
    else:
        xcoord, ycoord = rcoord, zcoord
        xmin, ymin = config.r_min, config.z_min
        step_x = config.step_r or config.d_max / max(config.bins_r, config.bins_z)
        step_y = config.step_z or config.d_max / max(config.bins_r, config.bins_z)
        xmax = xmin + (config.bins_r - 1) * step_x
        ymax = ymin + (config.bins_z - 1) * step_y
    xgrid = np.linspace(xmin, xmax, config.bins_r)
    ygrid = np.linspace(ymin, ymax, config.bins_z)
    output_frames: list[np.ndarray] = []
    deviation_frames: list[np.ndarray] = []
    last_counts = np.zeros((config.bins_z, config.bins_r), dtype=np.int64)
    rejected = {"maximum": 0, "zero": 0, "resolution": 0, "backstop": 0, "outside": 0}

    base_valid = (
        (dstar >= config.d_min)
        & (dstar <= config.d_max)
        & ~((np.abs(rcoord) < config.backstop_r) & (np.abs(zcoord) < config.backstop_z))
    )
    for frame in dataset.data:
        valid = base_valid & np.isfinite(frame) & (frame != 0) & (frame <= config.maximum)
        rejected["maximum"] += int(np.count_nonzero(frame > config.maximum))
        rejected["zero"] += int(np.count_nonzero(frame == 0))
        rejected["resolution"] += int(np.count_nonzero((dstar < config.d_min) | (dstar > config.d_max)))
        values = frame.astype(float) * correction
        if config.mapping_mode == "interpolate":
            points = np.column_stack((xcoord[valid], ycoord[valid]))
            gx, gy = np.meshgrid(xgrid, ygrid)
            result = griddata(points, values[valid], (gx, gy), method="linear", fill_value=np.nan)
            count = np.isfinite(result).astype(np.int64)
            std = np.zeros_like(result)
        else:
            xstep = (xmax - xmin) / max(config.bins_r - 1, 1)
            ystep = (ymax - ymin) / max(config.bins_z - 1, 1)
            # Fortran NINT produces a one-based bin; array element ID is
            # represented by Python index ID-1.
            xi = np.floor((xcoord - xmin) / xstep + 0.5).astype(int) - 1
            yi = np.floor((ycoord - ymin) / ystep + 0.5).astype(int) - 1
            valid &= (xi >= 0) & (xi < config.bins_r) & (yi >= 0) & (yi < config.bins_z)
            sums = np.zeros((config.bins_z, config.bins_r), dtype=float)
            squares = np.zeros_like(sums)
            count = np.zeros_like(sums, dtype=np.int64)
            np.add.at(sums, (yi[valid], xi[valid]), values[valid])
            np.add.at(squares, (yi[valid], xi[valid]), values[valid] ** 2)
            np.add.at(count, (yi[valid], xi[valid]), 1)
            result = np.divide(sums, count, out=np.full_like(sums, np.nan), where=count > 0)
            centered = squares - np.divide(
                sums**2, count, out=np.zeros_like(sums), where=count > 0
            )
            variance = np.divide(
                centered, count - 1, out=np.zeros_like(centered), where=count > 1
            )
            std = np.sqrt(np.maximum(variance, 0))
        rejected["outside"] += int(np.count_nonzero(~valid))
        output_frames.append(np.where(np.isfinite(result), result, INVALID_PIXEL).astype(np.float32))
        deviation_frames.append(np.where(np.isfinite(result), std, INVALID_PIXEL).astype(np.float32))
        last_counts = count

    metadata = {
        "x_min": xmin, "x_step": (xmax - xmin) / max(config.bins_r - 1, 1),
        "y_min": ymin, "y_step": (ymax - ymin) / max(config.bins_z - 1, 1),
        "coordinate_mode": config.coordinate_mode,
    }
    reciprocal = BSLDataset(np.stack(output_frames), "FTOREC Python output", str(metadata), metadata)
    deviation = (
        BSLDataset(np.stack(deviation_frames), "FTOREC standard deviation", str(metadata), metadata)
        if config.output_standard_deviation
        else None
    )
    return FTORECResult(reciprocal, deviation, last_counts, rejected)

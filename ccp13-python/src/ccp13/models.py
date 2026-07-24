"""Shared data models."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from numpy.typing import NDArray

INVALID_PIXEL = np.float32(-1.0e30)


@dataclass(slots=True)
class BSLDataset:
    """A BSL image stack with shape ``(frames, rasters, pixels)``."""

    data: NDArray[np.float32]
    title1: str = ""
    title2: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    byte_order: str = "<"
    binary_names: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        array = np.asarray(self.data, dtype=np.float32)
        if array.ndim == 2:
            array = array[np.newaxis, ...]
        if array.ndim != 3:
            raise ValueError("BSL data must have 2 or 3 dimensions")
        self.data = np.ascontiguousarray(array)
        if self.byte_order not in {"<", ">", "="}:
            raise ValueError("byte_order must be '<', '>', or '='")

    @property
    def frames(self) -> int:
        return int(self.data.shape[0])

    @property
    def rasters(self) -> int:
        return int(self.data.shape[1])

    @property
    def pixels(self) -> int:
        return int(self.data.shape[2])

    @property
    def invalid_mask(self) -> NDArray[np.bool_]:
        return (~np.isfinite(self.data)) | (self.data <= INVALID_PIXEL)


@dataclass(slots=True)
class IntensityTable:
    """Seven-column CCP13 integrated-intensity data."""

    h: NDArray[np.int64]
    k: NDArray[np.int64]
    layer: NDArray[np.int64]
    radius: NDArray[np.float64]
    multiplicity: NDArray[np.int64]
    intensity: NDArray[np.float64]
    sigma: NDArray[np.float64]
    mode: str = "bragg"
    cell: tuple[float, ...] = ()
    delta_r: float = 0.0
    comments: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.h = np.asarray(self.h, dtype=np.int64)
        self.k = np.asarray(self.k, dtype=np.int64)
        self.layer = np.asarray(self.layer, dtype=np.int64)
        self.radius = np.asarray(self.radius, dtype=np.float64)
        self.multiplicity = np.asarray(self.multiplicity, dtype=np.int64)
        self.intensity = np.asarray(self.intensity, dtype=np.float64)
        self.sigma = np.asarray(self.sigma, dtype=np.float64)
        sizes = {
            len(self.h),
            len(self.k),
            len(self.layer),
            len(self.radius),
            len(self.multiplicity),
            len(self.intensity),
            len(self.sigma),
        }
        if len(sizes) != 1:
            raise ValueError("all intensity columns must have the same length")
        self.mode = self.mode.lower()
        if self.mode not in {"bragg", "continuous"}:
            raise ValueError("mode must be 'bragg' or 'continuous'")

    def __len__(self) -> int:
        return len(self.h)

    def take(self, indices: Iterable[int] | NDArray[np.bool_]) -> "IntensityTable":
        idx = np.asarray(indices)
        return IntensityTable(
            self.h[idx],
            self.k[idx],
            self.layer[idx],
            self.radius[idx],
            self.multiplicity[idx],
            self.intensity[idx],
            self.sigma[idx],
            self.mode,
            self.cell,
            self.delta_r,
            list(self.comments),
        )

    @classmethod
    def empty(cls) -> "IntensityTable":
        z_i = np.array([], dtype=np.int64)
        z_f = np.array([], dtype=np.float64)
        return cls(z_i, z_i, z_i, z_f, z_i, z_f, z_f)


PathLike = str | Path


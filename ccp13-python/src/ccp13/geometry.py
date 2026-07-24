"""Reciprocal-space geometry shared by the ports."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from .exceptions import ConfigurationError


def reciprocal_basis(cell: tuple[float, ...]) -> NDArray[np.float64]:
    """Return reciprocal basis vectors without the crystallographic 2π factor."""

    if len(cell) == 1:
        c = float(cell[0])
        if c <= 0:
            raise ConfigurationError("continuous repeat must be positive")
        return np.diag([1.0, 1.0, 1.0 / c])
    if len(cell) not in {3, 6}:
        raise ConfigurationError("cell needs 1, 3, or 6 values")
    a, b, c = map(float, cell[:3])
    if min(a, b, c) <= 0:
        raise ConfigurationError("cell lengths must be positive")
    alpha, beta, gamma = (
        np.deg2rad(cell[3:6]) if len(cell) == 6 else np.deg2rad((90.0, 90.0, 90.0))
    )
    sg = np.sin(gamma)
    if abs(sg) < 1e-12:
        raise ConfigurationError("cell gamma angle is singular")
    direct = np.array(
        [
            [a, b * np.cos(gamma), c * np.cos(beta)],
            [0.0, b * sg, c * (np.cos(alpha) - np.cos(beta) * np.cos(gamma)) / sg],
            [
                0.0,
                0.0,
                c
                * np.sqrt(
                    max(
                        0.0,
                        1
                        + 2 * np.cos(alpha) * np.cos(beta) * np.cos(gamma)
                        - np.cos(alpha) ** 2
                        - np.cos(beta) ** 2
                        - np.cos(gamma) ** 2,
                    )
                )
                / sg,
            ],
        ]
    )
    if abs(np.linalg.det(direct)) < 1e-15:
        raise ConfigurationError("cell has zero volume")
    return np.linalg.inv(direct).T


def reciprocal_radius(
    cell: tuple[float, ...],
    h: NDArray[np.int64],
    k: NDArray[np.int64],
    layer: NDArray[np.int64],
    radius: NDArray[np.float64],
    mode: str,
) -> NDArray[np.float64]:
    if mode == "continuous":
        if not cell:
            raise ConfigurationError("continuous data require the axial repeat")
        return np.sqrt(radius**2 + (layer / float(cell[0])) ** 2)
    basis = reciprocal_basis(cell)
    hkl = np.column_stack((h, k, layer))
    return np.linalg.norm(hkl @ basis.T, axis=1)


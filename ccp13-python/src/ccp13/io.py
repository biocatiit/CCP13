"""Readers and writers for legacy CCP13 interchange formats."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import numpy as np

from .exceptions import FileFormatError
from .models import BSLDataset, IntensityTable, PathLike

_NUMBER = re.compile(r"^[\s+-]?(?:\d|\.\d)")


def _binary_path(header: Path, binary_name: str) -> Path:
    candidate = Path(binary_name.strip())
    return candidate if candidate.is_absolute() else header.parent / candidate


def _title_metadata(title: str) -> dict[str, object]:
    stripped = title.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            parsed = ast.literal_eval(stripped)
        except (SyntaxError, ValueError):
            parsed = None
        if isinstance(parsed, dict):
            return parsed
    parts = stripped.split()
    if len(parts) >= 8 and parts[0] in {"CARTN", "POLAR"} and parts[1] in {"IMAGE", "ESDS"}:
        try:
            return {
                "coordinate_mode": "cartesian" if parts[0] == "CARTN" else "polar",
                "pixels": int(parts[2]),
                "x_step": float(parts[3]),
                "x_min": float(parts[4]),
                "rasters": int(parts[5]),
                "y_step": float(parts[6]),
                "y_min": float(parts[7]),
            }
        except ValueError:
            pass
    return {}


def read_bsl(path: PathLike, *, byte_order: str = "<") -> BSLDataset:
    """Read a standard BSL header and all referenced float32 frames."""

    header = Path(path)
    try:
        lines = header.read_text(encoding="ascii", errors="replace").splitlines()
    except OSError as exc:
        raise FileFormatError(f"cannot read BSL header {header}: {exc}") from exc
    if len(lines) < 4:
        raise FileFormatError(f"{header} is too short to be a BSL header")

    title1, title2 = lines[:2]
    cursor = 2
    arrays: list[np.ndarray] = []
    names: list[str] = []
    descriptors: list[tuple[int, ...]] = []
    while cursor < len(lines):
        descriptor_line = lines[cursor].strip()
        cursor += 1
        if not descriptor_line:
            continue
        try:
            values = tuple(int(part) for part in descriptor_line.split())
        except ValueError as exc:
            raise FileFormatError(f"invalid BSL descriptor at line {cursor}") from exc
        if len(values) < 3 or cursor >= len(lines):
            raise FileFormatError(f"incomplete BSL descriptor at line {cursor}")
        pixels, rasters, frames = values[:3]
        if min(pixels, rasters, frames) <= 0:
            raise FileFormatError("BSL dimensions must be positive")
        binary_name = lines[cursor].strip()
        cursor += 1
        binary = _binary_path(header, binary_name)
        expected = pixels * rasters * frames
        try:
            raw = np.fromfile(binary, dtype=np.dtype(f"{byte_order}f4"))
        except OSError as exc:
            raise FileFormatError(f"cannot read BSL binary {binary}: {exc}") from exc
        if raw.size != expected:
            raise FileFormatError(
                f"{binary} contains {raw.size} floats; header requires {expected}"
            )
        arrays.append(raw.astype(np.float32).reshape(frames, rasters, pixels))
        names.append(binary_name)
        descriptors.append(values)

    if not arrays:
        raise FileFormatError(f"{header} contains no binary descriptors")
    shape = arrays[0].shape[1:]
    if any(array.shape[1:] != shape for array in arrays):
        raise FileFormatError("all BSL files in a header must share raster dimensions")
    metadata = _title_metadata(title2)
    metadata.update(
        {
            "descriptors": descriptors,
            "header_path": str(header),
        }
    )
    return BSLDataset(
        np.concatenate(arrays, axis=0),
        title1,
        title2,
        metadata,
        byte_order,
        names,
    )


def _default_binary_name(header: Path) -> str:
    name = header.name.upper()
    if len(name) >= 6:
        return f"{name[:5]}1{name[6:]}"
    return f"{name}.BIN"


def write_bsl(
    path: PathLike,
    dataset: BSLDataset,
    *,
    binary_name: str | None = None,
) -> tuple[Path, Path]:
    """Write one standard BSL header and one contiguous binary dataset."""

    header = Path(path)
    header.parent.mkdir(parents=True, exist_ok=True)
    name = binary_name or _default_binary_name(header)
    binary = _binary_path(header, name)
    descriptor = [dataset.pixels, dataset.rasters, dataset.frames] + [0] * 7
    header.write_text(
        f"{dataset.title1[:79]}\n{dataset.title2[:79]}\n"
        + "".join(f"{value:8d}" for value in descriptor)
        + f"\n{name}\n",
        encoding="ascii",
    )
    output = np.asarray(dataset.data, dtype=np.dtype(f"{dataset.byte_order}f4"))
    output.tofile(binary)
    return header, binary


def read_intensity(path: PathLike) -> IntensityTable:
    """Read LSQINT/FDSCALE seven-column text output."""

    source = Path(path)
    mode = "bragg"
    cell: tuple[float, ...] = ()
    delta_r = 0.0
    rows: list[list[float]] = []
    comments: list[str] = []
    try:
        lines = source.read_text(encoding="ascii", errors="replace").splitlines()
    except OSError as exc:
        raise FileFormatError(f"cannot read intensity file {source}: {exc}") from exc
    for line_number, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith(("!", "#")):
            comments.append(raw)
            continue
        parts = line.replace(",", " ").split()
        keyword = parts[0].lower()
        if keyword.startswith("brag"):
            mode = "bragg"
            continue
        if keyword.startswith("cont"):
            mode = "continuous"
            continue
        if keyword.startswith("cell"):
            try:
                cell = tuple(float(value) for value in parts[1:])
            except ValueError as exc:
                raise FileFormatError(f"invalid CELL line {line_number}") from exc
            continue
        if keyword.startswith("delt"):
            try:
                delta_r = float(parts[1])
            except (IndexError, ValueError) as exc:
                raise FileFormatError(f"invalid DELTA line {line_number}") from exc
            continue
        if not _NUMBER.match(line):
            comments.append(raw)
            continue
        if len(parts) < 7:
            raise FileFormatError(f"expected seven columns at line {line_number}")
        try:
            rows.append([float(value) for value in parts[:7]])
        except ValueError as exc:
            raise FileFormatError(f"invalid numeric row at line {line_number}") from exc
    if not rows:
        return IntensityTable.empty()
    data = np.asarray(rows, dtype=np.float64)
    return IntensityTable(
        data[:, 0].astype(np.int64),
        data[:, 1].astype(np.int64),
        data[:, 2].astype(np.int64),
        data[:, 3],
        data[:, 4].astype(np.int64),
        data[:, 5],
        data[:, 6],
        mode,
        cell,
        delta_r,
        comments,
    )


def write_intensity(path: PathLike, table: IntensityTable) -> Path:
    """Write an intensity table in a form accepted by the legacy programs."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = ["BRAGG" if table.mode == "bragg" else "CONTINUOUS"]
    if table.cell:
        lines.append("CELL " + " ".join(f"{value:.9g}" for value in table.cell))
    if table.delta_r:
        lines.append(f"DELTA {table.delta_r:.9g}")
    lines.extend(table.comments)
    for index in range(len(table)):
        lines.append(
            f"{table.h[index]:5d} {table.k[index]:5d} {table.layer[index]:5d} "
            f"{table.radius[index]:14.7g} {table.multiplicity[index]:5d} "
            f"{table.intensity[index]:16.8g} {table.sigma[index]:16.8g}"
        )
    target.write_text("\n".join(lines) + "\n", encoding="ascii")
    return target

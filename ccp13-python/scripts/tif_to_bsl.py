#!/usr/bin/env python
"""Convert a grayscale TIFF image or image stack to a CCP13 BSL dataset."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import tifffile

from ccp13.io import write_bsl
from ccp13.models import BSLDataset


def _as_frame_stack(data: np.ndarray, axes: str) -> np.ndarray:
    """Return TIFF data as ``(frames, rasters, pixels)``."""

    if "S" in axes or "C" in axes:
        raise ValueError(
            f"colour or multi-sample TIFF data is not supported (axes: {axes!r}); "
            "provide a grayscale TIFF"
        )
    if not axes.endswith("YX") or data.ndim < 2:
        raise ValueError(
            f"TIFF series must end in raster axes YX (got shape {data.shape}, axes {axes!r})"
        )
    if np.issubdtype(data.dtype, np.complexfloating):
        raise ValueError("complex TIFF samples cannot be represented in BSL")
    if not (np.issubdtype(data.dtype, np.number) or np.issubdtype(data.dtype, np.bool_)):
        raise ValueError(f"unsupported TIFF sample type: {data.dtype}")

    rasters, pixels = data.shape[-2:]
    return np.asarray(data, dtype=np.float32).reshape(-1, rasters, pixels)


def convert_tiff(
    input_path: Path,
    output_path: Path,
    *,
    series: int = 0,
    title1: str | None = None,
    title2: str | None = None,
    byte_order: str = "<",
) -> tuple[Path, Path]:
    """Convert one TIFF series and return the BSL header and binary paths."""

    try:
        with tifffile.TiffFile(input_path) as tif:
            if series < 0 or series >= len(tif.series):
                raise ValueError(
                    f"TIFF series {series} does not exist; {input_path} has "
                    f"{len(tif.series)} series"
                )
            source = tif.series[series]
            page = source.pages[0]
            photometric = getattr(getattr(page, "photometric", None), "name", "")
            if photometric in {"RGB", "PALETTE"}:
                raise ValueError(
                    f"{photometric.lower()} TIFF data is not supported; "
                    "provide a grayscale TIFF"
                )
            data = _as_frame_stack(source.asarray(), source.axes)
    except (OSError, tifffile.TiffFileError) as exc:
        raise ValueError(f"cannot read TIFF file {input_path}: {exc}") from exc

    dataset = BSLDataset(
        data,
        title1 or input_path.name,
        title2 or f"Converted from TIFF series {series} by tif_to_bsl.py",
        byte_order=byte_order,
    )
    return write_bsl(output_path, dataset)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Convert a grayscale TIFF image or stack to a BSL header and float32 binary file."
        )
    )
    parser.add_argument("input", type=Path, help="input .tif or .tiff file")
    parser.add_argument("output", type=Path, help="output BSL header (for example A01000.IMG)")
    parser.add_argument(
        "--series",
        type=int,
        default=0,
        help="zero-based TIFF series to convert (default: 0)",
    )
    parser.add_argument("--title1", help="first BSL header title")
    parser.add_argument("--title2", help="second BSL header title")
    parser.add_argument(
        "--byte-order",
        choices=("little", "big"),
        default="little",
        help="byte order of the BSL float32 binary (default: little)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        header, binary = convert_tiff(
            args.input,
            args.output,
            series=args.series,
            title1=args.title1,
            title2=args.title2,
            byte_order="<" if args.byte_order == "little" else ">",
        )
    except (ValueError, OSError) as exc:
        raise SystemExit(f"error: {exc}") from exc
    print(f"Wrote BSL header: {header}")
    print(f"Wrote BSL binary: {binary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python
"""Compare Python and reference CCP13 outputs and write JSON/Markdown reports."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from ccp13.io import read_bsl, read_intensity


@dataclass
class Comparison:
    kind: str
    reference: str
    python: str
    equal_structure: bool
    compared_values: int
    mismatches: int
    maximum_absolute_error: float
    maximum_relative_error: float
    rtol: float
    atol: float


def compare(reference: Path, python: Path, kind: str, rtol: float, atol: float) -> Comparison:
    if kind == "bsl":
        left, right = read_bsl(reference), read_bsl(python)
        structure = left.data.shape == right.data.shape
        a, b = left.data.astype(float).ravel(), right.data.astype(float).ravel()
    else:
        left, right = read_intensity(reference), read_intensity(python)
        structure = (
            len(left) == len(right)
            and np.array_equal(left.h, right.h)
            and np.array_equal(left.k, right.k)
            and np.array_equal(left.layer, right.layer)
        )
        a = np.column_stack((left.radius, left.intensity, left.sigma)).ravel()
        b = np.column_stack((right.radius, right.intensity, right.sigma)).ravel()
    if a.size != b.size:
        return Comparison(kind, str(reference), str(python), False, 0, max(a.size, b.size), np.inf, np.inf, rtol, atol)
    finite = np.isfinite(a) & np.isfinite(b)
    absolute = np.abs(a[finite] - b[finite])
    relative = absolute / np.maximum(np.abs(a[finite]), atol)
    close = np.isclose(a, b, rtol=rtol, atol=atol, equal_nan=True)
    return Comparison(
        kind, str(reference), str(python), structure, int(a.size),
        int(np.count_nonzero(~close)), float(absolute.max(initial=0)),
        float(relative.max(initial=0)), rtol, atol
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", default="all")
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--python", type=Path)
    parser.add_argument("--kind", choices=["bsl", "intensity"], default="bsl")
    parser.add_argument("--report-dir", type=Path, default=Path("comparison-reports"))
    args = parser.parse_args()
    pairs = []
    if args.reference and args.python:
        pairs.append((args.reference, args.python, args.kind))
    else:
        root = Path("build/reference-cases")
        for manifest in root.glob("*/comparison.json"):
            spec = json.loads(manifest.read_text())
            if args.case == "all" or manifest.parent.name == args.case:
                pairs.append((Path(spec["reference"]), Path(spec["python"]), spec["kind"]))
    if not pairs:
        parser.error("no comparison pairs found; pass --reference and --python")
    results = [
        compare(a, b, kind, 1e-4 if "lsqint" in str(a).lower() else 5e-5, 1e-6 if kind == "bsl" else 1e-7)
        for a, b, kind in pairs
    ]
    args.report_dir.mkdir(parents=True, exist_ok=True)
    (args.report_dir / "comparison.json").write_text(
        json.dumps([asdict(item) for item in results], indent=2) + "\n"
    )
    lines = ["# CCP13 comparison report", "", "| Case | Structure | Mismatches | Max abs | Max rel |", "|---|---:|---:|---:|---:|"]
    for item in results:
        lines.append(
            f"| {Path(item.reference).name} | {item.equal_structure} | {item.mismatches} | "
            f"{item.maximum_absolute_error:.6g} | {item.maximum_relative_error:.6g} |"
        )
    (args.report_dir / "comparison.md").write_text("\n".join(lines) + "\n")
    return 1 if any(not item.equal_structure or item.mismatches for item in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())

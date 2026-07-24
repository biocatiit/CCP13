"""Command-line interface for the Python ports."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from .config import dataclass_config, load_toml, lsqint_config
from .exceptions import CCP13Error
from .fd2bsl import FD2BSLConfig, fd2bsl
from .fdscale import FDScaleConfig, fdscale
from .ftorec import FTORECConfig, ftorec
from .io import read_bsl, read_intensity, write_bsl, write_intensity
from .lsqint import lsqint


def _section(path: str, name: str) -> dict[str, Any]:
    values = load_toml(path)
    section = values.get(name, values)
    if not isinstance(section, dict):
        raise CCP13Error(f"[{name}] configuration must be a TOML table")
    return section


def _fd2bsl(args: argparse.Namespace) -> None:
    config = dataclass_config(FD2BSLConfig, _section(args.config, "fd2bsl"))
    write_bsl(args.output, fd2bsl(read_intensity(args.input), config))


def _fdscale(args: argparse.Namespace) -> None:
    config = dataclass_config(FDScaleConfig, _section(args.config, "fdscale"))
    result = fdscale([read_intensity(path) for path in args.input], config)
    output = Path(args.output)
    if result.merged is not None:
        write_intensity(output, result.merged)
    else:
        for index, table in enumerate(result.tables, 1):
            write_intensity(output.with_name(f"{output.stem}-{index}{output.suffix}"), table)
    report = {
        "scale_factors": result.scale_factors.tolist(),
        "temperature_factors": result.temperature_factors.tolist(),
        "scale_errors": result.scale_errors.tolist(),
        "temperature_errors": result.temperature_errors.tolist(),
        "rsym": result.rsym,
    }
    output.with_suffix(output.suffix + ".json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )


def _ftorec(args: argparse.Namespace) -> None:
    config = dataclass_config(FTORECConfig, _section(args.config, "ftorec"))
    result = ftorec(read_bsl(args.input), config)
    write_bsl(args.output, result.reciprocal)
    if result.standard_deviation is not None:
        output = Path(args.output)
        write_bsl(output.with_name(f"{output.stem}-sd{output.suffix}"), result.standard_deviation)


def _lsqint(args: argparse.Namespace) -> None:
    config = lsqint_config(_section(args.config, "lsqint"))
    sigma = read_bsl(args.sigma) if args.sigma else None
    result = lsqint(read_bsl(args.input), config, sigma)
    write_intensity(args.output, result.intensities)
    output = Path(args.output)
    if result.calculated is not None:
        write_bsl(output.with_suffix(".CAL"), result.calculated)
    if result.background is not None:
        write_bsl(output.with_suffix(".BAK"), result.background)
    output.with_suffix(".log").write_text("\n".join(result.log) + "\n", encoding="utf-8")


def _legacy(args: argparse.Namespace) -> None:
    root = Path(os.environ.get("CCP13_LEGACY_BIN", Path(__file__).parents[2] / "build/legacy/bin"))
    executable = root / ("lsqint" if args.program == "lsqint_aug02" else args.program)
    if not executable.is_file():
        raise CCP13Error(
            f"legacy executable {executable} is unavailable; run scripts/build_legacy.sh"
        )
    with Path(args.command_file).open("rb") as commands:
        completed = subprocess.run([str(executable)], stdin=commands, check=False)
    if completed.returncode:
        raise CCP13Error(f"legacy {args.program} exited with status {completed.returncode}")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="ccp13")
    commands = root.add_subparsers(dest="command", required=True)
    for name, handler in (("fd2bsl", _fd2bsl), ("ftorec", _ftorec), ("lsqint", _lsqint)):
        item = commands.add_parser(name)
        item.add_argument("--config", required=True)
        item.add_argument("input")
        item.add_argument("output")
        if name == "lsqint":
            item.add_argument("--sigma")
        item.set_defaults(handler=handler)
    scale = commands.add_parser("fdscale")
    scale.add_argument("--config", required=True)
    scale.add_argument("input", nargs="+")
    scale.add_argument("--output", required=True)
    scale.set_defaults(handler=_fdscale)
    legacy = commands.add_parser("legacy")
    legacy.add_argument("program", choices=["ftorec", "lsqint", "lsqint_aug02", "fdscale", "fd2bsl"])
    legacy.add_argument("command_file")
    legacy.set_defaults(handler=_legacy)
    return root


def main(argv: list[str] | None = None) -> int:
    try:
        args = parser().parse_args(argv)
        args.handler(args)
        return 0
    except (CCP13Error, ValueError, OSError) as exc:
        print(f"ccp13: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())


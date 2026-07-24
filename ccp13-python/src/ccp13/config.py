"""TOML configuration loading."""

from __future__ import annotations

import dataclasses
import tomllib
from pathlib import Path
from typing import Any, TypeVar, cast

from .exceptions import ConfigurationError
from .lsqint import LSQINTConfig, Reflection

T = TypeVar("T")


def load_toml(path: str | Path) -> dict[str, Any]:
    try:
        with Path(path).open("rb") as stream:
            return tomllib.load(stream)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigurationError(f"cannot load configuration {path}: {exc}") from exc


def dataclass_config(cls: type[T], values: dict[str, Any]) -> T:
    fields = {field.name for field in dataclasses.fields(cast(Any, cls))}
    unknown = set(values) - fields
    if unknown:
        raise ConfigurationError(f"unknown {cls.__name__} options: {sorted(unknown)}")
    return cls(**values)


def lsqint_config(values: dict[str, Any]) -> LSQINTConfig:
    copied = dict(values)
    copied["reflections"] = [Reflection(**item) for item in copied.get("reflections", [])]
    return dataclass_config(LSQINTConfig, copied)

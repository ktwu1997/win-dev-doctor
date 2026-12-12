"""Read optional project settings for win-dev-doctor."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

_VERSION_PREFIX = re.compile(r"\d+(?:\.\d+)*")


@dataclass(slots=True)
class ProjectConfig:
    checks: tuple[str, ...] | None = None
    ignore: frozenset[str] = frozenset()
    dev_ports: frozenset[int] | None = None
    tool_versions: dict[str, str] = field(default_factory=dict)


def _check_ids(data: dict[str, Any], key: str) -> tuple[str, ...] | None:
    if key not in data:
        return None
    values = data[key]
    if not isinstance(values, list) or any(not isinstance(item, str) or not item.strip() for item in values):
        raise ValueError(f"{key} must be an array of nonempty check IDs")
    return tuple(dict.fromkeys(item.strip().lower() for item in values))


def load_project_config(directory: Path | None = None) -> ProjectConfig:
    """Read .wdd.toml first, falling back to pyproject.toml's tool table."""
    root = Path.cwd() if directory is None else directory
    local_config = root / ".wdd.toml"
    project_config = root / "pyproject.toml"
    if local_config.is_file():
        inline = tomllib.loads(local_config.read_text(encoding="utf-8"))
        data = inline.get("wdd", inline)
    elif project_config.is_file():
        text = project_config.read_text(encoding="utf-8")
        if "win-dev-doctor" not in text:
            return ProjectConfig()
        tools = tomllib.loads(text).get("tool", {})
        data = tools.get("win-dev-doctor", {}) if isinstance(tools, dict) else {}
    else:
        return ProjectConfig()

    if not isinstance(data, dict):
        raise ValueError("win-dev-doctor settings must be a TOML table")
    ports = data.get("dev_ports")
    if ports is not None and (
        not isinstance(ports, list) or any(type(port) is not int or not 1 <= port <= 65535 for port in ports)
    ):
        raise ValueError("dev_ports must be an array of integers from 1 to 65535")
    versions = data.get("tool_versions", {})
    if not isinstance(versions, dict) or any(
        not isinstance(value, str) or not _VERSION_PREFIX.fullmatch(value) for value in versions.values()
    ):
        raise ValueError(
            "tool_versions must be a TOML table of numeric version prefixes, such as '24' or '24.14'"
        )

    return ProjectConfig(
        checks=_check_ids(data, "checks"),
        ignore=frozenset(_check_ids(data, "ignore") or ()),
        dev_ports=frozenset(ports) if ports is not None else None,
        tool_versions=versions,
    )

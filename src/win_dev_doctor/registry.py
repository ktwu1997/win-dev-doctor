"""Automatic plugin discovery for checks in `win_dev_doctor.checks`."""

from __future__ import annotations

import importlib
import importlib.metadata
import inspect
import pkgutil
from collections.abc import Iterable

import win_dev_doctor.checks as checks_pkg
from win_dev_doctor.models import BaseCheck


def discover_checks(
    selected_ids: Iterable[str] | None = None, *, include_deep: bool = False
) -> list[BaseCheck]:
    """Import all modules in `win_dev_doctor.checks` and instantiate BaseCheck subclasses."""
    discovered: dict[str, BaseCheck] = {}

    module_names = [
        m.name for m in pkgutil.iter_modules(checks_pkg.__path__) if not m.name.startswith("_")
    ]
    if not module_names:
        module_names = [
            "caches",
            "defender",
            "dev_tools",
            "env_vars",
            "git_config",
            "git_credentials",
            "long_paths",
            "node_managers",
            "path_health",
            "ports",
            "symlinks",
            "wsl",
        ]

    for name in module_names:
        module = importlib.import_module(f"{checks_pkg.__name__}.{name}")
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if (
                issubclass(obj, BaseCheck)
                and obj is not BaseCheck
                and not inspect.isabstract(obj)
                and obj.id
            ):
                discovered[obj.id] = obj()

    for ep in importlib.metadata.entry_points(group="win_dev_doctor.checks"):
        try:
            loaded = ep.load()
            if (
                inspect.isclass(loaded)
                and issubclass(loaded, BaseCheck)
                and loaded is not BaseCheck
                and not inspect.isabstract(loaded)
                and loaded.id
            ):
                discovered.setdefault(loaded.id, loaded())
            elif isinstance(loaded, BaseCheck) and loaded.id:
                discovered.setdefault(loaded.id, loaded)
        except Exception:
            continue

    checks = sorted(discovered.values(), key=lambda c: (c.order, c.id))

    if selected_ids is not None:
        wanted = {cid.strip().lower() for cid in selected_ids if cid.strip()}
        checks = [c for c in checks if c.id.lower() in wanted]
    elif not include_deep:
        checks = [c for c in checks if not c.deep]

    return checks

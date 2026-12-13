"""Automatic plugin discovery for checks in `win_dev_doctor.checks`."""

from __future__ import annotations

import importlib
import importlib.metadata
import inspect
import logging
import pkgutil
from collections.abc import Iterable
from dataclasses import dataclass

import win_dev_doctor.checks as checks_pkg
from win_dev_doctor.models import BaseCheck

_LOGGER = logging.getLogger(__name__)

BUILTIN_PROVIDER = "built-in"


@dataclass(frozen=True, slots=True)
class CheckConflict:
    """A check ID that a plugin tried to register after someone else already had it."""

    check_id: str
    ignored: str
    kept: str

    def message(self) -> str:
        """Human-readable explanation of the conflict."""
        return (
            f"Plugin '{self.ignored}' registers check ID '{self.check_id}', which {self.kept} "
            "already provides; keeping the existing check."
        )


def discover_checks(
    selected_ids: Iterable[str] | None = None,
    *,
    include_deep: bool = False,
    conflicts: list[CheckConflict] | None = None,
) -> list[BaseCheck]:
    """Import all modules in `win_dev_doctor.checks` and instantiate BaseCheck subclasses.

    Entry-point plugins may not shadow an existing check ID; the conflict is logged and
    appended to ``conflicts`` when the caller passes a list.
    """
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

    plugin_sources: dict[str, str] = {}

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
                instance = loaded()
            elif isinstance(loaded, BaseCheck) and loaded.id:
                instance = loaded
            else:
                continue
        except Exception:
            continue

        check_id = instance.id
        source = getattr(ep, "name", "") or getattr(ep, "value", "") or "<plugin>"
        if check_id in discovered:
            conflict = CheckConflict(
                check_id=check_id,
                ignored=source,
                kept=plugin_sources.get(check_id, BUILTIN_PROVIDER),
            )
            _LOGGER.warning("%s", conflict.message())
            if conflicts is not None:
                conflicts.append(conflict)
            continue
        discovered[check_id] = instance
        plugin_sources[check_id] = source

    checks = sorted(discovered.values(), key=lambda c: (c.order, c.id))

    if selected_ids is not None:
        wanted = {cid.strip().lower() for cid in selected_ids if cid.strip()}
        checks = [c for c in checks if c.id.lower() in wanted]
    elif not include_deep:
        checks = [c for c in checks if not c.deep]

    return checks

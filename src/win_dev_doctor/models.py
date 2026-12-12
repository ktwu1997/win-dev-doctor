"""Core data models and base class for modular diagnostic checks."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum


class Status(str, Enum):
    """Outcome severity for a diagnostic check."""

    OK = "ok"
    INFO = "info"
    WARN = "warn"
    FAIL = "fail"


@dataclass(slots=True)
class CheckResult:
    """Structured output returned by every check."""

    check_id: str
    name: str
    category: str
    status: Status
    summary: str
    details: list[str] = field(default_factory=list)
    fix_hint: str | None = None
    duration_ms: float | None = None

    def to_dict(self) -> dict[str, object]:
        result: dict[str, object] = {
            "id": self.check_id,
            "name": self.name,
            "category": self.category,
            "status": self.status.value,
            "summary": self.summary,
            "details": self.details,
            "fix_hint": self.fix_hint,
        }
        if self.duration_ms is not None:
            result["duration_ms"] = self.duration_ms
        return result


class BaseCheck(ABC):
    """Base interface for all diagnostic checks.

    Drop a subclass into `src/win_dev_doctor/checks/<your_check>.py` and it is
    auto-discovered by the registry — no central registration needed.
    """

    id: str = ""
    name: str = ""
    category: str = "general"
    description: str = ""
    order: int = 100
    deep: bool = False

    @abstractmethod
    def run(self) -> CheckResult:
        """Execute the check and return a CheckResult."""
        raise NotImplementedError

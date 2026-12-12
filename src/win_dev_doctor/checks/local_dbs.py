"""Report local development database clients and common listening ports."""

from __future__ import annotations

import shutil

from win_dev_doctor.checks.ports import list_listening_ports
from win_dev_doctor.models import BaseCheck, CheckResult, Status

_DATABASES = (
    ("PostgreSQL", "psql", 5432),
    ("Redis", "redis-cli", 6379),
    ("MongoDB", "mongosh", 27017),
    ("MySQL", "mysql", 3306),
)


class LocalDbsCheck(BaseCheck):
    id = "local-dbs"
    name = "Local database tools and ports"
    category = "toolchain"
    description = "Check for local database clients and listeners on their common TCP ports."
    order = 103

    def run(self) -> CheckResult:
        listening = {entry.port for entry in list_listening_ports()}
        details = []
        for name, client, port in _DATABASES:
            observations = []
            if shutil.which(client):
                observations.append(f"{client} on PATH")
            if port in listening:
                observations.append(f"listener on TCP {port}")
            if observations:
                details.append(f"{name}: {', '.join(observations)}")

        if not details:
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "No common database clients or ports detected"
            )
        return CheckResult(
            self.id,
            self.name,
            self.category,
            Status.OK,
            "Local database clients or common ports detected",
            details,
        )

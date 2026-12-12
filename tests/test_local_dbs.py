"""Test local database observations using a mocked socket snapshot."""

from __future__ import annotations

from win_dev_doctor.checks import local_dbs
from win_dev_doctor.checks.ports import PortEntry
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def test_reports_clients_and_distinct_ports_independently(monkeypatch) -> None:
    monkeypatch.setattr(local_dbs.shutil, "which", {"psql": "psql", "mongosh": "mongosh"}.get)
    monkeypatch.setattr(
        local_dbs,
        "list_listening_ports",
        lambda: [
            PortEntry(5432, "::", 1, "sample-a", "", ""),
            PortEntry(5432, "0.0.0.0", 1, "sample-a", "", ""),
            PortEntry(3306, "127.0.0.1", 2, "unverified-process", "", ""),
            PortEntry(8080, "127.0.0.1", 3, "example", "", ""),
        ],
    )
    result = local_dbs.LocalDbsCheck().run()
    assert result.status is Status.OK
    assert result.details == [
        "PostgreSQL: psql on PATH, listener on TCP 5432",
        "MongoDB: mongosh on PATH",
        "MySQL: listener on TCP 3306",
    ]


def test_empty_host_is_informational(monkeypatch) -> None:
    monkeypatch.setattr(local_dbs.shutil, "which", lambda name: None)
    monkeypatch.setattr(local_dbs, "list_listening_ports", lambda: [])
    assert local_dbs.LocalDbsCheck().run().status is Status.INFO


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["local-dbs"])] == ["local-dbs"]

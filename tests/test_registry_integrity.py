"""Verify that all registered diagnostic checks have unique IDs and valid metadata."""

from __future__ import annotations

from win_dev_doctor.registry import discover_checks


def test_all_registered_checks_have_unique_ids_and_metadata() -> None:
    checks = discover_checks(include_deep=True)
    assert len(checks) >= 100
    seen_ids: set[str] = set()
    for chk in checks:
        assert chk.id, f"Check {chk!r} has empty id"
        assert chk.id not in seen_ids, f"Duplicate check id: {chk.id}"
        seen_ids.add(chk.id)
        assert chk.name.strip(), f"Check {chk.id} has empty name"
        assert chk.category.strip(), f"Check {chk.id} has empty category"
        assert isinstance(chk.description, str)

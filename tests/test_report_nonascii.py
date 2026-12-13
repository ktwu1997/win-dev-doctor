"""`wdd report -o` must handle non-ASCII paths and create missing parent folders."""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from win_dev_doctor import cli, mcp_server
from win_dev_doctor.cli import app
from win_dev_doctor.models import BaseCheck, CheckResult, Status

SUMMARY = "проверка пройдена ✓"


class FastCheck(BaseCheck):
    id = "fast"
    name = "Fast"
    category = "test"

    def run(self) -> CheckResult:
        return CheckResult(self.id, self.name, self.category, Status.OK, SUMMARY)


@pytest.fixture
def one_fast_check(monkeypatch):
    monkeypatch.setattr(cli, "discover_checks", lambda selected_ids: [FastCheck()])
    monkeypatch.setattr(mcp_server, "discover_checks", lambda selected: [FastCheck()])


def test_html_report_is_written_into_a_new_cyrillic_folder(tmp_path, one_fast_check) -> None:
    target = tmp_path / "Отчёты" / "вложенная папка" / "диагностика.html"

    result = CliRunner().invoke(app, ["report", "-o", str(target)])

    assert result.exit_code == 0
    assert target.is_file()
    text = target.read_text(encoding="utf-8")
    assert text.lstrip().startswith("<!DOCTYPE html>")
    assert SUMMARY in text


def test_markdown_report_keeps_non_ascii_text(tmp_path, one_fast_check) -> None:
    target = tmp_path / "Отчёты" / "сводка.md"

    result = CliRunner().invoke(app, ["report", "-o", str(target), "-f", "md"])

    assert result.exit_code == 0
    text = target.read_text(encoding="utf-8")
    assert SUMMARY in text
    assert "|" in text


def test_unwritable_target_reports_an_error_instead_of_a_traceback(tmp_path, one_fast_check) -> None:
    directory = tmp_path / "каталог"
    directory.mkdir()

    result = CliRunner().invoke(app, ["report", "-o", str(directory)])

    assert result.exit_code == 2
    assert "Could not write" in result.output


def test_mcp_generate_report_creates_parent_folders(tmp_path, one_fast_check) -> None:
    target = tmp_path / "Отчёты" / "mcp" / "отчёт.html"

    response = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "generate_report",
                "arguments": {"format": "html", "output_path": str(target)},
            },
        }
    )

    assert response is not None
    payload = json.loads(response["result"]["content"][0]["text"])
    assert payload["output_path"] == str(target)
    assert target.is_file()
    assert SUMMARY in target.read_text(encoding="utf-8")


def test_mcp_generate_report_reports_a_bad_path(tmp_path, one_fast_check) -> None:
    directory = tmp_path / "каталог"
    directory.mkdir()

    response = mcp_server.handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "generate_report",
                "arguments": {"format": "html", "output_path": str(directory)},
            },
        }
    )

    assert response is not None
    assert "Could not write" in response["result"]["content"][0]["text"]

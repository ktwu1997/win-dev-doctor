"""Tests for the zero-dependency MCP stdio server."""

from __future__ import annotations

import io
import json
from types import SimpleNamespace

import pytest

from win_dev_doctor import fixer, mcp_server, mcp_setup
from win_dev_doctor.mcp_server import handle_jsonrpc_message, serve_stdio
from win_dev_doctor.models import CheckResult, Status


def test_mcp_initialize_and_tools_list() -> None:
    init_resp = handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-11-25", "capabilities": {}},
        }
    )
    assert init_resp is not None
    assert init_resp["result"]["protocolVersion"] == "2025-11-25"
    assert init_resp["result"]["serverInfo"]["name"] == "win-dev-doctor"
    assert "prompts" in init_resp["result"]["capabilities"]

    # Notification must return None
    assert handle_jsonrpc_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    list_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp is not None
    tool_names = {t["name"] for t in list_resp["result"]["tools"]}
    assert {
        "run_health_check",
        "inspect_path",
        "list_ports",
        "kill_port",
        "scan_caches",
        "clean_caches",
        "setup_mcp_client",
    }.issubset(tool_names)


def test_list_and_get_troubleshooting_prompts() -> None:
    listed = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 1, "method": "prompts/list"})
    assert listed is not None
    prompts = {p["name"]: p for p in listed["result"]["prompts"]}
    expected_tools = {
        "troubleshoot-port": "list_ports",
        "fix-windows-path": "inspect_path",
        "clean-dev-disk": "scan_caches",
    }
    assert prompts.keys() >= expected_tools.keys()
    for name, tool in expected_tools.items():
        result = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 2, "method": "prompts/get", "params": {"name": name}}
        )
        assert result is not None and result["id"] == 2
        assert result["result"]["description"] == prompts[name]["description"]
        (message,) = result["result"]["messages"]
        assert message["role"] == "user"
        assert message["content"]["type"] == "text"
        assert tool in message["content"]["text"]


@pytest.mark.parametrize(
    "params", [{}, {"name": "missing"}, {"name": "clean-dev-disk", "arguments": {"extra": "value"}}]
)
def test_invalid_prompt_request(params) -> None:
    response = handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 4, "method": "prompts/get", "params": params}
    )
    assert response is not None and response["id"] == 4
    assert response["error"]["code"] == -32602


def test_mcp_tools_call_run_health_check_and_inspect_path() -> None:
    resp = handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "run_health_check", "arguments": {"only": "path,env"}},
        }
    )
    assert resp is not None
    assert resp["result"]["isError"] is False
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert [item["id"] for item in payload] == ["path", "env"]
    assert all(item["duration_ms"] >= 0 for item in payload)

    path_resp = handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "inspect_path", "arguments": {}},
        }
    )
    assert path_resp is not None
    path_data = json.loads(path_resp["result"]["content"][0]["text"])
    assert "total_entries" in path_data


def test_mcp_stdio_loop() -> None:
    stdin = io.StringIO(
        "\ufeff"
        + json.dumps({"jsonrpc": "2.0", "id": 10, "method": "ping"})
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 11, "method": "unknown/method"})
        + "\n"
    )
    stdout = io.StringIO()
    serve_stdio(stdin=stdin, stdout=stdout)

    lines = [json.loads(line) for line in stdout.getvalue().strip().splitlines()]
    assert len(lines) == 2
    assert lines[0] == {"jsonrpc": "2.0", "id": 10, "result": {}}
    assert lines[1]["error"]["code"] == -32601


def test_advertises_markdown_report_and_path_resources() -> None:
    response = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 100, "method": "resources/list"})
    resources = {entry["uri"]: entry["mimeType"] for entry in response["result"]["resources"]}
    assert resources == {
        "wdd://report": "application/json",
        "win-dev-doctor://report": "text/markdown",
        "win-dev-doctor://path": "application/json",
    }


def test_reads_markdown_report_resource(monkeypatch) -> None:
    check = SimpleNamespace(run=lambda: CheckResult("sample", "Sample", "test", Status.OK, "Check complete"))
    monkeypatch.setattr("win_dev_doctor.mcp_server.discover_checks", lambda: [check])
    uri = "win-dev-doctor://report"
    request = {"jsonrpc": "2.0", "id": 101, "method": "resources/read", "params": {"uri": uri}}
    resource = handle_jsonrpc_message(request)["result"]["contents"][0]
    assert resource["uri"] == uri
    assert resource["mimeType"] == "text/markdown"
    assert "# win-dev-doctor Report" in resource["text"]
    assert "Check complete" in resource["text"]


def test_reads_path_resource_as_plain_json(monkeypatch) -> None:
    snapshot = SimpleNamespace(entries=["one"], missing=["missing"], duplicates=[], shadows=[])
    monkeypatch.setattr("win_dev_doctor.mcp_server.inspect_path", lambda: snapshot)
    uri = "win-dev-doctor://path"
    request = {"jsonrpc": "2.0", "id": 102, "method": "resources/read", "params": {"uri": uri}}
    resource = handle_jsonrpc_message(request)["result"]["contents"][0]
    assert resource["mimeType"] == "application/json"
    assert json.loads(resource["text"]) == {
        "total_entries": 1, "missing": ["missing"], "duplicates": [], "shadows": [],
    }


def test_unknown_resource_uri_is_rejected() -> None:
    request = {
        "jsonrpc": "2.0", "id": 103, "method": "resources/read", "params": {"uri": "win-dev-doctor://absent"},
    }
    assert handle_jsonrpc_message(request)["error"]["code"] == -32602


def test_health_checks_report_progress_and_durations(monkeypatch) -> None:
    first = CheckResult("first", "First", "test", Status.OK, "Complete")
    second = CheckResult("second", "Second", "test", Status.OK, "Complete")
    checks = [SimpleNamespace(run=lambda: first), SimpleNamespace(run=lambda: second)]
    monkeypatch.setattr("win_dev_doctor.mcp_server.discover_checks", lambda selected: checks)
    clock = iter([1.0, 1.0025, 2.0, 2.01])
    monkeypatch.setattr("win_dev_doctor.mcp_server.perf_counter", lambda: next(clock))
    request = {
        "jsonrpc": "2.0", "id": 30, "method": "tools/call",
        "params": {"name": "run_health_check", "_meta": {"progressToken": "check-30"}},
    }
    stdout = io.StringIO()
    serve_stdio(io.StringIO(json.dumps(request) + "\n"), stdout)
    progress1, progress2, response = [json.loads(line) for line in stdout.getvalue().splitlines()]
    for count, notification in enumerate((progress1, progress2), start=1):
        assert notification == {
            "jsonrpc": "2.0", "method": "notifications/progress",
            "params": {"progressToken": "check-30", "progress": count, "total": 2},
        }
    assert response["id"] == 30
    result = json.loads(response["result"]["content"][0]["text"])
    assert [item["duration_ms"] for item in result] == [2.5, 10.0]
    assert first.duration_ms is None and second.duration_ms is None


def test_no_progress_notification_without_token(monkeypatch) -> None:
    check = SimpleNamespace(run=lambda: CheckResult("one", "One", "test", Status.OK, "Complete"))
    monkeypatch.setattr("win_dev_doctor.mcp_server.discover_checks", lambda selected: [check])
    request = {"jsonrpc": "2.0", "id": 31, "method": "tools/call", "params": {"name": "run_health_check"}}
    stdout = io.StringIO()
    serve_stdio(io.StringIO(json.dumps(request) + "\n"), stdout)
    response, = stdout.getvalue().splitlines()
    assert json.loads(response)["id"] == 31


def test_mcp_preview_fixes_and_generate_report(tmp_path) -> None:
    preview_resp = handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 20,
            "method": "tools/call",
            "params": {"name": "preview_fixes", "arguments": {}},
        }
    )
    assert preview_resp is not None
    preview_data = json.loads(preview_resp["result"]["content"][0]["text"])
    assert preview_data["dry_run"] is True
    assert "path_plan" in preview_data
    assert "git_plan" in preview_data

    out_html = tmp_path / "mcp-report.html"
    report_resp = handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 21,
            "method": "tools/call",
            "params": {
                "name": "generate_report",
                "arguments": {"format": "html", "only": "path,git", "output_path": str(out_html)},
            },
        }
    )
    assert report_resp is not None
    report_data = json.loads(report_resp["result"]["content"][0]["text"])
    assert report_data["format"] == "html"
    assert "<!DOCTYPE html>" in out_html.read_text(encoding="utf-8")


def test_mcp_tools_include_safety_annotations() -> None:
    tools_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 30, "method": "tools/list"})
    assert tools_resp is not None
    by_name = {tool["name"]: tool for tool in tools_resp["result"]["tools"]}
    assert by_name["run_health_check"]["annotations"] == {"readOnlyHint": True, "destructiveHint": False}
    assert by_name["preview_fixes"]["annotations"] == {"readOnlyHint": True, "destructiveHint": False}
    assert by_name["kill_port"]["annotations"] == {"readOnlyHint": False, "destructiveHint": True}
    assert by_name["clean_caches"]["annotations"] == {"readOnlyHint": False, "destructiveHint": True}


def test_setup_mcp_tool_previews_until_apply_is_explicit(monkeypatch, tmp_path) -> None:
    def configure(client_id, **options):
        return mcp_setup.configure_client(client_id, cwd=tmp_path, **options)

    monkeypatch.setattr(mcp_server, "configure_client", configure)
    config = tmp_path / ".mcp.json"
    config.write_text('{"mcpServers":{"existing":{"command":"example"}}}', encoding="utf-8")
    original = config.read_text(encoding="utf-8")
    preview = mcp_server.call_mcp_tool("setup_mcp_client", {"client": "claude-code"})
    payload = json.loads(preview["content"][0]["text"])
    assert not preview["isError"]
    assert payload["status"] == "added"
    assert payload["dry_run"] is True
    assert payload["backup_path"] is None
    assert config.read_text(encoding="utf-8") == original

    applied = mcp_server.call_mcp_tool(
        "setup_mcp_client", {"client": "claude-code", "runner": "wdd", "dry_run": False}
    )
    payload = json.loads(applied["content"][0]["text"])
    assert not applied["isError"]
    assert payload["dry_run"] is False
    backup = config.with_suffix(".json.bak")
    assert payload["backup_path"] == str(backup)
    assert backup.read_text(encoding="utf-8") == original
    assert json.loads(config.read_text(encoding="utf-8"))["mcpServers"] == {
        "existing": {"command": "example"},
        "win-dev-doctor": {"command": "wdd", "args": ["mcp"]},
    }


def test_setup_requires_supported_client_and_boolean_dry_run() -> None:
    assert mcp_server.call_mcp_tool("setup_mcp_client", {"client": "unknown"})["isError"]
    assert mcp_server.call_mcp_tool("setup_mcp_client", {"client": "claude-code", "dry_run": "false"})[
        "isError"
    ]


def _call_tool(name: str, arguments: dict | None = None) -> dict:
    request = {"name": name, "arguments": arguments or {}}
    response = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 40, "method": "tools/call", "params": request})
    assert response is not None
    return response["result"]


def test_rollback_last_fix_tool_is_listed_as_destructive() -> None:
    tools_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 41, "method": "tools/list"})
    assert tools_resp is not None
    by_name = {tool["name"]: tool for tool in tools_resp["result"]["tools"]}
    tool = by_name["rollback_last_fix"]
    assert tool["annotations"] == {"readOnlyHint": False, "destructiveHint": True}
    assert tool["inputSchema"] == {"type": "object", "properties": {}}


def test_rollback_last_fix_reports_restored_backup(monkeypatch, tmp_path) -> None:
    backup = tmp_path / "backup-20261212T101500Z.json"
    monkeypatch.setattr(mcp_server, "rollback_last_fix", lambda: backup)
    result = _call_tool("rollback_last_fix")
    assert not result["isError"]
    assert json.loads(result["content"][0]["text"]) == {"restored": True, "backup_path": str(backup)}


def test_rollback_last_fix_without_backup_is_not_an_error(monkeypatch) -> None:
    monkeypatch.setattr(mcp_server, "rollback_last_fix", lambda: None)
    result = _call_tool("rollback_last_fix")
    assert not result["isError"]
    assert json.loads(result["content"][0]["text"]) == {
        "restored": False,
        "backup_path": None,
        "message": "No backups found to roll back.",
    }


def test_rollback_last_fix_failure_is_a_tool_error(monkeypatch) -> None:
    def fail() -> None:
        raise RuntimeError("User PATH registry editing is only supported on Windows.")

    monkeypatch.setattr(mcp_server, "rollback_last_fix", fail)
    result = _call_tool("rollback_last_fix")
    assert result["isError"]
    assert result["content"][0]["text"] == "User PATH registry editing is only supported on Windows."


def _fake_fix_summary(**overrides) -> fixer.FixSummary:
    summary = fixer.FixSummary(
        path_plan=fixer.PathFixPlan(
            raw_before=r"C:\gone;C:\tools;C:\tools",
            raw_after=r"C:\tools",
            removed_missing=[r"C:\gone"],
            removed_duplicates=[r"C:\tools"],
        ),
        git_plan=fixer.GitFixPlan(changes={"core.longpaths": (None, "true")}),
    )
    for key, value in overrides.items():
        setattr(summary, key, value)
    return summary


_EXPECTED_PLANS = {
    "path_plan": {
        "has_changes": True,
        "removed_missing": [r"C:\gone"],
        "removed_duplicates": [r"C:\tools"],
    },
    "git_plan": {"has_changes": True, "changes": {"core.longpaths": {"from": None, "to": "true"}}},
}


def _record_apply_fixes(monkeypatch, summary: fixer.FixSummary) -> list[dict]:
    calls: list[dict] = []

    def fake_apply_fixes(**kwargs):
        calls.append(kwargs)
        return summary

    monkeypatch.setattr(mcp_server, "apply_fixes", fake_apply_fixes)
    return calls


def test_fix_environment_tool_is_listed_as_destructive_with_dry_run_default() -> None:
    tools_resp = handle_jsonrpc_message({"jsonrpc": "2.0", "id": 42, "method": "tools/list"})
    assert tools_resp is not None
    by_name = {tool["name"]: tool for tool in tools_resp["result"]["tools"]}
    tool = by_name["fix_environment"]
    assert tool["annotations"] == {"readOnlyHint": False, "destructiveHint": True}
    properties = tool["inputSchema"]["properties"]
    assert {name: spec["type"] for name, spec in properties.items()} == {
        "dry_run": "boolean",
        "fix_path": "boolean",
        "fix_git": "boolean",
    }
    assert "default: true" in properties["dry_run"]["description"]
    assert "required" not in tool["inputSchema"]


def test_fix_environment_defaults_to_dry_run(monkeypatch) -> None:
    calls = _record_apply_fixes(monkeypatch, _fake_fix_summary())
    result = _call_tool("fix_environment")
    assert not result["isError"]
    assert calls == [{"dry_run": True, "fix_path": True, "fix_git": True}]
    assert json.loads(result["content"][0]["text"]) == {
        "dry_run": True,
        "applied": False,
        "backup_path": None,
        **_EXPECTED_PLANS,
    }


def test_fix_environment_applies_and_returns_backup_path(monkeypatch, tmp_path) -> None:
    backup = tmp_path / "backup-20261212T101500Z.json"
    calls = _record_apply_fixes(monkeypatch, _fake_fix_summary(applied=True, backup_file=backup))
    result = _call_tool("fix_environment", {"dry_run": False})
    assert not result["isError"]
    assert calls == [{"dry_run": False, "fix_path": True, "fix_git": True}]
    assert json.loads(result["content"][0]["text"]) == {
        "dry_run": False,
        "applied": True,
        "backup_path": str(backup),
        **_EXPECTED_PLANS,
    }


def test_fix_environment_passes_fix_flags_through(monkeypatch) -> None:
    calls = _record_apply_fixes(monkeypatch, _fake_fix_summary(path_plan=None, git_plan=None))
    result = _call_tool("fix_environment", {"dry_run": False, "fix_path": False, "fix_git": False})
    assert calls == [{"dry_run": False, "fix_path": False, "fix_git": False}]
    payload = json.loads(result["content"][0]["text"])
    assert payload["path_plan"] is None
    assert payload["git_plan"] is None
    assert payload["applied"] is False
    assert payload["backup_path"] is None


@pytest.mark.parametrize("arguments", [{"dry_run": "false"}, {"fix_path": "no"}, {"fix_git": 0}])
def test_fix_environment_rejects_non_boolean_flags(monkeypatch, arguments) -> None:
    calls = _record_apply_fixes(monkeypatch, _fake_fix_summary())
    result = _call_tool("fix_environment", arguments)
    assert result["isError"]
    assert calls == []


def test_preview_fixes_stays_a_dry_run_with_same_shape(monkeypatch) -> None:
    calls = _record_apply_fixes(monkeypatch, _fake_fix_summary())
    result = _call_tool("preview_fixes", {"dry_run": False})
    assert calls == [{"dry_run": True, "fix_path": True, "fix_git": True}]
    assert json.loads(result["content"][0]["text"]) == {"dry_run": True, **_EXPECTED_PLANS}

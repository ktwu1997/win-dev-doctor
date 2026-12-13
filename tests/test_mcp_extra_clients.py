"""Test new MCP client config paths and backups using temporary profiles."""

from __future__ import annotations

import json

import pytest

from win_dev_doctor import mcp_setup


@pytest.mark.parametrize(
    ("client", "key", "directories"),
    [
        ("windsurf", "mcpServers", (".codeium", "windsurf", "mcp_config.json")),
        ("zed", "context_servers", ("roaming", "Zed", "settings.json")),
        (
            "cline",
            "mcpServers",
            (
                "roaming",
                "Code",
                "User",
                "globalStorage",
                "saoudrizwan.claude-dev",
                "settings",
                "cline_mcp_settings.json",
            ),
        ),
        (
            "roo-code",
            "mcpServers",
            (
                "roaming",
                "Code",
                "User",
                "globalStorage",
                "rooveterinaryinc.roo-cline",
                "settings",
                "mcp_settings.json",
            ),
        ),
        ("gemini-cli", "mcpServers", (".gemini", "settings.json")),
    ],
)
def test_windows_client_preview_and_backup(monkeypatch, tmp_path, client, key, directories) -> None:
    monkeypatch.setattr(mcp_setup.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    original = {
        "theme": "example",
        key: {"existing": {"url": "https://example.invalid/mcp"}},
    }
    path = tmp_path.joinpath(*directories)
    assert mcp_setup.resolve_client_path(client, home=tmp_path) == path
    path.parent.mkdir(parents=True)
    source = json.dumps(original, indent=2)
    if client == "zed":
        source = "// Settings for this editor\n" + source[:-2] + ",\n}\n"
    path.write_text(source, encoding="utf-8")

    assert client in mcp_setup.detect_installed_clients(home=tmp_path, cwd=tmp_path)
    preview = mcp_setup.configure_client(client, home=tmp_path, dry_run=True)
    assert preview.status == "added"
    assert path.read_text(encoding="utf-8") == source
    assert preview.backup_path is None

    result = mcp_setup.configure_client(client, home=tmp_path, dry_run=False)
    assert result.status == "added"
    assert result.backup_path.read_text(encoding="utf-8") == source
    updated = json.loads(path.read_text(encoding="utf-8"))
    assert updated["theme"] == original["theme"]
    assert updated[key]["existing"] == original[key]["existing"]
    assert updated[key]["win-dev-doctor"]["command"] == "uvx"
    if client == "cline":
        assert updated[key]["win-dev-doctor"]["autoApprove"] == []
    if client == "roo-code":
        assert updated[key]["win-dev-doctor"]["alwaysAllow"] == []


def test_roo_code_uses_its_own_settings_file_and_removes_with_backup(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(mcp_setup.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    roo_path = mcp_setup.resolve_client_path("roo-code", home=tmp_path)
    assert roo_path != mcp_setup.resolve_client_path("cline", home=tmp_path)
    roo_path.parent.mkdir(parents=True)

    assert mcp_setup.detect_installed_clients(home=tmp_path, cwd=tmp_path) == ["roo-code"]
    assert mcp_setup.configure_client("roo-code", home=tmp_path, dry_run=False).status == "added"
    written = roo_path.read_text(encoding="utf-8")

    removed = mcp_setup.configure_client("roo-code", home=tmp_path, remove=True, dry_run=False)
    assert removed.status == "removed"
    assert removed.backup_path.read_text(encoding="utf-8") == written
    assert json.loads(roo_path.read_text(encoding="utf-8")) == {"mcpServers": {}}
    assert not mcp_setup.resolve_client_path("cline", home=tmp_path).exists()


def test_gemini_cli_detects_settings_dir_and_updates_with_backup(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(mcp_setup.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    gemini_path = mcp_setup.resolve_client_path("gemini-cli", home=tmp_path)
    assert gemini_path == tmp_path / ".gemini" / "settings.json"
    gemini_path.parent.mkdir()

    assert mcp_setup.detect_installed_clients(home=tmp_path, cwd=tmp_path) == ["gemini-cli"]
    assert mcp_setup.configure_client("gemini-cli", home=tmp_path, dry_run=False).status == "added"
    assert json.loads(gemini_path.read_text(encoding="utf-8"))["mcpServers"]["win-dev-doctor"] == {
        "command": "uvx",
        "args": ["--from", "win-dev-doctor", "wdd", "mcp"],
    }

    updated = mcp_setup.configure_client("gemini-cli", home=tmp_path, use_uvx=False, dry_run=False)
    assert updated.status == "updated"
    assert updated.backup_path == gemini_path.with_name("settings.json.bak")
    assert json.loads(gemini_path.read_text(encoding="utf-8"))["mcpServers"]["win-dev-doctor"] == {
        "command": "wdd",
        "args": ["mcp"],
    }

    removed = mcp_setup.configure_client("gemini-cli", home=tmp_path, remove=True, dry_run=False)
    assert removed.status == "removed"
    assert json.loads(gemini_path.read_text(encoding="utf-8")) == {"mcpServers": {}}

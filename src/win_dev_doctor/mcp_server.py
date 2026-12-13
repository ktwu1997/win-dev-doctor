"""Zero-dependency MCP (Model Context Protocol) stdio server for win-dev-doctor."""

from __future__ import annotations

import ipaddress
import json
import sys
from collections.abc import Callable
from dataclasses import replace
from time import perf_counter
from typing import Any, TextIO

from win_dev_doctor import __version__
from win_dev_doctor.checks.caches import clean_cache_dir, format_bytes, scan_caches
from win_dev_doctor.checks.path_health import inspect_path
from win_dev_doctor.checks.ports import kill_port, list_listening_ports
from win_dev_doctor.fixer import FixSummary, apply_fixes, rollback_last_fix
from win_dev_doctor.mcp_setup import CLIENTS, configure_client
from win_dev_doctor.registry import discover_checks
from win_dev_doctor.reporter import render_html_report, render_markdown_report

SUPPORTED_PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

_MCP_RESOURCES = {
    "wdd://report": {
        "name": "Diagnostic Report",
        "description": "Full JSON diagnostic report from win-dev-doctor checks.",
        "mimeType": "application/json",
    },
    "win-dev-doctor://report": {
        "name": "Markdown Diagnostic Report",
        "description": "Environment check results and fix hints as Markdown.",
        "mimeType": "text/markdown",
    },
    "win-dev-doctor://path": {
        "name": "PATH Audit",
        "description": "Missing PATH entries, duplicates, and shadowed executables as JSON.",
        "mimeType": "application/json",
    },
}

# Each entry supplies a description for discovery and a user message for invocation.
MCP_PROMPTS = {
    "troubleshoot-port": (
        "Find out which process is using a local TCP port.",
        "Help me troubleshoot a busy local TCP port. Ask which port if I haven't specified "
        "one, then use list_ports with that port. Show the listening process and PID, "
        "and explain my options before asking whether I want to stop it.",
    ),
    "fix-windows-path": (
        "Inspect PATH and preview repairs to missing or duplicate entries.",
        "Use inspect_path to find missing directories, duplicates and shadowed executables. "
        "Use preview_fixes with fix_path=true and fix_git=false to show which user PATH "
        "entries would be removed. Explain how those changes would affect my commands.",
    ),
    "clean-dev-disk": (
        "Find large developer caches and preview the space a cleanup would reclaim.",
        "Use scan_caches to show my largest package caches and their sizes. Ask which "
        "caches I want to clean, then use clean_caches with those targets and dry_run=true. "
        "Show the estimated space savings and ask for confirmation before deleting files.",
    ),
}

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "run_health_check",
        "title": "Run Windows Developer Health Checks",
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "description": (
            "Run modular Windows developer environment diagnostics (PATH, env vars, "
            "LongPathsEnabled, symlinks, toolchain, git, WSL, ports, caches, Defender)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "only": {
                    "type": "string",
                    "description": "Optional comma-separated check IDs (e.g. 'path,env,long-paths,ports').",
                }
            },
        },
    },
    {
        "name": "inspect_path",
        "title": "Audit Windows PATH",
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "description": "Find missing directories, duplicate entries, and shadowed dev binaries in PATH.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_ports",
        "title": "List Listening TCP Ports",
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "description": "Inspect active listening TCP ports and owning processes (PID, name, exe).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "all_ports": {
                    "type": "boolean",
                    "description": "If true, list all listening TCP ports instead of only common dev ports.",
                },
                "port": {
                    "type": "integer",
                    "description": "Optional specific TCP port number to filter.",
                },
            },
        },
    },
    {
        "name": "kill_port",
        "title": "Kill Process on TCP Port",
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
        "description": "Terminate the process listening on a given local TCP port.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "port": {"type": "integer", "description": "TCP port number to free."},
                "force": {
                    "type": "boolean",
                    "description": "Force-kill immediately instead of graceful terminate.",
                },
            },
            "required": ["port"],
        },
    },
    {
        "name": "scan_caches",
        "title": "Scan Developer Package Caches",
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "description": "Measure reclaimable space in pip, uv, npm, pnpm, yarn, cargo, ruff, gradle, nuget.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "clean_caches",
        "title": "Clean Developer Package Caches",
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
        "description": "Safely clean specific developer caches (defaults to dry_run=true for safety).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "targets": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Cache IDs to clean (e.g. ['pip', 'uv']). Empty cleans all found.",
                },
                "dry_run": {
                    "type": "boolean",
                    "description": "Preview only without deleting files (default: true).",
                },
            },
        },
    },
    {
        "name": "preview_fixes",
        "title": "Preview Safe PATH & Git Fixes",
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "description": (
            "Dry-run preview of safe user PATH cleanup (missing/duplicate entries) "
            "and recommended Windows Git settings without modifying anything."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fix_path": {
                    "type": "boolean",
                    "description": "Include user PATH cleanup preview (default: true).",
                },
                "fix_git": {
                    "type": "boolean",
                    "description": "Include recommended Git config preview (default: true).",
                },
            },
        },
    },
    {
        "name": "fix_environment",
        "title": "Apply Safe PATH & Git Fixes",
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
        "description": (
            "Clean up missing/duplicate user PATH entries and apply recommended Windows Git settings "
            "(defaults to dry_run=true for safety; applying writes a backup for rollback_last_fix)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "dry_run": {
                    "type": "boolean",
                    "description": "Preview only without changing PATH or Git config (default: true).",
                },
                "fix_path": {
                    "type": "boolean",
                    "description": "Include user PATH cleanup (default: true).",
                },
                "fix_git": {
                    "type": "boolean",
                    "description": "Include recommended Git config changes (default: true).",
                },
            },
        },
    },
    {
        "name": "rollback_last_fix",
        "title": "Roll Back Last PATH & Git Fix",
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
        "description": (
            "Restore user PATH and Git settings from the most recent backup written by `wdd fix`."
        ),
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "generate_report",
        "title": "Generate Diagnostic Report",
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
        "description": (
            "Generate a shareable Markdown or standalone HTML diagnostic report "
            "with local usernames redacted by default."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {
                    "type": "string",
                    "enum": ["md", "html"],
                    "description": "Report format: 'md' (default) or 'html'.",
                },
                "only": {
                    "type": "string",
                    "description": "Optional comma-separated check IDs (e.g. 'path,git,ports').",
                },
                "redact": {
                    "type": "boolean",
                    "description": "Mask local username in paths (default: true).",
                },
                "output_path": {
                    "type": "string",
                    "description": "Optional file path to write the report instead of returning full text.",
                },
            },
        },
    },
    {
        "name": "setup_mcp_client",
        "title": "Preview or register win-dev-doctor in an MCP client",
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
        "description": (
            "Preview MCP client registration by default. Set dry_run to false to apply with a backup."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "client": {"type": "string", "enum": list(CLIENTS)},
                "runner": {"type": "string", "enum": ["uvx", "wdd"], "default": "uvx"},
                "dry_run": {"type": "boolean", "default": True},
            },
            "required": ["client"],
        },
    },
]


def _text_result(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    text = payload if isinstance(payload, str) else json.dumps(payload, indent=2, ensure_ascii=False)
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _fix_plans(outcome: FixSummary) -> dict[str, Any]:
    return {
        "path_plan": {
            "has_changes": outcome.path_plan.has_changes,
            "removed_missing": outcome.path_plan.removed_missing,
            "removed_duplicates": outcome.path_plan.removed_duplicates,
        }
        if outcome.path_plan
        else None,
        "git_plan": {
            "has_changes": outcome.git_plan.has_changes,
            "changes": {k: {"from": old, "to": new} for k, (old, new) in outcome.git_plan.changes.items()},
        }
        if outcome.git_plan
        else None,
    }


def call_mcp_tool(
    name: str,
    arguments: dict[str, Any] | None = None,
    *,
    on_progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """Execute a win-dev-doctor MCP tool and return an MCP CallToolResult dict."""
    args = arguments or {}

    if name == "run_health_check":
        only = args.get("only")
        selected = [s.strip() for s in str(only).split(",") if s.strip()] if only else None
        checks = discover_checks(selected)
        if not checks:
            return _text_result("No matching checks found.", is_error=True)
        results = []
        for completed, check in enumerate(checks, start=1):
            started = perf_counter()
            result = check.run()
            duration = round((perf_counter() - started) * 1000, 2)
            results.append(replace(result, duration_ms=duration).to_dict())
            if on_progress is not None:
                on_progress(completed, len(checks))
        return _text_result(results)

    if name == "inspect_path":
        report = inspect_path()
        return _text_result(
            {
                "total_entries": len(report.entries),
                "missing": report.missing,
                "duplicates": report.duplicates,
                "shadows": report.shadows,
            }
        )

    if name == "list_ports":
        all_ports = bool(args.get("all_ports", False))
        port = args.get("port")
        port_int = int(port) if port is not None else None
        dev_only = not all_ports and port_int is None
        entries = list_listening_ports(dev_only=dev_only, port_filter=port_int)
        return _text_result(
            [
                {
                    "port": e.port,
                    "address": e.address,
                    "pid": e.pid,
                    "process": e.process_name,
                    "exe": e.exe,
                }
                for e in entries
            ]
        )

    if name == "kill_port":
        if "port" not in args:
            return _text_result("Missing required argument: port", is_error=True)
        port_int = int(args["port"])
        force = bool(args.get("force", False))
        killed, errors = kill_port(port_int, force=force)
        return _text_result(
            {
                "port": port_int,
                "killed": [{"pid": k.pid, "process": k.process_name} for k in killed],
                "errors": errors,
            },
            is_error=bool(errors and not killed),
        )

    if name == "scan_caches":
        caches = scan_caches()
        return _text_result(
            {
                "total_human": format_bytes(sum(c.size_bytes for c in caches)),
                "caches": [
                    {
                        "id": c.id,
                        "name": c.name,
                        "size_bytes": c.size_bytes,
                        "size_human": format_bytes(c.size_bytes),
                        "path": str(c.path),
                    }
                    for c in caches
                ],
            }
        )

    if name == "clean_caches":
        dry_run = bool(args.get("dry_run", True))
        raw_targets = args.get("targets") or []
        wanted = {str(t).strip().lower() for t in raw_targets if str(t).strip()}
        caches = scan_caches()
        if wanted:
            caches = [c for c in caches if c.id.lower() in wanted]

        if dry_run:
            return _text_result(
                {
                    "dry_run": True,
                    "reclaimable_human": format_bytes(sum(c.size_bytes for c in caches)),
                    "targets": [c.id for c in caches],
                }
            )

        cleaned = []
        for c in caches:
            reclaimed, failed = clean_cache_dir(c.path)
            cleaned.append(
                {
                    "id": c.id,
                    "reclaimed_human": format_bytes(reclaimed),
                    "failed_items": failed,
                }
            )
        return _text_result({"dry_run": False, "cleaned": cleaned})

    if name == "preview_fixes":
        fix_path = bool(args.get("fix_path", True))
        fix_git = bool(args.get("fix_git", True))
        outcome = apply_fixes(dry_run=True, fix_path=fix_path, fix_git=fix_git)
        return _text_result({"dry_run": True, **_fix_plans(outcome)})

    if name == "fix_environment":
        flags = {key: args.get(key, True) for key in ("dry_run", "fix_path", "fix_git")}
        if not all(isinstance(value, bool) for value in flags.values()):
            return _text_result("dry_run, fix_path and fix_git must be boolean values.", is_error=True)
        outcome = apply_fixes(**flags)
        return _text_result(
            {
                "dry_run": flags["dry_run"],
                "applied": outcome.applied,
                "backup_path": str(outcome.backup_file) if outcome.backup_file is not None else None,
                **_fix_plans(outcome),
            }
        )

    if name == "rollback_last_fix":
        restored = rollback_last_fix()
        if restored is None:
            return _text_result(
                {"restored": False, "backup_path": None, "message": "No backups found to roll back."}
            )
        return _text_result({"restored": True, "backup_path": str(restored)})

    if name == "generate_report":
        fmt = str(args.get("format", "md")).strip().lower()
        if fmt not in {"md", "html"}:
            return _text_result(f"Unsupported format '{fmt}'. Use 'md' or 'html'.", is_error=True)
        only = args.get("only")
        selected = [s.strip() for s in str(only).split(",") if s.strip()] if only else None
        checks = discover_checks(selected)
        if not checks:
            return _text_result("No matching checks found.", is_error=True)
        redact = bool(args.get("redact", True))
        results = [c.run() for c in checks]
        rendered = (
            render_html_report(results, redact=redact)
            if fmt == "html"
            else render_markdown_report(results, redact=redact)
        )
        output_path = args.get("output_path")
        if output_path:
            from pathlib import Path

            out = Path(str(output_path))
            try:
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(rendered, encoding="utf-8")
            except OSError as exc:
                return _text_result(f"Could not write {out}: {exc}", is_error=True)
            payload = {"format": fmt, "output_path": str(out), "bytes": len(rendered.encode("utf-8"))}
            return _text_result(payload)
        return _text_result(rendered)

    if name == "setup_mcp_client":
        client = args.get("client")
        runner = args.get("runner", "uvx")
        dry_run = args.get("dry_run", True)
        if not isinstance(client, str) or client not in CLIENTS:
            return _text_result("Choose a supported MCP client.", is_error=True)
        if runner not in ("uvx", "wdd") or not isinstance(dry_run, bool):
            return _text_result("Choose runner 'uvx' or 'wdd' and a boolean dry_run value.", is_error=True)
        action = configure_client(client, use_uvx=runner == "uvx", dry_run=dry_run)
        return _text_result(
            {
                "client": action.client_id,
                "path": str(action.config_path),
                "dry_run": dry_run,
                "status": action.status,
                "backup_path": str(action.backup_path) if action.backup_path is not None else None,
                "error": action.error,
            },
            is_error=action.status == "error",
        )

    return _text_result(f"Unknown tool: {name}", is_error=True)


def handle_jsonrpc_message(
    msg: dict[str, Any], *, notify: Callable[[dict[str, Any]], None] | None = None
) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 MCP message. Returns response dict or None for notifications."""
    msg_id = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params") or {}

    if msg_id is None:
        return None

    if method == "initialize":
        requested = str(params.get("protocolVersion", ""))
        version = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": version,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "prompts": {"listChanged": False},
                    "resources": {"listChanged": False},
                },
                "serverInfo": {
                    "name": "win-dev-doctor",
                    "title": "Win Dev Doctor MCP",
                    "version": __version__,
                },
                "instructions": (
                    "Diagnose Windows developer environments: check PATH, env vars, "
                    "LongPathsEnabled, symlinks, ports, and package caches."
                ),
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "prompts/list":
        prompts = [
            {"name": name, "description": description}
            for name, (description, _) in MCP_PROMPTS.items()
        ]
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"prompts": prompts}}

    if method == "prompts/get":
        name = params.get("name") if isinstance(params, dict) else None
        if not isinstance(name, str) or name not in MCP_PROMPTS:
            error = {"code": -32602, "message": "Unknown prompt name"}
            return {"jsonrpc": "2.0", "id": msg_id, "error": error}
        if params.get("arguments", {}) != {}:
            error = {"code": -32602, "message": "This prompt takes no arguments"}
            return {"jsonrpc": "2.0", "id": msg_id, "error": error}
        description, text = MCP_PROMPTS[name]
        result = {
            "description": description,
            "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
        }
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    if method == "resources/list":
        resources = [{"uri": uri, **resource} for uri, resource in _MCP_RESOURCES.items()]
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"resources": resources}}

    if method == "resources/read":
        uri = params.get("uri") if isinstance(params, dict) else None
        if not isinstance(uri, str) or uri not in _MCP_RESOURCES:
            error = {"code": -32602, "message": "Unknown resource URI"}
            return {"jsonrpc": "2.0", "id": msg_id, "error": error}
        if uri == "win-dev-doctor://report":
            text = render_markdown_report([check.run() for check in discover_checks()])
        elif uri == "win-dev-doctor://path":
            text = call_mcp_tool("inspect_path")["content"][0]["text"]
        else:
            text = json.dumps(call_mcp_tool("run_health_check", {}), indent=2)
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": _MCP_RESOURCES[uri]["mimeType"],
                        "text": text,
                    }
                ]
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": MCP_TOOLS}}

    if method == "tools/call":
        tool_name = str(params.get("name", ""))
        tool_args = params.get("arguments") or {}
        metadata = params.get("_meta")
        token = metadata.get("progressToken") if isinstance(metadata, dict) else None
        try:
            if tool_name == "run_health_check" and notify is not None and type(token) in (str, int):
                def progress(completed: int, total: int) -> None:
                    notify({
                        "jsonrpc": "2.0",
                        "method": "notifications/progress",
                        "params": {"progressToken": token, "progress": completed, "total": total},
                    })

                result = call_mcp_tool(tool_name, tool_args, on_progress=progress)
            else:
                result = call_mcp_tool(tool_name, tool_args)
            return {"jsonrpc": "2.0", "id": msg_id, "result": result}
        except Exception as exc:  # pragma: no cover
            return {"jsonrpc": "2.0", "id": msg_id, "result": _text_result(str(exc), is_error=True)}

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio(stdin: TextIO | None = None, stdout: TextIO | None = None) -> None:
    """Run the MCP JSON-RPC 2.0 stdio loop."""
    in_stream = sys.stdin if stdin is None else stdin
    out_stream = sys.stdout if stdout is None else stdout

    def send(message: dict[str, Any]) -> None:
        out_stream.write(json.dumps(message) + "\n")
        out_stream.flush()

    for raw_line in in_stream:
        line = raw_line.strip().lstrip("\ufeff")
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            send(err)
            continue

        if not isinstance(msg, dict):
            continue
        response = handle_jsonrpc_message(msg, notify=send)
        if response is not None:
            send(response)


LOOPBACK_HOST = "127.0.0.1"

# Addresses that expose the listener to every interface rather than one.
_WILDCARD_HOSTS = frozenset({"0.0.0.0", "::", "*", "0:0:0:0:0:0:0:0"})


def is_loopback_host(host: str) -> bool:
    """Return True when ``host`` binds only to this machine's loopback interface."""
    value = (host or "").strip().lower()
    if not value:
        return False
    if value in {"localhost", "loopback"}:
        return True
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return address.is_loopback


def exposure_warning(host: str, port: int) -> str | None:
    """Return a warning for a listener reachable off-device, or None for loopback."""
    if is_loopback_host(host):
        return None
    value = (host or "").strip().lower()
    if value in _WILDCARD_HOSTS:
        return (
            f"Binding the MCP server to {value} accepts connections from anything that can reach this "
            f"machine, and every tool call runs local commands with your privileges. Use "
            f"--host {LOOPBACK_HOST} unless a firewall or an authenticating proxy is in front of "
            f"http://{value}:{port}/mcp."
        )
    return (
        f"Binding the MCP server to {host} makes it reachable from other machines on this network, "
        f"not just this one. Use --host {LOOPBACK_HOST} unless that exposure is intended."
    )


def serve_http(host: str = LOOPBACK_HOST, port: int = 8765) -> None:
    """Run a lightweight Streamable HTTP / JSON-RPC MCP server on localhost."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class _MCPHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/health":
                body = json.dumps({"status": "ok", "version": __version__}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            if self.path not in ("/mcp", "/"):
                self.send_response(404)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                self.send_response(400)
                self.end_headers()
                return
            resp = handle_jsonrpc_message(msg)
            if resp is None:
                self.send_response(202)
                self.end_headers()
                return
            body = json.dumps(resp).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer((host, port), _MCPHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

"""Render shareable Markdown and standalone HTML diagnostic reports."""

from __future__ import annotations

import getpass
import html
import json
import platform
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import quote

from win_dev_doctor import __version__
from win_dev_doctor.models import CheckResult, Status


def redact_text(text: str, username: str) -> str:
    """Mask the local OS username in Windows and POSIX paths."""
    if not username or len(username) < 2:
        return text
    return text.replace(f"\\{username}\\", "\\<USER>\\").replace(f"/{username}/", "/<USER>/")


def _clean(text: str, username: str, *, redact: bool) -> str:
    return redact_text(text, username) if redact else text


def render_sarif_report(results: list[CheckResult], *, location: Path | None = None) -> str:
    """Render warnings and failures as a SARIF 2.1.0 report."""
    levels = {Status.WARN: "warning", Status.FAIL: "error"}
    rules = []
    findings = []
    username = getpass.getuser()
    for result in results:
        if result.status not in levels:
            continue
        rules.append({"id": result.check_id, "shortDescription": {"text": result.name}})
        finding: dict[str, Any] = {
            "ruleId": result.check_id,
            "level": levels[result.status],
            "message": {"text": redact_text(result.summary, username)},
        }
        if location is not None:
            finding["locations"] = [{"physicalLocation": {
                "artifactLocation": {"uri": quote(location.as_posix())},
                "region": {"startLine": 1},
            }}]
        findings.append(finding)

    return json.dumps({
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "win-dev-doctor", "version": __version__, "rules": rules}},
            "results": findings,
        }],
    }, indent=2)


def render_markdown_report(results: list[CheckResult], *, redact: bool = True) -> str:
    """Format diagnostic results as a shareable Markdown document."""
    username = getpass.getuser()
    lines = [
        f"# win-dev-doctor Report (`v{__version__}`)",
        "",
        f"- **OS:** {platform.platform()}",
        f"- **Python:** {platform.python_version()}",
        "",
        "| Status | Check | Summary |",
        "|---|---|---|",
    ]
    for res in results:
        summary = _clean(res.summary, username, redact=redact)
        lines.append(f"| `{res.status.value.upper()}` | {res.name} | {summary} |")

    for res in results:
        if not res.details and not res.fix_hint:
            continue
        lines.extend(["", f"### {res.name} (`{res.check_id}`)"])
        for detail in res.details:
            lines.append(f"- {_clean(detail, username, redact=redact)}")
        if res.fix_hint:
            lines.append(f"- **Fix:** {_clean(res.fix_hint, username, redact=redact)}")

    return "\n".join(lines) + "\n"


def render_html_report(results: list[CheckResult], *, redact: bool = True) -> str:
    """Format diagnostic results as a self-contained HTML dashboard."""
    username = getpass.getuser()
    counts = Counter(r.status for r in results)

    summary_cards = []
    for status in (Status.OK, Status.WARN, Status.FAIL, Status.INFO):
        summary_cards.append(
            f'<div class="kpi status-{status.value}">'
            f'<span class="kpi-num">{counts.get(status, 0)}</span>'
            f'<span class="kpi-label">{status.value.upper()}</span></div>'
        )

    rows = []
    for res in results:
        badge = f'<span class="pill status-{res.status.value}">{res.status.value.upper()}</span>'
        summary_html = html.escape(_clean(res.summary, username, redact=redact))
        details_html = ""
        if res.details or res.fix_hint:
            items = "".join(
                f"<li>{html.escape(_clean(d, username, redact=redact))}</li>" for d in res.details
            )
            hint = ""
            if res.fix_hint:
                clean_hint = html.escape(_clean(res.fix_hint, username, redact=redact))
                hint = f'<div class="hint"><strong>Fix:</strong> <code>{clean_hint}</code></div>'
            details_html = f'<ul class="details">{items}</ul>{hint}'

        rows.append(
            "<tr>"
            f"<td>{badge}</td>"
            f'<td><div class="chk-name">{html.escape(res.name)}</div>'
            f'<div class="chk-meta">{html.escape(res.check_id)} · {html.escape(res.category)}</div></td>'
            f"<td><div>{summary_html}</div>{details_html}</td>"
            "</tr>"
        )

    os_info = html.escape(platform.platform())
    py_info = html.escape(platform.python_version())
    ver = html.escape(__version__)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>win-dev-doctor Report (v{ver})</title>
<style>
  :root {{
    color-scheme: dark;
    --page: #0b1017; --text: #e6edf3; --surface: #111823; --header: #151e2b; --border: #263140;
    --muted: #8b949e; --secondary: #9fb0c3;
    --ok: #22c55e; --info: #38bdf8; --warn: #eab308; --fail: #ff7171;
  }}
  :root[data-theme="light"] {{
    color-scheme: light;
    --page: #fff; --text: #1f2937; --surface: #fff; --header: #f1f5f9; --border: #cbd5e1;
    --muted: #475569; --secondary: #334155;
    --ok: #166534; --info: #075985; --warn: #794400; --fail: #991b1b;
  }}
  .status-ok {{ --status: var(--ok); }}
  .status-info {{ --status: var(--info); }}
  .status-warn {{ --status: var(--warn); }}
  .status-fail {{ --status: var(--fail); }}
  .kpi, .pill {{
    --tint: color-mix(in srgb, var(--status) 12%, var(--surface));
    --outline: color-mix(in srgb, var(--status) 40%, var(--surface));
  }}
  #theme-toggle {{
    padding: 6px 12px; font: inherit; color: var(--text); background: var(--header);
    border: 1px solid var(--muted); border-radius: 6px; cursor: pointer;
  }}
  #theme-toggle[aria-pressed="true"] {{ background: var(--info); color: var(--page); }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 32px 20px;
    background: var(--page); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    line-height: 1.5;
  }}
  .wrap {{ max-width: 980px; margin: 0 auto; }}
  header {{
    display: flex; flex-wrap: wrap; justify-content: space-between; gap: 16px;
    align-items: center; margin-bottom: 24px;
  }}
  h1 {{ margin: 0; font-size: 26px; font-weight: 700; }}
  h1 span {{ color: var(--info); }}
  .meta {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
  .kpis {{
    display: grid; grid-template-columns: repeat(4, minmax(110px, 1fr)); gap: 12px; margin-bottom: 24px;
  }}
  .kpi {{
    border: 1px solid var(--outline); background: var(--tint); border-radius: 10px; padding: 12px 16px;
    display: flex; flex-direction: column;
  }}
  .kpi-num {{ color: var(--status); font-size: 26px; font-weight: 700; line-height: 1.1; }}
  .kpi-label {{ font-size: 12px; color: var(--secondary); margin-top: 4px; letter-spacing: 0.6px; }}
  .card {{
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px; overflow: hidden;
  }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{
    text-align: left; padding: 14px 16px; border-bottom: 1px solid var(--border); vertical-align: top;
  }}
  th {{
    background: var(--header); font-size: 12px; text-transform: uppercase;
    letter-spacing: 0.6px; color: var(--muted);
  }}
  tr:last-child td {{ border-bottom: none; }}
  .pill {{
    display: inline-block; padding: 3px 10px; border-radius: 999px; border: 1px solid var(--outline);
    background: var(--tint); color: var(--status); font-size: 11.5px; font-weight: 700; letter-spacing: 0.5px;
  }}
  .chk-name {{ font-weight: 600; color: var(--text); }}
  .chk-meta {{ font-size: 12px; color: var(--muted); font-family: ui-monospace, Consolas, monospace; }}
  .details {{ margin: 8px 0 0; padding-left: 18px; color: var(--secondary); font-size: 13px; }}
  .hint {{ margin-top: 8px; font-size: 12.5px; color: var(--secondary); }}
  code {{
    background: var(--page); border: 1px solid var(--border); border-radius: 6px;
    padding: 2px 6px; font-family: ui-monospace, Consolas, monospace; font-size: 12px;
  }}
  @media (max-width: 680px) {{
    .kpis {{ grid-template-columns: repeat(2, 1fr); }}
  }}
</style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>win-dev-<span>doctor</span> report</h1>
        <div class="meta">v{ver} &middot; {os_info} &middot; Python {py_info}</div>
      </div>
      <button type="button" id="theme-toggle" aria-pressed="false" hidden>Light mode</button>
    </header>
    <section class="kpis">{''.join(summary_cards)}</section>
    <div class="card">
      <table>
        <thead><tr><th>Status</th><th>Check</th><th>Details</th></tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
    </div>
  </div>
<script>
  const toggle = document.getElementById("theme-toggle");
  toggle.hidden = false;
  toggle.addEventListener("click", () => {{
    const light = toggle.getAttribute("aria-pressed") !== "true";
    document.documentElement.dataset.theme = light ? "light" : "dark";
    toggle.setAttribute("aria-pressed", String(light));
  }});
</script>
</body>
</html>
"""


def export_diagnostic_bundle(
    output_zip: Path,
    results: list[CheckResult],
    path_data: dict[str, Any],
    *,
    redact: bool = True,
) -> Path:
    """Write a redacted diagnostic zip bundle containing HTML, Markdown, checks JSON, and PATH dump."""
    username = getpass.getuser()
    checks_json = _clean(json.dumps([r.to_dict() for r in results], indent=2), username, redact=redact)
    path_json = _clean(json.dumps(path_data, indent=2), username, redact=redact)
    md_text = render_markdown_report(results, redact=redact)
    html_text = render_html_report(results, redact=redact)

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("report.html", html_text)
        zf.writestr("report.md", md_text)
        zf.writestr("checks.json", checks_json)
        zf.writestr("path.json", path_json)
    return output_zip

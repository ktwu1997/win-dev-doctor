# Roadmap & Versioning Policy

- **Current phase:** `0.x.x` (Beta) — iterating on backlog issues and community PRs.
- **Milestone `1.0.0` (Stable Release):**
  - Trigger: after closing the main backlog (~98 remaining issues).
  - Update `Development Status :: 5 - Production/Stable` in `pyproject.toml`.
  - Announce `1.0.0` on Reddit / Hacker News / X / Dev.to.
- **Post-`1.0.0` (Strict SemVer):**
  - `1.0.x` (Patch): bug fixes, output formatting tweaks, minor improvements to existing checks.
  - `1.x.0` (Minor): new checks/tools/features without breaking existing CLI flags or JSON schemas.
  - `2.0.0` (Major): breaking CLI or JSON output changes.

## Post-1.0.0 Backlog Plan (30-40 New Issues, Do Not Create Until 1.0.0 Ships)

1. **Bug Hunting & Edge Cases (`bug`, 10-12 issues):**
   - Cyrillic & spaces in Windows paths (`C:\Program Files\...`, non-ASCII usernames).
   - Subprocess timeouts on hung tools (Docker Desktop, WSL2) so `wdd check` never hangs.
   - Legacy PowerShell / CMD encoding (`cp1251` / `cp866`) for Unicode tables and colors.
   - Duplicate check IDs / registry conflicts test.
2. **New Features & MCP (`enhancement`, 15-20 issues):**
   - Additional MCP clients in `wdd setup` (e.g., Continue.dev, Roo Code).
   - Safer `wdd fix` flows (`--dry-run` exact fix commands, interactive PATH edits).
   - LLM-friendly compact report export (`--format markdown` / clipboard).
   - New stacks (e.g., Ollama / LM Studio GPU & port checks).
3. **Docs & Polish (`documentation` / `good first issue`, 5-8 issues):**
   - Auto-generated full checks table in `README.md`.
   - Updated badges & demo GIF/SVG.

# Changelog

All notable changes to `win-dev-doctor` are documented in this file.

## [0.4.3] - 2026-12-09

### Added
- HTTP/SSE MCP transport (`wdd mcp --transport http`), interactive TUI mode (`wdd tui`), and Windows symlinks/Developer Mode helper (`symlinks` check).
- Entry-point plugin discovery (`win_dev_doctor.checks` entry points) in `registry.py`.
- `readOnlyHint` and `destructiveHint` MCP tool annotations.
- `power_plan` and `app_aliases` diagnostics checks, plus persisted Windows PATH snapshot export/compare (`#309`).

### Fixed
- Cross-platform path normalization in `app_aliases` check for Linux/macOS CI.
- Disabled `uv` cache in `ci.yml` during GitHub Actions cache service outage.

## [0.4.2] - 2026-12-08

### Added
- 20+ new community-contributed checks & diagnostics: `py_packaging`, `dotnet`, `dust`, `minikube`, `js_global_path`, `biome`, `kind`, `python_launcher`, `sops`, `age`, `media_cli` (FFmpeg/ImageMagick), `git_defaults`, `trivy`, `gomodcache`, `tilt`, `direnv_hook`, `pipx`, and `gitignore_global`.
- `wdd clean --json` / JSON cache size & cleanup reporting, `.pre-commit-hooks.yaml`, and faster CI (`uv` cache + Python 3.12 macOS matrix).
- Expanded test suite to **517 passing unit tests**.

## [0.4.1] - 2026-12-07

### Added
- `wdd ports --count` to print only the number of listening ports.
- `wdd check --plain` for plain ASCII status tags (`[PASS]`, `[WARN]`, `[FAIL]`).
- 24 community-contributed developer tool & environment checks: `act`, `bandwhich`, `bat`, `btm` (bottom), `delta`, `fd`, `fzf`, `hyperfine`, `jq`, `make`, `mise`, `mkcert`, `ngrok`, `path_length` (Windows User PATH length warning), `procs`, `pyenv`, `ripgrep`, `sd`, `shellcheck`, `shfmt`, `tokei`, `xh`, `yq`, and `zig`.
- Expanded test suite to 398 passing unit tests.

## [0.4.0] - 2026-12-06

### Added
- `preview_fixes` and `generate_report` MCP tools in `wdd mcp` (8 tools total).
- `wdd ports --watch` (`--interval`) live terminal port monitor.
- `wdd config` (`--json`) to inspect detected AI MCP clients and config paths.
- Community-contributed checks and CLI flags: Hyper-V/WinNAT excluded TCP port ranges (`excluded_ports`), Go toolchain (`golang`), Git LFS (`git_lfs`), GitHub CLI auth (`gh_cli`), custom SSL CA bundle (`ssl_ca`), Linux inotify/open-file limits (`linux_limits`), `wdd version --verbose`, `--no-color`, and `wdd list --json`.

## [0.3.3] - 2026-12-05

### Added
- `wdd check --strict`, `wdd check --quiet` / `-q`, `wdd report --only`, and `wdd clean --older-than`.
- Automated PyPI Trusted Publishing in `release.yml`.

## [0.3.2] - 2026-12-04

### Added
- `wdd setup` to auto-configure Claude Desktop, Claude Code, Cursor, and VS Code with `.bak` backups.
- `wdd report -o report.html` standalone dark HTML diagnostic report.

## [0.3.0] - 2026-12-04

### Added
- `wdd fix` with timestamped JSON backups and `--rollback`.

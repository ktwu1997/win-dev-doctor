# Changelog

All notable changes to `win-dev-doctor` are documented in this file.

## [0.4.6] - 2026-12-12

### Added
- **CLI & Reporting:**
  - `wdd check --category` (`-c`) to filter checks by category (`#379`), `--parallel` for bounded concurrent execution (`#376`), and `--deep` opt-in checks.
  - `wdd completion powershell|pwsh|bash` shell completion generator (`#390`).
  - `wdd kill --name` with `--dry-run` preview and PID reuse protection (`#399`).
  - `wdd ports --docker` to map listening TCP ports to Docker containers (`#391`), plus `--verbose` (`-v`) redacted command previews (`#400`).
  - SARIF diagnostic export (`#383`), stale workspace build directory scanner (`#401`).
- **MCP Server & Clients:**
  - `win-dev-doctor://report` (Markdown) and `win-dev-doctor://path` (JSON) MCP resources (`#394`).
  - MCP check progress notifications (`notifications/progress`) and per-check durations (`#395`).
  - Opt-in MCP client registration tool (`#402`) and setup support for **Windsurf, Zed, and Cline** (`#396`).
- **35+ New Diagnostics:**
  - Windows system & environment: `dev_drive`, `pending_reboot`, `clock_sync`, `virtualization`, `onedrive`, `recent_crashes`, `temp_bloat`, `browser_caches`, `powershell_policy`, `encoding`.
  - Toolchains & package managers: `winget`, `scoop`, `ruby`, `conda`, `python_env`, `pipx_tool`, `poetry_tool`, `dotnet`, `msvc`, `cpp_tools`, `java_android`, `xcode_clt`, `homebrew`, `docker`, `local_dbs`, `ide_cli`, `deno`, `fnm`, `eza`, `zoxide`, `starship`, `httpie`, `helm`, `kubectl`, `uv_tool`, `php_env`, `postgres`, `jvm_build`, `cloud_cli`, `task_runner`.

### Fixed
- Decode localized Windows diagnostic output (`#377`) and improve Git signing checks (`#380`).

## [0.4.5] - 2026-12-11 (1-Week Anniversary Release)

### Added
- 12 new community-contributed checks: `path_length` (persisted Windows PATH length limits, `#332`), `cloudflared` (`#333`), `watchexec` (`#334`), `pre_commit` (`#335`), `cuda` (`#336`), `corepack` (`#337`), `terraform` / OpenTofu (`#338`), `git_signing` (`#339`), `choco` (`#340`), `just` (`#341`), `lazygit` (`#342`), and `bun` (`#343`).

### Fixed
- Pinned `README.md` CI badge to `branch=main` and dropped `macos-latest` from `ci.yml` due to GitHub Actions queue timeouts.

### Contributors
Huge thank you to everyone who contributed during the first week of `win-dev-doctor`:
`@reillywalter`, `@FranklinNexus`, `@Alkhanizi-hashem`, `@Yaswanth-15`, `@ktwu1997`, `@hedigrrr1`, `@NginxL`, `@adhirajdevtiwari`, `@ryzetv7505`, `@Mugunth007`, `@devashish10079`, `@friedman-max`, `@rithuvarshiniudhayakumar-oss`, `@Aadithya-kl`, `@omarelshamy25x`, `@ocakciomursel-pixel`, `@Daronely`, `@amulyapalani`, `@Yash200531`, `@Priyanshu8959`, `@kalongol`, `@mir-ashiq`, `@qorud02`, `@zaytrillinaudio`, `@janya-mahesh`, `@s1reyash`, `@prathameshsawant6636`, `@TheNinoDev`, `@Turbo-Light`, `@KiranSinha872`, `@chenxiaokeng666-prog`, `@gardemia-desing`, `@anushkasingh-commits`, `@Abdulrehman1978`.

## [0.4.4] - 2026-12-10

### Added
- `wdd init` command to generate a `.wdd.toml` project config with auto-detected checks.
- `wdd fix --interactive` (`-i`) step-by-step confirmation wizard for PATH and Git fixes.
- `wdd://report` MCP resource (`resources/list` and `resources/read`) plus MCP troubleshooting prompts (`#322`).
- 15 new community-contributed checks: `kustomize`, `oxlint`, `clang`, `starship_config`, `taskwarrior`, `glow`, `pip_config`, `poetry_tool`, `ruff_tool`, `windows_terminal`, `tldr`, `volta`, `k9s`, `caddy`, and `lazydocker`.
- Light mode for standalone HTML reports (`#310`), JSON Schema output (`#314`), saved check report diffing (`#315`), `wdd setup --status` (`#316`), and README MCP client table (`#319`).
- Expanded test suite to **635 passing unit tests** with **33 contributors**.

### Fixed
- Recognize PATH directory aliases without reporting false shadows (`#318`).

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

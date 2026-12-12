"""Tests for the Scoop bucket manifest."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "bucket" / "win-dev-doctor.json"
RELEASE_URL = (
    "https://github.com/reillywalter/win-dev-doctor/releases/download/"
    "v{version}/wdd-windows-amd64.exe#/wdd.exe"
)


def _manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def test_scoop_manifest_installs_the_release_exe() -> None:
    manifest = _manifest()
    release = manifest["architecture"]["64bit"]

    assert re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"])
    assert release["url"] == RELEASE_URL.format(version=manifest["version"])
    assert re.fullmatch(r"[0-9a-f]{64}", release["hash"])
    assert manifest["bin"] == "wdd.exe"
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://github.com/reillywalter/win-dev-doctor"


def test_scoop_manifest_autoupdates_from_github_releases() -> None:
    manifest = _manifest()
    autoupdate = manifest["autoupdate"]["architecture"]["64bit"]

    assert manifest["checkver"] == "github"
    assert autoupdate["url"] == RELEASE_URL.format(version="$version")
    assert autoupdate["hash"]["url"] == "$baseurl/SHA256SUMS.txt"


def test_release_workflow_updates_the_scoop_manifest() -> None:
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

    assert "dist/wdd-windows-amd64.exe" in workflow
    assert "dist/SHA256SUMS.txt" in workflow
    assert "bucket/win-dev-doctor.json" in workflow


# The real SHA256SUMS.txt of v0.4.6. The release job writes it with PowerShell's
# Set-Content, so its lines end with CRLF.
V046_SHA256SUMS = (
    b"ebbce377f9b0bc2f7d13969ca6cabbbc00ac5626953ce5a598f9973b30f67213  wdd-windows-amd64.exe\r\n"
    b"35d717d5fd0675bb24903455360fa4880697a9105d2faf893036d3e83665f87d  "
    b"win_dev_doctor-0.4.6-py3-none-any.whl\r\n"
    b"aa9a9a581d40e08b1b4a3461b390019aadd5a9905ff5ddbd4ad3f558dd476c42  win_dev_doctor-0.4.6.tar.gz\r\n"
)
NEXT_HASH = "0123456789abcdef" * 4
NEXT_SHA256SUMS = (
    f"{NEXT_HASH}  wdd-windows-amd64.exe\r\n{'f' * 64}  win_dev_doctor-0.4.7-py3-none-any.whl\r\n"
).encode("ascii")


def _load_updater():
    path = ROOT / "scripts" / "update_scoop_manifest.py"
    spec = importlib.util.spec_from_file_location("update_scoop_manifest", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_inputs(tmp_path: Path, sums: bytes, manifest: bytes | None = None) -> tuple[Path, Path]:
    sums_path = tmp_path / "SHA256SUMS.txt"
    sums_path.write_bytes(sums)
    manifest_path = tmp_path / "win-dev-doctor.json"
    manifest_path.write_bytes(MANIFEST.read_bytes() if manifest is None else manifest)
    return sums_path, manifest_path


def _run_updater(tag: str, sums_path: Path, manifest_path: Path) -> int:
    return _load_updater().main(["--tag", tag, "--sums", str(sums_path), "--manifest", str(manifest_path)])


def test_updater_reads_the_hash_from_a_crlf_sha256sums(tmp_path: Path) -> None:
    sums_path, manifest_path = _write_inputs(tmp_path, NEXT_SHA256SUMS)

    assert _run_updater("v0.4.7", sums_path, manifest_path) == 0

    updated = json.loads(manifest_path.read_text(encoding="utf-8"))
    original = _manifest()
    assert updated["version"] == "0.4.7"
    assert updated["architecture"]["64bit"] == {
        "url": RELEASE_URL.format(version="0.4.7"),
        "hash": NEXT_HASH,
    }
    for key in ("description", "homepage", "license", "bin", "checkver", "autoupdate"):
        assert updated[key] == original[key]


def test_updater_reproduces_the_committed_manifest_from_the_v046_release(tmp_path: Path) -> None:
    older = _manifest()
    older["version"] = "0.4.5"
    older["architecture"]["64bit"] = {"url": RELEASE_URL.format(version="0.4.5"), "hash": "0" * 64}
    sums_path, manifest_path = _write_inputs(
        tmp_path, V046_SHA256SUMS, (json.dumps(older, indent=4) + "\n").encode("utf-8")
    )

    assert _run_updater("v0.4.6", sums_path, manifest_path) == 0

    # The updater writes LF; a Windows checkout may have turned the committed file into CRLF.
    assert manifest_path.read_bytes() == MANIFEST.read_bytes().replace(b"\r\n", b"\n")


def test_updater_fails_when_the_exe_is_missing_from_sha256sums(tmp_path: Path) -> None:
    sums = f"{'a' * 64}  win_dev_doctor-0.4.7.tar.gz\r\n{'b' * 64}  wdd-windows-amd64.exe.sig\r\n".encode()
    sums_path, manifest_path = _write_inputs(tmp_path, sums)

    assert _run_updater("v0.4.7", sums_path, manifest_path) != 0
    assert manifest_path.read_bytes() == MANIFEST.read_bytes()


@pytest.mark.parametrize("tag", ["v0.5.0rc1", "v0.5.0-beta.1", "v1.0", "nightly"])
def test_updater_skips_tags_that_are_not_plain_versions(tmp_path: Path, tag: str) -> None:
    sums_path, manifest_path = _write_inputs(tmp_path, NEXT_SHA256SUMS)

    assert _run_updater(tag, sums_path, manifest_path) == 0
    assert manifest_path.read_bytes() == MANIFEST.read_bytes()


@pytest.mark.parametrize("tag", ["v0.4.6", "v0.4.5", "v0.3.10"])
def test_updater_skips_tags_that_are_not_newer_than_the_manifest(tmp_path: Path, tag: str) -> None:
    sums_path, manifest_path = _write_inputs(tmp_path, NEXT_SHA256SUMS)

    assert _run_updater(tag, sums_path, manifest_path) == 0
    assert manifest_path.read_bytes() == MANIFEST.read_bytes()


def _workflow_step_run(step_name: str) -> str:
    lines = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8").splitlines()
    start = lines.index(f"      - name: {step_name}")
    run_line = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "run: |")
    body = []
    for line in lines[run_line + 1 :]:
        if line.strip() and not line.startswith(" " * 10):
            break
        body.append(line[10:])
    return "\n".join(body).strip() + "\n"


@pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None, reason="runs the ubuntu job's bash step"
)
def test_release_workflow_step_updates_the_manifest_from_a_crlf_sha256sums(tmp_path: Path) -> None:
    work = tmp_path / "repo"
    (work / "bucket").mkdir(parents=True)
    shutil.copy(MANIFEST, work / "bucket" / "win-dev-doctor.json")
    if (ROOT / "scripts" / "update_scoop_manifest.py").exists():
        (work / "scripts").mkdir()
        shutil.copy(ROOT / "scripts" / "update_scoop_manifest.py", work / "scripts")
    sums = tmp_path / "release" / "SHA256SUMS.txt"
    sums.parent.mkdir()
    sums.write_bytes(NEXT_SHA256SUMS)
    runner_temp = tmp_path / "runner-temp"
    runner_temp.mkdir()

    # Stand-ins for the runner's gh (copies the release file into --dir) and python3.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(
        '#!/usr/bin/env bash\nwhile [ "$#" -gt 0 ]; do\n'
        '  if [ "$1" = "--dir" ]; then cp "$FAKE_SUMS" "$2/SHA256SUMS.txt"; fi\n'
        "  shift\ndone\n",
        encoding="utf-8",
    )
    python3 = bin_dir / "python3"
    python3.write_text(f'#!/usr/bin/env bash\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
    for tool in (gh, python3):
        tool.chmod(0o755)
    script = tmp_path / "step.sh"
    script.write_text(_workflow_step_run("Update bucket/win-dev-doctor.json"), encoding="utf-8")

    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "FAKE_SUMS": str(sums),
        "RUNNER_TEMP": str(runner_temp),
        "GITHUB_REPOSITORY": "reillywalter/win-dev-doctor",
        "GH_TOKEN": "unused",
        "TAG": "v0.4.7",
    }
    result = subprocess.run(
        ["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", str(script)],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    updated = json.loads((work / "bucket" / "win-dev-doctor.json").read_text(encoding="utf-8"))
    assert updated["version"] == "0.4.7"
    assert updated["architecture"]["64bit"]["url"] == RELEASE_URL.format(version="0.4.7")
    assert updated["architecture"]["64bit"]["hash"] == NEXT_HASH


def test_release_workflow_serializes_scoop_manifest_updates() -> None:
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    job = workflow.split("  update-scoop-manifest:\n", 1)[1].split("\n  build-unix:\n", 1)[0]

    assert "\n    concurrency:\n      group: update-scoop-manifest\n" in job
    assert "python3 scripts/update_scoop_manifest.py" in job

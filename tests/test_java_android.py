"""Test configured JDK and Android platform-tools detection."""

from __future__ import annotations

from win_dev_doctor.checks import java_android
from win_dev_doctor.models import Status
from win_dev_doctor.registry import discover_checks


def _windows(monkeypatch, tools):
    monkeypatch.setattr(java_android.sys, "platform", "win32")
    monkeypatch.setattr(java_android.shutil, "which", tools.get)
    for name in ("JAVA_HOME", "ANDROID_HOME", "ANDROID_SDK_ROOT"):
        monkeypatch.delenv(name, raising=False)


def test_missing_java_and_android_are_informational(monkeypatch) -> None:
    _windows(monkeypatch, {})
    assert java_android.JavaAndroidCheck().run().status is Status.INFO


def test_java_home_must_contain_java(monkeypatch, tmp_path) -> None:
    _windows(monkeypatch, {})
    monkeypatch.setenv("JAVA_HOME", str(tmp_path))
    result = java_android.JavaAndroidCheck().run()
    assert result.status is Status.WARN
    assert result.details == ["JAVA_HOME does not contain the Java executable"]


def test_oracle_shim_takes_precedence_over_jdk(monkeypatch, tmp_path) -> None:
    _windows(monkeypatch, {"java": "C:/Common Files/Oracle/Java/javapath/java.exe"})
    java = tmp_path / "jdk" / "bin" / "java.exe"
    java.parent.mkdir(parents=True)
    java.touch()
    monkeypatch.setenv("JAVA_HOME", str(java.parent.parent))
    result = java_android.JavaAndroidCheck().run()
    assert result.status is Status.WARN
    assert "Oracle javapath takes precedence over JAVA_HOME on PATH" in result.details


def test_android_platform_tools_need_path_when_sdk_is_configured(monkeypatch, tmp_path) -> None:
    adb = tmp_path / "sdk" / "platform-tools" / "adb.exe"
    adb.parent.mkdir(parents=True)
    adb.touch()
    _windows(monkeypatch, {})
    monkeypatch.setenv("ANDROID_SDK_ROOT", str(adb.parent.parent))
    result = java_android.JavaAndroidCheck().run()
    assert result.status is Status.WARN
    assert "ADB exists under the Android SDK, but adb is not on PATH" in result.details

    monkeypatch.setattr(java_android.shutil, "which", {"adb": str(adb)}.get)
    assert java_android.JavaAndroidCheck().run().status is Status.OK


def test_is_discovered() -> None:
    assert [check.id for check in discover_checks(["java-android"])] == ["java-android"]

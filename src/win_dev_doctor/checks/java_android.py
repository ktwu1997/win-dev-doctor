"""Check the Java and Android tool paths used by local builds."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from win_dev_doctor.models import BaseCheck, CheckResult, Status


class JavaAndroidCheck(BaseCheck):
    id = "java-android"
    name = "Java and Android SDK"
    category = "toolchain"
    description = "Check JAVA_HOME, Android SDK locations, and Java and ADB PATH precedence."
    order = 98

    def run(self) -> CheckResult:
        java_home = os.environ.get("JAVA_HOME")
        android_home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
        java = shutil.which("java")
        adb = shutil.which("adb")
        if not any((java_home, android_home, java, adb)):
            return CheckResult(
                self.id, self.name, self.category, Status.INFO, "No Java or Android tools detected"
            )

        windows = sys.platform == "win32"
        suffix = ".exe" if windows else ""
        details = [f"{name}: on PATH" for name, path in (("java", java), ("adb", adb)) if path]
        warnings = []
        if java_home:
            configured_java = Path(java_home) / "bin" / f"java{suffix}"
            if not configured_java.is_absolute() or not configured_java.is_file():
                warnings.append("JAVA_HOME does not contain the Java executable")
            else:
                details.append("JAVA_HOME contains a Java executable")
                if not java:
                    warnings.append("Java is not on PATH even though JAVA_HOME is set")
                elif (
                    windows
                    and Path(java).parent.name.casefold() == "javapath"
                    and "oracle" in {part.casefold() for part in Path(java).parts}
                ):
                    warnings.append("Oracle javapath takes precedence over JAVA_HOME on PATH")

        if android_home:
            root = Path(android_home)
            if not root.is_absolute() or not root.is_dir():
                warnings.append("Configured Android SDK directory is unavailable")
            elif (root / "platform-tools" / f"adb{suffix}").is_file():
                details.append("Android SDK contains platform-tools")
                if not adb:
                    warnings.append("ADB exists under the Android SDK, but adb is not on PATH")
            else:
                warnings.append("Android SDK platform-tools are missing")

        if warnings:
            return CheckResult(
                self.id,
                self.name,
                self.category,
                Status.WARN,
                "Review Java or Android SDK configuration",
                warnings + details,
                fix_hint="Verify the configured SDK locations and order of their bin directories on PATH.",
            )
        return CheckResult(
            self.id, self.name, self.category, Status.OK, "Java or Android tools detected", details
        )

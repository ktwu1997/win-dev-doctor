"""Tests for OllamaCheck."""

from __future__ import annotations

from types import SimpleNamespace

from win_dev_doctor.checks import ollama as ollama_mod
from win_dev_doctor.checks.ollama import OllamaCheck
from win_dev_doctor.models import Status


def test_ollama_not_found(monkeypatch) -> None:
    monkeypatch.setattr(ollama_mod.shutil, "which", lambda _name: None)
    res = OllamaCheck().run()
    assert res.status == Status.INFO
    assert "not found" in res.summary


def test_ollama_found_and_listening(monkeypatch) -> None:
    monkeypatch.setattr(ollama_mod.shutil, "which", lambda _name: "C:\\Ollama\\ollama.exe")
    monkeypatch.setattr(
        ollama_mod.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(stdout="ollama version is 0.5.1\n", stderr=""),
    )
    monkeypatch.setattr(ollama_mod, "_is_port_listening", lambda _port=11434: True)
    res = OllamaCheck().run()
    assert res.status == Status.OK
    assert "0.5.1" in res.summary
    assert "listening on :11434" in res.summary

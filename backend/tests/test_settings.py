from __future__ import annotations

import pytest

from backend.core.settings import get_settings, reset_settings_cache


def test_defaults() -> None:
    s = get_settings()
    assert s.host == "127.0.0.1"
    assert s.timezone == "Europe/London"
    assert s.day_rollover_hour == 4
    assert s.backup_keep == 14
    assert s.db_url == "sqlite://"  # test env override


def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FOCUSOS_PORT", "9999")
    monkeypatch.setenv("FOCUSOS_OLLAMA_MODEL", "llama3.2:3b")
    reset_settings_cache()
    s = get_settings()
    assert s.port == 9999
    assert s.ollama_model == "llama3.2:3b"


def test_anthropic_key_accepts_plain_env_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    reset_settings_cache()
    assert get_settings().anthropic_api_key == "sk-test"

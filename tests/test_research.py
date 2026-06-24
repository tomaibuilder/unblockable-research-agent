import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "research.py"


def load_research():
    spec = importlib.util.spec_from_file_location("research", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_placeholder_credentials_are_rejected(monkeypatch, capsys):
    research = load_research()
    monkeypatch.setenv("DATAIMPULSE_LOGIN", "your_proxy_username_here")
    monkeypatch.setenv("DATAIMPULSE_PASSWORD", "your_proxy_password_here")

    with pytest.raises(SystemExit) as exc:
        research.build_proxy()

    assert exc.value.code == 2
    assert "DataImpulse credentials not set" in capsys.readouterr().err


def test_search_falls_back_to_brave_when_duckduckgo_has_no_results(monkeypatch, capsys):
    research = load_research()
    monkeypatch.setattr(research, "build_proxy", lambda **kwargs: {"http": "proxy", "https": "proxy"})

    calls = []

    def fake_get(url, proxies, timeout=30, retries=3):
        calls.append(url)
        if "duckduckgo" in url:
            return SimpleNamespace(text='<html><title>DuckDuckGo</title></html>')
        return SimpleNamespace(
            text='''
            <html>
              <a href="https://code.claude.com/docs/en/skills">Claude skills docs</a>
              <a href="https://search.brave.com/help">ignore brave</a>
              <a href="https://github.com/anthropics/anthropic-cookbook">Cookbook</a>
            </html>
            '''
        )

    monkeypatch.setattr(research, "proxied_get", fake_get)
    args = SimpleNamespace(query="claude code skills", country=None, ttl=30, timeout=5, retries=1, limit=2)

    research.cmd_search(args)

    payload = json.loads(capsys.readouterr().out)
    assert payload["source"] == "brave"
    assert payload["urls"] == [
        "https://code.claude.com/docs/en/skills",
        "https://github.com/anthropics/anthropic-cookbook",
    ]
    assert any("duckduckgo" in call for call in calls)
    assert any("search.brave.com" in call for call in calls)


def test_search_returns_json_error_instead_of_traceback(monkeypatch, capsys):
    research = load_research()
    monkeypatch.setattr(research, "build_proxy", lambda **kwargs: {"http": "proxy", "https": "proxy"})

    def fake_get(*args, **kwargs):
        raise RuntimeError("network exploded")

    monkeypatch.setattr(research, "proxied_get", fake_get)
    args = SimpleNamespace(query="blocked site", country=None, ttl=30, timeout=5, retries=1, limit=2)

    research.cmd_search(args)

    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "error"
    assert payload["urls"] == []
    assert "network exploded" in payload["error"]


def test_fetch_marks_verification_wall_as_blocked(monkeypatch, capsys):
    research = load_research()
    monkeypatch.setattr(research, "build_proxy", lambda **kwargs: {"http": "proxy", "https": "proxy"})
    monkeypatch.setattr(
        research,
        "proxied_get",
        lambda *args, **kwargs: SimpleNamespace(
            status_code=200,
            url="https://www.reddit.com/r/ClaudeCode/",
            text="<html><title>Reddit - Please wait for verification</title><body>Please wait for verification</body></html>",
        ),
    )
    args = SimpleNamespace(
        urls=["https://www.reddit.com/r/ClaudeCode/"],
        country=None,
        sticky=False,
        session=0,
        ttl=30,
        timeout=5,
        retries=1,
        raw=False,
    )

    research.cmd_fetch(args)

    result = json.loads(capsys.readouterr().out)["results"][0]
    assert result["status"] == "blocked"
    assert "verification" in result["error"].lower()

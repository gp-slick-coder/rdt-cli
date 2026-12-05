"""Tests for the persistent request log and `rdt stats`."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from click.testing import CliRunner

from rdt_cli import request_log
from rdt_cli.cli import cli
from rdt_cli.commands.stats import parse_since, summarize
from rdt_cli.config import RuntimeConfig
from rdt_cli.exceptions import NotFoundError, RateLimitError, RedditApiError
from rdt_cli.fingerprint import BrowserFingerprint
from rdt_cli.session import SessionState
from rdt_cli.transports import ReadTransport, WriteTransport


def _entries(log_dir) -> list[dict]:
    lines: list[dict] = []
    for path in sorted(log_dir.glob("requests-*.jsonl")):
        lines += [json.loads(line) for line in path.read_text().splitlines()]
    return lines


def _transport(handler, cls=ReadTransport, *, max_retries: int = 3, session: SessionState | None = None):
    session = session or SessionState(cookies={})
    t = cls(
        session,
        config=RuntimeConfig(max_retries=max_retries),
        fingerprint=BrowserFingerprint.chrome133_mac(),
        request_delay=0,
    )
    t._http = httpx.Client(base_url="https://www.reddit.com", transport=httpx.MockTransport(handler))
    return t


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("rdt_cli.transports.time.sleep", lambda _s: None)


def test_success_is_logged_with_params_and_rate_limit(_isolated_request_log):
    def handler(request):
        return httpx.Response(
            200, json={"ok": 1},
            headers={"x-ratelimit-used": "12", "x-ratelimit-remaining": "88.0", "x-ratelimit-reset": "340"},
        )

    request_log.set_command("search")
    try:
        _transport(handler).request("GET", "/r/python/search.json", params={"q": "httpx", "limit": 5})
    finally:
        request_log.set_command(None)

    [e] = _entries(_isolated_request_log)
    assert e["outcome"] == "ok" and e["status"] == 200 and e["final"] is True
    assert e["transport"] == "read" and e["cmd"] == "search"
    assert e["host"] == "www.reddit.com"
    assert e["path"] == "/r/python/search.json"
    assert e["endpoint"] == "/r/{sub}/search.json"
    assert e["params"] == {"q": "httpx", "limit": 5}
    assert e["rl_used"] == 12 and e["rl_remaining"] == 88 and e["rl_reset"] == 340
    assert e["run"] == request_log.RUN_ID


def test_timeouts_are_logged_per_attempt(_isolated_request_log):
    def handler(request):
        raise httpx.ReadTimeout("timed out", request=request)

    with pytest.raises(RedditApiError):
        _transport(handler).request("GET", "/r/popular.json")

    entries = _entries(_isolated_request_log)
    assert [e["outcome"] for e in entries] == ["timeout"] * 3
    assert [e["attempt"] for e in entries] == [1, 2, 3]
    assert [e["final"] for e in entries] == [False, False, True]
    assert entries[0]["status"] is None and "ReadTimeout" in entries[0]["error"]
    assert entries[0]["endpoint"] == "/r/popular.json"


def test_rate_limit_then_success(_isolated_request_log):
    responses = iter([httpx.Response(429, headers={"Retry-After": "2"}), httpx.Response(200, json={})])
    _transport(lambda r: next(responses)).request("GET", "/.json")

    first, second = _entries(_isolated_request_log)
    assert first["outcome"] == "rate_limited" and first["retry_after"] == 2 and first["final"] is False
    assert second["outcome"] == "ok" and second["final"] is True


def test_rate_limit_exhausted(_isolated_request_log):
    with pytest.raises(RateLimitError):
        _transport(lambda r: httpx.Response(429), max_retries=2).request("GET", "/.json")
    assert [e["final"] for e in _entries(_isolated_request_log)] == [False, True]


def test_server_error_on_write_is_final_immediately(_isolated_request_log):
    session = SessionState(cookies={"reddit_session": "x"}, modhash="mh")
    session.refresh_capabilities()
    t = _transport(lambda r: httpx.Response(500, text="boom"), WriteTransport, session=session)
    with pytest.raises(RedditApiError):
        t.request("POST", "/svc/shreddit/graphql", json={"operation": "CreatePost", "variables": {}})

    [e] = _entries(_isolated_request_log)
    assert e["outcome"] == "http_5xx" and e["final"] is True
    assert e["gql_op"] == "CreatePost" and e["transport"] == "write"


def test_not_found_and_html(_isolated_request_log):
    with pytest.raises(NotFoundError):
        _transport(lambda r: httpx.Response(404)).request("GET", "/user/spez/about.json")
    with pytest.raises(RedditApiError):
        _transport(lambda r: httpx.Response(200, text="<html>login</html>")).request("GET", "/.json")

    nf, html = _entries(_isolated_request_log)
    assert nf["outcome"] == "http_4xx" and nf["endpoint"] == "/user/{name}/about.json"
    assert html["outcome"] == "html_instead_of_json"


def test_secrets_in_params_are_redacted(_isolated_request_log):
    client = httpx.Client(base_url="https://api.solvecaptcha.com",
                          transport=httpx.MockTransport(lambda r: httpx.Response(200, text="OK|1")))
    request_log.logged_request(client, "captcha", "GET", "/res.php", params={"key": "secret", "id": "42"})

    [e] = _entries(_isolated_request_log)
    assert e["params"] == {"key": "***", "id": "42"}
    assert e["transport"] == "captcha" and e["host"] == "api.solvecaptcha.com"
    assert "secret" not in json.dumps(e)


def test_disabled(monkeypatch, _isolated_request_log):
    monkeypatch.setenv("RDT_REQUEST_LOG", "0")
    _transport(lambda r: httpx.Response(200, json={})).request("GET", "/.json")
    assert not _isolated_request_log.exists()


def test_default_dir_follows_xdg_state_home(monkeypatch, tmp_path):
    monkeypatch.delenv("RDT_REQUEST_LOG_DIR")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert request_log.log_dir() == tmp_path / "state" / "rdt-cli" / "logs"
    monkeypatch.delenv("XDG_STATE_HOME")
    assert str(request_log.log_dir()).endswith(".local/state/rdt-cli/logs")


def test_old_files_are_pruned(monkeypatch, _isolated_request_log):
    monkeypatch.setattr(request_log, "_cleanup_done", False)
    monkeypatch.setenv("RDT_REQUEST_LOG_RETENTION_DAYS", "7")
    _isolated_request_log.mkdir(parents=True)
    old = request_log.log_file_for(datetime.now(timezone.utc).date() - timedelta(days=8))
    keep = request_log.log_file_for(datetime.now(timezone.utc).date() - timedelta(days=6))
    old.write_text("")
    keep.write_text("")

    _transport(lambda r: httpx.Response(200, json={})).request("GET", "/.json")
    assert not old.exists() and keep.exists()


def test_endpoint_normalization():
    n = request_log.normalize_endpoint
    assert n("/r/python/comments/abc123/some_title/.json") == "/r/{sub}/comments/{id}/.json"
    assert n("/comments/abc123.json") == "/comments/{id}.json"
    assert n("/r/popular.json") == "/r/popular.json"
    assert n("/r/python/new.json") == "/r/{sub}/new.json"
    assert n("/r/python.json") == "/r/{sub}.json"
    assert n("/user/spez/submitted.json") == "/user/{name}/submitted.json"


# ── rdt stats ───────────────────────────────────────────────────────


def _e(**kw):
    base = {"ts": "2026-11-28T10:00:00.000Z", "run": "r1", "cmd": "feed", "method": "GET",
            "host": "www.reddit.com", "endpoint": "/.json", "outcome": "ok", "final": True,
            "attempt": 1, "ms": 100}
    return {**base, **kw}


def test_summarize():
    report = summarize([
        _e(ms=100, rl_remaining=90, rl_used=10),
        _e(ms=300, outcome="timeout", final=False, error="ReadTimeout"),
        _e(ms=200, attempt=2, rl_remaining=50, rl_used=50),
        _e(run="r2", cmd="search", endpoint="/search.json", outcome="http_5xx", status=503, ms=50),
        _e(run="r2", cmd="search", host="api.reddit.com", endpoint="/search", ms=70),
    ])
    t = report["totals"]
    assert (t["runs"], t["calls"], t["attempts"], t["retries"], t["failed_calls"]) == (2, 4, 5, 1, 1)
    assert t["success_rate"] == 75.0
    assert report["outcomes"] == {"ok": 3, "timeout": 1, "http_5xx": 1}
    assert report["rate_limit"]["min_remaining"] == 50 and report["rate_limit"]["max_used"] == 50

    home = next(r for r in report["endpoints"] if r["endpoint"] == "/.json")
    assert (home["attempts"], home["calls"], home["timeouts"], home["p50_ms"], home["max_ms"]) == (3, 2, 1, 200, 300)
    assert any(r["endpoint"] == "/search" for r in report["endpoints"])  # api. host is unprefixed

    feed = next(c for c in report["commands"] if c["cmd"] == "feed")
    assert feed["runs"] == 1 and feed["requests"] == 3 and feed["errors"] == 1
    assert [e["outcome"] for e in report["recent_errors"]] == ["timeout", "http_5xx"]


def test_parse_since():
    assert parse_since("30m") == timedelta(minutes=30)
    assert parse_since("7d") == timedelta(days=7)


def test_stats_command_json(_isolated_request_log):
    _transport(lambda r: httpx.Response(200, json={})).request("GET", "/r/python/hot.json")

    result = CliRunner().invoke(cli, ["stats", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["ok"] is True
    data = payload["data"]
    assert data["totals"]["attempts"] == 1
    assert data["endpoints"][0]["endpoint"] == "/r/{sub}/hot.json"
    assert data["log_dir"] == str(_isolated_request_log)


def test_stats_command_rich_empty():
    result = CliRunner().invoke(cli, ["stats"], env={"OUTPUT": "rich"})
    assert result.exit_code == 0, result.output
    assert "No requests logged" in result.output


# ── 429 handling via x-ratelimit-reset ──────────────────────────────


def test_rate_limit_wait_header_priority():
    from rdt_cli.transports import rate_limit_wait

    assert rate_limit_wait(httpx.Response(429, headers={"Retry-After": "3", "x-ratelimit-reset": "100"})) == 3
    assert rate_limit_wait(httpx.Response(429, headers={"x-ratelimit-reset": "8"})) == 9  # +1s margin
    assert rate_limit_wait(httpx.Response(429, headers={"x-ratelimit-reset": "junk"})) == 5
    assert rate_limit_wait(httpx.Response(429)) == 5


def test_long_rate_limit_reset_fails_fast(monkeypatch, _isolated_request_log):
    sleeps: list[float] = []
    monkeypatch.setattr("rdt_cli.transports.time.sleep", sleeps.append)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "143"})

    with pytest.raises(RateLimitError) as exc_info:
        _transport(handler).request("GET", "/r/popular.json")

    assert len(calls) == 1 and sleeps == []
    assert exc_info.value.retry_after == 144
    [e] = _entries(_isolated_request_log)
    assert e["outcome"] == "rate_limited" and e["final"] is True


def test_short_rate_limit_reset_waits_then_retries(monkeypatch, _isolated_request_log):
    sleeps: list[float] = []
    monkeypatch.setattr("rdt_cli.transports.time.sleep", sleeps.append)
    responses = iter([
        httpx.Response(429, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "4"}),
        httpx.Response(200, json={}),
    ])

    _transport(lambda r: next(responses)).request("GET", "/.json")

    assert sleeps == [5]
    first, second = _entries(_isolated_request_log)
    assert first["final"] is False and second["outcome"] == "ok"

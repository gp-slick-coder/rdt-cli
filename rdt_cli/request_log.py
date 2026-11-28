"""Persistent per-request log (JSONL) for every outgoing HTTP call.

One line is appended per HTTP *attempt* (retries are separate lines; the last
attempt of a logical call carries ``"final": true``). Files are written per day
to ``$XDG_STATE_HOME/rdt-cli/logs/requests-YYYY-MM-DD.jsonl`` (default
``~/.local/state/rdt-cli/logs``), so concurrent ``rdt`` processes only ever
append and no rotation is needed. Files older than the retention period are
deleted on the first write of a process.

Never logged: cookies, headers, request/response bodies. Query parameters are
logged (useful to see what was searched), with secrets such as API keys or the
modhash redacted.

Environment:
    RDT_REQUEST_LOG=0                  disable logging
    RDT_REQUEST_LOG_DIR=/path          override the log directory
    RDT_REQUEST_LOG_RETENTION_DAYS=30  days to keep (0 = keep forever)

Logging must never break a request: every filesystem error is swallowed.
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import httpx

ENV_ENABLED = "RDT_REQUEST_LOG"
ENV_DIR = "RDT_REQUEST_LOG_DIR"
ENV_RETENTION = "RDT_REQUEST_LOG_RETENTION_DAYS"
DEFAULT_RETENTION_DAYS = 30
FILE_PREFIX = "requests-"
FILE_SUFFIX = ".jsonl"

# Outcomes (one per attempt)
OK = "ok"
HTTP_4XX = "http_4xx"
HTTP_5XX = "http_5xx"
RATE_LIMITED = "rate_limited"
HTML_INSTEAD_OF_JSON = "html_instead_of_json"
TIMEOUT = "timeout"
NETWORK_ERROR = "network_error"
REQUEST_ERROR = "request_error"

_REDACTED_PARAMS = frozenset({
    "key", "api_key", "uh", "token", "csrf_token", "access_token",
    "signature", "x-amz-signature", "x-amz-credential", "x-amz-security-token",
})

# Collapse variable path segments so stats group by endpoint, not by subreddit/post.
_COMMENTS_RE = re.compile(r"/comments/[^/.]+(?:/[^/.]+)?")
_SUBREDDIT_RE = re.compile(r"^/r/([^/.]+)")
_USER_RE = re.compile(r"^/(?:user|u)/[^/.]+")
_MULTI_RE = re.compile(r"^/api/multi/user/[^/]+/m/[^/.]+")
_FIXED_SUBREDDITS = frozenset({"popular", "all"})

RUN_ID = uuid.uuid4().hex[:8]
_command: str | None = None
_cleanup_done = False


# ── Configuration ───────────────────────────────────────────────────


def is_enabled() -> bool:
    return os.getenv(ENV_ENABLED, "1").strip().lower() not in ("0", "false", "no", "off")


def log_dir() -> Path:
    override = os.getenv(ENV_DIR, "").strip()
    if override:
        return Path(override).expanduser()
    state_home = os.getenv("XDG_STATE_HOME", "").strip()
    base = Path(state_home) if state_home else Path.home() / ".local" / "state"
    return base / "rdt-cli" / "logs"


def retention_days() -> int:
    try:
        return max(0, int(os.getenv(ENV_RETENTION, str(DEFAULT_RETENTION_DAYS))))
    except ValueError:
        return DEFAULT_RETENTION_DAYS


def set_command(name: str | None) -> None:
    """Remember the CLI subcommand so every log line can be attributed to it."""
    global _command
    _command = name


def log_file_for(day: date) -> Path:
    return log_dir() / f"{FILE_PREFIX}{day.isoformat()}{FILE_SUFFIX}"


# ── Classification helpers ──────────────────────────────────────────


def normalize_endpoint(path: str) -> str:
    path = _COMMENTS_RE.sub("/comments/{id}", path)
    match = _SUBREDDIT_RE.match(path)
    if match and match.group(1).lower() not in _FIXED_SUBREDDITS:
        path = "/r/{sub}" + path[match.end():]
    path = _USER_RE.sub("/user/{name}", path)
    path = _MULTI_RE.sub("/api/multi/user/{name}/m/{feed}", path)
    return path or "/"


def outcome_for_response(resp: httpx.Response, *, expect_json: bool = False) -> str:
    code = resp.status_code
    if code == 429:
        return RATE_LIMITED
    if code >= 500:
        return HTTP_5XX
    if code >= 400:
        return HTTP_4XX
    if expect_json:
        try:
            if resp.text.lstrip().startswith("<"):
                return HTML_INSTEAD_OF_JSON
        except Exception:  # undecodable body — leave classification to the caller
            pass
    return OK


def outcome_for_exception(exc: BaseException) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return TIMEOUT
    if isinstance(exc, httpx.NetworkError):
        return NETWORK_ERROR
    return REQUEST_ERROR


def _float_header(resp: httpx.Response, name: str) -> float | None:
    value = resp.headers.get(name)
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _redact(params: dict[str, Any]) -> dict[str, Any]:
    return {k: ("***" if k.lower() in _REDACTED_PARAMS else v) for k, v in params.items()}


def _collect_params(url: str, params: Any) -> dict[str, Any] | None:
    merged: dict[str, Any] = dict(parse_qsl(urlsplit(url).query, keep_blank_values=True))
    if isinstance(params, dict):
        merged.update({str(k): v for k, v in params.items() if v is not None})
    elif params:
        try:
            merged.update(dict(params))
        except (TypeError, ValueError):
            pass
    return _redact(merged) if merged else None


# ── Writing ─────────────────────────────────────────────────────────


def record(
    *,
    transport: str,
    method: str,
    url: str,
    base_url: str | None = None,
    params: Any = None,
    outcome: str,
    duration: float,
    response: httpx.Response | None = None,
    error: BaseException | str | None = None,
    attempt: int = 1,
    final: bool = True,
    gql_op: str | None = None,
) -> None:
    """Append one attempt to today's log file. Never raises."""
    if not is_enabled():
        return
    try:
        full = url if "://" in url else (base_url or "") + url
        parts = urlsplit(full)
        path = parts.path or "/"
        entry: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "run": RUN_ID,
            "cmd": _command,
            "transport": transport,
            "method": method.upper(),
            "host": parts.netloc or None,
            "path": path,
            "endpoint": normalize_endpoint(path),
            "params": _collect_params(full, params),
            "gql_op": gql_op,
            "attempt": attempt,
            "final": final,
            "status": response.status_code if response is not None else None,
            "outcome": outcome,
            "ms": round(duration * 1000),
        }
        if response is not None:
            try:
                entry["bytes"] = len(response.content)
            except httpx.ResponseNotRead:
                entry["bytes"] = None
            entry["rl_used"] = _float_header(response, "x-ratelimit-used")
            entry["rl_remaining"] = _float_header(response, "x-ratelimit-remaining")
            entry["rl_reset"] = _float_header(response, "x-ratelimit-reset")
            if response.status_code == 429:
                entry["retry_after"] = _float_header(response, "retry-after")
        if error is not None:
            msg = f"{type(error).__name__}: {error}" if isinstance(error, BaseException) else str(error)
            entry["error"] = " ".join(msg.split())[:300]
        _append(json.dumps(entry, ensure_ascii=False, default=str))
    except Exception:  # pragma: no cover — logging must never break a request
        pass


def logged_request(
    client: httpx.Client, transport: str, method: str, url: str, **kwargs: Any
) -> httpx.Response:
    """``client.request`` that records the attempt (single attempt, no retry)."""
    base_url = str(client.base_url) or None
    t0 = time.time()
    try:
        resp = client.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        record(
            transport=transport, method=method, url=url, base_url=base_url, params=kwargs.get("params"),
            outcome=outcome_for_exception(exc), duration=time.time() - t0, error=exc,
        )
        raise
    record(
        transport=transport, method=method, url=url, base_url=base_url, params=kwargs.get("params"),
        outcome=outcome_for_response(resp), duration=time.time() - t0, response=resp,
    )
    return resp


def _append(line: str) -> None:
    path = log_file_for(datetime.now(timezone.utc).date())
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # One write() per line in append mode: lines from concurrent processes
        # don't interleave for lines this short.
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        return
    _cleanup_once()


def _cleanup_once() -> None:
    global _cleanup_done
    if _cleanup_done:
        return
    _cleanup_done = True
    keep = retention_days()
    if keep <= 0:
        return
    cutoff = datetime.now(timezone.utc).date() - timedelta(days=keep)
    for path, day in _iter_log_files():
        if day < cutoff:
            try:
                path.unlink()
            except OSError:
                pass


# ── Reading (used by `rdt stats`) ───────────────────────────────────


def _iter_log_files() -> Iterator[tuple[Path, date]]:
    directory = log_dir()
    try:
        candidates = sorted(directory.glob(f"{FILE_PREFIX}*{FILE_SUFFIX}"))
    except OSError:
        return
    for path in candidates:
        stem = path.name[len(FILE_PREFIX) : -len(FILE_SUFFIX)]
        try:
            yield path, date.fromisoformat(stem)
        except ValueError:
            continue


def read_entries(since: datetime) -> Iterator[dict[str, Any]]:
    """Yield log entries with ``ts >= since`` (aware datetime), oldest first."""
    since_utc = since.astimezone(timezone.utc)
    for path, day in _iter_log_files():
        if day < since_utc.date():
            continue
        try:
            fh = open(path, encoding="utf-8")
        except OSError:
            continue
        with fh:
            for line in fh:
                try:
                    entry = json.loads(line)
                    ts = datetime.fromisoformat(str(entry["ts"]).replace("Z", "+00:00"))
                except (ValueError, KeyError, TypeError):
                    continue
                if ts >= since_utc:
                    yield entry

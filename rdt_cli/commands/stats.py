"""`rdt stats` — summarize the persistent request log."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from typing import Any

import click
from rich.table import Table

from .. import request_log
from ._common import _stdout, maybe_print_structured, structured_output_options

_SINCE_RE = re.compile(r"^\s*(\d+)\s*([mhdw])\s*$")
_SINCE_UNITS = {"m": "minutes", "h": "hours", "d": "days", "w": "weeks"}
# Hosts shown without prefix: reads go to api., writes/graphql to www.
_DEFAULT_HOSTS = {"www.reddit.com", "api.reddit.com"}


def parse_since(value: str) -> timedelta:
    match = _SINCE_RE.match(value.lower())
    if not match:
        raise click.BadParameter("use e.g. 30m, 6h, 7d, 2w", param_hint="--since")
    return timedelta(**{_SINCE_UNITS[match.group(2)]: int(match.group(1))})


def _percentile(sorted_values: list[int], pct: float) -> int | None:
    if not sorted_values:
        return None
    rank = max(1, math.ceil(pct / 100 * len(sorted_values)))
    return sorted_values[rank - 1]


def endpoint_label(entry: dict[str, Any]) -> str:
    if entry.get("gql_op"):
        return f"graphql {entry['gql_op']}"
    endpoint = entry.get("endpoint") or entry.get("path") or "?"
    host = entry.get("host")
    if host and host not in _DEFAULT_HOSTS:
        return f"{host}{endpoint}"
    return endpoint


def summarize(entries: Iterable[dict[str, Any]], *, top: int = 20, recent_errors: int = 10) -> dict[str, Any]:
    """Aggregate request-log entries (one per HTTP attempt) into a report."""
    outcomes: Counter[str] = Counter()
    runs: dict[str, dict[str, Any]] = {}
    endpoints: dict[tuple[str, str], dict[str, Any]] = {}
    errors: list[dict[str, Any]] = []
    attempts = calls = failed_calls = 0
    rl_remaining: list[float] = []
    rl_used: list[float] = []
    first_ts = last_ts = None

    for e in entries:
        attempts += 1
        outcome = e.get("outcome", "?")
        outcomes[outcome] += 1
        is_final = bool(e.get("final", True))
        if is_final:
            calls += 1
            if outcome != request_log.OK:
                failed_calls += 1
        first_ts = first_ts or e.get("ts")
        last_ts = e.get("ts")

        run = runs.setdefault(e.get("run") or "?", {"cmd": e.get("cmd") or "?", "attempts": 0, "errors": 0})
        run["attempts"] += 1
        if outcome != request_log.OK:
            run["errors"] += 1

        key = (str(e.get("method", "?")), endpoint_label(e))
        ep = endpoints.setdefault(
            key, {"attempts": 0, "calls": 0, "errors": 0, "timeouts": 0, "rate_limited": 0, "ms": []}
        )
        ep["attempts"] += 1
        ep["calls"] += int(is_final)
        if outcome != request_log.OK:
            ep["errors"] += 1
        if outcome == request_log.TIMEOUT:
            ep["timeouts"] += 1
        if outcome == request_log.RATE_LIMITED:
            ep["rate_limited"] += 1
        if isinstance(e.get("ms"), int):
            ep["ms"].append(e["ms"])

        if isinstance(e.get("rl_remaining"), (int, float)):
            rl_remaining.append(e["rl_remaining"])
        if isinstance(e.get("rl_used"), (int, float)):
            rl_used.append(e["rl_used"])

        if outcome != request_log.OK:
            errors.append({
                "ts": e.get("ts"),
                "cmd": e.get("cmd"),
                "method": e.get("method"),
                "endpoint": endpoint_label(e),
                "status": e.get("status"),
                "outcome": outcome,
                "attempt": e.get("attempt"),
                "error": e.get("error"),
            })

    endpoint_rows = []
    for (method, label), ep in endpoints.items():
        ms = sorted(ep.pop("ms"))
        endpoint_rows.append({
            "method": method,
            "endpoint": label,
            **ep,
            "p50_ms": _percentile(ms, 50),
            "p95_ms": _percentile(ms, 95),
            "max_ms": ms[-1] if ms else None,
        })
    endpoint_rows.sort(key=lambda r: (-r["attempts"], r["endpoint"]))

    by_cmd: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for run in runs.values():
        by_cmd[run["cmd"]].append(run)
    command_rows = sorted(
        (
            {
                "cmd": cmd,
                "runs": len(rs),
                "requests": sum(r["attempts"] for r in rs),
                "avg_per_run": round(sum(r["attempts"] for r in rs) / len(rs), 1),
                "max_per_run": max(r["attempts"] for r in rs),
                "errors": sum(r["errors"] for r in rs),
            }
            for cmd, rs in by_cmd.items()
        ),
        key=lambda r: (-r["requests"], r["cmd"]),
    )

    return {
        "first": first_ts,
        "last": last_ts,
        "totals": {
            "runs": len(runs),
            "calls": calls,
            "attempts": attempts,
            "retries": attempts - calls,
            "failed_calls": failed_calls,
            "success_rate": round((calls - failed_calls) / calls * 100, 1) if calls else None,
        },
        "outcomes": dict(outcomes.most_common()),
        "rate_limit": {
            "min_remaining": min(rl_remaining) if rl_remaining else None,
            "max_used": max(rl_used) if rl_used else None,
            "rate_limited": outcomes.get(request_log.RATE_LIMITED, 0),
        },
        "endpoints": endpoint_rows[:top] if top > 0 else endpoint_rows,
        "endpoint_count": len(endpoint_rows),
        "commands": command_rows,
        "recent_errors": errors[-recent_errors:] if recent_errors > 0 else [],
    }


# ── Rendering ───────────────────────────────────────────────────────


def _fmt(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _render(report: dict[str, Any]) -> None:
    out = _stdout
    t = report["totals"]
    out.print(
        f"[bold]Request log[/bold] [dim]{report['since']} → now · {report['log_dir']}[/dim]"
    )
    if not t["attempts"]:
        out.print("[dim]No requests logged in this period.[/dim]")
        return

    rate = f"{t['success_rate']}%" if t["success_rate"] is not None else "-"
    out.print(
        f"{t['runs']} runs · {t['calls']} calls · {t['attempts']} HTTP attempts "
        f"({t['retries']} retries) · [{'green' if t['failed_calls'] == 0 else 'red'}]"
        f"{t['failed_calls']} failed[/] · success {rate}"
    )
    rl = report["rate_limit"]
    out.print(
        f"Rate limit: min remaining {_fmt(rl['min_remaining'])} · max used {_fmt(rl['max_used'])} "
        f"· 429s {rl['rate_limited']}"
    )
    out.print("Outcomes: " + ", ".join(
        f"[{'green' if k == request_log.OK else 'red'}]{k}[/] {v}" for k, v in report["outcomes"].items()
    ))

    table = Table(title=f"Endpoints (top {len(report['endpoints'])} of {report['endpoint_count']})",
                  title_justify="left", show_edge=False)
    for col, justify in (("Method", "left"), ("Endpoint", "left"), ("Attempts", "right"), ("Errors", "right"),
                         ("Timeouts", "right"), ("429", "right"), ("p50 ms", "right"), ("p95 ms", "right"),
                         ("max ms", "right")):
        table.add_column(col, justify=justify)  # type: ignore[arg-type]
    for r in report["endpoints"]:
        table.add_row(r["method"], r["endpoint"], str(r["attempts"]),
                      f"[red]{r['errors']}[/]" if r["errors"] else "0",
                      str(r["timeouts"]), str(r["rate_limited"]),
                      _fmt(r["p50_ms"]), _fmt(r["p95_ms"]), _fmt(r["max_ms"]))
    out.print()
    out.print(table)

    table = Table(title="Commands", title_justify="left", show_edge=False)
    for col, justify in (("Command", "left"), ("Runs", "right"), ("Requests", "right"),
                         ("Ø / run", "right"), ("max / run", "right"), ("Errors", "right")):
        table.add_column(col, justify=justify)  # type: ignore[arg-type]
    for r in report["commands"]:
        table.add_row(r["cmd"], str(r["runs"]), str(r["requests"]), _fmt(r["avg_per_run"]),
                      str(r["max_per_run"]), f"[red]{r['errors']}[/]" if r["errors"] else "0")
    out.print()
    out.print(table)

    if report["recent_errors"]:
        table = Table(title="Recent errors", title_justify="left", show_edge=False)
        for col in ("Time (UTC)", "Command", "Request", "Status", "Outcome", "Error"):
            table.add_column(col)
        for e in report["recent_errors"]:
            table.add_row(str(e["ts"])[:19].replace("T", " "), _fmt(e["cmd"]),
                          f"{e['method']} {e['endpoint']}", _fmt(e["status"]), e["outcome"],
                          (e["error"] or "")[:80])
        out.print()
        out.print(table)


@click.command()
@click.option("--since", "since", default="24h", show_default=True, help="Time window, e.g. 30m, 6h, 7d, 2w")
@click.option("--top", default=20, show_default=True, help="Number of endpoints to show (0 = all)")
@structured_output_options
def stats(since: str, top: int, as_json: bool, as_yaml: bool) -> None:
    """Show API request statistics from the local request log"""
    window = parse_since(since)
    since_dt = datetime.now(timezone.utc) - window
    report = summarize(request_log.read_entries(since_dt), top=top)
    report = {
        "since": since_dt.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "log_dir": str(request_log.log_dir()),
        "logging_enabled": request_log.is_enabled(),
        **report,
    }
    if maybe_print_structured(report, as_json=as_json, as_yaml=as_yaml):
        return
    _render(report)

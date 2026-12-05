"""HTTP transports for read and write Reddit requests."""

from __future__ import annotations

import logging
import random
import ssl
import time
from typing import Any

import httpx

from . import request_log
from .config import RuntimeConfig
from .constants import API_BASE_URL, BASE_URL
from .exceptions import (
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    RedditApiError,
    SessionExpiredError,
)
from .fingerprint import BrowserFingerprint
from .session import SessionState

logger = logging.getLogger(__name__)

RETRYABLE_SERVER_STATUSES = (500, 502, 503, 504)
DEFAULT_RATE_LIMIT_WAIT = 5.0


def rate_limit_wait(resp: httpx.Response) -> float:
    """Seconds to wait after a 429: ``Retry-After`` if sent, else Reddit's
    ``x-ratelimit-reset`` (seconds until the window resets, +1s margin), else
    a short default.
    """
    for header, margin in (("Retry-After", 0.0), ("x-ratelimit-reset", 1.0)):
        value = resp.headers.get(header)
        if value is None:
            continue
        try:
            return max(0.0, float(value)) + margin
        except ValueError:
            continue
    return DEFAULT_RATE_LIMIT_WAIT


def _graphql_operation(payload: Any) -> str | None:
    """Operation name of a shreddit GraphQL JSON body, for the request log."""
    if isinstance(payload, dict):
        op = payload.get("operation")
        if isinstance(op, str):
            return op
    return None


def build_ssl_context() -> ssl.SSLContext:
    """SSL context whose TLS fingerprint Reddit's WAF accepts.

    httpx/httpcore ship a curated, restricted cipher list. The resulting
    ClientHello fingerprint is rejected (HTTP 403 "blocked by network security")
    by Reddit's edge on POST /svc/shreddit/graphql — while reads and the legacy
    /api/* endpoints are unaffected. Python's stock cipher set passes, so we
    build a default context and reset it to OpenSSL's DEFAULT ciphers. Cert
    verification is preserved.
    """
    context = ssl.create_default_context()
    context.set_ciphers("DEFAULT")
    return context


SSL_CONTEXT = build_ssl_context()


class BaseTransport:
    """Shared retry, throttling, and cookie management."""

    # WriteTransport opts out: mutations aren't idempotent (a 500 may follow a
    # partial success) and recaptcha tokens are single-use, so a retry can at
    # best fail again and at worst double-post.
    retry_server_errors = True
    name = "base"  # transport label in the request log
    base_url = BASE_URL

    def __init__(
        self,
        session: SessionState,
        *,
        config: RuntimeConfig,
        fingerprint: BrowserFingerprint,
        request_delay: float,
    ) -> None:
        self.session = session
        self.config = config
        self.fingerprint = fingerprint
        self._request_delay = request_delay
        self._max_retries = config.max_retries
        self._last_request_time = 0.0
        self._request_count = 0
        self._http = httpx.Client(
            base_url=self.base_url,
            headers=self.default_headers(),
            cookies=session.cookies,
            follow_redirects=True,
            timeout=httpx.Timeout(config.timeout),
            verify=SSL_CONTEXT,
        )

    def close(self) -> None:
        self._http.close()

    @property
    def client(self) -> httpx.Client:
        return self._http

    @property
    def request_count(self) -> int:
        return self._request_count

    def default_headers(self) -> dict[str, str]:
        raise NotImplementedError

    def _rate_limit_delay(self) -> None:
        if self._request_delay <= 0:
            return
        elapsed = time.time() - self._last_request_time
        if elapsed < self._request_delay:
            jitter = max(0.0, random.gauss(0.3, 0.15))
            if random.random() < 0.05:
                jitter += random.uniform(2.0, 5.0)
            time.sleep(self._request_delay - elapsed + jitter)

    def _merge_response_cookies(self, resp: httpx.Response) -> None:
        for name, value in resp.cookies.items():
            if not value:
                continue
            self.client.cookies.set(name, value)
            self.session.cookies[name] = value
        self.session.refresh_capabilities()

    def _is_retryable(self, resp: httpx.Response) -> bool:
        if resp.status_code == 429:
            return rate_limit_wait(resp) <= self.config.max_rate_limit_wait
        return self.retry_server_errors and resp.status_code in RETRYABLE_SERVER_STATUSES

    def _send(self, method: str, url: str, *, attempt: int = 0, **kwargs: Any) -> httpx.Response:
        """One attempt: send, absorb Set-Cookie into the session, count, log.

        Every attempt — including timeouts and network errors — is appended to
        the persistent request log (see :mod:`rdt_cli.request_log`).
        """
        final_attempt = attempt + 1 >= self._max_retries
        log_fields = {
            "transport": self.name,
            "method": method,
            "url": url,
            "base_url": str(self.client.base_url),
            "params": kwargs.get("params"),
            "attempt": attempt + 1,
            "gql_op": _graphql_operation(kwargs.get("json")),
        }
        t0 = time.time()
        try:
            resp = self.client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            self._request_count += 1
            self._last_request_time = time.time()
            retryable = isinstance(exc, (httpx.TimeoutException, httpx.NetworkError))
            request_log.record(
                **log_fields,
                outcome=request_log.outcome_for_exception(exc),
                duration=time.time() - t0,
                error=exc,
                final=final_attempt or not retryable,
            )
            raise
        duration = time.time() - t0
        self._merge_response_cookies(resp)
        self._request_count += 1
        self._last_request_time = time.time()
        request_log.record(
            **log_fields,
            outcome=request_log.outcome_for_response(resp, expect_json=True),
            duration=duration,
            response=resp,
            final=final_attempt or not self._is_retryable(resp),
        )
        logger.info(
            "[#%d] %s %s -> %d (%.2fs)",
            self._request_count,
            method,
            url[:80],
            resp.status_code,
            duration,
        )
        return resp

    @staticmethod
    def _backoff(attempt: int, reason: str) -> None:
        wait = (2**attempt) + random.uniform(0, 1)
        logger.warning("%s, retrying in %.1fs", reason, wait)
        time.sleep(wait)

    @staticmethod
    def _terminal(resp: httpx.Response) -> Any:
        """Turn a non-retryable response into parsed JSON or a typed error."""
        if resp.status_code == 401:
            raise SessionExpiredError()
        if resp.status_code == 403:
            raise ForbiddenError()
        if resp.status_code == 404:
            raise NotFoundError()
        resp.raise_for_status()

        text = resp.text
        if text.strip().startswith("<"):
            raise RedditApiError("Received HTML instead of JSON (possible auth redirect)")
        if not text.strip():
            return {}
        return resp.json()

    def request(self, method: str, url: str, **kwargs: Any) -> Any:
        """Send with retry policy: 429 waits for Retry-After / x-ratelimit-reset
        (failing fast when that exceeds ``max_rate_limit_wait``); 5xx backs off
        exponentially (skipped when ``retry_server_errors`` is off) and the
        final error body is surfaced; network errors back off; other statuses
        resolve immediately via :meth:`_terminal`.
        """
        self._rate_limit_delay()
        last_exc: Exception | None = None
        last_error_resp: httpx.Response | None = None

        for attempt in range(self._max_retries):
            final = attempt + 1 >= self._max_retries
            try:
                resp = self._send(method, url, attempt=attempt, **kwargs)
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_exc = exc
                if not final:
                    self._backoff(attempt, f"Network error: {exc}")
                continue

            if resp.status_code == 429:
                wait = rate_limit_wait(resp)
                if final or wait > self.config.max_rate_limit_wait:
                    raise RateLimitError(retry_after=wait)
                logger.warning("Rate limited, retrying in %.1fs", wait)
                time.sleep(wait)
                continue

            if resp.status_code in RETRYABLE_SERVER_STATUSES:
                last_error_resp = resp
                if not self.retry_server_errors or final:
                    break  # raise below with the body, no further attempts
                self._backoff(attempt, f"HTTP {resp.status_code}")
                continue

            return self._terminal(resp)

        if last_error_resp is not None:
            # Surface the server's error body — it may carry the actual
            # failure reason as JSON.
            detail = " ".join(last_error_resp.text.split())[:500]
            raise RedditApiError(
                f"HTTP {last_error_resp.status_code}" + (f": {detail}" if detail else "")
            )
        if last_exc:
            raise RedditApiError(f"Request failed after {self._max_retries} retries: {last_exc}") from last_exc
        raise RedditApiError(f"Request failed after {self._max_retries} retries")


class ReadTransport(BaseTransport):
    """Transport for low-risk listing and detail requests (api.reddit.com)."""

    name = "read"
    base_url = API_BASE_URL

    def default_headers(self) -> dict[str, str]:
        return self.fingerprint.read_headers()


class WriteTransport(BaseTransport):
    """Transport for state-changing authenticated requests."""

    retry_server_errors = False
    name = "write"

    def default_headers(self) -> dict[str, str]:
        return self.fingerprint.write_headers(modhash=self.session.modhash)

    def request(self, method: str, url: str, **kwargs: Any) -> Any:
        if not self.session.can_write:
            raise RedditApiError("Session is not write-capable yet; run 'rdt status' or 'rdt whoami' to validate")

        headers = dict(kwargs.pop("headers", {}))
        headers.update(self.fingerprint.write_headers(modhash=self.session.modhash))

        if "json" in kwargs:
            # GraphQL / JSON writes (svc/shreddit/graphql): send application/json
            # and do not inject the form-style `uh` modhash. CSRF is carried in
            # the JSON body + cookie by the caller.
            headers["Content-Type"] = "application/json"
        else:
            data = kwargs.get("data")
            if isinstance(data, dict) and self.session.modhash and "uh" not in data:
                kwargs["data"] = {**data, "uh": self.session.modhash}

        kwargs["headers"] = headers
        return super().request(method, url, **kwargs)

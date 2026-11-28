"""Runtime configuration for transport, auth, and anti-detection defaults.

Also hosts loading of the optional user config file
(``~/.config/rdt-cli/config.json``) — plain JSON with settings like
``solvecaptcha_api_key`` that apply when no env var overrides them — and of
optional ``.env`` files (``./.env``, ``~/.config/rdt-cli/.env``).
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .constants import DOTENV_FILENAME, USER_CONFIG_FILE, USER_DOTENV_FILE

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RuntimeConfig:
    """Normalized runtime config used by transports and session validation."""

    timeout: float = 30.0
    read_request_delay: float = 1.0
    write_request_delay: float = 2.5
    max_retries: int = 3
    status_check_timeout: float = 10.0
    # On HTTP 429, sleep and retry only if Reddit's announced wait is at most
    # this long; otherwise fail fast instead of burning retries on a closed window.
    max_rate_limit_wait: float = 15.0


DEFAULT_CONFIG = RuntimeConfig()


def load_user_config() -> dict[str, Any]:
    """Load the optional user config file (``~/.config/rdt-cli/config.json``).

    Returns an empty dict when the file is absent, unreadable, or not a JSON
    object — the file is entirely optional and must never break the CLI.
    """
    try:
        data = json.loads(USER_CONFIG_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        logger.warning("Ignoring unreadable config file %s: %s", USER_CONFIG_FILE, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Ignoring config file %s: top level must be a JSON object", USER_CONFIG_FILE)
        return {}
    return data


# ── .env files ──────────────────────────────────────────────────────


def dotenv_paths() -> list[Path]:
    """Dotenv files checked at startup, highest priority first."""
    return [Path.cwd() / DOTENV_FILENAME, USER_DOTENV_FILE]


def parse_dotenv(text: str) -> dict[str, str]:
    """Parse dotenv text: ``KEY=value`` lines, optional ``export`` prefix.

    Blank lines and ``#`` comments are skipped. Values may be wrapped in single
    or double quotes (kept verbatim inside, so cookie values with ``;``/``=``
    survive); unquoted values lose a trailing `` # comment``. No variable
    interpolation or multi-line values.
    """
    result: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep or not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].rstrip()
        result[key] = value
    return result


def load_dotenv_files(paths: list[Path] | None = None) -> list[Path]:
    """Load variables from dotenv files into ``os.environ``.

    Variables already set in the environment are never overridden, and empty
    values are ignored (so a template line like ``RDT_SESSION=`` is harmless).
    Missing or unreadable files are skipped. Returns the files that were read.
    """
    loaded: list[Path] = []
    for path in dotenv_paths() if paths is None else paths:
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            continue
        except (OSError, UnicodeDecodeError) as exc:
            logger.warning("Ignoring unreadable env file %s: %s", path, exc)
            continue
        for key, value in parse_dotenv(text).items():
            if value and key not in os.environ:
                os.environ[key] = value
        loaded.append(path)
        logger.debug("Loaded env file %s", path)
    return loaded

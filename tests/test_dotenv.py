"""Loading of optional .env files (./.env, ~/.config/rdt-cli/.env)."""

from __future__ import annotations

import os

import pytest

from rdt_cli.config import load_dotenv_files, parse_dotenv

_KEYS = ("RDT_TEST_A", "RDT_TEST_B", "RDT_TEST_C")


@pytest.fixture(autouse=True)
def _clean_keys(monkeypatch):
    # delenv records the original state, so values load_dotenv_files writes
    # into os.environ are removed again after each test.
    for key in _KEYS:
        monkeypatch.delenv(key, raising=False)


class TestParseDotenv:
    def test_basic_comments_blanks_export(self):
        text = "# comment\n\nA=1\nexport B=2\n  C = 3  \n"
        assert parse_dotenv(text) == {"A": "1", "B": "2", "C": "3"}

    def test_quoted_values_kept_verbatim(self):
        text = "A='x=1; y=2 # not a comment'\nB=\"two words\"\n"
        assert parse_dotenv(text) == {"A": "x=1; y=2 # not a comment", "B": "two words"}

    def test_unquoted_inline_comment_stripped(self):
        assert parse_dotenv("A=abc # note") == {"A": "abc"}

    def test_value_may_contain_equals(self):
        assert parse_dotenv("A=a=b==") == {"A": "a=b=="}

    def test_invalid_lines_skipped(self):
        assert parse_dotenv("no_equals\n=novalue\nA=1") == {"A": "1"}

    def test_empty_value(self):
        assert parse_dotenv("RDT_SESSION=") == {"RDT_SESSION": ""}


class TestLoadDotenvFiles:
    def test_loads_into_environ(self, tmp_path):
        f = tmp_path / ".env"
        f.write_text("RDT_TEST_A=hello\n")
        assert load_dotenv_files([f]) == [f]
        assert os.environ["RDT_TEST_A"] == "hello"

    def test_existing_env_wins(self, tmp_path, monkeypatch):
        monkeypatch.setenv("RDT_TEST_A", "from-shell")
        f = tmp_path / ".env"
        f.write_text("RDT_TEST_A=from-file\n")
        load_dotenv_files([f])
        assert os.environ["RDT_TEST_A"] == "from-shell"

    def test_first_file_wins(self, tmp_path):
        first, second = tmp_path / "a.env", tmp_path / "b.env"
        first.write_text("RDT_TEST_A=first\n")
        second.write_text("RDT_TEST_A=second\nRDT_TEST_B=only-second\n")
        load_dotenv_files([first, second])
        assert os.environ["RDT_TEST_A"] == "first"
        assert os.environ["RDT_TEST_B"] == "only-second"

    def test_empty_values_ignored(self, tmp_path):
        f = tmp_path / ".env"
        f.write_text("RDT_TEST_C=\n")
        load_dotenv_files([f])
        assert "RDT_TEST_C" not in os.environ

    def test_missing_file_skipped(self, tmp_path):
        assert load_dotenv_files([tmp_path / "nope.env"]) == []

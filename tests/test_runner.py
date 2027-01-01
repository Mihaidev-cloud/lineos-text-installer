import logging
import sys

import pytest

from lineos_installer.engine.runner import CommandError, Runner


def test_dry_run_is_default_and_executes_nothing(caplog):
    runner = Runner()
    with caplog.at_level(logging.INFO, logger="lineos.runner"):
        out = runner.run(["/nonexistent/binary", "--flag"])
    assert out == ""
    assert "[dry-run]" in caplog.text


def test_real_run_captures_output():
    runner = Runner(dry_run=False)
    out = runner.run([sys.executable, "-c", "print('hello')"])
    assert out.strip() == "hello"


def test_failure_raises_command_error():
    runner = Runner(dry_run=False)
    with pytest.raises(CommandError) as info:
        runner.run([sys.executable, "-c", "import sys; sys.exit(3)"])
    assert info.value.returncode == 3


def test_check_false_returns_instead_of_raising():
    runner = Runner(dry_run=False)
    runner.run([sys.executable, "-c", "import sys; sys.exit(3)"], check=False)


def test_secrets_are_redacted_from_logs(caplog):
    runner = Runner(dry_run=True, secrets=("hunter2secret",))
    with caplog.at_level(logging.INFO, logger="lineos.runner"):
        runner.run(["useradd", "--password", "hunter2secret", "alice"])
    assert "hunter2secret" not in caplog.text
    assert "********" in caplog.text


def test_argv_must_be_list_of_strings():
    runner = Runner()
    with pytest.raises(ValueError):
        runner.run([])
    with pytest.raises(ValueError):
        runner.run(["ls", 42])  # type: ignore[list-item]

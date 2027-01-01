from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from typing import Sequence

log = logging.getLogger("lineos.runner")


class CommandError(RuntimeError):
    def __init__(self, argv: Sequence[str], returncode: int, output: str) -> None:
        super().__init__(f"{argv[0]} exited with status {returncode}")
        self.argv = list(argv)
        self.returncode = returncode
        self.output = output


@dataclass
class Runner:
    """Runs external commands as argument lists. Never uses a shell.

    dry_run defaults to True: state-changing commands do not execute unless
    a caller turns dry_run off. Commands marked read_only=True only inspect
    the system, so they run even in dry-run mode.
    secrets are scrubbed from everything written to logs or error messages.
    """

    dry_run: bool = True
    secrets: tuple[str, ...] = ()

    def redact(self, text: str) -> str:
        for secret in self.secrets:
            if secret:
                text = text.replace(secret, "********")
        return text

    def run(
        self,
        argv: Sequence[str],
        *,
        stdin: str | None = None,
        check: bool = True,
        read_only: bool = False,
    ) -> str:
        if not argv or not all(isinstance(a, str) for a in argv):
            raise ValueError("argv must be a non-empty sequence of strings")

        shown = self.redact(" ".join(argv))
        if self.dry_run and not read_only:
            log.info("[dry-run] %s", shown)
            return ""

        log.info("$ %s", shown)
        proc = subprocess.run(
            list(argv),
            input=stdin,  # stdin is never logged, so passwords passed here stay out of logs
            text=True,
            capture_output=True,
            check=False,
        )
        output = self.redact((proc.stdout or "") + (proc.stderr or ""))
        if output.strip():
            log.debug("%s", output.rstrip())

        if check and proc.returncode != 0:
            raise CommandError(argv, proc.returncode, output)
        return output

from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable


class RedactingFormatter(logging.Formatter):
    """Formats records and scrubs secrets from the final text, including tracebacks."""

    def __init__(self, fmt: str, secrets: Iterable[str] = ()) -> None:
        super().__init__(fmt)
        self.secrets = [s for s in secrets if s]

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        for secret in self.secrets:
            text = text.replace(secret, "********")
        return text


def setup_logging(log_path: Path, secrets: Iterable[str] = ()) -> logging.Handler:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(
        RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s", secrets)
    )
    root = logging.getLogger("lineos")
    root.setLevel(logging.DEBUG)
    root.addHandler(handler)
    return handler

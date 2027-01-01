from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, Literal

log = logging.getLogger("lineos.plan")

Status = Literal["pending", "running", "done", "failed"]


@dataclass
class Step:
    name: str
    action: Callable[[], None]
    status: Status = "pending"


@dataclass
class Plan:
    steps: list[Step] = field(default_factory=list)

    def add(self, name: str, action: Callable[[], None]) -> None:
        self.steps.append(Step(name, action))

    def run(self, on_update: Callable[[Step], None] | None = None) -> None:
        notify = on_update or (lambda step: None)
        for step in self.steps:
            step.status = "running"
            notify(step)
            log.info("step started: %s", step.name)
            try:
                step.action()
            except Exception:
                step.status = "failed"
                notify(step)
                log.exception("step failed: %s", step.name)
                raise  # never swallow a failed step; later steps must not run
            step.status = "done"
            notify(step)
            log.info("step finished: %s", step.name)

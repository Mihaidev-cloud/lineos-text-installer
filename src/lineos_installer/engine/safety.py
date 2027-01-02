from __future__ import annotations

import logging
import re

from .runner import CommandError, Runner

log = logging.getLogger("lineos.safety")

DEVICE_RE = re.compile(r"^/dev/[A-Za-z0-9][A-Za-z0-9/_-]*$")


class SafetyError(ValueError):
    """Raised when a destructive action is not properly confirmed or is malformed."""


class CleanupError(RuntimeError):
    """Raised when one or more mounts could not be unmounted."""


def validate_device_path(device: str) -> None:
    if not DEVICE_RE.fullmatch(device):
        raise SafetyError(f"Not a valid device path: {device!r}")


def require_disk_confirmation(disk: str, typed: str) -> None:
    """The user must type the exact device name (e.g. /dev/nvme0n1) before erasing it."""
    validate_device_path(disk)
    if typed.strip() != disk:
        raise SafetyError(f"Type '{disk}' exactly to confirm that it will be erased.")


class MountTracker:
    """Mounts targets and unmounts them in reverse order on exit, even after an error."""

    def __init__(self, runner: Runner) -> None:
        self.runner = runner
        self._mounted: list[str] = []

    def mount(
        self,
        device: str,
        target: str,
        options: str | None = None,
        fstype: str | None = None,
    ) -> None:
        validate_device_path(device)
        self.runner.run(["mkdir", "-p", target])
        argv = ["mount"]
        if fstype:
            argv += ["-t", fstype]   # explicit type: the kernel must not guess right after mkfs
        if options:
            argv += ["-o", options]
        argv += [device, target]
        self.runner.run(argv)
        self._mounted.append(target)

    def unmount(self, target: str) -> None:
        """Unmount one target now. It stays tracked if the unmount fails, so cleanup retries it."""
        self.runner.run(["umount", target])
        if target in self._mounted:
            self._mounted.remove(target)

    def cleanup(self) -> None:
        failures: list[str] = []
        while self._mounted:
            target = self._mounted.pop()
            try:
                self.runner.run(["umount", "-R", target])
            except CommandError as exc:
                log.error("could not unmount %s: %s", target, exc.output.strip())
                failures.append(target)
        if failures:
            raise CleanupError(f"could not unmount: {', '.join(failures)}")

    def __enter__(self) -> "MountTracker":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.cleanup()
        return False

from __future__ import annotations

import logging
from pathlib import Path

from .configure import build_configure_plan
from .config import InstallConfig
from .disks import Disk
from .layout import PlannedPartition
from .packages import package_list
from .partition import MOUNT_ROOT, build_prepare_plan
from .plan import Plan
from .runner import Runner
from .safety import MountTracker

log = logging.getLogger("lineos.install")

FSTAB_PATH = Path(MOUNT_ROOT) / "etc" / "fstab"


def pacstrap_argv(packages: list[str]) -> list[str]:
    return ["pacstrap", "-K", MOUNT_ROOT, *packages]


def write_fstab(runner: Runner, fstab_path: Path = FSTAB_PATH) -> None:
    text = runner.run(["genfstab", "-U", MOUNT_ROOT])
    if runner.dry_run:
        log.info("[dry-run] would write %s", fstab_path)
        return
    if not text.strip():
        raise RuntimeError("genfstab produced no output; refusing to write an empty fstab")
    fstab_path.write_text(text, encoding="utf-8")
    log.info("wrote %s", fstab_path)


def build_install_plan(
    runner: Runner,
    tracker: MountTracker,
    disk: Disk,
    layout: list[PlannedPartition],
    cfg: InstallConfig,
    packages: list[str] | None = None,
) -> Plan:
    plan = build_prepare_plan(runner, tracker, disk, layout)
    pkgs = packages if packages is not None else package_list()
    plan.add(f"pacstrap {' '.join(pkgs)}", lambda: runner.run(pacstrap_argv(pkgs)))
    plan.add(f"write fstab to {FSTAB_PATH}", lambda: write_fstab(runner))
    plan.steps.extend(build_configure_plan(runner, cfg).steps)
    return plan

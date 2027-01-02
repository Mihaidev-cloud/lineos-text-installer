from __future__ import annotations

import logging
from pathlib import Path

from .configure import build_configure_plan
from .config import InstallConfig
from .disks import Disk
from .layout import PlannedPartition, partition_path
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


def append_swap_fstab(runner: Runner, dev: str, fstab_path: Path = FSTAB_PATH) -> None:
    """genfstab only lists mounted filesystems, so swap is added by UUID after it is created."""
    if runner.dry_run:
        log.info("[dry-run] would add swap %s to %s", dev, fstab_path)
        return
    uuid = runner.run(["blkid", "-s", "UUID", "-o", "value", dev], read_only=True).strip()
    if not uuid:
        raise RuntimeError(f"could not read the UUID of {dev}; refusing to write fstab without it")
    with fstab_path.open("a", encoding="utf-8") as f:
        f.write(f"UUID={uuid}\tnone\tswap\tdefaults\t0 0\n")
    log.info("added swap %s to %s", dev, fstab_path)


def build_install_plan(
    runner: Runner,
    tracker: MountTracker,
    disk: Disk,
    layout: list[PlannedPartition],
    cfg: InstallConfig,
    packages: list[str] | None = None,
    root_fs: str = "ext4",
) -> Plan:
    plan = build_prepare_plan(runner, tracker, disk, layout, root_fs)
    pkgs = packages if packages is not None else package_list()
    plan.add(f"pacstrap {' '.join(pkgs)}", lambda: runner.run(pacstrap_argv(pkgs)))
    plan.add(f"write fstab to {FSTAB_PATH}", lambda: write_fstab(runner))
    for part in layout:
        if part.label == "swap":
            dev = partition_path(disk.path, part.number)
            plan.add(f"add swap {dev} to fstab", lambda d=dev: append_swap_fstab(runner, d))
    plan.steps.extend(build_configure_plan(runner, cfg).steps)
    return plan

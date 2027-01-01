from __future__ import annotations

import logging
import shlex
from pathlib import Path
from typing import Callable

from .bootloader import require_uefi
from .config import InstallConfig
from .disks import Disk, list_disks
from .install import FSTAB_PATH, build_install_plan, pacstrap_argv
from .layout import basic_layout, partition_path, sgdisk_commands
from .logging_setup import setup_logging
from .packages import package_list
from .partition import MOUNT_ROOT, format_commands
from .plan import Step
from .runner import Runner
from .safety import MountTracker, require_disk_confirmation

LOG_PATH = Path("/tmp/lineos-installer.log")
_log_ready = False


def available_disks() -> list[Disk]:
    """Read-only disk listing for the UI."""
    return list_disks(Runner())


def preview_lines(disk: Disk, cfg: InstallConfig) -> list[str]:
    """Everything the install will do, as plain text. Changes nothing."""
    layout = basic_layout(disk)
    pkgs = package_list()
    lines = ["Partitions:"]
    for part in layout:
        size = f"{part.size_mib} MiB" if part.size_mib else "rest of disk"
        lines.append(
            f"  {partition_path(disk.path, part.number)}  {size}  {part.label}  "
            f"mounted at {part.mountpoint}"
        )
    lines += ["", "Commands:"]
    for cmd in sgdisk_commands(disk.path, layout) + format_commands(disk.path, layout):
        lines.append("  " + shlex.join(cmd))
    lines += [
        "",
        "Base system:",
        "  packages: " + " ".join(pkgs),
        "  " + shlex.join(pacstrap_argv(pkgs)),
        f"  genfstab -U {MOUNT_ROOT} > {FSTAB_PATH}",
        "",
        "System:",
        f"  hostname {cfg.hostname}, user {cfg.username} (sudo)",
        f"  timezone {cfg.timezone}, locale {cfg.locale}, keymap {cfg.keymap}",
        "  GRUB for UEFI, NetworkManager enabled",
        "",
        f"WARNING: every file on {disk.path} will be ERASED.",
    ]
    return lines


def execute(
    disk: Disk,
    cfg: InstallConfig,
    typed: str,
    on_update: Callable[[Step], None],
) -> None:
    """Destructive. Called only after the UI's confirmation screen."""
    global _log_ready
    require_disk_confirmation(disk.path, typed)
    require_uefi()
    layout = basic_layout(disk)

    secrets = (cfg.password,)
    if not _log_ready:
        setup_logging(LOG_PATH, secrets)
        _log_ready = True
    runner = Runner(dry_run=False, secrets=secrets)
    tracker = MountTracker(runner)
    plan = build_install_plan(runner, tracker, disk, layout, cfg)
    with tracker:
        plan.run(on_update=on_update)

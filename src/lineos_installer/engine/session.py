from __future__ import annotations

import logging
import shlex
from pathlib import Path
from typing import Callable

from .bootloader import require_uefi
from .config import InstallConfig
from .disks import Disk, list_disks
from .install import FSTAB_PATH, build_install_plan, pacstrap_argv
from .layout import LayoutOptions, advanced_layout, partition_path, sgdisk_commands
from .logging_setup import setup_logging
from .packages import package_list
from .partition import MOUNT_ROOT, format_commands
from .plan import Step
from .runner import Runner
from .safety import MountTracker, SafetyError, require_disk_confirmation
from .preflight import blocking, run_preflight

LOG_PATH = Path("/tmp/lineos-installer.log")
_log_ready = False


def available_disks() -> list[Disk]:
    """Read-only disk listing for the UI."""
    return list_disks(Runner())


def preview_lines(disk: Disk, cfg: InstallConfig, opts: LayoutOptions | None = None) -> list[str]:
    """Everything the install will do, as plain text. Changes nothing."""
    opts = opts or LayoutOptions()
    layout = advanced_layout(disk, opts)
    pkgs = package_list(root_fs=opts.root_fs)

    lines = ["Partitions:"]
    for part in layout:
        size = f"{part.size_mib} MiB" if part.size_mib else "rest of disk"
        lines.append(
            f"  {partition_path(disk.path, part.number)}  {size}  {part.label}  "
            f"mounted at {part.mountpoint}"
        )
    lines += ["", "Filesystems:", "  EFI: FAT32", f"  root: {opts.root_fs}"]
    if opts.root_fs == "btrfs":
        lines.append("  btrfs subvolumes: @ -> /, @home -> /home")
    if opts.swap_mib:
        lines.append(f"  swap partition: {opts.swap_mib} MiB")
    if opts.swap_file_mib:
        lines.append(f"  swap file: /swapfile, {opts.swap_file_mib} MiB")
    if not (opts.swap_mib or opts.swap_file_mib):
        lines.append("  swap: none")

    lines += ["", "Commands:"]
    for cmd in sgdisk_commands(disk.path, layout) + format_commands(disk.path, layout, opts.root_fs):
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
        "  GRUB for UEFI (with fallback boot file), NetworkManager enabled",
        "",
        f"WARNING: every file on {disk.path} will be ERASED.",
    ]
    return lines


def execute(
    disk: Disk,
    cfg: InstallConfig,
    typed: str,
    on_update: Callable[[Step], None],
    opts: LayoutOptions | None = None,
) -> None:
    """Destructive. Called only after the UI's confirmation screen."""
    global _log_ready
    opts = opts or LayoutOptions()
    require_disk_confirmation(disk.path, typed)
    require_uefi()
    stops = blocking(run_preflight(Runner(), disk))
    if stops:
        raise SafetyError('preflight stopped the install: ' + '; '.join(f.message for f in stops))
    layout = advanced_layout(disk, opts)

    secrets = (cfg.password,)
    if not _log_ready:
        setup_logging(LOG_PATH, secrets)
        _log_ready = True
    runner = Runner(dry_run=False, secrets=secrets)
    tracker = MountTracker(runner)
    plan = build_install_plan(
        runner, tracker, disk, layout, cfg,
        root_fs=opts.root_fs,
        swapfile_mib=opts.swap_file_mib,
    )
    with tracker:
        plan.run(on_update=on_update)


def preflight(disk: Disk):
    return run_preflight(Runner(), disk)

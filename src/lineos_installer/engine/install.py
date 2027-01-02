from __future__ import annotations

import logging
import shutil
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
from .boot_entry import register_boot_entry
from .verify import verify_boot_files

log = logging.getLogger("lineos.install")

FSTAB_PATH = Path(MOUNT_ROOT) / "etc" / "fstab"
SWAPFILE_PATH = Path(MOUNT_ROOT) / "swapfile"
SWAPFILE_FSTAB_ENTRY = "/swapfile none swap defaults 0 0"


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


def create_swapfile(runner: Runner, size_mib: int, root_fs: str, path: Path = SWAPFILE_PATH) -> None:
    if root_fs == "btrfs":
        # btrfs needs its own tool: a plain fallocate file is not usable as swap on btrfs.
        runner.run(["btrfs", "filesystem", "mkswapfile", "--size", f"{size_mib}M", str(path)])
    else:
        runner.run(["fallocate", "-l", f"{size_mib}M", str(path)])
        runner.run(["mkswap", str(path)])
    runner.run(["chmod", "600", str(path)])


def append_swapfile_fstab(runner: Runner, fstab_path: Path = FSTAB_PATH) -> None:
    if runner.dry_run:
        log.info("[dry-run] would add %s to %s", SWAPFILE_FSTAB_ENTRY, fstab_path)
        return
    with fstab_path.open("a", encoding="utf-8") as f:
        f.write(SWAPFILE_FSTAB_ENTRY + "\n")
    log.info("added swap file to %s", fstab_path)


LIVE_LOG_PATH = Path("/tmp/lineos-installer.log")
INSTALLED_LOG_PATH = Path(MOUNT_ROOT) / "var" / "log" / "lineos-install.log"


def save_install_log(runner: Runner, source: Path = LIVE_LOG_PATH,
                     dest: Path = INSTALLED_LOG_PATH) -> None:
    """Copy the install log onto the new system, so it survives the first reboot.
    Not fatal: the install itself has already succeeded at this point."""
    if runner.dry_run:
        log.info("[dry-run] would save %s to %s", source, dest)
        return
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
    except OSError as exc:
        log.warning("could not save the install log to %s: %s", dest, exc)
        return
    log.info("saved install log to %s", dest)


def build_install_plan(
    runner: Runner,
    tracker: MountTracker,
    disk: Disk,
    layout: list[PlannedPartition],
    cfg: InstallConfig,
    packages: list[str] | None = None,
    root_fs: str = "ext4",
    swapfile_mib: int = 0,
) -> Plan:
    plan = build_prepare_plan(runner, tracker, disk, layout, root_fs)
    pkgs = packages if packages is not None else package_list(root_fs=root_fs)
    plan.add(f"pacstrap {' '.join(pkgs)}", lambda: runner.run(pacstrap_argv(pkgs)))
    plan.add(f"write fstab to {FSTAB_PATH}", lambda: write_fstab(runner))
    for part in layout:
        if part.label == "swap":
            dev = partition_path(disk.path, part.number)
            plan.add(f"add swap {dev} to fstab", lambda d=dev: append_swap_fstab(runner, d))
    if swapfile_mib:
        plan.add(f"create {swapfile_mib} MiB swap file",
                 lambda: create_swapfile(runner, swapfile_mib, root_fs))
        plan.add("add swap file to fstab", lambda: append_swapfile_fstab(runner))
    plan.steps.extend(build_configure_plan(runner, cfg, root_fs).steps)
    esp = next(p for p in layout if p.label == "EFI")
    # Verify before the unmount, so a broken boot fails the install instead of the first reboot.
    plan.add("verify boot files",
             lambda: None if runner.dry_run else verify_boot_files(Path(MOUNT_ROOT), root_fs))
    plan.add("register UEFI boot entry",
             lambda: None if runner.dry_run else register_boot_entry(runner, disk.path, esp.number))
    plan.add(f"save install log to {INSTALLED_LOG_PATH}",
             lambda: save_install_log(runner, LIVE_LOG_PATH, INSTALLED_LOG_PATH))
    return plan

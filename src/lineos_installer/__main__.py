from __future__ import annotations

import argparse
import getpass
import shlex
import sys
from pathlib import Path

from . import __version__
from .engine.bootloader import require_uefi
from .engine.config import InstallConfig
from .engine.disks import Disk, list_disks
from .engine.install import FSTAB_PATH, build_install_plan, pacstrap_argv
from .engine.layout import LayoutError, PlannedPartition, basic_layout, partition_path, sgdisk_commands
from .engine.logging_setup import setup_logging
from .engine.packages import package_list
from .engine.partition import MOUNT_ROOT, build_prepare_plan, format_commands
from .engine.runner import CommandError, Runner
from .engine.safety import MountTracker, SafetyError, require_disk_confirmation

LOG_PATH = Path("/tmp/lineos-installer.log")


def _find_disk(device: str) -> Disk | None:
    for d in list_disks(Runner()):
        if d.path == device:
            return d
    return None


def _show_plan(device: str, layout: list[PlannedPartition], cfg: InstallConfig | None) -> None:
    print("Partitions and filesystems:")
    for part in layout:
        size = f"{part.size_mib} MiB" if part.size_mib else "rest of disk"
        print(f"  {partition_path(device, part.number):<18} {size:<16} {part.label:<6} mounted at {part.mountpoint}")
    for cmd in sgdisk_commands(device, layout) + format_commands(device, layout):
        print("  " + shlex.join(cmd))
    if cfg is not None:
        pkgs = package_list()
        print("\nBase system:")
        print("  packages: " + " ".join(pkgs))
        print("  " + shlex.join(pacstrap_argv(pkgs)))
        print(f"  genfstab -U {MOUNT_ROOT} > {FSTAB_PATH}")
        print("\nSystem setup:")
        print(f"  hostname: {cfg.hostname}   user: {cfg.username} (sudo)")
        print(f"  timezone: {cfg.timezone}   locale: {cfg.locale}   keymap: {cfg.keymap}")
        print("  bootloader: GRUB for UEFI, NetworkManager enabled")


def _print_disks() -> int:
    disks = list_disks(Runner())
    if not disks:
        print("No disks found.")
        return 0
    for d in disks:
        gib = d.size_bytes / 1024**3
        tags = []
        if d.removable:
            tags.append("removable")
        tags.append(f"IN USE ({', '.join(d.mountpoints)})" if d.in_use else "free")
        print(f"{d.path:<16} {gib:8.1f} GiB  {d.model or '-':<24} {' '.join(tags)}")
    return 0


def _print_plan(device: str) -> int:
    disk = _find_disk(device)
    if disk is None:
        print(f"error: {device} is not a whole disk on this system", file=sys.stderr)
        return 1
    layout = basic_layout(disk)
    print("DRY RUN: nothing will be changed.")
    _show_plan(device, layout, cfg=None)
    return 0


def _ask_config(args) -> InstallConfig:
    password = getpass.getpass(f"Password for {args.user}: ")
    if password != getpass.getpass("Repeat password: "):
        raise ValueError("The passwords do not match.")
    cfg = InstallConfig(
        disk=args.install,
        hostname=args.hostname,
        username=args.user,
        password=password,
        timezone=args.timezone,
        keymap=args.keymap,
        locale=args.locale,
    )
    cfg.validate()
    return cfg


def _run(device: str, install: bool, cfg: InstallConfig | None) -> int:
    if not sys.stdin.isatty():
        raise SafetyError("This needs an interactive terminal so you can type the device name.")
    if install:
        require_uefi()

    disk = _find_disk(device)
    if disk is None:
        print(f"error: {device} is not a whole disk on this system", file=sys.stderr)
        return 1
    layout = basic_layout(disk)

    _show_plan(device, layout, cfg if install else None)
    print(f"\nWARNING: every file on {device} will be ERASED.")
    if install:
        print("The base system will be downloaded from the internet and installed onto it.")
    try:
        typed = input(f"Type {device} to confirm: ")
    except (EOFError, KeyboardInterrupt):
        print("\nAborted. Nothing was changed.")
        return 1
    require_disk_confirmation(device, typed)

    secrets = (cfg.password,) if cfg else ()
    setup_logging(LOG_PATH, secrets)
    runner = Runner(dry_run=False, secrets=secrets)
    tracker = MountTracker(runner)
    if install:
        plan = build_install_plan(runner, tracker, disk, layout, cfg)
    else:
        plan = build_prepare_plan(runner, tracker, disk, layout)

    print(f"\nRunning. Log: {LOG_PATH}")
    print("pacstrap can take several minutes with no output here. Follow progress in another terminal with: tail -f " + str(LOG_PATH))
    with tracker:
        plan.run(on_update=lambda s: print(f"  [{s.status:<7}] {s.name}"))
    print("Done. Mounts cleaned up.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lineos-installer",
        description="Terminal installer. Phase 4: disk discovery, planning, preparation, base install and system setup.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--list-disks", action="store_true", help="list whole disks (read-only)")
    parser.add_argument("--plan", metavar="DEVICE", help="show the full plan for DEVICE (dry-run)")
    parser.add_argument("--execute", metavar="DEVICE", help="ERASE and partition/format DEVICE only")
    parser.add_argument("--install", metavar="DEVICE", help="ERASE DEVICE and install a complete system")
    parser.add_argument("--user", help="username to create (required with --install)")
    parser.add_argument("--hostname", default="lineos-vm", help="hostname (default: lineos-vm)")
    parser.add_argument("--timezone", default="UTC", help="timezone, e.g. Europe/Bucharest (default: UTC)")
    parser.add_argument("--keymap", default="us", help="console keymap (default: us)")
    parser.add_argument("--locale", default="en_US.UTF-8", help="locale (default: en_US.UTF-8)")
    args = parser.parse_args(argv)

    try:
        if args.list_disks:
            return _print_disks()
        if args.plan:
            return _print_plan(args.plan)
        if args.execute:
            return _run(args.execute, install=False, cfg=None)
        if args.install:
            if not args.user:
                parser.error("--install needs --user")
            cfg = _ask_config(args)
            return _run(args.install, install=True, cfg=cfg)
    except (LayoutError, SafetyError, CommandError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        if LOG_PATH.exists():
            print(f"See the log for details: {LOG_PATH}", file=sys.stderr)
        return 1

    print("lineos-installer Phase 4: use --list-disks, --plan, --execute or --install with a DEVICE.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

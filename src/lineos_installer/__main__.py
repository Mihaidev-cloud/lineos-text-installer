from __future__ import annotations

import argparse
import shlex
import sys

from . import __version__
from .engine.disks import list_disks
from .engine.layout import LayoutError, basic_layout, partition_path, sgdisk_commands
from .engine.runner import CommandError, Runner
from .engine.safety import SafetyError


def _print_disks(runner: Runner) -> int:
    disks = list_disks(runner)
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


def _print_plan(runner: Runner, device: str) -> int:
    disks = {d.path: d for d in list_disks(runner)}
    if device not in disks:
        print(f"error: {device} is not a whole disk on this system", file=sys.stderr)
        return 1
    layout = basic_layout(disks[device])
    print("DRY RUN: nothing will be changed. Partition plan:")
    for part in layout:
        size = f"{part.size_mib} MiB" if part.size_mib else "rest of disk"
        print(f"  {partition_path(device, part.number):<18} {size:<16} {part.label:<6} mounted at {part.mountpoint}")
    print("\nCommands that would run:")
    for cmd in sgdisk_commands(device, layout):
        print("  " + shlex.join(cmd))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lineos-installer",
        description="Terminal installer. Phase 2a: read-only disk discovery and planning.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--list-disks", action="store_true", help="list whole disks (read-only)")
    parser.add_argument("--plan", metavar="DEVICE", help="show the partition plan for DEVICE (dry-run)")
    args = parser.parse_args(argv)

    runner = Runner(dry_run=True)
    try:
        if args.list_disks:
            return _print_disks(runner)
        if args.plan:
            return _print_plan(runner, args.plan)
    except (LayoutError, SafetyError, CommandError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print("lineos-installer Phase 2a: use --list-disks or --plan DEVICE. Nothing has been changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

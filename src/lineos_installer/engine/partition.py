from __future__ import annotations

import shlex

from .disks import Disk
from .layout import PlannedPartition, partition_path, sgdisk_commands
from .plan import Plan
from .runner import Runner
from .safety import MountTracker

MOUNT_ROOT = "/mnt"
EFI_MOUNT = "/mnt/boot/efi"

ROOT_MKFS = {
    "ext4": ["mkfs.ext4", "-F", "-L", "root"],
    "xfs": ["mkfs.xfs", "-f", "-L", "root"],
}


def format_commands(
    disk_path: str,
    layout: list[PlannedPartition],
    root_fs: str = "ext4",
) -> list[list[str]]:
    if root_fs not in ROOT_MKFS:
        raise ValueError(f"unsupported root filesystem: {root_fs}")
    commands: list[list[str]] = []
    for part in layout:
        dev = partition_path(disk_path, part.number)
        if part.label == "EFI":
            commands.append(["mkfs.fat", "-F32", "-n", "EFI", dev])
        elif part.label == "swap":
            commands.append(["mkswap", "-L", "swap", dev])
        elif part.label == "root":
            commands.append([*ROOT_MKFS[root_fs], dev])
        else:
            raise ValueError(f"no filesystem defined for partition label {part.label!r}")
    return commands


def build_prepare_plan(
    runner: Runner,
    tracker: MountTracker,
    disk: Disk,
    layout: list[PlannedPartition],
    root_fs: str = "ext4",
) -> Plan:
    dev = disk.path
    plan = Plan()

    def add_command(argv: list[str]) -> None:
        plan.add(shlex.join(argv), lambda a=argv: runner.run(a))

    add_command(["wipefs", "--all", dev])
    for cmd in sgdisk_commands(dev, layout):
        add_command(cmd)
    add_command(["partprobe", dev])
    add_command(["udevadm", "settle"])
    for cmd in format_commands(dev, layout, root_fs):
        add_command(cmd)

    root = next(p for p in layout if p.label == "root")
    esp = next(p for p in layout if p.label == "EFI")
    root_dev = partition_path(dev, root.number)
    esp_dev = partition_path(dev, esp.number)

    plan.add(f"mount {root_dev} at {MOUNT_ROOT}",
             lambda: tracker.mount(root_dev, MOUNT_ROOT))
    plan.add(f"mount {esp_dev} at {EFI_MOUNT}",
             lambda: tracker.mount(esp_dev, EFI_MOUNT))
    return plan

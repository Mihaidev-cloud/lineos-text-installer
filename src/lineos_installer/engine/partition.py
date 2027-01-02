from __future__ import annotations

import shlex

from .disks import Disk
from .layout import PlannedPartition, partition_path, sgdisk_commands
from .plan import Plan
from .runner import Runner
from .safety import MountTracker

MOUNT_ROOT = "/mnt"
EFI_MOUNT = "/mnt/boot/efi"
HOME_MOUNT = "/mnt/home"
BTRFS_TOP = "/run/lineos-btrfs"   # temporary mount of the raw btrfs volume
BTRFS_SUBVOLUMES = ("@", "@home")

ROOT_MKFS = {
    "ext4": ["mkfs.ext4", "-F", "-L", "root"],
    "xfs": ["mkfs.xfs", "-f", "-L", "root"],
    "btrfs": ["mkfs.btrfs", "-f", "-L", "root"],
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


def btrfs_create_subvolumes(runner: Runner, tracker: MountTracker, root_dev: str) -> None:
    """Mount the raw btrfs volume briefly, create the subvolumes, then unmount it."""
    tracker.mount(root_dev, BTRFS_TOP, fstype="btrfs")
    for name in BTRFS_SUBVOLUMES:
        runner.run(["btrfs", "subvolume", "create", f"{BTRFS_TOP}/{name}"])
    tracker.unmount(BTRFS_TOP)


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
    # Formatting changes the partitions' signatures. Let udev and the kernel catch up
    # before anything tries to mount them.
    add_command(["partprobe", dev])
    add_command(["udevadm", "settle"])

    root = next(p for p in layout if p.label == "root")
    esp = next(p for p in layout if p.label == "EFI")
    root_dev = partition_path(dev, root.number)
    esp_dev = partition_path(dev, esp.number)

    if root_fs == "btrfs":
        plan.add("create btrfs subvolumes @ and @home",
                 lambda: btrfs_create_subvolumes(runner, tracker, root_dev))
        plan.add(f"mount {root_dev} (subvol @) at {MOUNT_ROOT}",
                 lambda: tracker.mount(root_dev, MOUNT_ROOT, options="subvol=@", fstype="btrfs"))
        plan.add(f"mount {root_dev} (subvol @home) at {HOME_MOUNT}",
                 lambda: tracker.mount(root_dev, HOME_MOUNT, options="subvol=@home", fstype="btrfs"))
    else:
        plan.add(f"mount {root_dev} at {MOUNT_ROOT}",
                 lambda: tracker.mount(root_dev, MOUNT_ROOT, fstype=root_fs))

    plan.add(f"mount {esp_dev} at {EFI_MOUNT}",
             lambda: tracker.mount(esp_dev, EFI_MOUNT, fstype="vfat"))
    return plan

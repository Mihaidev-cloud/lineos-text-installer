from __future__ import annotations

from dataclasses import dataclass

from .disks import MIN_DISK_BYTES, Disk
from .safety import validate_device_path


class LayoutError(ValueError):
    pass


@dataclass(frozen=True)
class PlannedPartition:
    number: int
    size_mib: int | None  # None means "use the rest of the disk"
    type_code: str        # sgdisk type code, e.g. ef00 = EFI System
    label: str
    mountpoint: str


def partition_path(disk: str, number: int) -> str:
    """/dev/sda -> /dev/sda1, but /dev/nvme0n1 -> /dev/nvme0n1p1."""
    separator = "p" if disk[-1].isdigit() else ""
    return f"{disk}{separator}{number}"


def basic_layout(disk: Disk, esp_mib: int = 512) -> list[PlannedPartition]:
    """Basic mode: one EFI System Partition plus one ext4 root using the rest."""
    validate_device_path(disk.path)
    if disk.in_use:
        raise LayoutError(f"{disk.path} is in use (mounted at {', '.join(disk.mountpoints)}); refusing to use it.")
    if disk.size_bytes < MIN_DISK_BYTES:
        raise LayoutError(f"{disk.path} is smaller than {MIN_DISK_BYTES // 1024**3} GiB.")
    return [
        PlannedPartition(1, esp_mib, "ef00", "EFI", "/boot/efi"),
        PlannedPartition(2, None, "8300", "root", "/"),
    ]


def sgdisk_commands(disk_path: str, layout: list[PlannedPartition]) -> list[list[str]]:
    """Build the commands as argument lists. Printed only in Phase 2a; never executed yet."""
    validate_device_path(disk_path)
    commands = [["sgdisk", "--zap-all", disk_path]]
    for part in layout:
        end = f"+{part.size_mib}M" if part.size_mib else "0"
        commands.append([
            "sgdisk",
            "-n", f"{part.number}:0:{end}",
            "-t", f"{part.number}:{part.type_code}",
            "-c", f"{part.number}:{part.label}",
            disk_path,
        ])
    return commands

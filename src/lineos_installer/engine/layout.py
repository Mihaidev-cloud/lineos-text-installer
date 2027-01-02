from __future__ import annotations

from dataclasses import dataclass

from .disks import MIN_DISK_BYTES, Disk
from .safety import validate_device_path

ROOT_FILESYSTEMS = ("ext4", "xfs", "btrfs")
MIN_ESP_MIB, MAX_ESP_MIB = 256, 2048
MAX_SWAP_MIB = 32 * 1024


class LayoutError(ValueError):
    pass


@dataclass(frozen=True)
class PlannedPartition:
    number: int
    size_mib: int | None  # None means "use the rest of the disk"
    type_code: str        # sgdisk type code, e.g. ef00 = EFI System
    label: str
    mountpoint: str       # "swap" for swap, "/" for root


@dataclass(frozen=True)
class LayoutOptions:
    esp_mib: int = 512
    root_fs: str = "ext4"
    swap_mib: int = 0       # swap partition; 0 = none
    swap_file_mib: int = 0  # swap file on root; 0 = none


def partition_path(disk: str, number: int) -> str:
    """/dev/sda -> /dev/sda1, but /dev/nvme0n1 -> /dev/nvme0n1p1."""
    separator = "p" if disk[-1].isdigit() else ""
    return f"{disk}{separator}{number}"


def advanced_layout(disk: Disk, opts: LayoutOptions) -> list[PlannedPartition]:
    validate_device_path(disk.path)
    if disk.in_use:
        raise LayoutError(f"{disk.path} is in use (mounted at {', '.join(disk.mountpoints)}); refusing to use it.")
    if disk.size_bytes < MIN_DISK_BYTES:
        raise LayoutError(f"{disk.path} is smaller than {MIN_DISK_BYTES // 1024**3} GiB.")
    if not MIN_ESP_MIB <= opts.esp_mib <= MAX_ESP_MIB:
        raise LayoutError(f"EFI size must be between {MIN_ESP_MIB} and {MAX_ESP_MIB} MiB.")
    if opts.root_fs not in ROOT_FILESYSTEMS:
        raise LayoutError(f"Root filesystem must be one of: {', '.join(ROOT_FILESYSTEMS)}.")
    if not 0 <= opts.swap_mib <= MAX_SWAP_MIB:
        raise LayoutError(f"Swap must be between 0 and {MAX_SWAP_MIB} MiB.")
    if not 0 <= opts.swap_file_mib <= MAX_SWAP_MIB:
        raise LayoutError(f"Swap file must be between 0 and {MAX_SWAP_MIB} MiB.")
    if opts.swap_mib and opts.swap_file_mib:
        raise LayoutError("Choose a swap partition or a swap file, not both.")

    parts = [PlannedPartition(1, opts.esp_mib, "ef00", "EFI", "/boot/efi")]
    number = 2
    if opts.swap_mib:
        parts.append(PlannedPartition(number, opts.swap_mib, "8200", "swap", "swap"))
        number += 1
    parts.append(PlannedPartition(number, None, "8300", "root", "/"))
    return parts


def basic_layout(disk: Disk, esp_mib: int = 512) -> list[PlannedPartition]:
    """Basic mode: one EFI System Partition plus one root using the rest."""
    return advanced_layout(disk, LayoutOptions(esp_mib=esp_mib))


def sgdisk_commands(disk_path: str, layout: list[PlannedPartition]) -> list[list[str]]:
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

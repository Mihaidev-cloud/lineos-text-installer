from __future__ import annotations

from pathlib import Path

BASE_PACKAGES = ["base", "linux", "linux-firmware", "networkmanager", "sudo", "nano"]

# Userspace tools the installed system needs to manage its root filesystem.
FILESYSTEM_PACKAGES = {
    "ext4": [],
    "xfs": ["xfsprogs"],
    "btrfs": ["btrfs-progs"],
}

MICROCODE = {
    "GenuineIntel": "intel-ucode",
    "AuthenticAMD": "amd-ucode",
}


def detect_microcode(cpuinfo: Path = Path("/proc/cpuinfo")) -> str | None:
    """Return the microcode package for this CPU vendor, or None if unknown or unreadable."""
    try:
        text = cpuinfo.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("vendor_id"):
            vendor = line.split(":", 1)[1].strip()
            return MICROCODE.get(vendor)
    return None


def package_list(cpuinfo: Path = Path("/proc/cpuinfo"), root_fs: str = "ext4") -> list[str]:
    packages = list(BASE_PACKAGES) + FILESYSTEM_PACKAGES[root_fs]
    microcode = detect_microcode(cpuinfo)
    if microcode:
        packages.append(microcode)
    return packages

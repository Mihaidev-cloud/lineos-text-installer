from __future__ import annotations

import logging
import re
from pathlib import Path

from .runner import CommandError, Runner

log = logging.getLogger("lineos.packages")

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

# PCI vendor id -> (name, packages for that vendor's display device).
GPU_VENDORS = {
    "8086": ("Intel", ["mesa", "vulkan-intel"]),
    "1002": ("AMD", ["mesa", "vulkan-radeon"]),
    "10de": ("NVIDIA", ["mesa"]),  # open nouveau driver; proprietary NVIDIA is a separate choice
}
GPU_CLASSES = ("VGA compatible controller", "3D controller", "Display controller")
VENDOR_ID_RE = re.compile(r"\[([0-9a-fA-F]{4}):[0-9a-fA-F]{4}\]")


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


def gpu_vendors(lspci_text: str) -> list[str]:
    """Vendor ids of the display devices in `lspci -nn` output, in order, without repeats."""
    vendors: list[str] = []
    for line in lspci_text.splitlines():
        if not any(c in line for c in GPU_CLASSES):
            continue
        found = VENDOR_ID_RE.findall(line)
        if not found:
            continue
        vendor = found[0].lower()
        if vendor in GPU_VENDORS and vendor not in vendors:
            vendors.append(vendor)
    return vendors


def graphics_packages(lspci_text: str) -> list[str]:
    packages: list[str] = []
    for vendor in gpu_vendors(lspci_text):
        for pkg in GPU_VENDORS[vendor][1]:
            if pkg not in packages:
                packages.append(pkg)
    return packages


def graphics_names(lspci_text: str) -> list[str]:
    return [GPU_VENDORS[v][0] for v in gpu_vendors(lspci_text)]


def read_lspci() -> str:
    """Read the PCI device list from the running system. Returns "" if it cannot be read."""
    try:
        return Runner(dry_run=False).run(["lspci", "-nn"], read_only=True)
    except (CommandError, OSError) as exc:
        log.warning("could not read PCI devices (%s); no graphics driver will be chosen", exc)
        return ""


def package_list(
    cpuinfo: Path = Path("/proc/cpuinfo"),
    root_fs: str = "ext4",
    lspci_text: str | None = None,
) -> list[str]:
    packages = list(BASE_PACKAGES) + FILESYSTEM_PACKAGES[root_fs]
    microcode = detect_microcode(cpuinfo)
    if microcode:
        packages.append(microcode)
    if lspci_text is None:
        lspci_text = read_lspci()
    for pkg in graphics_packages(lspci_text):
        if pkg not in packages:
            packages.append(pkg)
    return packages

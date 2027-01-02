"""Firmware facts read from the running system. Read-only."""
from __future__ import annotations

from pathlib import Path

EFI_SYSFS = Path("/sys/firmware/efi")


def firmware_mode(efi: Path = EFI_SYSFS) -> str:
    return "UEFI" if efi.exists() else "BIOS (legacy): not supported yet"


def secure_boot_state(efi: Path = EFI_SYSFS) -> str:
    """Secure Boot is the last byte of its EFI variable: 1 = enabled, 0 = disabled."""
    vars_dir = efi / "efivars"
    if not vars_dir.exists():
        return "unknown"
    files = sorted(vars_dir.glob("SecureBoot-*"))
    if not files:
        return "unknown"
    try:
        data = files[0].read_bytes()
    except OSError:
        return "unknown"
    if len(data) < 5:
        return "unknown"
    return "enabled" if data[-1] == 1 else "disabled"

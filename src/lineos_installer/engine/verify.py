"""Check that the installed system has what the firmware and kernel need, before unmounting it."""
from __future__ import annotations

from pathlib import Path

MIN_EFI_BYTES = 100_000


def verify_boot_files(base: Path = Path("/mnt"), root_fs: str = "ext4") -> None:
    problems: list[str] = []
    boot = base / "boot"

    fallback = boot / "efi" / "EFI" / "BOOT" / "BOOTX64.EFI"
    if not fallback.is_file():
        problems.append("EFI/BOOT/BOOTX64.EFI is missing")
    elif fallback.stat().st_size < MIN_EFI_BYTES:
        problems.append(f"EFI/BOOT/BOOTX64.EFI is truncated ({fallback.stat().st_size} bytes)")

    for name in ("vmlinuz-linux", "initramfs-linux.img"):
        if not (boot / name).is_file():
            problems.append(f"/boot/{name} is missing")

    cfg = boot / "grub" / "grub.cfg"
    if not cfg.is_file():
        problems.append("/boot/grub/grub.cfg is missing")
    else:
        text = cfg.read_text(encoding="utf-8", errors="replace")
        if "root=" not in text:
            problems.append("grub.cfg has no root= parameter")
        if root_fs == "btrfs" and "rootflags=subvol=@" not in text:
            problems.append("grub.cfg has no rootflags=subvol=@ for btrfs")

    if problems:
        raise RuntimeError("boot verification failed: " + "; ".join(problems))

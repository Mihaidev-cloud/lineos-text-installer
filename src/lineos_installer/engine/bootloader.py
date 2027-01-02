from __future__ import annotations

from pathlib import Path

EFI_SYSFS = Path("/sys/firmware/efi")
BOOTLOADER_ID = "LineOS"


def require_uefi(path: Path = EFI_SYSFS) -> None:
    """This phase only supports UEFI. The kernel exposes /sys/firmware/efi only when booted with UEFI."""
    if not path.exists():
        raise RuntimeError(
            "This machine booted in BIOS mode. This installer currently supports UEFI only. "
            "Enable EFI in the VM settings and boot the ISO again."
        )


def grub_commands() -> list[list[str]]:
    """Run inside the installed system (via arch-chroot). Argument lists only, no shell."""
    return [
        ["pacman", "-S", "--noconfirm", "--needed", "grub", "efibootmgr"],
        [
            "grub-install",
            "--target=x86_64-efi",
            "--efi-directory=/boot/efi",
            f"--bootloader-id={BOOTLOADER_ID}",
            "--recheck",
            "--removable",  # also writes EFI/BOOT/BOOTX64.EFI, which firmware boots without a saved entry
        ],
        ["grub-mkconfig", "-o", "/boot/grub/grub.cfg"],
    ]

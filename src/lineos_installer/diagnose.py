"""Read-only checks of this machine's firmware, disks and EFI partition.

Makes no changes. The only write is a temporary read-only mount when --esp is given,
and that mount is always unmounted afterwards.
"""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from .engine.disks import list_disks
from .engine.packages import detect_microcode
from .engine.runner import CommandError, Runner

EFI_SYSFS = Path("/sys/firmware/efi")


def firmware_mode(efi: Path = EFI_SYSFS) -> str:
    return "UEFI" if efi.exists() else "BIOS (legacy): this installer cannot boot here"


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


def sata_messages(runner: Runner) -> list[str]:
    out = runner.run(["dmesg"], read_only=True)
    keys = ("ahci", "sata link", "ata1", "ata2")
    hits = [line for line in out.splitlines() if any(k in line.lower() for k in keys)]
    return hits[-10:] or ["no SATA/AHCI messages found"]


def boot_entries(runner: Runner) -> list[str]:
    out = runner.run(["efibootmgr", "-v"], read_only=True)
    return out.strip().splitlines() or ["no UEFI boot entries"]


def esp_files(esp_dev: str) -> list[str]:
    runner = Runner(dry_run=False)
    mnt = Path(tempfile.mkdtemp(prefix="lineos-esp-"))
    mounted = False
    try:
        runner.run(["mount", "-o", "ro", "-t", "vfat", esp_dev, str(mnt)])
        mounted = True
        efi = mnt / "EFI"
        fallback = efi / "BOOT" / "BOOTX64.EFI"
        grub = sorted(p.relative_to(mnt) for p in efi.glob("*/grubx64.efi")) if efi.exists() else []
        return [
            f"EFI/BOOT/BOOTX64.EFI: {'present' if fallback.exists() else 'MISSING'}",
            "GRUB entries: " + (", ".join(str(p) for p in grub) or "MISSING"),
        ]
    finally:
        if mounted:
            runner.run(["umount", str(mnt)], check=False)
        try:
            mnt.rmdir()
        except OSError:
            pass


def _lines(fn, *args) -> list[str]:
    """Run one check. A failure is reported as a line, so the rest still runs."""
    try:
        return fn(*args)
    except FileNotFoundError as exc:
        return [f"tool missing: {exc.filename}"]
    except (CommandError, OSError) as exc:
        return [f"unavailable: {exc}"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lineos-diagnose",
        description="Read-only checks of firmware, disks and boot entries.",
    )
    parser.add_argument("--esp", metavar="PARTITION",
                        help="also check an EFI partition, e.g. /dev/sda1 (mounted read-only)")
    args = parser.parse_args(argv)

    runner = Runner(dry_run=False)

    print("Firmware")
    print(f"  boot mode:    {firmware_mode()}")
    print(f"  secure boot:  {secure_boot_state()}")
    print(f"  CPU microcode: {detect_microcode() or 'none for this CPU vendor'}")

    print("\nDisks (kernel view)")
    for line in _lines(lambda: [
        f"{d.path}  {d.size_bytes / 1024**3:.1f} GiB  {d.model or '-'}  "
        f"{'IN USE' if d.in_use else 'free'}  partitions: {', '.join(d.partitions) or 'none'}"
        for d in list_disks(runner)
    ]):
        print("  " + line)

    print("\nSATA/AHCI kernel messages")
    for line in _lines(sata_messages, runner):
        print("  " + line)

    print("\nUEFI boot entries (firmware view)")
    for line in _lines(boot_entries, runner):
        print("  " + line)

    if args.esp:
        print(f"\nEFI partition {args.esp}")
        for line in _lines(esp_files, args.esp):
            print("  " + line)

    print("\nNothing was changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

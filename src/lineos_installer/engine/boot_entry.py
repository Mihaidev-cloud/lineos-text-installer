"""Register a UEFI boot entry that points at the fallback loader.

Runs on the live system, not in the chroot, because it writes the firmware's own
boot list for the machine it is running on. Failure is logged, not fatal: the
fallback file EFI/BOOT/BOOTX64.EFI boots without any registered entry.
"""
from __future__ import annotations

import logging
import re
import shutil

from .runner import CommandError, Runner

log = logging.getLogger("lineos.boot_entry")

LABEL = "LineOS"
LOADER = r"\EFI\BOOT\BOOTX64.EFI"

ENTRY_RE = re.compile(r"^Boot([0-9A-Fa-f]{4})\*?\s+(.*)$")
BOOTORDER_RE = re.compile(r"^BootOrder:\s*(.*)$", re.MULTILINE)


def labelled_entries(listing: str, label: str = LABEL) -> list[str]:
    found: list[str] = []
    for line in listing.splitlines():
        match = ENTRY_RE.match(line.strip())
        if not match:
            continue
        words = match.group(2).split()
        if words and words[0] == label:
            found.append(match.group(1).upper())
    return found


def parse_bootorder(listing: str) -> list[str]:
    match = BOOTORDER_RE.search(listing)
    if not match:
        return []
    return [item.strip().upper() for item in match.group(1).split(",") if item.strip()]


def build_bootorder(new: str, current: list[str]) -> list[str]:
    return [new] + [item for item in current if item != new]


def ensure_efibootmgr(runner: Runner) -> None:
    if shutil.which("efibootmgr") is None:
        log.info("efibootmgr not found on the live system; installing it")
        runner.run(["pacman", "-S", "--needed", "--noconfirm", "efibootmgr"])


def register_boot_entry(runner: Runner, disk_path: str, esp_partnum: int) -> None:
    try:
        ensure_efibootmgr(runner)

        listing = runner.run(["efibootmgr", "-v"], read_only=True)
        for number in labelled_entries(listing):
            log.info("removing stale %s entry %s", LABEL, number)
            runner.run(["efibootmgr", "-b", number, "-B"])

        runner.run([
            "efibootmgr", "-c",
            "-d", disk_path,
            "-p", str(esp_partnum),
            "-L", LABEL,
            "-l", LOADER,
        ])

        listing = runner.run(["efibootmgr", "-v"], read_only=True)
        created = labelled_entries(listing)
        if not created:
            raise RuntimeError("the new boot entry does not appear in efibootmgr output")

        order = build_bootorder(created[-1], parse_bootorder(listing))
        runner.run(["efibootmgr", "-o", ",".join(order)])
        log.info("%s boot entry %s is first in BootOrder", LABEL, created[-1])
    except (CommandError, OSError, RuntimeError) as exc:
        log.warning(
            "UEFI boot entry not registered (%s). The fallback file %s still boots this disk.",
            exc, LOADER,
        )

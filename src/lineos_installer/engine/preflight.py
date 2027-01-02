"""Checks that run before anything is erased. Nothing here changes the system.

Each check reports one of three levels:
  stop: the install must not continue
  warn: the user must see it before continuing
  info: context for the summary

A check that cannot run is never silently skipped. If it guards safety, it stops.
"""
from __future__ import annotations

import json
import logging
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .disks import Disk
from .firmware import EFI_SYSFS, firmware_mode, secure_boot_state
from .runner import CommandError, Runner

log = logging.getLogger("lineos.preflight")

STOP, WARN, INFO = "stop", "warn", "info"
MIRROR_HOST, MIRROR_PORT = "archlinux.org", 443
LIVE_LABEL_PREFIX = "ARCHISO"
LIVE_MOUNT = "/run/archiso"


@dataclass(frozen=True)
class Finding:
    level: str
    message: str


def blocking(findings: list[Finding]) -> list[Finding]:
    return [f for f in findings if f.level == STOP]


def firmware_findings(efi: Path = EFI_SYSFS) -> list[Finding]:
    if firmware_mode(efi).startswith("UEFI"):
        return [Finding(INFO, "Firmware: UEFI")]
    return [Finding(STOP, "This machine started in BIOS (legacy) mode. BIOS installs are not "
                          "supported yet. Enable UEFI in the firmware setup and boot again.")]


def secure_boot_findings(efi: Path = EFI_SYSFS) -> list[Finding]:
    state = secure_boot_state(efi)
    if state == "enabled":
        return [Finding(STOP, "Secure Boot is on. The bootloader is not signed for Secure Boot, so "
                              "the machine would refuse to start it. Turn Secure Boot off in the "
                              "firmware setup, then run the installer again.")]
    if state == "unknown":
        return [Finding(WARN, "Could not read the Secure Boot state. If the installed system later "
                              "shows a Security Violation error, turn Secure Boot off in the firmware setup.")]
    return [Finding(INFO, "Secure Boot: off")]


def network_findings(connect: Callable = socket.create_connection) -> list[Finding]:
    try:
        with connect((MIRROR_HOST, MIRROR_PORT), timeout=5):
            pass
    except OSError:
        return [Finding(STOP, f"No connection to {MIRROR_HOST}. The base system is downloaded from the "
                              "internet. Connect a cable, or run nmtui to join Wi-Fi, then try again.")]
    return [Finding(INFO, "Network: package mirror reachable")]


def clock_findings(runner: Runner) -> list[Finding]:
    try:
        out = runner.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                         read_only=True).strip()
    except (CommandError, OSError):
        return [Finding(WARN, "Could not read the clock status. If package downloads fail with "
                              "signature or date errors, check the clock with timedatectl.")]
    if out == "yes":
        return [Finding(INFO, "Clock: synchronized")]
    return [Finding(WARN, "The clock is not synchronized. A wrong date makes package signatures fail. "
                          "Wait a minute, or run timedatectl set-ntp true.")]


def _disk_tree(runner: Runner, device: str) -> dict:
    out = runner.run(["lsblk", "-J", "-b", "-o", "NAME,PATH,TYPE,FSTYPE,LABEL,MOUNTPOINTS", device],
                     read_only=True)
    return json.loads(out)["blockdevices"][0]


def _walk(node: dict):
    yield node
    for child in node.get("children") or []:
        yield from _walk(child)


def live_media_findings(runner: Runner, device: str) -> list[Finding]:
    for node in _walk(_disk_tree(runner, device)):
        label = node.get("label") or ""
        mounts = [m for m in (node.get("mountpoints") or []) if m]
        if label.upper().startswith(LIVE_LABEL_PREFIX) or any(m.startswith(LIVE_MOUNT) for m in mounts):
            return [Finding(STOP, f"{device} holds the live system you booted from ({node.get('path')}). "
                                  "Installing onto it would erase the installer itself. Choose another disk.")]
    return [Finding(INFO, f"{device} does not hold the live system")]


def existing_data_findings(runner: Runner, device: str) -> list[Finding]:
    children = list(_walk(_disk_tree(runner, device)))[1:]
    if not children:
        return [Finding(INFO, f"{device} has no existing partitions")]
    parts = []
    for node in children:
        fs = node.get("fstype") or "unknown filesystem"
        label = node.get("label")
        parts.append(f"{node.get('path')} ({fs}{', label ' + label if label else ''})")
    windows = any((n.get("fstype") or "") == "ntfs" for n in children)
    hint = " This looks like a Windows disk." if windows else ""
    return [Finding(WARN, f"{device} has existing partitions, all of which will be erased: "
                          + ", ".join(parts) + "." + hint)]


def _guarded(check: Callable[[], list[Finding]], label: str, on_failure: str) -> list[Finding]:
    try:
        return check()
    except Exception as exc:  # a check that cannot run must not be silently skipped
        log.warning("preflight check could not run: %s: %s", label, exc)
        suffix = " Stopping to be safe." if on_failure == STOP else ""
        return [Finding(on_failure, f"Could not check {label}: {exc}.{suffix}")]


def run_preflight(runner: Runner, disk: Disk, efi: Path = EFI_SYSFS,
                  connect: Callable = socket.create_connection) -> list[Finding]:
    findings: list[Finding] = []
    findings += _guarded(lambda: firmware_findings(efi), "firmware mode", STOP)
    findings += _guarded(lambda: secure_boot_findings(efi), "Secure Boot", WARN)
    findings += _guarded(lambda: live_media_findings(runner, disk.path), "live system location", STOP)
    findings += _guarded(lambda: existing_data_findings(runner, disk.path), "existing data", WARN)
    findings += _guarded(lambda: clock_findings(runner), "clock", WARN)
    findings += _guarded(lambda: network_findings(connect), "network", STOP)
    return findings

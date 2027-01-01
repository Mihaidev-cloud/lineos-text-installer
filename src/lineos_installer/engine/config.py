from __future__ import annotations

import re
from dataclasses import dataclass, field

from .safety import SafetyError, validate_device_path

# Phase 1 supports ext4 only. btrfs and xfs come in a later phase.
FILESYSTEMS = ("ext4",)
BOOTLOADERS = ("grub", "systemd-boot")

HOSTNAME_RE = re.compile(r"^(?=.{1,63}$)[a-z0-9]([a-z0-9-]*[a-z0-9])?$")
USERNAME_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
KEYMAP_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
TIMEZONE_RE = re.compile(r"^(UTC|[A-Za-z_]+(/[A-Za-z0-9_+-]+)+)$")
LOCALE_RE = re.compile(r"^[a-z]{2,3}_[A-Z]{2}(\.UTF-8)?$")

MIN_PASSWORD_LENGTH = 8
RESERVED_USERNAMES = frozenset({"root"})


class ConfigError(ValueError):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = list(errors)


@dataclass
class InstallConfig:
    disk: str
    hostname: str
    username: str
    password: str = field(repr=False)  # kept out of repr() and therefore out of logs
    timezone: str = "UTC"
    keymap: str = "us"
    locale: str = "en_US.UTF-8"
    filesystem: str = "ext4"
    bootloader: str = "grub"

    def validate(self) -> None:
        errors: list[str] = []

        try:
            validate_device_path(self.disk)
        except SafetyError as exc:
            errors.append(str(exc))

        if not HOSTNAME_RE.fullmatch(self.hostname):
            errors.append("Hostname: 1-63 lowercase letters, digits or hyphens, not starting or ending with a hyphen.")

        if self.username in RESERVED_USERNAMES:
            errors.append(f"Username '{self.username}' is reserved.")
        elif not USERNAME_RE.fullmatch(self.username):
            errors.append("Username: start with a lowercase letter or underscore; use lowercase letters, digits, '_' or '-' (max 32).")

        if len(self.password) < MIN_PASSWORD_LENGTH:
            errors.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
        if "\n" in self.password or "\r" in self.password:
            errors.append("Password must not contain line breaks.")

        if not TIMEZONE_RE.fullmatch(self.timezone):
            errors.append(f"Timezone looks invalid: {self.timezone!r} (expected e.g. Europe/Bucharest).")
        if not KEYMAP_RE.fullmatch(self.keymap):
            errors.append(f"Keymap looks invalid: {self.keymap!r}.")
        if not LOCALE_RE.fullmatch(self.locale):
            errors.append(f"Locale looks invalid: {self.locale!r} (expected e.g. en_US.UTF-8).")

        if self.filesystem not in FILESYSTEMS:
            errors.append(f"Filesystem must be one of: {', '.join(FILESYSTEMS)}.")
        if self.bootloader not in BOOTLOADERS:
            errors.append(f"Bootloader must be one of: {', '.join(BOOTLOADERS)}.")

        if errors:
            raise ConfigError(errors)

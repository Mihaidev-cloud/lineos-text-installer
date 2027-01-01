import pytest

from lineos_installer.engine.bootloader import grub_commands, require_uefi
from lineos_installer.engine.config import ConfigError, InstallConfig
from lineos_installer.engine.configure import build_configure_plan


class Recorder:
    """Records commands without executing anything. Dry-run file writes are no-ops."""

    def __init__(self):
        from lineos_installer.engine.runner import Runner
        self.inner = Runner(dry_run=True)
        self.dry_run = True
        self.calls = []

    def run(self, argv, *, stdin=None, check=True, read_only=False):
        self.calls.append((list(argv), stdin))
        return ""


def cfg(**overrides):
    base = dict(
        disk="/dev/sdb",
        hostname="lineos-vm",
        username="alice",
        password="correct horse battery",
        timezone="Europe/Bucharest",
        keymap="us",
        locale="en_US.UTF-8",
    )
    base.update(overrides)
    return InstallConfig(**base)


def test_invalid_config_is_refused_before_any_command():
    rec = Recorder()
    with pytest.raises(ConfigError):
        build_configure_plan(rec, cfg(username="root"))
    assert rec.calls == []


def test_password_never_appears_in_argv():
    rec = Recorder()
    build_configure_plan(rec, cfg()).run()
    for argv, _ in rec.calls:
        assert "correct horse battery" not in " ".join(argv)


def test_password_is_sent_through_stdin_to_chpasswd():
    rec = Recorder()
    build_configure_plan(rec, cfg()).run()
    chpasswd = [(a, s) for a, s in rec.calls if a[-1] == "chpasswd"]
    assert chpasswd == [(["arch-chroot", "/mnt", "chpasswd"], "alice:correct horse battery\n")]


def test_user_is_created_in_wheel_group():
    rec = Recorder()
    build_configure_plan(rec, cfg()).run()
    assert ["arch-chroot", "/mnt", "useradd", "-m", "-G", "wheel", "alice"] in [a for a, _ in rec.calls]


def test_grub_is_installed_for_uefi_with_bootloader_id():
    rec = Recorder()
    build_configure_plan(rec, cfg()).run()
    grub_install = [a for a, _ in rec.calls if a[2] == "grub-install"]
    assert grub_install and "--target=x86_64-efi" in grub_install[0]
    assert "--efi-directory=/boot/efi" in grub_install[0]


def test_networkmanager_is_enabled():
    rec = Recorder()
    build_configure_plan(rec, cfg()).run()
    assert ["arch-chroot", "/mnt", "systemctl", "enable", "NetworkManager.service"] in [a for a, _ in rec.calls]


def test_grub_commands_are_argument_lists():
    assert all(isinstance(a, str) for cmd in grub_commands() for a in cmd)


def test_require_uefi_refuses_bios(tmp_path):
    with pytest.raises(RuntimeError, match="BIOS"):
        require_uefi(tmp_path / "no-efi-here")


def test_require_uefi_passes_when_efi_exists(tmp_path):
    efi = tmp_path / "efi"
    efi.mkdir()
    require_uefi(efi)

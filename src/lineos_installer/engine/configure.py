from __future__ import annotations

import logging
from pathlib import Path

from .bootloader import grub_commands
from .config import InstallConfig
from .partition import MOUNT_ROOT
from .plan import Plan
from .runner import Runner

log = logging.getLogger("lineos.configure")

# Root filesystems whose driver must be in the initramfs. mkinitcpio's autodetection
# reads the live ISO's hardware, so it cannot be trusted to add these for the target.
INITRAMFS_MODULES = {"btrfs", "xfs"}


def chroot(*argv: str) -> list[str]:
    return ["arch-chroot", MOUNT_ROOT, *argv]


def target(path: str) -> Path:
    """Map an absolute path inside the new system to its path on the live system."""
    return Path(MOUNT_ROOT) / path.lstrip("/")


def write_file(runner: Runner, path: str, text: str) -> None:
    dest = target(path)
    if runner.dry_run:
        log.info("[dry-run] would write %s", dest)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    log.info("wrote %s", dest)


def _set_timezone(runner: Runner, cfg: InstallConfig) -> None:
    zone = f"/usr/share/zoneinfo/{cfg.timezone}"
    if not runner.dry_run and not target(zone).exists():
        raise RuntimeError(f"Timezone {cfg.timezone} does not exist in the new system.")
    runner.run(chroot("ln", "-sf", zone, "/etc/localtime"))
    runner.run(chroot("hwclock", "--systohc"))


def _set_locale(runner: Runner, cfg: InstallConfig) -> None:
    base = cfg.locale.split(".")[0]          # en_US.UTF-8 -> en_US
    write_file(runner, "/etc/locale.gen", f"{base}.UTF-8 UTF-8\n")
    runner.run(chroot("locale-gen"))
    write_file(runner, "/etc/locale.conf", f"LANG={base}.UTF-8\n")


def _create_user(runner: Runner, cfg: InstallConfig) -> None:
    runner.run(chroot("useradd", "-m", "-G", "wheel", cfg.username))
    # The password travels through stdin, so it never appears in argv or in the log.
    runner.run(chroot("chpasswd"), stdin=f"{cfg.username}:{cfg.password}\n")


def _enable_sudo(runner: Runner) -> None:
    sudoers = str(target("/etc/sudoers"))
    runner.run(["sed", "-i",
                r"s/^# %wheel ALL=(ALL:ALL) ALL/%wheel ALL=(ALL:ALL) ALL/",
                sudoers])
    runner.run(chroot("visudo", "-c"))   # refuse to continue if sudoers is broken


def _add_initramfs_module(runner: Runner, module: str) -> None:
    conf = target("/etc/mkinitcpio.conf")
    runner.run(["sed", "-i", f"s/^MODULES=()/MODULES=({module})/", str(conf)])
    if not runner.dry_run and f"MODULES=({module})" not in conf.read_text(encoding="utf-8"):
        raise RuntimeError(f"could not add {module} to MODULES in {conf}")


def _set_grub_rootflags(runner: Runner) -> None:
    """Tell the kernel that root is the @ subvolume. Without this, a btrfs root
    boots into the top-level volume, which has no system files."""
    conf = target("/etc/default/grub")
    runner.run(["sed", "-i",
                r's/^GRUB_CMDLINE_LINUX=.*/GRUB_CMDLINE_LINUX="rootflags=subvol=@"/',
                str(conf)])
    if not runner.dry_run and "rootflags=subvol=@" not in conf.read_text(encoding="utf-8"):
        raise RuntimeError(f"could not set rootflags=subvol=@ in {conf}")


def build_configure_plan(runner: Runner, cfg: InstallConfig, root_fs: str = "ext4") -> Plan:
    cfg.validate()
    plan = Plan()
    plan.add("set hostname", lambda: write_file(runner, "/etc/hostname", cfg.hostname + "\n"))
    plan.add("set timezone", lambda: _set_timezone(runner, cfg))
    plan.add("set locale", lambda: _set_locale(runner, cfg))
    plan.add("set keymap", lambda: write_file(runner, "/etc/vconsole.conf", f"KEYMAP={cfg.keymap}\n"))
    plan.add(f"create user {cfg.username}", lambda: _create_user(runner, cfg))
    plan.add("enable sudo for wheel", lambda: _enable_sudo(runner))
    plan.add("enable NetworkManager", lambda: runner.run(chroot("systemctl", "enable", "NetworkManager.service")))
    if root_fs in INITRAMFS_MODULES:
        plan.add(f"add {root_fs} to initramfs modules", lambda: _add_initramfs_module(runner, root_fs))
        plan.add("rebuild initramfs", lambda: runner.run(chroot("mkinitcpio", "-P")))
    for argv in grub_commands():
        # /etc/default/grub is created by the grub package, so this must come after it is installed.
        if argv[0] == "grub-mkconfig" and root_fs == "btrfs":
            plan.add("set btrfs root subvolume for GRUB", lambda: _set_grub_rootflags(runner))
        plan.add(" ".join(argv[:2]) if argv[0] == "pacman" else argv[0],
                 lambda a=argv: runner.run(chroot(*a)))
    return plan

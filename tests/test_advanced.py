import pytest

from lineos_installer.engine.config import InstallConfig
from lineos_installer.engine.disks import Disk
from lineos_installer.engine.install import append_swap_fstab, build_install_plan
from lineos_installer.engine.layout import (
    LayoutError,
    LayoutOptions,
    advanced_layout,
    basic_layout,
    sgdisk_commands,
)
from lineos_installer.engine.partition import format_commands
from lineos_installer.engine.runner import Runner
from lineos_installer.engine.safety import MountTracker

GIB = 1024**3


def disk(size=10 * GIB, mounts=None):
    return Disk(path="/dev/sdb", size_bytes=size, model="x", removable=False, mountpoints=mounts or [])


def test_default_advanced_layout_equals_basic():
    assert advanced_layout(disk(), LayoutOptions()) == basic_layout(disk())


def test_swap_partition_sits_between_efi_and_root():
    layout = advanced_layout(disk(), LayoutOptions(swap_mib=2048))
    assert [(p.number, p.label) for p in layout] == [(1, "EFI"), (2, "swap"), (3, "root")]
    assert layout[1].size_mib == 2048
    assert layout[2].size_mib is None


def test_swap_sgdisk_uses_fixed_size_and_root_takes_rest():
    cmds = sgdisk_commands("/dev/sdb", advanced_layout(disk(), LayoutOptions(swap_mib=1024)))
    assert "2:0:+1024M" in cmds[2]
    assert "3:0:0" in cmds[3]


def test_xfs_root_and_swap_format_commands():
    layout = advanced_layout(disk(), LayoutOptions(root_fs="xfs", swap_mib=1024))
    assert format_commands("/dev/sdb", layout, "xfs") == [
        ["mkfs.fat", "-F32", "-n", "EFI", "/dev/sdb1"],
        ["mkswap", "-L", "swap", "/dev/sdb2"],
        ["mkfs.xfs", "-f", "-L", "root", "/dev/sdb3"],
    ]


def test_unknown_root_filesystem_is_refused():
    with pytest.raises(LayoutError):
        advanced_layout(disk(), LayoutOptions(root_fs="btrfs"))


def test_out_of_range_values_are_refused():
    with pytest.raises(LayoutError):
        advanced_layout(disk(), LayoutOptions(esp_mib=10))
    with pytest.raises(LayoutError):
        advanced_layout(disk(), LayoutOptions(swap_mib=10**9))


def test_swap_fstab_is_skipped_in_dry_run(tmp_path):
    target = tmp_path / "fstab"
    target.write_text("existing\n", encoding="utf-8")
    append_swap_fstab(Runner(dry_run=True), "/dev/sdb2", target)
    assert target.read_text(encoding="utf-8") == "existing\n"


def test_install_plan_includes_swap_step_only_when_swap_exists():
    cfg = InstallConfig(disk="/dev/sdb", hostname="lineos-vm", username="alice",
                        password="correct horse battery")
    runner = Runner(dry_run=True)
    with_swap = build_install_plan(runner, MountTracker(runner), disk(),
                                   advanced_layout(disk(), LayoutOptions(swap_mib=1024)), cfg, packages=["base"])
    without = build_install_plan(runner, MountTracker(runner), disk(),
                                 basic_layout(disk()), cfg, packages=["base"])
    assert any(s.name.startswith("add swap") for s in with_swap.steps)
    assert not any(s.name.startswith("add swap") for s in without.steps)

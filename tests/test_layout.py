import pytest

from lineos_installer.engine.disks import Disk
from lineos_installer.engine.layout import LayoutError, basic_layout, partition_path, sgdisk_commands
from lineos_installer.engine.safety import SafetyError

GIB = 1024**3


def disk(path="/dev/sdb", size=10 * GIB, mounts=None):
    return Disk(path=path, size_bytes=size, model="x", removable=False, mountpoints=mounts or [])


def test_partition_paths():
    assert partition_path("/dev/sda", 1) == "/dev/sda1"
    assert partition_path("/dev/nvme0n1", 2) == "/dev/nvme0n1p2"


def test_basic_layout_is_esp_plus_root():
    layout = basic_layout(disk())
    assert [(p.number, p.label, p.mountpoint) for p in layout] == [(1, "EFI", "/boot/efi"), (2, "root", "/")]
    assert layout[1].size_mib is None  # root takes the rest


def test_mounted_disk_is_refused():
    with pytest.raises(LayoutError, match="in use"):
        basic_layout(disk(mounts=["/"]))


def test_small_disk_is_refused():
    with pytest.raises(LayoutError, match="smaller"):
        basic_layout(disk(size=2 * GIB))


def test_invalid_device_path_is_refused():
    with pytest.raises(SafetyError):
        basic_layout(disk(path="sdb"))


def test_sgdisk_commands_are_argument_lists():
    layout = basic_layout(disk())
    cmds = sgdisk_commands("/dev/sdb", layout)
    assert cmds[0] == ["sgdisk", "--zap-all", "/dev/sdb"]
    assert all(isinstance(a, str) for c in cmds for a in c)
    assert cmds[1][:2] == ["sgdisk", "-n"] and "1:0:+512M" in cmds[1]
    assert "2:0:0" in cmds[2]

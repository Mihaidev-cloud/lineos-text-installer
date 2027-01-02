from lineos_installer.engine import session
from lineos_installer.engine.config import InstallConfig
from lineos_installer.engine.disks import Disk
from lineos_installer.engine.layout import LayoutOptions
from lineos_installer.ui.screens import layout_text

GIB = 1024**3


def _disk():
    return Disk(path="/dev/sdb", size_bytes=10 * GIB, model="x", removable=False)


def _cfg():
    return InstallConfig(
        disk="/dev/sdb",
        hostname="lineos-vm",
        username="alice",
        password="correct horse battery",
    )


def test_preview_lists_partitions_and_commands_without_the_password():
    text = "\n".join(session.preview_lines(_disk(), _cfg()))
    assert "/dev/sdb1" in text and "/dev/sdb2" in text
    assert "sgdisk" in text and "pacstrap" in text
    assert "correct horse battery" not in text


def test_preview_shows_btrfs_subvolumes_and_swap_file():
    opts = LayoutOptions(root_fs="btrfs", swap_file_mib=1024)
    text = "\n".join(session.preview_lines(_disk(), _cfg(), opts))
    assert "btrfs subvolumes: @ -> /, @home -> /home" in text
    assert "swap file: /swapfile, 1024 MiB" in text
    assert "mkfs.btrfs" in text


def test_preview_shows_swap_partition_and_xfs():
    opts = LayoutOptions(root_fs="xfs", swap_mib=512)
    text = "\n".join(session.preview_lines(_disk(), _cfg(), opts))
    assert "swap partition: 512 MiB" in text
    assert "mkfs.xfs" in text
    assert "/dev/sdb2" in text and "/dev/sdb3" in text


def test_layout_text_describes_the_choice():
    assert layout_text(LayoutOptions()) == "Layout: EFI 512 MiB, root ext4, no swap"
    assert "swap file 2048 MiB" in layout_text(LayoutOptions(root_fs="btrfs", swap_file_mib=2048))

from lineos_installer.engine import session
from lineos_installer.engine.config import InstallConfig
from lineos_installer.engine.disks import Disk

GIB = 1024**3


def test_preview_lists_partitions_and_commands_without_the_password():
    disk = Disk(path="/dev/sdb", size_bytes=10 * GIB, model="x", removable=False)
    cfg = InstallConfig(
        disk="/dev/sdb",
        hostname="lineos-vm",
        username="alice",
        password="correct horse battery",
    )
    text = "\n".join(session.preview_lines(disk, cfg))
    assert "/dev/sdb1" in text and "/dev/sdb2" in text
    assert "sgdisk" in text and "pacstrap" in text
    assert "correct horse battery" not in text

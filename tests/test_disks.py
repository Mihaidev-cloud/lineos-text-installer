import json

from lineos_installer.engine.disks import parse_lsblk
from lineos_installer.engine.runner import Runner

GIB = 1024**3

SAMPLE = json.dumps({
    "blockdevices": [
        {"name": "sr0", "path": "/dev/sr0", "type": "rom", "size": "1000", "model": "CD", "rm": True,
         "mountpoints": ["/run/archiso/bootmnt"]},
        {"name": "sda", "path": "/dev/sda", "type": "disk", "size": str(20 * GIB), "model": "VBOX HARDDISK ",
         "rm": False, "mountpoints": [None],
         "children": [{"name": "sda1", "path": "/dev/sda1", "type": "part", "mountpoints": ["/"]}]},
        {"name": "sdb", "path": "/dev/sdb", "type": "disk", "size": str(10 * GIB), "model": "VBOX HARDDISK",
         "rm": "0", "mountpoints": [None]},
    ]
})


def test_only_whole_disks_are_returned():
    disks = parse_lsblk(SAMPLE)
    assert [d.path for d in disks] == ["/dev/sda", "/dev/sdb"]


def test_mounted_disk_is_marked_in_use():
    sda, sdb = parse_lsblk(SAMPLE)
    assert sda.in_use
    assert not sdb.in_use
    assert sda.partitions == ["/dev/sda1"]


def test_fields_are_parsed():
    sda, sdb = parse_lsblk(SAMPLE)
    assert sda.size_bytes == 20 * GIB
    assert sda.model == "VBOX HARDDISK"
    assert sdb.removable is False


def test_list_disks_is_read_only_even_in_dry_run():
    from lineos_installer.engine import disks as disks_mod

    class Recorder(Runner):
        def run(self, argv, **kwargs):
            self.seen = kwargs
            return SAMPLE

    runner = Recorder(dry_run=True)
    result = disks_mod.list_disks(runner)
    assert runner.seen.get("read_only") is True
    assert len(result) == 2

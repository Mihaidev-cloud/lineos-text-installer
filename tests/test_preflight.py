import json
from contextlib import nullcontext

import pytest

from lineos_installer.engine.disks import Disk
from lineos_installer.engine.preflight import (
    INFO, STOP, WARN, blocking, clock_findings, existing_data_findings,
    firmware_findings, live_media_findings, network_findings, run_preflight,
    secure_boot_findings,
)

GIB = 1024**3


class FakeRunner:
    dry_run = True

    def __init__(self, children=(), timedate="yes", fail_lsblk=False):
        self.tree = {"blockdevices": [{"name": "sdb", "path": "/dev/sdb", "type": "disk",
                                       "mountpoints": [None], "children": list(children)}]}
        self.timedate = timedate
        self.fail_lsblk = fail_lsblk

    def run(self, argv, *, stdin=None, check=True, read_only=False):
        if argv[0] == "lsblk":
            if self.fail_lsblk:
                raise RuntimeError("lsblk failed")
            return json.dumps(self.tree)
        if argv[0] == "timedatectl":
            return self.timedate + "\n"
        raise AssertionError(f"unexpected command: {argv}")


def part(path, fstype=None, label=None, mounts=()):
    return {"name": path.split("/")[-1], "path": path, "type": "part", "fstype": fstype,
            "label": label, "mountpoints": list(mounts) or [None]}


def disk():
    return Disk(path="/dev/sdb", size_bytes=10 * GIB, model="x", removable=False)


def ok_connect(address, timeout):
    return nullcontext()


def failing_connect(address, timeout):
    raise OSError("network unreachable")


def test_bios_is_a_stop(tmp_path):
    assert [f.level for f in firmware_findings(tmp_path / "missing")] == [STOP]


def test_uefi_is_info(tmp_path):
    assert [f.level for f in firmware_findings(tmp_path)] == [INFO]


def test_secure_boot_enabled_stops(tmp_path):
    vars_dir = tmp_path / "efivars"
    vars_dir.mkdir()
    (vars_dir / "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c").write_bytes(b"\x06\x00\x00\x00\x01")
    assert [f.level for f in secure_boot_findings(tmp_path)] == [STOP]


def test_secure_boot_disabled_is_info(tmp_path):
    vars_dir = tmp_path / "efivars"
    vars_dir.mkdir()
    (vars_dir / "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c").write_bytes(b"\x06\x00\x00\x00\x00")
    assert [f.level for f in secure_boot_findings(tmp_path)] == [INFO]


def test_unknown_secure_boot_warns(tmp_path):
    assert [f.level for f in secure_boot_findings(tmp_path)] == [WARN]


def test_unreachable_mirror_stops():
    assert [f.level for f in network_findings(failing_connect)] == [STOP]


def test_reachable_mirror_is_info():
    assert [f.level for f in network_findings(ok_connect)] == [INFO]


def test_unsynced_clock_warns():
    assert [f.level for f in clock_findings(FakeRunner(timedate="no"))] == [WARN]


def test_live_system_label_stops():
    runner = FakeRunner(children=[part("/dev/sdb1", "iso9660", "ARCHISO_2027")])
    assert [f.level for f in live_media_findings(runner, "/dev/sdb")] == [STOP]


def test_mounted_live_system_stops():
    runner = FakeRunner(children=[part("/dev/sdb1", "vfat", "X", mounts=["/run/archiso/bootmnt"])])
    assert [f.level for f in live_media_findings(runner, "/dev/sdb")] == [STOP]


def test_empty_disk_is_not_live_media():
    assert [f.level for f in live_media_findings(FakeRunner(), "/dev/sdb")] == [INFO]


def test_windows_partitions_warn_and_are_named():
    runner = FakeRunner(children=[part("/dev/sdb1", "ntfs", "Windows")])
    findings = existing_data_findings(runner, "/dev/sdb")
    assert [f.level for f in findings] == [WARN]
    assert "Windows disk" in findings[0].message


def test_empty_disk_has_no_existing_data_warning():
    assert [f.level for f in existing_data_findings(FakeRunner(), "/dev/sdb")] == [INFO]


def test_failed_live_media_check_stops_instead_of_passing(tmp_path):
    (tmp_path / "efi").mkdir()
    findings = run_preflight(FakeRunner(fail_lsblk=True), disk(), efi=tmp_path / "efi", connect=ok_connect)
    stops = blocking(findings)
    assert any("live system location" in f.message for f in stops)


def test_clean_machine_has_no_stops(tmp_path):
    (tmp_path / "efi").mkdir()
    runner = FakeRunner(children=[part("/dev/sdb1", "vfat", "EFI")])
    assert blocking(run_preflight(runner, disk(), efi=tmp_path / "efi", connect=ok_connect)) == []

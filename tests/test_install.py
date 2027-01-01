import pytest

from lineos_installer.engine.install import pacstrap_argv, write_fstab
from lineos_installer.engine.packages import BASE_PACKAGES, detect_microcode, package_list
from lineos_installer.engine.runner import Runner


def cpuinfo(tmp_path, vendor):
    f = tmp_path / "cpuinfo"
    f.write_text(f"processor : 0\nvendor_id : {vendor}\nmodel name : test\n", encoding="utf-8")
    return f


def test_intel_gets_intel_microcode(tmp_path):
    assert detect_microcode(cpuinfo(tmp_path, "GenuineIntel")) == "intel-ucode"


def test_amd_gets_amd_microcode(tmp_path):
    assert detect_microcode(cpuinfo(tmp_path, "AuthenticAMD")) == "amd-ucode"


def test_unknown_vendor_gets_no_microcode(tmp_path):
    assert detect_microcode(cpuinfo(tmp_path, "KVMKVM")) is None


def test_unreadable_cpuinfo_gets_no_microcode(tmp_path):
    assert detect_microcode(tmp_path / "missing") is None


def test_package_list_has_base_and_microcode(tmp_path):
    pkgs = package_list(cpuinfo(tmp_path, "AuthenticAMD"))
    assert all(p in pkgs for p in BASE_PACKAGES)
    assert "amd-ucode" in pkgs


def test_pacstrap_argv_is_a_list():
    assert pacstrap_argv(["base", "linux"]) == ["pacstrap", "-K", "/mnt", "base", "linux"]


def test_dry_run_writes_no_fstab(tmp_path):
    target = tmp_path / "fstab"
    write_fstab(Runner(dry_run=True), target)
    assert not target.exists()


def test_empty_genfstab_output_is_refused(tmp_path):
    class Empty(Runner):
        def run(self, argv, **kwargs):
            return ""

    with pytest.raises(RuntimeError, match="empty fstab"):
        write_fstab(Empty(dry_run=False), tmp_path / "fstab")

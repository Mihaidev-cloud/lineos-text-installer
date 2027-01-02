import json

from lineos_installer.report import build_report, cpu_model, install_log_lines, machine_lines

LSPCI = (
    "00:02.0 VGA compatible controller [0300]: Intel Corporation Ivy Bridge [8086:0166]\n"
    "01:00.0 3D controller [0302]: NVIDIA Corporation GF117M [10de:1140]\n"
    "00:14.0 USB controller [0c03]: Intel Corporation USB xHCI [8086:1e31]\n"
)

LSBLK = json.dumps({"blockdevices": [{
    "name": "sda", "path": "/dev/sda", "type": "disk", "size": str(465 * 1024**3),
    "model": "WDC WD5000LPVX", "rm": False, "mountpoints": [None],
}]})


class FakeRunner:
    dry_run = False

    def run(self, argv, *, stdin=None, check=True, read_only=False):
        assert argv[0] == "lsblk"
        return LSBLK


def make_dmi(tmp_path):
    dmi = tmp_path / "dmi"
    dmi.mkdir()
    (dmi / "sys_vendor").write_text("ASUSTeK COMPUTER INC.\n", encoding="utf-8")
    (dmi / "product_name").write_text("X552VL\n", encoding="utf-8")
    (dmi / "board_name").write_text("X552VL\n", encoding="utf-8")
    (dmi / "bios_version").write_text("X552VL.208\n", encoding="utf-8")
    (dmi / "product_serial").write_text("SECRET-SERIAL-123\n", encoding="utf-8")
    (dmi / "product_uuid").write_text("SECRET-UUID-456\n", encoding="utf-8")
    return dmi


def make_report(tmp_path, log_text=None):
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text("model name\t: Intel(R) Core(TM) i3-3110M CPU @ 2.40GHz\n", encoding="utf-8")
    log = tmp_path / "installer.log"
    if log_text is not None:
        log.write_text(log_text, encoding="utf-8")
    return build_report(
        FakeRunner(),
        lspci_text=LSPCI,
        dmi=make_dmi(tmp_path),
        cpuinfo=cpuinfo,
        efi=tmp_path / "no-efi",
        log=log,
    )


def test_machine_lines_include_identity():
    dmi = make_dmi(__import__("pathlib").Path(__import__("tempfile").mkdtemp()))
    lines = machine_lines(dmi)
    assert "product_name: X552VL" in lines


def test_report_never_contains_serials_or_uuids(tmp_path):
    report = make_report(tmp_path)
    assert "SECRET-SERIAL-123" not in report
    assert "SECRET-UUID-456" not in report


def test_cpu_model_is_read(tmp_path):
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text("model name\t: Intel(R) Core(TM) i3-3110M CPU @ 2.40GHz\n", encoding="utf-8")
    assert cpu_model(cpuinfo) == "Intel(R) Core(TM) i3-3110M CPU @ 2.40GHz"


def test_graphics_keeps_display_devices_and_drops_usb(tmp_path):
    report = make_report(tmp_path)
    assert "VGA compatible controller" in report
    assert "3D controller" in report
    assert "USB controller" not in report


def test_install_log_keeps_boot_lines_and_drops_user_lines(tmp_path):
    log = (
        "2027 INFO lineos.boot_entry: LineOS boot entry 0003 is first in BootOrder\n"
        "2027 INFO lineos.plan: step started: create user mb\n"
        "2027 ERROR lineos.plan: step failed: something\n"
    )
    lines = install_log_lines(tmp_path / "log") if False else None
    report = make_report(tmp_path, log_text=log)
    assert "boot entry 0003" in report
    assert "step failed" in report
    assert "create user" not in report


def test_missing_log_explains_itself(tmp_path):
    lines = install_log_lines(tmp_path / "does-not-exist")
    assert lines[0].startswith("no install log found")


def test_checklist_is_in_report(tmp_path):
    report = make_report(tmp_path)
    assert "- [ ] Login works with the user and password" in report

import json
from pathlib import Path

from lineos_installer.report import build_report, cpu_model, machine_lines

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


def make_dmi(tmp_path: Path) -> Path:
    dmi = tmp_path / "dmi"
    dmi.mkdir()
    (dmi / "sys_vendor").write_text("ASUSTeK COMPUTER INC.\n", encoding="utf-8")
    (dmi / "product_name").write_text("X552VL\n", encoding="utf-8")
    (dmi / "board_name").write_text("X552VL\n", encoding="utf-8")
    (dmi / "bios_version").write_text("X552VL.208\n", encoding="utf-8")
    (dmi / "product_serial").write_text("SECRET-SERIAL-123\n", encoding="utf-8")
    (dmi / "product_uuid").write_text("SECRET-UUID-456\n", encoding="utf-8")
    return dmi


def make_report(tmp_path: Path, live_log=None, saved_log=None) -> str:
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text("model name\t: Intel(R) Core(TM) i3-3110M CPU @ 2.40GHz\n", encoding="utf-8")
    logs = (tmp_path / "live.log", tmp_path / "saved.log")
    if live_log is not None:
        logs[0].write_text(live_log, encoding="utf-8")
    if saved_log is not None:
        logs[1].write_text(saved_log, encoding="utf-8")
    return build_report(
        FakeRunner(),
        lspci_text=LSPCI,
        dmi=make_dmi(tmp_path),
        cpuinfo=cpuinfo,
        efi=tmp_path / "no-efi",
        logs=logs,
    )


def test_machine_lines_include_identity(tmp_path):
    assert "product_name: X552VL" in machine_lines(make_dmi(tmp_path))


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


def test_live_log_is_used_first(tmp_path):
    report = make_report(
        tmp_path,
        live_log="2027 INFO lineos.boot_entry: LineOS boot entry 0003 is first in BootOrder\n",
        saved_log="2027 INFO lineos.boot_entry: LineOS boot entry 0009 is first in BootOrder\n",
    )
    assert "boot entry 0003" in report
    assert "0009" not in report


def test_saved_log_is_used_after_reboot(tmp_path):
    report = make_report(
        tmp_path,
        saved_log="2027 INFO lineos.boot_entry: LineOS boot entry 0003 is first in BootOrder\n",
    )
    assert "boot entry 0003" in report
    assert "saved.log" in report


def test_create_user_lines_are_dropped(tmp_path):
    report = make_report(
        tmp_path,
        live_log=(
            "2027 INFO lineos.plan: step started: create user mb\n"
            "2027 ERROR lineos.plan: step failed: something\n"
        ),
    )
    assert "step failed" in report
    assert "create user" not in report


def test_missing_logs_explain_themselves(tmp_path):
    report = make_report(tmp_path)
    assert "no install log found" in report


def test_checklist_is_in_report(tmp_path):
    assert "- [ ] Login works with the user and password" in make_report(tmp_path)

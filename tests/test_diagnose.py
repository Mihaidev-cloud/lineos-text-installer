from lineos_installer.diagnose import _lines, firmware_mode, sata_messages, secure_boot_state


class FakeRunner:
    def __init__(self, text):
        self.text = text

    def run(self, argv, **kwargs):
        return self.text


def test_firmware_mode_detects_uefi(tmp_path):
    assert firmware_mode(tmp_path) == "UEFI"
    assert firmware_mode(tmp_path / "missing").startswith("BIOS")


def test_secure_boot_enabled_and_disabled(tmp_path):
    vars_dir = tmp_path / "efivars"
    vars_dir.mkdir()
    var = vars_dir / "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"
    var.write_bytes(b"\x06\x00\x00\x00\x01")
    assert secure_boot_state(tmp_path) == "enabled"
    var.write_bytes(b"\x06\x00\x00\x00\x00")
    assert secure_boot_state(tmp_path) == "disabled"


def test_secure_boot_unknown_without_efivars(tmp_path):
    assert secure_boot_state(tmp_path) == "unknown"


def test_sata_messages_keeps_only_controller_lines():
    text = "usb 1-1: new device\nahci 0000:00:1f.2: version 3.0\nata1: SATA link up\n"
    assert len(sata_messages(FakeRunner(text))) == 2


def test_missing_tool_is_reported_not_raised():
    def missing():
        raise FileNotFoundError(2, "No such file", "efibootmgr")

    assert _lines(missing) == ["tool missing: efibootmgr"]

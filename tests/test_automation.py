import pytest

from lineos_installer.engine.boot_entry import (
    build_bootorder,
    labelled_entries,
    parse_bootorder,
    register_boot_entry,
)
from lineos_installer.engine.verify import verify_boot_files

LISTING = """BootCurrent: 0002
Timeout: 0 seconds
BootOrder: 0002,0003,0001
Boot0001* CD/DVD Drive	BBS(CDROM,,0x0)
Boot0002* UEFI: Samsung Flash Drive 1100	PciRoot(0x0)
Boot0003* Hard Drive	BBS(HD,,0x0)
Boot0000* LineOS	HD(1,GPT,641302f0)/\\EFI\\BOOT\\BOOTX64.EFI
"""


class FakeEfi:
    dry_run = False

    def __init__(self, entries, order):
        self.entries = dict(entries)
        self.order = list(order)
        self.calls = []

    def run(self, argv, *, stdin=None, check=True, read_only=False):
        self.calls.append(list(argv))
        if "-c" in argv:
            new = f"{max(int(k, 16) for k in self.entries) + 1:04X}"
            self.entries[new] = argv[argv.index("-L") + 1]
            self.order.insert(0, new)
            return ""
        if "-B" in argv:
            number = argv[argv.index("-b") + 1]
            del self.entries[number]
            self.order = [n for n in self.order if n != number]
            return ""
        if "-o" in argv:
            self.order = argv[argv.index("-o") + 1].split(",")
            return ""
        lines = ["BootCurrent: 0002", f"BootOrder: {','.join(self.order)}"]
        lines += [f"Boot{k}* {v}\tHD(1,GPT,x)" for k, v in sorted(self.entries.items())]
        return "\n".join(lines) + "\n"


def test_labelled_entries_finds_only_lineos():
    assert labelled_entries(LISTING) == ["0000"]


def test_labelled_entries_does_not_match_a_longer_name():
    assert labelled_entries("Boot0007* LineOS-old\tHD(x)\n") == []


def test_parse_bootorder_reads_the_list():
    assert parse_bootorder(LISTING) == ["0002", "0003", "0001"]


def test_build_bootorder_puts_new_entry_first_without_duplicates():
    assert build_bootorder("0005", ["0002", "0005", "0001"]) == ["0005", "0002", "0001"]


def test_register_replaces_old_entry_and_puts_new_one_first():
    efi = FakeEfi(
        {"0001": "CD/DVD Drive", "0002": "Samsung Flash Drive", "0003": "Hard Drive", "0000": "LineOS"},
        ["0000", "0002", "0003", "0001"],
    )
    register_boot_entry(efi, "/dev/sda", 1)
    assert "0000" not in efi.entries
    assert efi.entries["0004"] == "LineOS"
    assert efi.order[0] == "0004"
    assert ["efibootmgr", "-b", "0000", "-B"] in efi.calls


def test_register_uses_the_fallback_loader_path():
    efi = FakeEfi({"0001": "CD/DVD Drive"}, ["0001"])
    register_boot_entry(efi, "/dev/sda", 1)
    create = next(c for c in efi.calls if "-c" in c)
    assert create[create.index("-l") + 1] == r"\EFI\BOOT\BOOTX64.EFI"
    assert create[create.index("-p") + 1] == "1"


def test_register_failure_is_not_fatal(caplog):
    class Broken:
        dry_run = False

        def run(self, argv, **kwargs):
            raise OSError("efivars not writable")

    register_boot_entry(Broken(), "/dev/sda", 1)
    assert "fallback file" in caplog.text


def make_tree(tmp_path, cfg_text="root=UUID=x rootflags=subvol=@", efi_size=200_000):
    boot = tmp_path / "boot"
    (boot / "efi" / "EFI" / "BOOT").mkdir(parents=True)
    (boot / "efi" / "EFI" / "BOOT" / "BOOTX64.EFI").write_bytes(b"x" * efi_size)
    (boot / "grub").mkdir()
    (boot / "grub" / "grub.cfg").write_text(cfg_text, encoding="utf-8")
    (boot / "vmlinuz-linux").write_bytes(b"k")
    (boot / "initramfs-linux.img").write_bytes(b"i")
    return tmp_path


def test_verify_passes_on_a_complete_install(tmp_path):
    verify_boot_files(make_tree(tmp_path), "btrfs")


def test_verify_refuses_a_missing_fallback_file(tmp_path):
    base = make_tree(tmp_path)
    (base / "boot" / "efi" / "EFI" / "BOOT" / "BOOTX64.EFI").unlink()
    with pytest.raises(RuntimeError, match="BOOTX64.EFI is missing"):
        verify_boot_files(base, "ext4")


def test_verify_refuses_a_truncated_loader(tmp_path):
    with pytest.raises(RuntimeError, match="truncated"):
        verify_boot_files(make_tree(tmp_path, efi_size=10), "ext4")


def test_verify_requires_rootflags_on_btrfs(tmp_path):
    base = make_tree(tmp_path, cfg_text="root=UUID=x")
    with pytest.raises(RuntimeError, match="rootflags"):
        verify_boot_files(base, "btrfs")
    verify_boot_files(base, "ext4")

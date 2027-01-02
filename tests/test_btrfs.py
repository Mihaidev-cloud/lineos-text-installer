from lineos_installer.engine.config import InstallConfig
from lineos_installer.engine.configure import build_configure_plan
from lineos_installer.engine.disks import Disk
from lineos_installer.engine.install import build_install_plan, create_swapfile
from lineos_installer.engine.layout import LayoutError, LayoutOptions, advanced_layout, basic_layout
from lineos_installer.engine.packages import package_list
from lineos_installer.engine.partition import build_prepare_plan, format_commands
from lineos_installer.engine.safety import MountTracker

GIB = 1024**3


class Recorder:
    def __init__(self):
        self.dry_run = True
        self.calls = []

    def run(self, argv, *, stdin=None, check=True, read_only=False):
        self.calls.append(list(argv))
        return ""


def disk():
    return Disk(path="/dev/sdb", size_bytes=10 * GIB, model="x", removable=False)


def cfg():
    return InstallConfig(disk="/dev/sdb", hostname="lineos-vm", username="alice",
                         password="correct horse battery")


def test_btrfs_format_command():
    layout = basic_layout(disk())
    assert format_commands("/dev/sdb", layout, "btrfs")[1] == ["mkfs.btrfs", "-f", "-L", "root", "/dev/sdb2"]


def test_btrfs_subvolumes_are_created_before_they_are_mounted():
    rec = Recorder()
    tracker = MountTracker(rec)
    build_prepare_plan(rec, tracker, disk(), basic_layout(disk()), root_fs="btrfs").run()
    calls = rec.calls
    top_mount = calls.index(["mount", "-t", "btrfs", "/dev/sdb2", "/run/lineos-btrfs"])
    create_at = calls.index(["btrfs", "subvolume", "create", "/run/lineos-btrfs/@"])
    top_unmount = calls.index(["umount", "/run/lineos-btrfs"])
    root_mount = calls.index(["mount", "-t", "btrfs", "-o", "subvol=@", "/dev/sdb2", "/mnt"])
    home_mount = calls.index(["mount", "-t", "btrfs", "-o", "subvol=@home", "/dev/sdb2", "/mnt/home"])
    assert top_mount < create_at < top_unmount < root_mount < home_mount
    assert ["mount", "-t", "vfat", "/dev/sdb1", "/mnt/boot/efi"] in calls


def test_unmount_stops_tracking_the_target():
    rec = Recorder()
    tracker = MountTracker(rec)
    tracker.mount("/dev/sdb2", "/x")
    tracker.unmount("/x")
    tracker.cleanup()
    assert ["umount", "/x"] in rec.calls
    assert ["umount", "-R", "/x"] not in rec.calls


def test_btrfs_swapfile_uses_mkswapfile():
    rec = Recorder()
    create_swapfile(rec, 1024, "btrfs")
    assert rec.calls[0][:3] == ["btrfs", "filesystem", "mkswapfile"]
    assert rec.calls[0][-1].endswith("swapfile")


def test_ext4_swapfile_uses_fallocate_and_mkswap():
    rec = Recorder()
    create_swapfile(rec, 1024, "ext4")
    assert [c[0] for c in rec.calls] == ["fallocate", "mkswap", "chmod"]


def test_filesystem_tools_are_added_to_the_installed_system(tmp_path):
    cpu = tmp_path / "cpuinfo"
    cpu.write_text("vendor_id : GenuineIntel\n", encoding="utf-8")
    assert "btrfs-progs" in package_list(cpu, root_fs="btrfs")
    assert "xfsprogs" in package_list(cpu, root_fs="xfs")
    assert "xfsprogs" not in package_list(cpu, root_fs="ext4")


def test_btrfs_root_adds_module_and_rebuilds_initramfs():
    rec = Recorder()
    build_configure_plan(rec, cfg(), root_fs="btrfs").run()
    assert any(c[:3] == ["sed", "-i", "s/^MODULES=()/MODULES=(btrfs)/"] for c in rec.calls)
    assert ["arch-chroot", "/mnt", "mkinitcpio", "-P"] in rec.calls


def test_ext4_root_does_not_touch_the_initramfs_or_grub_rootflags():
    rec = Recorder()
    build_configure_plan(rec, cfg(), root_fs="ext4").run()
    assert not any("mkinitcpio" in " ".join(c) for c in rec.calls)
    assert not any("rootflags" in " ".join(c) for c in rec.calls)


def test_btrfs_root_sets_rootflags_before_grub_mkconfig():
    rec = Recorder()
    build_configure_plan(rec, cfg(), root_fs="btrfs").run()
    joined = [" ".join(c) for c in rec.calls]
    flag = next(i for i, c in enumerate(joined) if "rootflags=subvol=@" in c)
    mkconfig = next(i for i, c in enumerate(joined) if "grub-mkconfig" in c)
    grub_installed = next(i for i, c in enumerate(joined) if "pacman -S" in c and "grub" in c)
    assert grub_installed < flag < mkconfig


def test_install_plan_adds_swapfile_steps():
    rec = Recorder()
    plan = build_install_plan(rec, MountTracker(rec), disk(), basic_layout(disk()), cfg(),
                              packages=["base"], root_fs="btrfs", swapfile_mib=1024)
    names = [s.name for s in plan.steps]
    assert any(n.startswith("create 1024 MiB swap file") for n in names)
    assert "add swap file to fstab" in names


def test_swap_partition_and_swap_file_cannot_both_be_chosen():
    try:
        advanced_layout(disk(), LayoutOptions(swap_mib=1024, swap_file_mib=1024))
    except LayoutError as exc:
        assert "not both" in str(exc)
    else:
        raise AssertionError("expected LayoutError")

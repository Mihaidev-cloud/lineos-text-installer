from lineos_installer.engine.disks import Disk
from lineos_installer.engine.layout import basic_layout
from lineos_installer.engine.partition import EFI_MOUNT, MOUNT_ROOT, build_prepare_plan, format_commands
from lineos_installer.engine.safety import MountTracker

GIB = 1024**3


class Recorder:
    def __init__(self):
        self.calls = []

    def run(self, argv, **kwargs):
        self.calls.append(list(argv))
        return ""


def disk():
    return Disk(path="/dev/sdb", size_bytes=10 * GIB, model="x", removable=False)


def test_format_commands_for_basic_layout():
    layout = basic_layout(disk())
    assert format_commands("/dev/sdb", layout) == [
        ["mkfs.fat", "-F32", "-n", "EFI", "/dev/sdb1"],
        ["mkfs.ext4", "-F", "-L", "root", "/dev/sdb2"],
    ]


def test_order_is_partition_then_format_then_mount_then_unmount():
    rec = Recorder()
    tracker = MountTracker(rec)
    layout = basic_layout(disk())
    plan = build_prepare_plan(rec, tracker, disk(), layout)
    with tracker:
        plan.run()

    names = [c[0] for c in rec.calls]
    assert names[0] == "wipefs"
    assert names.index("sgdisk") < names.index("partprobe")
    assert names.index("partprobe") < names.index("mkfs.fat")
    assert names.index("mkfs.fat") < names.index("mount")

    umounts = [c[-1] for c in rec.calls if c[0] == "umount"]
    assert umounts == [EFI_MOUNT, MOUNT_ROOT]


def test_mounts_target_the_right_partitions():
    rec = Recorder()
    tracker = MountTracker(rec)
    plan = build_prepare_plan(rec, tracker, disk(), basic_layout(disk()))
    plan.run()
    mounts = [c for c in rec.calls if c[0] == "mount"]
    assert mounts == [["mount", "/dev/sdb2", MOUNT_ROOT], ["mount", "/dev/sdb1", EFI_MOUNT]]

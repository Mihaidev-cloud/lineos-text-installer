import pytest

from lineos_installer.engine.runner import CommandError
from lineos_installer.engine.safety import (
    CleanupError,
    MountTracker,
    SafetyError,
    require_disk_confirmation,
)


class RecordingRunner:
    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on  # argv[0] that should fail

    def run(self, argv, **kwargs):
        self.calls.append(list(argv))
        if self.fail_on and argv[0] == self.fail_on:
            raise CommandError(argv, 32, "target is busy")
        return ""


def test_exact_disk_name_confirms():
    require_disk_confirmation("/dev/sda", "/dev/sda")


def test_wrong_disk_name_is_refused():
    with pytest.raises(SafetyError):
        require_disk_confirmation("/dev/sda", "/dev/sdb")


def test_empty_confirmation_is_refused():
    with pytest.raises(SafetyError):
        require_disk_confirmation("/dev/sda", "")


def test_invalid_disk_path_is_refused_even_if_typed_back():
    with pytest.raises(SafetyError):
        require_disk_confirmation("sda", "sda")


def test_mounts_are_unmounted_in_reverse_order_on_exit():
    runner = RecordingRunner()
    with MountTracker(runner) as mounts:
        mounts.mount("/dev/sda2", "/mnt")
        mounts.mount("/dev/sda1", "/mnt/boot")
    umounts = [c[-1] for c in runner.calls if c[0] == "umount"]
    assert umounts == ["/mnt/boot", "/mnt"]


def test_unmounts_even_when_body_raises():
    runner = RecordingRunner()
    with pytest.raises(RuntimeError):
        with MountTracker(runner) as mounts:
            mounts.mount("/dev/sda2", "/mnt")
            raise RuntimeError("install failed")
    assert ["umount", "-R", "/mnt"] in runner.calls


def test_failed_unmount_is_reported_not_swallowed():
    runner = RecordingRunner(fail_on="umount")
    tracker = MountTracker(runner)
    tracker.mount("/dev/sda2", "/mnt")
    tracker.mount("/dev/sda1", "/mnt/boot")
    with pytest.raises(CleanupError) as info:
        tracker.cleanup()
    assert "/mnt" in str(info.value)
    assert len([c for c in runner.calls if c[0] == "umount"]) == 2  # tried both

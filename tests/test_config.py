import pytest

from lineos_installer.engine.config import ConfigError, InstallConfig


def make(**overrides):
    base = dict(
        disk="/dev/sda",
        hostname="lineos-box",
        username="alice",
        password="correct horse",
        timezone="Europe/Bucharest",
        keymap="us",
        locale="en_US.UTF-8",
        filesystem="ext4",
        bootloader="grub",
    )
    base.update(overrides)
    return InstallConfig(**base)


def test_valid_config_passes():
    make().validate()


@pytest.mark.parametrize(
    "overrides, fragment",
    [
        ({"disk": "sda"}, "Not a valid device path"),
        ({"disk": "/dev/../etc"}, "Not a valid device path"),
        ({"hostname": "Bad_Name"}, "Hostname"),
        ({"hostname": "-leading"}, "Hostname"),
        ({"username": "root"}, "reserved"),
        ({"username": "1bad"}, "Username"),
        ({"password": "short"}, "at least 8"),
        ({"password": "long enough\nbut not"}, "line breaks"),
        ({"timezone": "Not/A Zone"}, "Timezone"),
        ({"filesystem": "btrfs"}, "Filesystem"),
        ({"bootloader": "lilo"}, "Bootloader"),
    ],
)
def test_invalid_values_are_rejected(overrides, fragment):
    with pytest.raises(ConfigError) as info:
        make(**overrides).validate()
    assert any(fragment in e for e in info.value.errors)


def test_all_errors_are_reported_together():
    with pytest.raises(ConfigError) as info:
        make(hostname="NO", username="root", password="x").validate()
    assert len(info.value.errors) >= 3


def test_password_not_in_repr():
    assert "correct horse" not in repr(make())

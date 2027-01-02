# LineOS installer

A terminal installer for a base Arch Linux system, built as a Python engine with a Textual interface.

**Status: early and tested only in VirtualBox.** It installs a UEFI system with GRUB, on ext4, xfs or btrfs, with an optional swap partition or swap file. Nothing is changed until you type the exact device name to confirm. It has not been tested on real hardware, and BIOS systems are not supported yet.

## Run the tests

```bash
python -m pip install -e '.[dev]'
python -m pytest
```

## Run the installer

Boot the Arch live ISO, clone this repository, and run it from there. Never run it from the installed system it is erasing.

```bash
pacman -Sy git python python-pytest python-textual
git clone https://github.com/Mihaidev-cloud/lineos-text-installer.git
cd lineos-text-installer
PYTHONPATH=src python -m lineos_installer.ui          # interface
PYTHONPATH=src python -m lineos_installer --list-disks
PYTHONPATH=src python -m lineos_installer --plan /dev/sdX --fs btrfs --swapfile 1024
```

## License

GPL-3.0-or-later. See `LICENSE`.

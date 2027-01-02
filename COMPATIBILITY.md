# Compatibility

Each row is one real machine tested end to end. A row counts only when the install boots to GRUB and logs in without manual steps.

| Machine | Firmware | Disk | Root fs | Boots to login | Notes |
|---|---|---|---|---|---|
| ASUS X552VL (i3-3110M, GT 710M) | UEFI, Secure Boot off, AHCI | WDC 465.8 GiB | btrfs, 2 GiB swap file | yes | Intel i915 and NVIDIA nouveau loaded; X not verified |

## How to add a row

1. Boot the Arch live ISO in UEFI mode and clone the repository.
2. Install onto a disk that has nothing you need on it.
3. Before rebooting, run `PYTHONPATH=src python -m lineos_installer --report` from the repository folder. It writes `lineos-report.md` in that folder.
4. Reboot, and check whether the machine reaches the GRUB menu and the login prompt.
5. Fill in the checklist at the end of the report, then send the file to the maintainer.

The report reads hardware identity, firmware state, disks, graphics devices, and the install log. It never reads serial numbers or UUIDs.

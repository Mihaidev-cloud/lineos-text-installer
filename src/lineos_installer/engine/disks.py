from __future__ import annotations

import json
from dataclasses import dataclass, field

from .runner import Runner

LSBLK_ARGS = ["lsblk", "-J", "-b", "-o", "NAME,PATH,TYPE,SIZE,MODEL,RM,MOUNTPOINTS"]
MIN_DISK_BYTES = 8 * 1024**3  # 8 GiB: the smallest target we will lay out


@dataclass
class Disk:
    path: str
    size_bytes: int
    model: str
    removable: bool
    mountpoints: list[str] = field(default_factory=list)
    partitions: list[str] = field(default_factory=list)

    @property
    def in_use(self) -> bool:
        """A disk with any mounted filesystem (including the live ISO) is never a target."""
        return bool(self.mountpoints)


def _to_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip() in ("1", "true", "True")


def _collect(node: dict, mounts: list[str], parts: list[str]) -> None:
    for child in node.get("children") or []:
        mounts.extend(m for m in (child.get("mountpoints") or []) if m)
        if child.get("type") == "part":
            parts.append(child["path"])
        _collect(child, mounts, parts)


def parse_lsblk(text: str) -> list[Disk]:
    """Turn `lsblk -J` output into Disk objects. Only whole disks are returned."""
    data = json.loads(text)
    disks: list[Disk] = []
    for dev in data.get("blockdevices", []):
        if dev.get("type") != "disk":
            continue
        mounts = [m for m in (dev.get("mountpoints") or []) if m]
        parts: list[str] = []
        _collect(dev, mounts, parts)
        disks.append(
            Disk(
                path=dev["path"],
                size_bytes=int(dev.get("size") or 0),
                model=(dev.get("model") or "").strip(),
                removable=_to_bool(dev.get("rm", False)),
                mountpoints=mounts,
                partitions=parts,
            )
        )
    return disks


def list_disks(runner: Runner) -> list[Disk]:
    """Read-only: safe to run even in dry-run mode."""
    output = runner.run(LSBLK_ARGS, read_only=True)
    return parse_lsblk(output)

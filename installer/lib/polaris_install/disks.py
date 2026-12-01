"""Which disks may be erased.

When in doubt a disk is not offered: the medium the live system runs from, anything
mounted or in use (swap, RAID, LVM, encryption) and disks too small for the system.
"""
import json

BOOTMNT = "/run/archiso/bootmnt"
MIN_SIZE = 16 * 10**9
# memory and virtual devices which lsblk may also call "disk"
PSEUDO = ("zram", "loop", "ram", "fd", "sr", "nbd", "dm-", "md")


class Refused(Exception):
    """The operation is not allowed; `code` is what the interface translates."""

    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code = code


def _walk(node):
    yield node
    for child in node.get("children") or []:
        yield from _walk(child)


def boot_devices(run):
    """Kernel names of the live medium: what is mounted and everything below it."""
    source = run(["findmnt", "--noheadings", "--output", "SOURCE", BOOTMNT]).strip()
    # "--inverse" lists the device followed by the devices it sits on
    lines = run(["lsblk", "--noheadings", "--list", "--inverse", "--output", "KNAME,TYPE",
                 source]).split("\n") if source.startswith("/dev/") else []
    found = [line.split() for line in lines if line.strip()]
    if not any(len(f) == 2 and f[1] in ("disk", "rom") for f in found):
        raise Refused("no-medium", "the medium of the live system cannot be identified")
    return {f[0] for f in found}


def listing(run):
    boot = boot_devices(run)
    tree = json.loads(run(["lsblk", "--json", "--bytes", "--output",
                           "KNAME,TYPE,SIZE,MODEL,TRAN,RM,RO,MOUNTPOINTS"]))
    result = []
    for disk in tree.get("blockdevices", []):
        name = disk.get("kname") or ""
        if disk.get("type") != "disk" or name.startswith(PSEUDO) \
                or not (name.isascii() and name.isalnum()):
            continue
        parts = list(_walk(disk))
        size = int(disk.get("size") or 0)
        if any(p.get("kname") in boot for p in parts):
            reason = "medium"
        elif disk.get("ro"):
            reason = "readonly"
        elif size < MIN_SIZE:
            reason = "small"
        elif any(m for p in parts for m in p.get("mountpoints") or []):
            reason = "mounted"
        elif any(p.get("type") not in ("disk", "part") for p in parts):
            reason = "busy"
        else:
            reason = ""
        result.append({
            # the size is part of the id: names like "sda" can move between devices
            "id": f"{name}-{size}",
            "name": name,
            "size": size,
            "model": (disk.get("model") or "").strip(),
            "bus": disk.get("tran") or "",
            "removable": bool(disk.get("rm")),
            "partitions": [p["kname"] for p in parts if p.get("type") == "part"],
            "usable": reason == "",
            "reason": reason,
        })
    return result


def choose(run, disk_id):
    """The usable disk with exactly this id, checked now."""
    for disk in listing(run):
        if disk["id"] == disk_id:
            if not disk["usable"]:
                raise Refused(disk["reason"])
            return disk
    raise Refused("gone", f"there is no disk {disk_id}")

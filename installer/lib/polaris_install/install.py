"""Erase a disk and put PolarisOS on it.

The disk gets a GPT table with three partitions: one for GRUB on BIOS computers, the
EFI system partition and the system itself. The system is the untouched image of the
live medium; afterwards only what differs between a live and an installed system is
changed. Both boot loaders are installed, so the disk starts on UEFI and BIOS.
"""
import glob
import json
import os
import re
import shutil
import uuid

from . import disks

IMAGES = ("/run/archiso/bootmnt/arch/x86_64/airootfs.sfs",
          "/run/archiso/copytoram/airootfs.sfs")
TARGET = "/run/polaris-install/target"

PARTITIONS = """label: gpt
size=1MiB, type=21686148-6449-6E6F-744E-656564454649, name="bios"
size=512MiB, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name="efi"
type=4F68BCE3-E8CD-4DB1-96E7-FBCAF984B709, name="polaris"
"""

INITRAMFS = """# written by the PolarisOS installer
HOOKS=(base udev plymouth autodetect microcode modconf kms keyboard keymap consolefont block filesystems fsck)
"""

PRESET = """# written by the PolarisOS installer
ALL_kver="/boot/vmlinuz-linux"
PRESETS=('default' 'fallback')
default_image="/boot/initramfs-linux.img"
fallback_image="/boot/initramfs-linux-fallback.img"
fallback_options="-S autodetect"
"""

GRUB = """# written by the PolarisOS installer
GRUB_DEFAULT=0
GRUB_TIMEOUT=2
GRUB_TIMEOUT_STYLE=hidden
GRUB_DISTRIBUTOR="PolarisOS"
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash loglevel=3"
GRUB_CMDLINE_LINUX=""
GRUB_DISABLE_OS_PROBER=true
"""

# the installed system keeps to the set of packages its release was built from and
# moves on with polaris-update
ARCHIVE = "https://archive.archlinux.org/repos/{}/$repo/os/$arch"
RELEASE = "usr/share/polaris/release.json"
REPOSITORY = "https://github.com/Nieuport-Labs/PolarisOS/releases/download/repo"

# settings made in the live system which the installed one should keep
CARRIED = ("var/lib/polaris/device.json", "etc/NetworkManager/system-connections")


def partition(name, number):
    """/dev/sda -> /dev/sda3, /dev/nvme0n1 -> /dev/nvme0n1p3."""
    return f"/dev/{name}{'p' if name[-1].isdigit() else ''}{number}"


def _write(root, path, text, mode=0o644):
    file = os.path.join(root, path)
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with open(file, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(file, mode)


def _edit(root, path, change):
    file = os.path.join(root, path)
    with open(file, encoding="utf-8") as f:
        text = f.read()
    with open(file, "w", encoding="utf-8") as f:  # keeps owner and permissions
        f.write(change(text))


def lock_root(shadow):
    """The live system lets root in without a password; the installed one never."""
    lines = shadow.split("\n")
    for i, line in enumerate(lines):
        fields = line.split(":")
        if fields[0] == "root" and len(fields) > 1:
            fields[1] = "!*"
            lines[i] = ":".join(fields)
    return "\n".join(lines)


def add_repositories(conf):
    """Multilib (Steam) and the repository of PolarisOS itself."""
    for name, lines in (("multilib", ["Include = /etc/pacman.d/mirrorlist"]),
                        ("polaris", ["SigLevel = Optional TrustAll",
                                     "Include = /etc/pacman.d/polaris-repo"])):
        if f"\n[{name}]\n" not in conf:
            conf = conf.rstrip("\n") + f"\n\n[{name}]\n" + "\n".join(lines) + "\n"
    return conf


def snapshot(root):
    try:
        with open(os.path.join(root, RELEASE), encoding="utf-8") as f:
            value = json.load(f)["snapshot"]
    except (OSError, ValueError, KeyError, TypeError):
        value = ""
    if not (isinstance(value, str) and re.fullmatch(r"[0-9]{4}/[0-9]{2}/[0-9]{2}", value)):
        raise disks.Refused("no-image", "the image does not say which release it is")
    return value


class Installer:
    """`run(argv, input=None, progress=None)` returns the output or raises;
    `report(step, percent)` tells the interface how far it is."""

    def __init__(self, run, report, target=TARGET, source_root="/", images=IMAGES,
                 efi="/sys/firmware/efi"):
        self.run = run
        self.report = report
        self.target = target
        self.source_root = source_root
        self.images = images
        self.efi = efi

    def chroot(self, *argv):
        return self.run(["arch-chroot", self.target, *argv])

    def optional(self, argv):
        try:
            self.run(argv)
        except Exception as e:  # noqa: BLE001 - reported, the system works without it
            print(f"skipped: {' '.join(argv)}: {e}", flush=True)

    def install(self, disk_id):
        self.report("prepare", 0)
        disk = disks.choose(self.run, disk_id)  # checked again, as root, right now
        image = next((i for i in self.images if os.path.isfile(i)), None)
        if image is None:
            raise disks.Refused("no-image", "the system image was not found on the medium")
        device = f"/dev/{disk['name']}"
        efi, system = partition(disk["name"], 2), partition(disk["name"], 3)
        self.optional(["umount", "--recursive", self.target])

        self.report("partition", 1)
        # old file system signatures would confuse the detection of the new ones
        for old in disk["partitions"]:
            self.run(["wipefs", "--all", "--force", f"/dev/{old}"])
        self.run(["wipefs", "--all", "--force", device])
        self.run(["sfdisk", "--wipe", "always", "--wipe-partitions", "always", device],
                 input=PARTITIONS)
        self.run(["udevadm", "settle"])

        self.report("format", 3)
        self.run(["mkfs.fat", "-F", "32", "-n", "POLARIS_EFI", efi])
        self.run(["mkfs.ext4", "-F", "-q", "-L", "polaris", system])
        os.makedirs(self.target, exist_ok=True)
        self.run(["mount", system, self.target])
        try:
            self.report("copy", 6)
            self.run(["unsquashfs", "-f", "-percentage", "-d", self.target, image],
                     progress=lambda p: self.report("copy", 6 + p * 69 // 100))
            os.makedirs(os.path.join(self.target, "boot/efi"), exist_ok=True)
            self.run(["mount", efi, os.path.join(self.target, "boot/efi")])
            self.configure(system, efi)
            self.report("initramfs", 77)
            self.chroot("mkinitcpio", "-P")
            self.report("bootloader", 90)
            self.bootloader(device)
            self.report("finish", 97)
            self.run(["sync"])
        finally:
            self.optional(["umount", "--recursive", self.target])
        self.report("done", 100)

    def configure(self, system, efi):
        self.report("configure", 75)
        root = self.target
        kernels = sorted(glob.glob(os.path.join(root, "usr/lib/modules/*/vmlinuz")))
        if not kernels:
            raise disks.Refused("no-image", "the image contains no kernel")
        shutil.copyfile(kernels[-1], os.path.join(root, "boot/vmlinuz-linux"))

        def uuid_of(device):
            value = self.run(["blkid", "-s", "UUID", "-o", "value", device]).strip()
            if not value:
                raise RuntimeError(f"no UUID on {device}")
            return value

        _write(root, "etc/fstab",
               f"UUID={uuid_of(system)}  /          ext4  rw,relatime  0 1\n"
               f"UUID={uuid_of(efi)}  /boot/efi  vfat  umask=0077,nofail  0 2\n")
        archiso = os.path.join(root, "etc/mkinitcpio.conf.d/archiso.conf")
        if os.path.exists(archiso):
            os.remove(archiso)
        _write(root, "etc/mkinitcpio.conf.d/polaris.conf", INITRAMFS)
        _write(root, "etc/mkinitcpio.d/linux.preset", PRESET)
        _write(root, "etc/default/grub", GRUB)
        _write(root, "etc/machine-id", uuid.uuid4().hex + "\n", 0o444)
        _edit(root, "etc/shadow", lock_root)
        _write(root, "etc/pacman.d/mirrorlist", f"Server = {ARCHIVE.format(snapshot(root))}\n")
        _write(root, "etc/pacman.d/polaris-repo", f"Server = {REPOSITORY}\n")
        _edit(root, "etc/pacman.conf", add_repositories)
        for path in CARRIED:
            self.carry(path)
        # the package keys which updates are checked with; the live system has none
        self.optional(["arch-chroot", root, "pacman-key", "--init"])
        self.optional(["arch-chroot", root, "pacman-key", "--populate", "archlinux"])
        self.optional(["arch-chroot", root, "gpgconf", "--homedir", "/etc/pacman.d/gnupg",
                       "--kill", "all"])

    def carry(self, path):
        source = os.path.join(self.source_root, path)
        destination = os.path.join(self.target, path)
        # copy2 keeps the permissions: network files hold passwords (0600)
        if os.path.isdir(source):
            shutil.copytree(source, destination, dirs_exist_ok=True)
        elif os.path.isfile(source):
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            shutil.copy2(source, destination)

    def bootloader(self, device):
        self.chroot("grub-install", "--target=i386-pc", "--recheck", device)
        efi = ["grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi"]
        # the fallback path works on any UEFI computer without an entry in its memory
        self.chroot(*efi, "--removable", "--no-nvram")
        if os.path.isdir(self.efi):
            self.optional(["arch-chroot", self.target, *efi, "--bootloader-id=PolarisOS"])
        self.chroot("grub-mkconfig", "-o", "/boot/grub/grub.cfg")

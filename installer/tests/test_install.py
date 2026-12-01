"""The installer with a made up computer: nothing here touches a real disk."""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from polaris_install import cli, disks, install  # noqa: E402

GB = 10**9


def dev(kname, type="disk", size=500 * GB, mounts=(None,), children=(), **more):
    node = {"kname": kname, "type": type, "size": size, "model": "Disk", "tran": "sata",
            "rm": False, "ro": False, "mountpoints": list(mounts), **more}
    if children:
        node["children"] = list(children)
    return node


class Computer:
    """Answers the commands the installer uses."""

    def __init__(self, tree=None, source="/dev/sdb1", below="sdb1 part\nsdb disk\n", fail=None):
        self.tree = tree if tree is not None else [
            dev("sda", children=[dev("sda1", "part")]),
            dev("sdb", size=32 * GB, rm=True,
                children=[dev("sdb1", "part", mounts=["/run/archiso/bootmnt"])])]
        self.source, self.below, self.fail = source, below, fail
        self.commands = []

    def __call__(self, argv, input=None, progress=None):
        self.commands.append(argv)
        if self.fail == argv[0]:
            raise cli.CommandError(f"{argv[0]}: broken")
        if argv[0] == "findmnt":
            return self.source + "\n"
        if argv[0] == "lsblk":
            return self.below if "--inverse" in argv else json.dumps({"blockdevices": self.tree})
        if argv[0] == "blkid":
            return "UUID-" + argv[-1].rsplit("/", 1)[-1] + "\n"
        if argv[0] == "unsquashfs":
            root = Path(argv[argv.index("-d") + 1])
            files = {"usr/lib/modules/7.0/vmlinuz": "kernel", "etc/machine-id": "uninitialized\n",
                     "etc/shadow": "root::14871::::::\nbin:!*:1::::::\n",
                     "etc/pacman.conf": "[options]\n[core]\n",
                     "etc/mkinitcpio.conf.d/archiso.conf": "HOOKS=(archiso)\n",
                     "usr/share/polaris/release.json": '{"snapshot": "2026/11/30"}',
                     "boot/.keep": ""}
            for path, text in files.items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(text)
            progress(50)
        return ""


def offered(computer):
    return {d["name"]: d["reason"] for d in disks.listing(computer)}


def test_the_live_medium_is_never_offered():
    assert offered(Computer()) == {"sda": "", "sdb": "medium"}


def test_medium_under_a_mapping_is_found():
    computer = Computer(source="/dev/mapper/ventoy", below="dm-0 dm\nsdb1 part\nsdb disk\n")
    assert offered(computer)["sdb"] == "medium"


@pytest.mark.parametrize("source,below", [("airootfs", ""), ("/dev/loop0", "loop0 loop\n")])
def test_unknown_medium_offers_nothing(source, below):
    with pytest.raises(disks.Refused) as e:
        disks.listing(Computer(source=source, below=below))
    assert e.value.code == "no-medium"


def test_disks_in_use_or_unfit_are_refused():
    tree = [dev("sda", children=[dev("sda1", "part", mounts=["/mnt"])]),
            dev("sdc", children=[dev("sdc1", "part", mounts=["[SWAP]"])]),
            dev("sdd", children=[dev("sdd1", "part", children=[dev("dm0", "lvm")])]),
            dev("sde", size=8 * GB), dev("sdf", ro=True), dev("zram0"), dev("loop0", "loop"),
            dev("sr0", "rom"), dev("sdb")]
    assert offered(Computer(tree)) == {"sda": "mounted", "sdc": "mounted", "sdd": "busy",
                                       "sde": "small", "sdf": "readonly", "sdb": "medium"}


def test_an_id_must_still_match():
    with pytest.raises(disks.Refused) as e:
        disks.choose(Computer(), f"sda-{400 * GB}")
    assert e.value.code == "gone"
    with pytest.raises(disks.Refused):
        disks.choose(Computer(), f"sdb-{32 * GB}")


def installer(tmp_path, computer):
    image = tmp_path / "airootfs.sfs"
    image.write_text("")
    live = tmp_path / "live"
    (live / "var/lib/polaris").mkdir(parents=True)
    (live / "var/lib/polaris/device.json").write_text('{"overscan": 1}')
    steps = []
    made = install.Installer(computer, lambda s, p: steps.append((s, p)),
                             target=str(tmp_path / "target"), source_root=str(live),
                             images=(str(image),), efi=str(tmp_path / "no-efi"))
    return made, steps


def test_installation(tmp_path):
    computer = Computer()
    made, steps = installer(tmp_path, computer)
    made.install(f"sda-{500 * GB}")
    root = tmp_path / "target"
    ran = [" ".join(c) for c in computer.commands]
    # nothing but the chosen disk is written to
    writing = [c for c in computer.commands
               if c[0] in ("wipefs", "sfdisk", "mkfs.fat", "mkfs.ext4")]
    assert writing and all(c[-1].startswith("/dev/sda") for c in writing)
    assert "mkfs.ext4 -F -q -L polaris /dev/sda3" in ran
    assert any(c.endswith("grub-install --target=i386-pc --recheck /dev/sda") for c in ran)
    assert any("--removable" in c for c in ran)
    assert ran[-1].startswith("umount --recursive")
    assert (root / "boot/vmlinuz-linux").read_text() == "kernel"
    assert "UUID=UUID-sda3  /  " in (root / "etc/fstab").read_text()
    assert (root / "etc/shadow").read_text().startswith("root:!*:14871:")
    assert len((root / "etc/machine-id").read_text().strip()) == 32
    assert not (root / "etc/mkinitcpio.conf.d/archiso.conf").exists()
    assert "archiso" not in (root / "etc/mkinitcpio.conf.d/polaris.conf").read_text()
    conf = (root / "etc/pacman.conf").read_text()
    assert "[multilib]" in conf and "[polaris]" in conf
    assert "repos/2026/11/30/$repo" in (root / "etc/pacman.d/mirrorlist").read_text()
    assert "releases/download/repo" in (root / "etc/pacman.d/polaris-repo").read_text()
    assert (root / "var/lib/polaris/device.json").read_text() == '{"overscan": 1}'
    percents = [p for _, p in steps]
    assert percents == sorted(percents) and steps[-1] == ("done", 100)


def test_refused_disk_is_not_touched(tmp_path):
    computer = Computer()
    made, _ = installer(tmp_path, computer)
    with pytest.raises(disks.Refused):
        made.install(f"sdb-{32 * GB}")
    assert not {c[0] for c in computer.commands} & {"wipefs", "sfdisk", "mkfs.ext4", "mount"}


def test_failure_unmounts_and_is_reported(tmp_path, monkeypatch):
    computer = Computer(fail="unsquashfs")
    image = tmp_path / "airootfs.sfs"
    image.write_text("")
    monkeypatch.setattr(install.Installer.__init__, "__defaults__",
                        (str(tmp_path / "target"), str(tmp_path), (str(image),), "/nonexistent"))
    assert cli.perform(f"sda-{500 * GB}", computer, str(tmp_path / "state")) == 1
    status = cli.read_status(str(tmp_path / "state/status.json"))
    assert status["state"] == "failed" and status["step"] == "copy"
    assert "broken" in status["message"]
    assert computer.commands[-1][:2] == ["umount", "--recursive"]
    assert os.stat(tmp_path / "state/status.json").st_mode & 0o777 == 0o644


def test_partition_names():
    assert install.partition("sda", 3) == "/dev/sda3"
    assert install.partition("nvme0n1", 3) == "/dev/nvme0n1p3"
    assert install.partition("mmcblk0", 2) == "/dev/mmcblk0p2"


def test_command_line_refuses_outside_the_live_system(monkeypatch, capsys):
    monkeypatch.setattr(cli, "live", lambda: False)
    assert cli.main(["run", "sda-1000"]) == 1
    assert cli.main(["start", "../x"]) == 2
    assert cli.main(["disks", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"live": False, "disks": [], "error": ""}

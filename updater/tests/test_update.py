"""Updates with a made up system: no package is installed."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from polaris_update import cli, core  # noqa: E402

OLD = {"version": "0.4.0", "snapshot": "2026/11/30"}
NEW = {"version": "0.4.1", "snapshot": "2026/12/05"}


@pytest.fixture
def system(tmp_path):
    files = {core.RELEASE: json.dumps(OLD),
             core.REPOSITORY: "Server = https://updates.example/repo/\n",
             core.MIRRORLIST: "Server = https://old.example\n",
             "/home/doma/keep": "mine", "/var/lib/polaris/device.json": "{}",
             "/var/lib/pacman/.keep": ""}
    for path, text in files.items():
        file = tmp_path / path.lstrip("/")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    return tmp_path


class Pacman:
    def __init__(self, fail=None):
        self.commands, self.fail = [], fail

    def __call__(self, argv, line=None, may_fail=False):
        self.commands.append(" ".join(argv))
        if self.fail and self.commands[-1] == self.fail:
            raise cli.CommandError("pacman: error: broken")
        if argv == ["pacman", "-Qu"]:
            line("a 1 -> 2")
            line("polaris 0.4.0-1 -> 0.4.1-1")
        if argv == ["pacman", "-Su", "--noconfirm"]:
            line("upgrading a...")
            line("upgrading polaris...")
        return 0


def updater(system, pacman, offer=NEW):
    steps, asked = [], []

    def get(url):
        asked.append(url)
        return offer

    return core.Updater(pacman, lambda s, p: steps.append((s, p)), str(system), get), steps, asked


def mirrors(system):
    return (system / "etc/pacman.d/mirrorlist").read_text()


def test_update_moves_to_the_snapshot_of_the_release(system):
    pacman = Pacman()
    made, steps, asked = updater(system, pacman)
    made.apply()
    assert asked == ["https://updates.example/repo/polaris-release.json"]
    assert "archive.archlinux.org/repos/2026/12/05/$repo/os/$arch" in mirrors(system)
    assert pacman.commands == [
        "pacman -Syy --noconfirm", "pacman -S --noconfirm --needed archlinux-keyring",
        "pacman -Su --noconfirm --downloadonly", "pacman -Qu", "pacman -Su --noconfirm", "sync"]
    percents = [p for _, p in steps]
    assert percents == sorted(percents) and steps[-1] == ("done", 100)
    # user data is not part of an update
    assert (system / "home/doma/keep").read_text() == "mine"
    assert (system / "var/lib/polaris/device.json").read_text() == "{}"


@pytest.mark.parametrize("failing", ["pacman -Syy --noconfirm",
                                     "pacman -Su --noconfirm --downloadonly"])
def test_a_failed_download_keeps_the_old_package_set(system, failing):
    made, _, _ = updater(system, Pacman(failing))
    with pytest.raises(cli.CommandError):
        made.apply()
    assert mirrors(system) == "Server = https://old.example\n"


def test_after_installing_began_the_new_set_stays(system):
    made, _, _ = updater(system, Pacman("pacman -Su --noconfirm"))
    with pytest.raises(cli.CommandError):
        made.apply()
    assert "2026/12/05" in mirrors(system)


@pytest.mark.parametrize("offer,code", [
    (OLD, "current"), ({"version": "0.3.9", "snapshot": "2027/01/01"}, "current"),
    ({"version": "1.0.0", "snapshot": "../../x"}, "invalid"),
    ({"version": "1.0; rm", "snapshot": "2026/12/05"}, "invalid"), ([], "invalid")])
def test_nothing_older_or_strange_is_installed(system, offer, code):
    pacman = Pacman()
    made, _, _ = updater(system, pacman, offer)
    with pytest.raises(core.Failed) as e:
        made.apply()
    assert e.value.code == code and not pacman.commands


def test_a_newer_snapshot_of_the_same_version_is_an_update(system):
    offer = {"version": "0.4.0", "snapshot": "2026/12/05"}
    assert core.check(str(system / core.RELEASE.lstrip("/")),
                      str(system / core.REPOSITORY.lstrip("/")), lambda _: offer)["newer"]


def test_a_running_pacman_is_not_disturbed(system):
    (system / "var/lib/pacman/db.lck").write_text("")
    made, _, _ = updater(system, Pacman())
    with pytest.raises(core.Failed) as e:
        made.apply()
    assert e.value.code == "locked"


def test_failure_is_reported_in_the_status_file(system, tmp_path):
    def factory(run, report):
        made, _, _ = updater(system, Pacman("pacman -Syy --noconfirm"))
        made.report = report
        return made

    assert cli.perform(factory, None, str(tmp_path / "state")) == 1
    status = cli.read_status(str(tmp_path / "state"))
    assert status["state"] == "failed" and "broken" in status["message"]


def test_live_system_is_not_updated(monkeypatch, capsys):
    monkeypatch.setattr(cli, "live", lambda: True)
    assert cli.main(["check"]) == 1 and cli.main(["apply"]) == 1
    assert cli.main(["status"]) == 0
    assert json.loads(capsys.readouterr().out)["installed"] is False

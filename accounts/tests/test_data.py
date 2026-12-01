"""The files installed next to the programs."""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NM = "org.freedesktop.NetworkManager."


def decide(user, groups, action, local=True, active=True):
    """Evaluates the polkit rules with a stand-in for the polkit object."""
    script = """
const rules = [], fs = require("fs");
global.polkit = {addRule: r => rules.push(r),
                 Result: {YES: "yes", NO: "no", NOT_HANDLED: null}};
eval(fs.readFileSync(process.argv[1], "utf8"));
const q = JSON.parse(process.argv[2]);
const subject = {user: q.user, local: q.local, active: q.active,
                 isInGroup: g => q.groups.includes(g)};
let result = null;
for (const rule of rules) {
  result = rule({id: q.action}, subject) || null;
  if (result) break;
}
console.log(JSON.stringify(result));
"""
    query = json.dumps({"user": user, "groups": groups, "action": action,
                        "local": local, "active": active})
    done = subprocess.run(
        ["node", "-e", script, os.path.join(ROOT, "data", "51-polaris-accounts.rules"), query],
        capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
@pytest.mark.parametrize("user,groups,action,expected", [
    ("anna", ["polaris-users"], "org.freedesktop.login1.power-off", "yes"),
    ("greeter", [], "org.freedesktop.login1.suspend", "yes"),
    ("stranger", [], "org.freedesktop.login1.reboot", None),
    ("anna", ["polaris-users"], "org.freedesktop.login1.reboot-ignore-inhibit", None),
    ("anna", ["polaris-users"], NM + "settings.modify.system", None),
    ("jirka", ["polaris-users", "polaris-admin"], NM + "settings.modify.system", "yes"),
    ("greeter", [], NM + "settings.modify.system", "yes"),
    ("deti", ["polaris-users", "polaris-child"], NM + "settings.modify.own", "no"),
    ("deti", ["polaris-users", "polaris-child"], NM + "network-control", None),
    ("jirka", ["polaris-admin"], "org.freedesktop.policykit.exec", None),
])
def test_polkit(user, groups, action, expected):
    assert decide(user, groups, action) == expected


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_polkit_ignores_remote_users():
    assert decide("jirka", ["polaris-admin"], NM + "settings.modify.system",
                  local=False) is None


def test_greeter_script_syntax():
    subprocess.run(["sh", "-n", os.path.join(ROOT, "data", "polaris-greeter-session")],
                   check=True)


@pytest.mark.skipif(not shutil.which("make"), reason="needs make")
def test_install(tmp_path):
    subprocess.run(["make", "-C", ROOT, "install", f"DESTDIR={tmp_path}", "PREFIX=/usr"],
                   check=True, capture_output=True)
    for directory, _, files in os.walk(tmp_path):
        for name in files:
            with open(os.path.join(directory, name), "rb") as f:
                content = f.read()
            assert b"@LIBDIR@\"\n" not in content.replace(b'LIB.startswith("@")', b"")
            assert b"@LIBEXECDIR@" not in content
            assert b"\r" not in content
    pam = (tmp_path / "etc/pam.d/polaris-login").read_text()
    assert "/usr/lib/polaris/accounts/polaris-pam nopin" in pam
    assert not (tmp_path / "etc/pam.d/greetd").exists()
    for program in ("usr/bin/polaris-greet", "usr/lib/polaris/accounts/polaris-pam"):
        assert os.access(tmp_path / program, os.X_OK)
    # the installed program finds its library
    greet = (tmp_path / "usr/bin/polaris-greet").read_text()
    assert 'LIB = "/usr/lib/polaris/accounts"' in greet

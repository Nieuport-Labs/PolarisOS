"""Integration checks, run by run.sh as root in a temporary container.

Real: useradd/userdel/gpasswd, the installed programs, SO_PEERCRED with different
uids, socket activation (systemd-socket-activate), PAM and greetd.
Not real: no systemd as PID 1, no logind, no VT (greetd vt="none"), and the
"PolarisOS session" and the greeter UI are small stand-in scripts."""
import ctypes
import ctypes.util
import glob
import json
import os
import pwd
import shutil
import stat
import subprocess
import sys
import time

QUEUE = "/tmp/it"
SOCK = "/run/polaris/accounts.sock"
PINS = {"admin": "814253", "anna": "5926", "new": "70417"}
failures = []


def check(label, condition, detail=""):
    print(("ok    " if condition else "FAIL  ") + label)
    if not condition:
        failures.append(label)
        if detail:
            print("      ", detail)


def run_as(user, argv, stdin=""):
    entry = pwd.getpwnam(user)
    groups = os.getgrouplist(user, entry.pw_gid)
    return subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=90,
                          user=entry.pw_uid, group=entry.pw_gid, extra_groups=groups,
                          env={"PATH": "/usr/bin"})


def api(user, **request):
    done = run_as(user, ["/usr/bin/polaris-accounts", "request"], json.dumps(request))
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {"ok": False, "error": "no-json", "stderr": done.stderr}


def expect(label, user, wanted, **request):
    answer = api(user, **request)
    got = "ok" if answer["ok"] else answer["error"]
    check(label, got == wanted, answer)
    return answer


# --- minimal PAM client, to ask other services what a PIN opens --------------

class Message(ctypes.Structure):
    _fields_ = [("style", ctypes.c_int), ("text", ctypes.c_char_p)]


class Response(ctypes.Structure):
    _fields_ = [("text", ctypes.c_void_p), ("code", ctypes.c_int)]


CONVERSE = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int,
                            ctypes.POINTER(ctypes.POINTER(Message)),
                            ctypes.POINTER(ctypes.POINTER(Response)), ctypes.c_void_p)


class Conversation(ctypes.Structure):
    _fields_ = [("function", CONVERSE), ("data", ctypes.c_void_p)]


def pam_auth(service, user, secret, authenticate=True):
    """PAM result code of pam_authenticate (0 = accepted), asked by root."""
    pam = ctypes.CDLL("libpam.so.0")
    libc = ctypes.CDLL(None)
    libc.calloc.restype = ctypes.c_void_p
    libc.calloc.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
    libc.strdup.restype = ctypes.c_void_p
    libc.strdup.argtypes = [ctypes.c_char_p]

    @CONVERSE
    def converse(count, messages, responses, data):
        memory = libc.calloc(count, ctypes.sizeof(Response))
        array = ctypes.cast(memory, ctypes.POINTER(Response))
        for i in range(count):
            array[i].text = libc.strdup(secret.encode())
        responses[0] = array
        return 0

    conversation = Conversation(converse, None)
    handle = ctypes.c_void_p()
    pam.pam_start.argtypes = [ctypes.c_char_p, ctypes.c_char_p,
                              ctypes.POINTER(Conversation), ctypes.POINTER(ctypes.c_void_p)]
    pam.pam_authenticate.argtypes = [ctypes.c_void_p, ctypes.c_int]
    pam.pam_setcred.argtypes = [ctypes.c_void_p, ctypes.c_int]
    pam.pam_end.argtypes = [ctypes.c_void_p, ctypes.c_int]
    code = pam.pam_start(service.encode(), user.encode(), ctypes.byref(conversation),
                         ctypes.byref(handle))
    if code:
        return code
    code = pam.pam_authenticate(handle, 0) if authenticate else 0
    if not code:
        code = pam.pam_setcred(handle, 0x2)  # PAM_ESTABLISH_CRED, as greetd does
    pam.pam_end(handle, code)
    return code


# --- stand-ins ---------------------------------------------------------------

GREETER = """#!/usr/bin/python -I
# stand-in for the login screen: takes one queued login, reports, exits on success
import glob, json, os, subprocess, time
q = "/tmp/it"
open(q + "/greeter-started", "a").write("%d\\n" % os.getuid())
while True:
    for case in sorted(glob.glob(q + "/case-*.in")):
        data = json.load(open(case))
        os.rename(case, case + ".taken")
        argv = ["/usr/bin/polaris-greet", "login", data["user"]]
        if data.get("session"):
            argv += ["--session", data["session"]]
        done = subprocess.run(argv, input=data.get("pin", "") + "\\n",
                              capture_output=True, text=True)
        with open(case[:-3] + ".tmp", "w") as f:
            json.dump({"out": done.stdout, "err": done.stderr, "code": done.returncode}, f)
        os.rename(case[:-3] + ".tmp", case[:-3] + ".out")
        if done.returncode == 0:
            raise SystemExit(0)
    time.sleep(0.1)
"""

SESSION = """#!/bin/sh
{ echo "user=$(id -un)"; echo "groups=$(id -Gn)"; echo "session=$XDG_SESSION_DESKTOP";
  echo "desktop=$XDG_CURRENT_DESKTOP"; echo "type=$XDG_SESSION_TYPE";
  echo "argv=$0 $*"; } > /tmp/it/session.tmp
mv /tmp/it/session.tmp "/tmp/it/session-$(id -un)-$(date +%s%N)"
"""

counter = 0


def wait_for(predicate, seconds=40):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(0.1)
    return None


def sessions_of(user):
    return sorted(glob.glob(f"{QUEUE}/session-{user}-*"))


def greet(user, pin="", session=None):
    global counter
    counter += 1
    case = f"{QUEUE}/case-{counter:03}"
    with open(case + ".tmp", "w") as f:
        json.dump({"user": user, "pin": pin, "session": session}, f)
    os.chmod(case + ".tmp", 0o666)
    os.rename(case + ".tmp", case + ".in")
    if not wait_for(lambda: os.path.exists(case + ".out")):
        return {"ok": False, "error": "no-greeter"}
    done = json.load(open(case + ".out"))
    try:
        return json.loads(done["out"])
    except ValueError:
        return {"ok": False, "error": "no-json", "detail": done}


def start_greetd(autologin_expected=False):
    subprocess.run(["/usr/lib/polaris/accounts/polaris-greetd-config"], check=True)
    with open("/run/polaris/greetd.toml") as f:
        config = f.read()
    # the only change made for the container: there is no virtual terminal
    with open("/tmp/greetd-it.toml", "w") as f:
        f.write(config.replace("vt = 1", 'vt = "none"'))
    for leftover in ("/run/greetd.run",):
        if os.path.exists(leftover):
            os.unlink(leftover)
    log = open("/tmp/greetd.log", "a")
    process = subprocess.Popen(["/usr/bin/greetd", "--config", "/tmp/greetd-it.toml"],
                               stdout=log, stderr=log, env={"PATH": "/usr/bin"})
    return process, config


def stop(process):
    process.terminate()
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:
        process.kill()
    subprocess.run(["pkill", "-KILL", "-u", "greeter"], check=False)
    time.sleep(0.5)


def main():
    os.makedirs(QUEUE, exist_ok=True)
    os.chmod(QUEUE, 0o777)  # not sticky: the greeter renames files made by root
    for path, text in (("/usr/bin/polaris-greeter-session", GREETER),
                       ("/usr/local/bin/polaris-session", SESSION)):
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)
    subprocess.run(["useradd", "--create-home", "stranger"], check=True)

    service_log = open("/tmp/accountsd.log", "w")
    daemon = subprocess.Popen(
        ["/usr/bin/systemd-socket-activate", "-l", SOCK,
         "/usr/lib/polaris/accounts/polaris-accountsd"],
        stdout=service_log, stderr=service_log, env={"PATH": "/usr/bin"})
    wait_for(lambda: os.path.exists(SOCK))
    os.chmod(SOCK, 0o666)  # SocketMode= of the .socket unit

    print("--- service, real users")
    expect("stranger is refused", "stranger", "forbidden", op="list")
    expect("stranger cannot create first admin", "stranger", "forbidden",
           op="create_first_admin", name="Zlo")
    first = expect("greeter sees first run", "greeter", "ok", op="list")
    check("first_run is true", first.get("first_run") is True)
    expect("greeter creates first admin", "greeter", "ok",
           op="create_first_admin", name="Jirka", pin=PINS["admin"])
    expect("second first admin refused", "greeter", "not_first_run",
           op="create_first_admin", name="Eva")
    expect("greeter without confirmation refused", "greeter", "admin_auth_required",
           op="create", name="Anna")
    expect("admin creates user with PIN", "jirka", "ok", op="create", name="Anna",
           pin=PINS["anna"])
    expect("admin creates user without PIN", "jirka", "ok", op="create", name="Host")
    expect("admin creates child", "jirka", "ok", op="create", name="Děti", child=True)
    expect("system-like name gets another login", "jirka", "ok", op="create", name="root")
    check("root untouched, new user root2",
          pwd.getpwnam("root").pw_uid == 0 and pwd.getpwnam("root2").pw_uid >= 1000)
    for request in ({"op": "create", "name": "X"},
                    {"op": "delete", "id": "jirka", "delete_home": True},
                    {"op": "set_pin", "id": "jirka", "pin": None},
                    {"op": "set_role", "id": "anna", "admin": True, "child": False}):
        expect(f"normal user: {request['op']} refused", "anna", "forbidden", **request)
    expect("normal user cannot delete system user", "jirka", "not_found",
           op="delete", id="stranger", delete_home=True)
    expect("own PIN needs current", "anna", "current_pin_required",
           op="set_pin", id="anna", pin=None)

    shadow = {line.split(":")[0]: line.split(":")[1] for line in open("/etc/shadow")}
    check("unix passwords locked",
          all(shadow[u].startswith("!") for u in ("jirka", "anna", "host", "deti")),
          {u: shadow[u][:2] for u in ("jirka", "anna", "host", "deti")})
    check("home is private", stat.S_IMODE(os.stat("/home/anna").st_mode) == 0o700)
    check("admin is not in wheel", "jirka" not in __import__("grp").getgrnam("wheel").gr_mem)
    record = "/var/lib/polaris/accounts/anna.json"
    check("record unreadable to users",
          run_as("anna", ["/usr/bin/cat", record]).returncode != 0)
    check("record has no plain PIN", PINS["anna"] not in open(record).read())

    print("--- PAM")
    check("polaris-login: no PIN opens PIN-less account",
          pam_auth("polaris-login", "host", "") == 0)
    check("polaris-login: right PIN", pam_auth("polaris-login", "anna", PINS["anna"]) == 0)
    check("polaris-login: wrong PIN", pam_auth("polaris-login", "anna", "0000") != 0)
    check("polaris-login: empty PIN", pam_auth("polaris-login", "anna", "") != 0)
    api("jirka", op="unlock", id="anna")
    helper = "/usr/lib/polaris/accounts/polaris-pam"
    os.rename(helper, helper + ".gone")
    check("missing PAM helper refuses everybody",
          pam_auth("polaris-login", "host", "") != 0
          and pam_auth("polaris-login", "anna", PINS["anna"]) != 0)
    os.rename(helper + ".gone", helper)
    check("PIN given for a PIN-less account is irrelevant, still that account only",
          pam_auth("polaris-login", "host", "0000") == 0)
    check("setcred without authentication works (greetd autologin)",
          pam_auth("polaris-login", "anna", "", authenticate=False) == 0)
    for user in ("root", "stranger", "greeter"):
        check(f"polaris-login: {user} refused", pam_auth("polaris-login", user, "") != 0)
    # su is tried with the real binary below: for a root caller pam_rootok answers.
    for service in ("login", "system-auth", "system-login", "sudo", "greetd",
                    "polkit-1", "sshd", "systemd-user", "other"):
        if service != "other" and not any(
                os.path.exists(f"{d}/{service}") for d in ("/etc/pam.d", "/usr/lib/pam.d")):
            continue
        opened = [u for u, s in (("host", ""), ("anna", PINS["anna"]),
                                 ("jirka", PINS["admin"]))
                  if pam_auth(service, u, s) == 0]
        check(f"{service}: neither PIN nor empty password opens anything", not opened, opened)
    done = run_as("stranger", ["/usr/bin/su", "host", "-c", "id"], "\n")
    check("su to PIN-less account fails for another user", done.returncode != 0)
    subprocess.run(["faillock", "--reset"], check=False)

    print("--- greetd")
    process, config = start_greetd()
    check("no autologin configured", "initial_session" not in config)
    check("greeter runs as greeter",
          bool(wait_for(lambda: os.path.exists(f"{QUEUE}/greeter-started")))
          and open(f"{QUEUE}/greeter-started").read().split()[0]
          == str(pwd.getpwnam("greeter").pw_uid))

    answer = greet("anna", "0000")
    check("wrong PIN through greetd", answer.get("error") == "bad_pin", answer)
    answer = greet("anna", "")
    check("missing PIN", answer.get("error") == "pin_required", answer)
    answer = greet("stranger", "")
    check("unmanaged user refused", answer.get("error") == "not_found", answer)

    def logged(label, user, pin, session=None):
        before = len(sessions_of(user))
        answer = greet(user, pin, session)
        check(f"{label}: accepted", answer.get("ok") is True, answer)
        if not answer.get("ok"):
            return {}
        found = wait_for(lambda: len(sessions_of(user)) > before)
        check(f"{label}: session ran", bool(found),
              open("/tmp/greetd.log").read()[-2000:])
        if not found:
            return {}
        return dict(line.rstrip("\n").split("=", 1) for line in open(sessions_of(user)[-1]))

    got = logged("PIN login", "anna", PINS["anna"])
    check("session runs as the account with its groups",
          got.get("user") == "anna" and "polaris-users" in got.get("groups", ""), got)
    check("session environment",
          (got.get("session"), got.get("desktop"), got.get("type"))
          == ("polaris", "Polaris", "wayland"), got)
    got = logged("login without PIN", "host", "")
    check("PIN-less session user", got.get("user") == "host", got)

    with open("/usr/share/wayland-sessions/other.desktop", "w") as f:
        f.write('[Desktop Entry]\nName=Other\nExec=/usr/local/bin/polaris-session "a b;id" %U\n'
                "DesktopNames=Other\n")
    got = logged("chosen session", "host", "", "other")
    check("chosen session started without shell splitting",
          got.get("session") == "other" and got.get("argv", "").endswith(" a b;id"), got)
    check("session remembered",
          api("greeter", op="login_info", id="host").get("session") == "other")
    check("remembered session used", logged("saved session", "host", "").get("session")
          == "other")

    for i in range(5):
        answer = greet("anna", "0000")
    check("fifth wrong PIN locks", answer.get("error") == "locked"
          and answer.get("retry_after", 0) > 0, answer)
    answer = greet("anna", PINS["anna"])
    check("right PIN refused while locked", answer.get("error") == "locked", answer)
    check("PAM refuses too (greeter bypassing polaris-greet)",
          pam_auth("polaris-login", "anna", PINS["anna"]) != 0)
    expect("admin unlocks", "jirka", "ok", op="unlock", id="anna")
    logged("login after unlock", "anna", PINS["anna"])

    expect("admin changes PIN", "jirka", "ok", op="set_pin", id="anna", pin=PINS["new"])
    check("old PIN no longer works",
          greet("anna", PINS["anna"]).get("error") in ("bad_pin", "bad_pin_format"))
    logged("new PIN", "anna", PINS["new"])
    stop(process)

    print("--- autologin")
    expect("greeter sets autologin with admin PIN", "greeter", "ok", op="set_autologin",
           id="anna", auth={"admin": "jirka", "pin": PINS["admin"]})
    for old in glob.glob(f"{QUEUE}/greeter-started"):
        os.unlink(old)
    before = len(sessions_of("anna"))
    process, config = start_greetd()
    check("initial_session generated", 'user = "anna"' in config, config)
    check("autologin starts the session",
          bool(wait_for(lambda: len(sessions_of("anna")) > before)),
          open("/tmp/greetd.log").read()[-2000:])
    check("greeter follows after the session ends",
          bool(wait_for(lambda: os.path.exists(f"{QUEUE}/greeter-started"))))
    stop(process)

    print("--- delete")
    sleeper = subprocess.Popen(["/usr/bin/sleep", "60"], user=pwd.getpwnam("host").pw_uid)
    expect("delete refused while logged in", "jirka", "busy", op="delete", id="host",
           delete_home=True)
    sleeper.kill()
    sleeper.wait()
    subprocess.run(["pkill", "-KILL", "-u", "host"], check=False)
    time.sleep(0.5)
    expect("delete with home", "jirka", "ok", op="delete", id="host", delete_home=True)
    check("user and home gone", not os.path.exists("/home/host") and not any(
        u.pw_name == "host" for u in pwd.getpwall()))
    old_uid = pwd.getpwnam("root2").pw_uid
    kept = expect("delete keeping home", "jirka", "ok", op="delete", id="root2",
                  delete_home=False)
    check("home kept out of reach", os.path.isdir(kept.get("kept_home", "/nonexistent"))
          and not os.path.exists("/home/root2")
          and run_as("anna", ["/usr/bin/ls", kept.get("kept_home", "/")]).returncode != 0,
          kept)
    expect("create again", "jirka", "ok", op="create", name="root")
    check("uid not reused", pwd.getpwnam("root2").pw_uid > old_uid)
    expect("promote", "jirka", "ok", op="set_role", id="anna", admin=True, child=False)
    expect("new admin acts at once", "anna", "ok", op="rename", id="deti", name="Mladší")
    expect("own account protected", "jirka", "own_account", op="delete", id="jirka",
           delete_home=True)
    expect("demote", "jirka", "ok", op="set_role", id="anna", admin=False, child=True)
    expect("demoted loses rights", "anna", "forbidden", op="create", name="Y")
    expect("last admin protected", "root", "last_admin", op="delete", id="jirka",
           delete_home=True)

    print("--- logs")
    daemon.terminate()
    daemon.wait(10)
    logs = open("/tmp/accountsd.log").read() + open("/tmp/greetd.log").read()
    check("service logged operations", "op=create_first_admin" in logs, logs[-1500:])
    check("no PIN in service or greetd logs", not any(p in logs for p in PINS.values()))
    broken = [line for line in open("/tmp/accountsd.log").read().splitlines()
              if "internal" in line or "Traceback" in line]
    check("no internal errors in the service log", not broken, broken[:5])

    print()
    if failures:
        print(f"{len(failures)} FAILED")
        print(open("/tmp/greetd.log").read()[-3000:])
        return 1
    print("all integration checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())

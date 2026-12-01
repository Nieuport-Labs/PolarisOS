"""Login flow with everything installed, run by run.sh as root in a temporary container.

Real: the account service (socket activated), useradd, PAM, greetd, the compositor, the
shell in greeter and session mode, polaris-media. Driven with a virtual mouse and wtype,
exactly as a person would: setup wizard -> first account -> sign in -> rest of the setup
-> home screen with titles from a media server -> back to the login screen -> sign in.
Not real: no systemd or logind (greetd without a terminal, runtime folders made here),
headless output, the media server is the fake one of media/tests."""
import json
import os
import pwd
import shutil
import subprocess
import sys
import time
from pathlib import Path

OUT = Path(sys.argv[1])
VPTR = os.environ.get("VPTR", "/tmp/b-vptr/tests/vptr")
sys.path.insert(0, "/tmp/tree/media/tests")
sys.dont_write_bytecode = True
from fake_servers import MediaBrowser, episode, movie  # noqa: E402

SOCK = "/run/polaris/accounts.sock"
PIN = "814253"
HEADLESS = """export XDG_RUNTIME_DIR=/tmp/xdg-$(id -u)
mkdir -p -m 700 "$XDG_RUNTIME_DIR"
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 QT_QUICK_BACKEND=software
"""


def script(path, body):
    Path(path).write_text("#!/bin/sh\n" + body)
    os.chmod(path, 0o755)


# the session script of the ISO, with the headless environment around it
shutil.copy("/tmp/tree/iso/airootfs/usr/local/bin/polaris-session", "/usr/local/bin/polaris-session.real")
os.chmod("/usr/local/bin/polaris-session.real", 0o755)
script("/usr/local/bin/polaris-session", HEADLESS + "exec /usr/local/bin/polaris-session.real\n")
script("/usr/local/bin/it-greeter", HEADLESS + "exec /usr/bin/polaris-greeter-session\n")


def wait(what, probe, seconds=60):
    end = time.time() + seconds
    last = None
    while time.time() < end:
        try:
            last = probe()
            if last:
                print("OK ", what, flush=True)
                return last
        except (AssertionError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            last = error
        time.sleep(0.5)
    for log in ("/tmp/greetd.log", "/tmp/accountsd.log", "/var/lib/polaris-greeter/greeter.log"):
        if os.path.exists(log):
            print(f"--- {log}\n" + Path(log).read_text(errors="replace")[-3000:])
    raise SystemExit(f"FAIL {what}: {last}")


class Seat:
    """The compositor of one user: its socket, screen, keyboard and mouse."""

    def __init__(self, user):
        self.user = pwd.getpwnam(user)
        self.runtime = Path(f"/tmp/xdg-{self.user.pw_uid}")

    def display(self):
        return next(p.name for p in self.runtime.glob("wayland-*") if not p.name.endswith(".lock"))

    def env(self):
        env = {"PATH": "/usr/local/bin:/usr/bin", "HOME": self.user.pw_dir,
               "XDG_RUNTIME_DIR": str(self.runtime), "LANG": "C.UTF-8"}
        if self.runtime.exists() and list(self.runtime.glob("wayland-*")):
            env["WAYLAND_DISPLAY"] = self.display()
        return env

    def identity(self):
        return {"user": self.user.pw_uid, "group": self.user.pw_gid,
                "extra_groups": os.getgrouplist(self.user.pw_name, self.user.pw_gid)}

    def run(self, argv, stdin="", check=True):
        done = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=60,
                              env=self.env(), **self.identity())
        if check:
            assert done.returncode == 0, (argv, done.stderr)
        return done.stdout

    def ctl(self, *argv):
        answer = json.loads(self.run(["polarisctl", *argv]))
        assert answer["ok"], answer
        return answer

    def up(self):
        return any(w["app_id"] == "polaris-shell" for w in self.ctl("list_windows")["windows"])

    def keys(self, *names, pause=0.35):
        for name in names:
            self.run(["wtype", "-k", name])
            time.sleep(pause)

    def type(self, text):
        self.run(["wtype", "-d", "120", text])
        time.sleep(0.6)

    def plug_mouse(self):
        """A mouse that stays plugged in: without one the screen has no pointer between
        the single commands below, and a client needs a while to pick up a new one."""
        self.mouse = subprocess.Popen([VPTR, "abs", "5", "300", "1280", "720", "sleep", "600000"],
                                      env=self.env(), **self.identity())
        time.sleep(1.5)

    def click(self, x, y):
        # approach first: a pointer that did not move would not enter anything new
        self.run([VPTR, "abs", str(x - 30), str(y - 8), "1280", "720", "sleep", "200",
                  "abs", str(x), str(y), "1280", "720", "sleep", "250", "click"])
        time.sleep(1.5)

    def shot(self, name):
        path = f"/tmp/shots/{self.user.pw_uid}-{name}.png"
        self.run(["grim", path])
        shutil.copy(path, OUT / f"{name}.png")
        print("    snímek", name, flush=True)


def accounts(**request):
    done = subprocess.run(["polaris-accounts", "request"], input=json.dumps(request),
                          capture_output=True, text=True, timeout=90)
    return json.loads(done.stdout)


os.makedirs("/tmp/shots", exist_ok=True)
os.chmod("/tmp/shots", 0o1777)
os.makedirs("/run/polaris", exist_ok=True)
daemon_log = open("/tmp/accountsd.log", "w")
processes = [subprocess.Popen(["/usr/bin/systemd-socket-activate", "-l", SOCK,
                               "/usr/lib/polaris/accounts/polaris-accountsd"],
                              stdout=daemon_log, stderr=daemon_log, env={"PATH": "/usr/bin"})]
server = None
try:
    wait("account service socket", lambda: os.path.exists(SOCK))
    os.chmod(SOCK, 0o666)  # SocketMode= of the .socket unit
    subprocess.run(["/usr/lib/polaris/accounts/polaris-greetd-config"], check=True)
    config = Path("/run/polaris/greetd.toml").read_text()
    # the only changes made for the container: no virtual terminal, headless wrapper
    config = config.replace("vt = 1", 'vt = "none"').replace(
        "/usr/bin/polaris-greeter-session", "/usr/local/bin/it-greeter")
    Path("/tmp/greetd-it.toml").write_text(config)
    greetd_log = open("/tmp/greetd.log", "w")
    processes.append(subprocess.Popen(["/usr/bin/greetd", "--config", "/tmp/greetd-it.toml"],
                                      stdout=greetd_log, stderr=greetd_log,
                                      env={"PATH": "/usr/local/bin:/usr/bin"}))

    greeter = Seat("greeter")
    wait("login screen runs under greetd", greeter.up, 90)
    assert accounts(op="list")["first_run"]
    time.sleep(4)
    greeter.shot("greeter-wizard-language")
    greeter.plug_mouse()

    # the wizard with the mouse and the keyboard only
    next_button = (697, 670)
    greeter.click(640, 670)                      # the first step has no "Back" beside it
    greeter.shot("greeter-wizard-picture")
    assert accounts(op="set_device", overscan={"top": 20, "left": 30, "right": 30, "bottom": 20})["ok"]
    wait("the login screen applies a device overscan at once",
         lambda: greeter.ctl("get_state")["overscan"]["left"] == 30)
    assert accounts(op="set_device", overscan={"top": 0, "left": 0, "right": 0, "bottom": 0})["ok"]
    wait("and takes it back", lambda: greeter.ctl("get_state")["overscan"]["left"] == 0)
    greeter.click(*next_button)
    greeter.shot("greeter-wizard-network")
    greeter.click(*next_button)
    greeter.shot("greeter-wizard-account")
    greeter.click(640, 157)                      # the name row opens the on-screen keyboard
    greeter.type("Eva")
    greeter.keys("Return")
    greeter.click(640, 283)                      # the PIN row
    for _ in range(2):                           # the new PIN and its repetition
        time.sleep(1)
        greeter.type(PIN)
        if _ == 0:
            greeter.keys("Down", "Down", "Down", "Down", "Return")  # the OK button
    time.sleep(1)
    greeter.shot("greeter-wizard-account-filled")
    greeter.click(*next_button)                  # create the account and sign in

    wait("first account created by the wizard", lambda: any(
        a["id"] == "eva" and a["admin"] and a["pin_length"] == 6 for a in accounts(op="list")["accounts"]), 90)
    eva = Seat("eva")
    wait("greetd starts the session of the new account", eva.up, 90)
    wait("the login screen is gone", lambda: subprocess.run(
        ["pgrep", "-u", "greeter", "-f", "polaris-shell"], capture_output=True).returncode == 1)
    time.sleep(5)
    eva.shot("session-setup")

    # a media server, added the way the shell does it (password on standard input)
    wallpaper = Path("/tmp/backdrop.jpg")
    subprocess.run(["magick", "-size", "1280x720", "gradient:#3a5a78-#1a1020", str(wallpaper)], check=True)
    server = MediaBrowser("jellyfin", items=[
        episode(), movie(),
        episode("e2", played="2026-11-28T20:00:00Z", SeriesName="Hlubina", Name="Návrat")])
    picture = wallpaper.read_bytes()
    server.fallback = lambda r: ((200, picture, {"Content-Type": "image/jpeg"})
                                 if "/Images/" in r.path else (404, b""))
    ident = eva.run(["polaris-media", "add", "--type", "jellyfin", f"--url={server.url}"]).strip()
    eva.run(["polaris-media", "login", ident, "--user=alice"], stdin="correct horse\n")
    eva.run(["polaris-media", "refresh", "--quiet"])
    items = json.loads(eva.run(["polaris-media", "continue", "--json", "--no-refresh"]))["items"]
    assert len(items) == 3, items
    print("OK  media server signed in, three unfinished titles")

    eva.keys("Escape")                           # skip the rest of the setup: asks first
    eva.keys("Right", "Return")
    welcomed = Path(eva.user.pw_dir, ".local/state/polaris/shell-welcomed")
    wait("setup finished", welcomed.exists)
    time.sleep(6)
    eva.shot("session-home")
    eva.keys("Down", "Right")
    time.sleep(2)
    eva.shot("session-home-rows")
    eva.keys("Down", "Right")
    time.sleep(2)
    eva.shot("session-home-apps")
    eva.ctl("list_windows")

    # signing out: without logind the session is ended by stopping its compositor
    subprocess.run(["pkill", "-TERM", "-u", "eva", "-x", "polaris-composi"], check=True)
    wait("greetd brings the login screen back", lambda: subprocess.run(
        ["pgrep", "-u", "greeter", "-f", "polaris-shell"], capture_output=True).returncode == 0
        and greeter.up(), 90)
    time.sleep(5)
    greeter.shot("greeter-login")
    greeter.keys("Return")                       # the only account
    greeter.shot("greeter-pin")
    greeter.type("000000")
    time.sleep(2)
    greeter.shot("greeter-pin-wrong")
    assert accounts(op="login_info", id="eva")["attempts_left"] == 4
    greeter.type(PIN)
    wait("signing in again with the PIN", eva.up, 90)
    print("ALL LOGIN CHECKS PASSED")
finally:
    if server:
        server.stop()
    for process in reversed(processes):
        process.terminate()
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()
    subprocess.run("pkill -KILL -u eva; pkill -KILL -u greeter", shell=True, check=False)
    shutil.copy("/tmp/greetd.log", OUT / "greetd.log") if os.path.exists("/tmp/greetd.log") else None
    log = Path("/var/lib/polaris-greeter/greeter.log")
    if log.exists():
        shutil.copy(log, OUT / "greeter.log")

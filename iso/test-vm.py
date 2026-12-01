#!/usr/bin/env python3
"""Nabootuje ISO v QEMU, projde přihlášením do PolarisOS a uloží snímky obrazovky.

Postup: přihlašovací obrazovka s průvodcem → účet vytvořený přes službu účtů (jako root) →
přihlášení PINem → přeskočení zbytku průvodce → domovská obrazovka → aplikace → přehled
z aktivního rohu → odhlášení.

Použití (Linux s qemu): test-vm.py <iso> <výstupní složka>
Jádro startuje přímo, aby šlo přidat sériovou konzoli pro kontroly.
"""
import json
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import time
import zlib

iso, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
work = tempfile.mkdtemp()
kvm = os.access("/dev/kvm", os.W_OK)
slow = 1 if kvm else 8  # bez virtualizace je vše mnohem pomalejší

subprocess.run(["bsdtar", "-xf", iso, "-C", work, "arch/boot/x86_64/vmlinuz-linux",
                "arch/boot/x86_64/initramfs-linux.img", "boot"], check=True)
with open(iso, "rb") as f:  # ISO 9660: štítek svazku
    f.seek(0x8028)
    label = f.read(32).decode().strip()
uuid = next(n for n in os.listdir(f"{work}/boot") if n.endswith(".uuid"))[:-5]
print("štítek", label, "uuid", uuid, "kvm", kvm)

qemu = subprocess.Popen([
    "qemu-system-x86_64", "-m", "4096", "-smp", "6",
    *(["-enable-kvm", "-cpu", "host"] if kvm else ["-accel", "tcg,thread=multi", "-cpu", "max"]),
    "-kernel", f"{work}/arch/boot/x86_64/vmlinuz-linux",
    "-initrd", f"{work}/arch/boot/x86_64/initramfs-linux.img",
    "-append", f"archisobasedir=arch archisosearchuuid={uuid} console=tty0 console=ttyS0,115200",
    "-cdrom", iso, "-vga", "none", "-device", "virtio-vga,xres=1280,yres=720",
    "-device", "virtio-tablet-pci",  # myš s absolutní polohou pro aktivní roh
    "-display", "none", "-nic", "user,model=virtio-net-pci",
    "-serial", f"unix:{work}/serial,server=on,wait=off",
    "-qmp", f"unix:{work}/qmp,server=on,wait=off"])


def connect(path):
    for _ in range(100):
        try:
            s = socket.socket(socket.AF_UNIX)
            s.connect(path)
            return s
        except OSError:
            time.sleep(0.2)
    raise SystemExit(f"nelze se připojit k {path}")


serial = connect(f"{work}/serial")
serial.settimeout(2)
qmp = connect(f"{work}/qmp").makefile("rw")
transcript = open(f"{out}/serial.log", "w")


def command(name, **arguments):
    qmp.write(json.dumps({"execute": name, "arguments": arguments}) + "\n")
    qmp.flush()
    while True:
        answer = json.loads(qmp.readline())
        if "return" in answer or "error" in answer:
            assert "error" not in answer, answer
            return answer["return"]


qmp.readline()
command("qmp_capabilities")
buffer = ""


def expect(pattern, seconds):
    global buffer
    end = time.time() + seconds * slow
    while time.time() < end:
        found = re.search(pattern, buffer)
        if found:
            buffer = buffer[found.end():]
            return found
        try:
            data = serial.recv(4096).decode(errors="replace")
            transcript.write(data)
            transcript.flush()
            buffer += data
        except socket.timeout:
            pass
    raise SystemExit(f"FAIL čekání na {pattern!r}; konec výpisu:\n{buffer[-1500:]}")


def sh(text, seconds=30):
    # Značky jsou rozdělené uvozovkami, aby je nenapodobil opsaný příkaz.
    serial.sendall(f"echo __B''EG__; {text}; echo __END$?__\n".encode())
    found = expect(r"(?s)__BEG__\r?\n(.*?)__END(\d+)__\r?\n", seconds)
    # odstraní řídicí sekvence terminálu (OSC a CSI)
    body = re.sub(r"\x1b\][^\x07\x1b]*[\x07\x1b].?|\x1b\[[0-9;?!]*[a-zA-Z]|\x1b.", "",
                  found.group(1))
    return int(found.group(2)), body.strip()


def check(what, text, pattern, seconds=60):
    end = time.time() + seconds * slow
    while True:
        code, output = sh(text)
        if code == 0 and re.search(pattern, output):
            print("OK ", what, flush=True)
            return output
        if time.time() > end:
            raise SystemExit(f"FAIL {what}: kód {code}\n{output}")
        time.sleep(3)


def png(ppm, target):
    """PPM z QEMU (i starších verzí) převede na PNG bez dalších knihoven."""
    with open(ppm, "rb") as f:
        assert f.readline().strip() == b"P6"
        width, height = map(int, f.readline().split())
        f.readline()
        data = f.read()
    rows = b"".join(bytes(1) + data[y * width * 3:(y + 1) * width * 3] for y in range(height))

    def chunk(kind, body):
        return (struct.pack(">I", len(body)) + kind + body
                + struct.pack(">I", zlib.crc32(kind + body)))

    with open(target, "wb") as f:
        f.write(bytes.fromhex("89504e470d0a1a0a")
                + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def screenshot(name):
    command("screendump", filename=f"{work}/{name}.ppm")
    png(f"{work}/{name}.ppm", f"{out}/{name}.png")
    print("snímek", name, flush=True)


def keys(*names):
    for name in names:
        command("send-key", keys=[{"type": "qcode", "data": name}])
        time.sleep(0.7 * slow / 2)


def pointer(x, y):
    """Přesune ukazatel na bod obrazu 1280x720."""
    command("input-send-event", events=[
        {"type": "abs", "data": {"axis": axis, "value": value * 32767 // size}}
        for axis, value, size in (("x", x, 1280), ("y", y, 720))])
    time.sleep(0.4 * slow)


def pause(seconds):
    time.sleep(seconds * slow)


def accounts(request):
    """Požadavek službě účtů jako root; PIN jde standardním vstupem."""
    return f"echo '{json.dumps(request)}' | polaris-accounts request"


def as_user(name):
    return f"runuser -u {name} -- env XDG_RUNTIME_DIR=/run/user/$(id -u {name})"


try:
    expect(r"login: ", 180)
    serial.sendall(b"root\n")
    time.sleep(2 * slow)
    sh("stty -echo; export PS1= SYSTEMD_PAGER= TERM=dumb", 60)
    print("OK  systém nabootoval")
    greeter, user = as_user("greeter"), as_user("test")
    check("greetd běží", "systemctl is-active greetd", r"^active", 90)
    check("oddíly se samy nepřipojují", "readlink /etc/systemd/system-generators/systemd-gpt-auto-generator"
          " && swapon --noheadings | wc -l", r"/dev/null\s+0", 30)
    check("soket služby účtů", "systemctl is-active polaris-accounts.socket", r"^active", 30)
    check("přihlašovací obrazovka běží", f"{greeter} polarisctl list_windows", "polaris-shell", 180)
    check("zatím žádný účet", "polaris-accounts list", '"first_run": ?true', 60)
    check("síť", "nmcli -t -f STATE general", "^connected", 90)
    # polkit rozhoduje podle relace: ptát se musíme za běžící proces rozhraní, ne přes runuser
    check("přihlašovací obrazovka smí ovládat síť", "pkcheck --process $(pgrep -u greeter -x polaris-shell)"
          " --action-id org.freedesktop.NetworkManager.network-control && echo povoleno", "povoleno", 30)
    pause(10)
    screenshot("01-wizard-language")
    keys("down", "down", "ret")  # přes druhý jazyk na tlačítko Dál
    pause(3)
    screenshot("02-wizard-next")

    # ořez zapsaný službou se hned projeví na běžící přihlašovací obrazovce
    check("ořez zařízení", accounts({"op": "set_device",
          "overscan": {"top": 30, "right": 40, "bottom": 30, "left": 40}}), '"ok": ?true')
    check("přihlašovací obrazovka ořez převzala", f"{greeter} polarisctl get_state",
          r'"overscan":\s*\{\s*"top":\s*30', 30)
    check("účet vytvořen přes službu", accounts({"op": "create_first_admin", "name": "Test",
          "pin": "1234"}), '"id": ?"test"', 90)
    pause(12)  # obrazovka si seznam účtů načítá po pěti sekundách
    screenshot("03-login")
    keys("ret")
    pause(3)
    screenshot("04-pin")
    keys("1", "2", "3", "4")
    check("relace účtu běží", f"{user} polarisctl list_windows", "polaris-shell", 180)
    check("ořez platí i v relaci", f"{user} polarisctl get_state",
          r'"overscan":\s*\{\s*"top":\s*30', 30)
    check("ovladač vstupů", f"{user} systemctl --user is-active polaris-inputd", "^active", 60)
    check("zvuk", f"{user} wpctl status", "PipeWire", 60)
    check("katalog", f"{user} env HOME=/home/test polaris-launch list --json", '"netflix"', 60)
    check("rozkoukaný obsah", f"{user} env HOME=/home/test polaris-media continue --json",
          '"items": ?\\[\\]', 60)
    check("seznam účtů zná přihlášeného", f"{user} polaris-accounts list",
          '"role": ?"admin", ?"id": ?"test"', 30)
    check("vypnutí smí účet", "pkcheck --process $(pgrep -u test -x polaris-shell)"
          " --action-id org.freedesktop.login1.power-off && echo povoleno", "povoleno", 30)
    pause(10)
    screenshot("05-setup")
    keys("esc")                  # přeskočit zbytek průvodce: otázka, výchozí je Zrušit
    pause(2)
    keys("right", "ret")
    check("průvodce dokončen", "test -f /home/test/.local/state/polaris/shell-welcomed && echo hotovo",
          "hotovo", 30)
    check("zrušení ořezu", accounts({"op": "set_device",
          "overscan": {"top": 0, "right": 0, "bottom": 0, "left": 0}}), '"ok": ?true')
    check("relace změnu ořezu převzala", f"{user} polarisctl get_state",
          r'"overscan":\s*\{\s*"top":\s*0', 30)
    pause(5)
    screenshot("06-home")
    keys("down", "right", "right")
    pause(3)
    screenshot("07-home-scrolled")
    check("spuštění webové aplikace", f"{user} env HOME=/home/test WAYLAND_DISPLAY=wayland-0 polaris-launch youtube"
          f" && sleep {15 * slow} && {user} polarisctl list_windows", "polaris-youtube", 90)
    pause(15)
    screenshot("08-youtube")
    pointer(640, 360)
    pointer(3, 3)
    pause(3)
    check("aktivní roh vede do rozhraní", f"{user} polarisctl get_state", '"active": ?[0-9]+', 30)
    check("v popředí je rozhraní",
          f"{user} polarisctl list_windows | python -c 'import json,sys; "
          "print([w[\"app_id\"] for w in json.load(sys.stdin)[\"windows\"] if w[\"active\"]])'",
          "polaris-shell", 30)
    screenshot("09-overview")
    check("odhlášení", "loginctl list-sessions --no-legend | awk '$3==\"test\"{print $1}' | head -1 "
          "| xargs -r loginctl terminate-session && echo ok", "ok", 30)
    check("přihlašovací obrazovka se vrátila", f"{greeter} polarisctl list_windows", "polaris-shell", 120)
    pause(10)
    screenshot("10-login-again")
    _, failed = sh("systemctl --failed --no-legend")
    _, greeter_log = sh("tail -30 /var/lib/polaris-greeter/greeter.log")
    _, journal = sh("tail -30 /home/test/.local/state/polaris/session.log")
    _, service = sh("journalctl -u polaris-accounts -u greetd --no-pager | tail -30")
    print("neúspěšné služby:", failed or "žádné")
    print("--- log přihlašovací obrazovky ---\n" + greeter_log)
    print("--- konec logu relace ---\n" + journal)
    print("--- služba účtů a greetd ---\n" + service)
    print("ISO TEST PROŠEL")
finally:
    try:
        screenshot("99-end")
    except Exception:
        pass
    qemu.kill()

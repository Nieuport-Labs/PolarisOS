#!/usr/bin/env python3
"""Nabootuje ISO v QEMU, zkontroluje běh PolarisOS a uloží snímky obrazovky.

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


try:
    expect(r"login: ", 180)
    serial.sendall(b"root\n")
    time.sleep(2 * slow)
    sh("stty -echo; export PS1= SYSTEMD_PAGER= TERM=dumb", 60)
    print("OK  systém nabootoval")
    user = "runuser -u polaris -- env XDG_RUNTIME_DIR=/run/user/$(id -u polaris)"
    check("greetd běží", "systemctl is-active greetd", r"^active", 90)
    check("compositor a rozhraní běží", f"{user} polarisctl list_windows", "polaris-shell", 180)
    check("síť", "nmcli -t -f STATE general", "^connected", 60)
    check("ovladač vstupů", f"{user} systemctl --user is-active polaris-inputd", "^active", 60)
    check("zvuk", f"{user} wpctl status", "PipeWire", 60)
    check("katalog", f"{user} polaris-launch list --json", '"netflix"', 60)
    time.sleep(10 * slow)
    screenshot("01-home")
    check("ořez za běhu", f"{user} polarisctl set_overscan top=60 left=80 right=80 bottom=60",
          '"ok": ?true')
    time.sleep(5 * slow)
    screenshot("02-overscan")
    keys("down", "right")
    time.sleep(3 * slow)
    screenshot("03-navigation")
    check("spuštění webové aplikace", f"{user} env WAYLAND_DISPLAY=wayland-0 polaris-launch youtube"
          f" && sleep {15 * slow} && {user} polarisctl list_windows", "polaris-youtube", 90)
    time.sleep(15 * slow)
    screenshot("04-youtube")
    check("uživatel smí ovládat síť", f"{user} nmcli general permissions", "network-control", 30)
    _, failed = sh("systemctl --failed --no-legend")
    _, journal = sh(f"cat /home/polaris/.local/state/polaris/session.log | tail -30")
    print("neúspěšné služby:", failed or "žádné")
    print("--- konec logu relace ---\n" + journal)
    print("ISO TEST PROŠEL")
finally:
    try:
        screenshot("99-end")
    except Exception:
        pass
    qemu.kill()

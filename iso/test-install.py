#!/usr/bin/env python3
"""Nainstaluje PolarisOS z ISO na prázdný virtuální disk a nabootuje z něj.

Postup: živý systém → účet správce → instalace tlačítkem v rozhraní (klávesami) → start
z disku skutečným zavaděčem v BIOSu i v UEFI → start jádrem z disku s ladicím shellem,
kontroly, nový účet, restart (účet musí zůstat), Terminál, aktualizace z rozhraní a další
restart, po kterém musí být nová verze a všechna data.

Použití (Linux s qemu, jako root kvůli připojení obrazu disku):
    test-install.py <iso> <výstupní složka> <bios|uefi> [repozitář s novější verzí]
(třetí: firmware živého systému; repozitář připraví make-test-update.sh)
Zapisuje jen do souboru s virtuálním diskem ve své dočasné složce.
"""
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import zlib

iso, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
firmware = sys.argv[3] if len(sys.argv) > 3 else "bios"
update = os.path.abspath(sys.argv[4]) if len(sys.argv) > 4 else None
os.makedirs(out, exist_ok=True)
work = tempfile.mkdtemp(prefix="polaris-install-test-")
disk = f"{work}/disk.raw"
OVMF = "/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_VARS_4M.fd"
subprocess.run(["truncate", "-s", "24G", disk], check=True)


class Machine:
    """One run of QEMU with a serial console and the monitor protocol."""
    count = 0

    def __init__(self, uefi, extra):
        Machine.count += 1
        base = f"{work}/m{Machine.count}"
        args = ["qemu-system-x86_64", "-m", "4096", "-smp", "6", "-enable-kvm", "-cpu", "host",
                "-drive", f"file={disk},format=raw,if=virtio",
                "-vga", "none", "-device", "virtio-vga,xres=1280,yres=720", "-display", "none",
                "-nic", "user,model=virtio-net-pci",
                "-serial", f"unix:{base}.serial,server=on,wait=off",
                "-qmp", f"unix:{base}.qmp,server=on,wait=off", *extra]
        if uefi:
            variables = f"{base}.vars"
            shutil.copyfile(OVMF[1], variables)
            args += ["-drive", f"if=pflash,format=raw,readonly=on,file={OVMF[0]}",
                     "-drive", f"if=pflash,format=raw,file={variables}"]
        self.process = subprocess.Popen(args)
        self.serial = self._connect(f"{base}.serial")
        self.serial.settimeout(2)
        self.qmp = self._connect(f"{base}.qmp").makefile("rw")
        self.qmp.readline()
        self.command("qmp_capabilities")
        self.buffer = ""
        self.log = open(f"{out}/serial-{Machine.count}.log", "w")

    def _connect(self, path):
        for _ in range(100):
            try:
                s = socket.socket(socket.AF_UNIX)
                s.connect(path)
                return s
            except OSError:
                time.sleep(0.2)
        raise SystemExit(f"FAIL qemu neběží ({path})")

    def command(self, name, **arguments):
        self.qmp.write(json.dumps({"execute": name, "arguments": arguments}) + "\n")
        self.qmp.flush()
        while True:
            answer = json.loads(self.qmp.readline())
            if "return" in answer or "error" in answer:
                assert "error" not in answer, answer
                return answer["return"]

    def expect(self, pattern, seconds):
        end = time.time() + seconds
        while time.time() < end:
            found = re.search(pattern, self.buffer)
            if found:
                self.buffer = self.buffer[found.end():]
                return found
            try:
                data = self.serial.recv(4096).decode(errors="replace")
                self.log.write(data)
                self.log.flush()
                self.buffer += data
            except socket.timeout:
                pass
        raise SystemExit(f"FAIL čekání na {pattern!r}; konec výpisu:\n{self.buffer[-1500:]}")

    def sh(self, text, seconds=60):
        # the marks are split by quotes, so the echoed command does not imitate them
        self.serial.sendall(f"echo __B''EG__; {text}; echo __END$?__\n".encode())
        found = self.expect(r"(?s)__BEG__\r?\n(.*?)__END(\d+)__\r?\n", seconds)
        body = re.sub(r"\x1b\][^\x07\x1b]*[\x07\x1b].?|\x1b\[[0-9;?!]*[a-zA-Z]|\x1b.", "",
                      found.group(1))
        return int(found.group(2)), body.strip()

    def check(self, what, text, pattern, seconds=90):
        end = time.time() + seconds
        while True:
            code, output = self.sh(text)
            if code == 0 and re.search(pattern, output):
                print("OK ", what, flush=True)
                return output
            if time.time() > end:
                raise SystemExit(f"FAIL {what}: kód {code}\n{output}")
            time.sleep(3)

    def debug_shell(self):
        """The shell on the serial console. It asks the terminal about itself at first and
        swallows what arrives meanwhile, so try until it answers."""
        self.expect(r"sh-[0-9.]+# ", 180)
        for attempt in range(8):
            time.sleep(5)
            try:
                self.sh("stty -echo; export PS1= SYSTEMD_PAGER= TERM=dumb", 10)
                return
            except SystemExit:
                if attempt == 7:
                    raise
                self.serial.sendall(b"\x03\n")

    def screenshot(self, name):
        ppm = f"{work}/{name}.ppm"
        self.command("screendump", filename=ppm)
        with open(ppm, "rb") as f:
            assert f.readline().strip() == b"P6"
            width, height = map(int, f.readline().split())
            f.readline()
            data = f.read()
        rows = b"".join(bytes(1) + data[y * width * 3:(y + 1) * width * 3] for y in range(height))

        def chunk(kind, body):
            return (struct.pack(">I", len(body)) + kind + body
                    + struct.pack(">I", zlib.crc32(kind + body)))

        with open(f"{out}/{name}.png", "wb") as f:
            f.write(bytes.fromhex("89504e470d0a1a0a")
                    + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                    + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
        print("snímek", name, flush=True)
        # share of pixels which are not black: tells a drawn screen from a dead one
        return sum(1 for i in range(0, len(data), 3 * 97) if sum(data[i:i + 3]) > 30) \
            / max(1, len(range(0, len(data), 3 * 97)))

    def keys(self, *names):
        for name in names:
            self.command("send-key", keys=[{"type": "qcode", "data": name}])
            time.sleep(0.7)

    def stop(self):
        self.process.kill()
        self.process.wait()


def accounts(request):
    return f"echo '{json.dumps(request)}' | polaris-accounts request"


def as_user(name):
    return f"runuser -u {name} -- env XDG_RUNTIME_DIR=/run/user/$(id -u {name})"


def create_admin_and_sign_in(m, name):
    greeter, user = as_user("greeter"), as_user(name.lower())
    m.check("přihlašovací obrazovka běží", f"{greeter} polarisctl list_windows", "polaris-shell", 180)
    m.check("zatím žádný účet", "polaris-accounts list", '"first_run": ?true')
    m.check("účet správce vytvořen", accounts({"op": "create_first_admin", "name": name,
            "pin": "1234"}), f'"id": ?"{name.lower()}"')
    time.sleep(12)  # the login screen reloads the accounts every five seconds
    m.keys("ret")
    time.sleep(3)
    m.keys("1", "2", "3", "4")
    m.check("relace účtu běží", f"{user} polarisctl list_windows", "polaris-shell", 180)
    time.sleep(8)
    m.keys("esc")                # leave the rest of the setup: asks, "Cancel" selected
    time.sleep(2)
    m.keys("right", "ret")
    m.check("průvodce dokončen",
            f"test -f /home/{name.lower()}/.local/state/polaris/shell-welcomed && echo hotovo", "hotovo")
    time.sleep(5)
    return user


machine = None
try:
    # ---- the live system -------------------------------------------------------------
    subprocess.run(["bsdtar", "-xf", iso, "-C", work, "arch/boot/x86_64/vmlinuz-linux",
                    "arch/boot/x86_64/initramfs-linux.img", "boot"], check=True)
    uuid = next(n for n in os.listdir(f"{work}/boot") if n.endswith(".uuid"))[:-5]
    machine = m = Machine(firmware == "uefi", [
        "-kernel", f"{work}/arch/boot/x86_64/vmlinuz-linux",
        "-initrd", f"{work}/arch/boot/x86_64/initramfs-linux.img",
        "-append", f"archisobasedir=arch archisosearchuuid={uuid} cow_spacesize=75% copytoram=n "
        "console=tty0 console=ttyS0,115200", "-cdrom", iso])
    m.expect(r"login: ", 240)
    m.serial.sendall(b"root\n")
    time.sleep(2)
    m.sh("stty -echo; export PS1= SYSTEMD_PAGER= TERM=dumb")
    print(f"OK  živý systém nabootoval ({firmware})")
    user = create_admin_and_sign_in(m, "Test")
    listing = json.loads(m.check("seznam disků", f"{user} polaris-install disks --json 2>/dev/null", '"live"'))
    usable = [d for d in listing["disks"] if d["usable"]]
    assert listing["live"] and [d["name"] for d in usable] == ["vda"], listing
    print("OK  nabízí se jen virtuální disk:", usable[0]["id"])
    m.screenshot("01-home")
    m.keys("up", "left")          # the menu button opens the side menu
    time.sleep(2)
    m.keys("down", "down", "down", "down", "down")
    m.screenshot("02-menu")
    m.keys("ret")
    time.sleep(3)
    m.keys("ret")                 # from the category into the page: the first disk
    time.sleep(1)
    m.screenshot("03-disks")
    m.keys("ret")
    time.sleep(2)
    m.screenshot("04-confirm")
    m.keys("right", "ret")        # "Cancel" is preselected
    m.check("instalaci spustilo rozhraní", "polaris-install status", '"state": "(running|done)"', 40)
    time.sleep(15)
    m.screenshot("05-progress")
    seen = ""
    end = time.time() + 900
    while True:
        status = json.loads(m.sh("polaris-install status")[1])
        line = f"{status['state']} {status['step']} {status['percent']}"
        if line != seen:
            print("   ", line, flush=True)
            seen = line
        if status["state"] != "running":
            break
        if time.time() > end:
            raise SystemExit("FAIL instalace trvá přes 15 minut")
        time.sleep(5)
    if status["state"] != "done":
        print(m.sh("journalctl -u 'polaris-install@*' --no-pager | tail -60")[1])
        raise SystemExit(f"FAIL instalace: {status}")
    print("OK  instalace dokončena")
    time.sleep(3)
    m.screenshot("06-done")
    print(m.sh("journalctl -u 'polaris-install@*' --no-pager | grep -iE 'skipped|error|warning' | tail -20")[1])
    m.stop()

    # ---- the installed disk through its own boot loader ------------------------------
    for kind in ("bios", "uefi"):
        machine = m = Machine(kind == "uefi", [])
        end = time.time() + 150
        time.sleep(45)
        while m.screenshot(f"07-disk-{kind}") < 0.5 and time.time() < end:
            time.sleep(10)
        time.sleep(15)
        drawn = m.screenshot(f"07-disk-{kind}")
        assert drawn > 0.5, f"FAIL {kind}: na obrazovce z disku nic není ({drawn:.2f})"
        print(f"OK  disk startuje v {kind.upper()} (zkontrolujte snímek 07-disk-{kind})")
        m.stop()

    # ---- inside the installed system -------------------------------------------------
    loop = subprocess.run(["losetup", "--find", "--show", "--partscan", "--read-only", disk],
                          check=True, capture_output=True, text=True).stdout.strip()
    try:
        os.makedirs(f"{work}/mnt")
        subprocess.run(["mount", "-o", "ro,noload", f"{loop}p3", f"{work}/mnt"], check=True)
        try:
            for name in ("vmlinuz-linux", "initramfs-linux.img"):
                shutil.copyfile(f"{work}/mnt/boot/{name}", f"{work}/installed-{name}")
            fstab = open(f"{work}/mnt/etc/fstab").read()
            grub = open(f"{work}/mnt/boot/grub/grub.cfg").read()
        finally:
            subprocess.run(["umount", f"{work}/mnt"], check=True)
    finally:
        subprocess.run(["losetup", "--detach", loop], check=True)
    root_uuid = re.search(r"^UUID=(\S+)\s+/\s", fstab, re.M).group(1)
    assert f"root=UUID={root_uuid}" in grub and "archiso" not in grub, "FAIL grub.cfg"
    installed = ["-kernel", f"{work}/installed-vmlinuz-linux",
                 "-initrd", f"{work}/installed-initramfs-linux.img",
                 "-append", f"root=UUID={root_uuid} rw console=tty0 console=ttyS0,115200 "
                 "systemd.debug_shell=ttyS0"]
    server = subprocess.Popen([sys.executable, "-m", "http.server", "8765", "--bind", "127.0.0.1",
                               "--directory", update], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) if update else None
    for round_number in (1, 2, 3) if update else (1, 2):
        machine = m = Machine(False, installed)
        m.debug_shell()
        if round_number == 1:
            m.check("kořen je na disku", "findmnt -no SOURCE,FSTYPE /", r"/dev/vda3\s+ext4")
            m.check("EFI oddíl připojen", "findmnt -no SOURCE /boot/efi", r"/dev/vda2")
            m.check("účet root je zamčený", "passwd -S root", r"^root L")
            m.check("instalátor se nenabízí", "polaris-install disks --json", '"live": false')
            m.check("zaváděcí obraz bez archiso", "lsinitcpio /boot/initramfs-linux.img | grep -c archiso || echo none", "none|^0")
            m.check("komprimovaný swap", "swapon --noheadings --show=NAME", "zram0")
            m.check("klíče balíčků", "pacman-key --list-keys 2>/dev/null | grep -c ^pub", r"[1-9]")
            m.check("databáze balíčků", "pacman -Q linux steam grub", "steam")
            user = create_admin_and_sign_in(m, "Doma")
            m.screenshot("08-installed-home")
            _, failed = m.sh("systemctl --failed --no-legend --plain")
            print("neúspěšné služby:", failed or "žádné")
            m.check("zapsáno na disk", "echo trvalé > /home/doma/pozustane && sync && echo ok", "ok")
            m.sh("systemctl poweroff", 30)
            m.process.wait(90)
        elif round_number == 2:
            m.check("po restartu účet zůstal", "polaris-accounts list", '"id": ?"doma"')
            m.check("po restartu soubor zůstal", "cat /home/doma/pozustane", "trvalé")
            greeter, user = as_user("greeter"), as_user("doma")
            m.check("přihlašovací obrazovka běží", f"{greeter} polarisctl list_windows",
                    "polaris-shell", 180)
            time.sleep(10)
            m.screenshot("09-login-after-restart")
            m.keys("ret")
            time.sleep(3)
            m.keys("1", "2", "3", "4")
            m.check("přihlášení po restartu", f"{user} polarisctl list_windows", "polaris-shell", 180)
            time.sleep(10)
            desktop = f"{user} env HOME=/home/doma WAYLAND_DISPLAY=wayland-0"
            m.check("Terminál se spustí", f"{desktop} polaris-launch terminal && sleep 8 && "
                    f"{user} polarisctl list_windows", '"foot"')
            m.check("Terminál je v domovské složce",
                    "readlink /proc/$(pgrep -u doma -x bash | tail -1)/cwd", "^/home/doma$")
            m.screenshot("10-terminal")
            m.keys("meta_l")            # the Windows key: overview, then its "Home"
            time.sleep(3)
            m.screenshot("11-overview")
            m.keys("down", "down", "left", "left", "left", "ret")
            time.sleep(3)
            if not update:
                m.stop()
                break
            m.check("adresa zkušebního repozitáře",
                    "echo 'Server = http://10.0.2.2:8765' > /etc/pacman.d/polaris-repo && echo ok", "ok")
            m.check("novější verze je vidět", f"{user} polaris-update check", '"newer": true')
            m.screenshot("12-home")
            m.keys("up", "right", "ret")    # "Home" on top, the settings button next to it
            time.sleep(3)
            m.keys(*["down"] * 10)
            time.sleep(1)
            m.keys("ret")                    # into the page: "Check for updates"
            time.sleep(8)
            m.screenshot("13-updates")
            m.keys("down", "ret")
            time.sleep(2)
            m.screenshot("14-update-confirm")
            m.keys("right", "ret")
            m.check("aktualizaci spustilo rozhraní", "polaris-update status",
                    '"state": "(running|done)"', 40)
            time.sleep(10)
            m.screenshot("15-updating")
            end = time.time() + 900
            while True:
                status = json.loads(m.sh("polaris-update status")[1])
                if status["state"] != "running":
                    break
                assert time.time() < end, "FAIL aktualizace trvá přes 15 minut"
                time.sleep(5)
            if status["state"] != "done":
                print(m.sh("journalctl -u polaris-update --no-pager | tail -60")[1])
                raise SystemExit(f"FAIL aktualizace: {status}")
            print("OK  aktualizace dokončena")
            print(m.sh("journalctl -u polaris-update --no-pager | grep -E 'upgrad|install|warning|error' | tail -30")[1])
            time.sleep(3)
            m.screenshot("16-updated")
            m.check("nová verze balíčku", "pacman -Q polaris", "polaris 0.4.1-1")
            m.sh("sync; systemctl poweroff", 30)
            m.process.wait(120)
            # the next boot uses what the update left on the disk
            loop = subprocess.run(["losetup", "--find", "--show", "--partscan", "--read-only", disk],
                                  check=True, capture_output=True, text=True).stdout.strip()
            try:
                subprocess.run(["mount", "-o", "ro,noload", f"{loop}p3", f"{work}/mnt"], check=True)
                try:
                    for name in ("vmlinuz-linux", "initramfs-linux.img"):
                        shutil.copyfile(f"{work}/mnt/boot/{name}", f"{work}/installed-{name}")
                finally:
                    subprocess.run(["umount", f"{work}/mnt"], check=True)
            finally:
                subprocess.run(["losetup", "--detach", loop], check=True)
        else:
            m.check("po aktualizaci běží nová verze", "polaris-update status", '"version": "0.4.1"')
            m.check("značka z nové verze", "cat /usr/share/polaris/update-marker", "0.4.1")
            m.check("účet po aktualizaci zůstal", "polaris-accounts list", '"id": ?"doma"')
            m.check("soubor po aktualizaci zůstal", "cat /home/doma/pozustane", "trvalé")
            m.check("přihlašovací obrazovka běží",
                    f"{as_user('greeter')} polarisctl list_windows", "polaris-shell", 180)
            _, failed = m.sh("systemctl --failed --no-legend --plain")
            print("neúspěšné služby:", failed or "žádné")
            time.sleep(10)
            m.screenshot("17-login-after-update")
            m.stop()
            # and the updated disk still starts through its own boot loader
            for kind in ("bios", "uefi"):
                machine = m = Machine(kind == "uefi", [])
                time.sleep(70)
                drawn = m.screenshot(f"18-updated-disk-{kind}")
                assert drawn > 0.5, f"FAIL po aktualizaci nestartuje {kind} ({drawn:.2f})"
                print(f"OK  aktualizovaný disk startuje v {kind.upper()}")
                m.stop()
    if server:
        server.kill()
    print("INSTALL TEST PROŠEL")
finally:
    if machine and machine.process.poll() is None:
        try:
            machine.screenshot("99-end")
        except Exception:
            pass
        machine.stop()
    shutil.rmtree(work, ignore_errors=True)

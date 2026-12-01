#!/usr/bin/env bash
# Sestaví live ISO PolarisOS. Běží JEN v dočasném privilegovaném kontejneru archlinux
# (spouští ho build.ps1). /src = projekt (jen pro čtení), /out = výstup.
set -euo pipefail
[ -f /.dockerenv ] && [ "$(id -u)" = 0 ] || { echo "Spouštějte přes iso/build.ps1." >&2; exit 2; }

# uBlock Origin Lite (GPL-3.0): pevná verze s kontrolním součtem z oficiálního vydání.
UBOL_VERSION=2026.1127.1828
UBOL_SHA256=bb9a7ef1babbd981259ef59bd12015462edc32161e6caf05b3c35b42a33108ff
UBOL_URL="https://github.com/uBlockOrigin/uBOL-home/releases/download/$UBOL_VERSION/uBOLite_$UBOL_VERSION.chromium.zip"

step() { printf '\n=== %s\n' "$*"; }

step "nástroje pro sestavení"
pacman -Syu --noconfirm --needed archiso mkinitcpio base-devel meson ninja cmake pkgconf unzip curl \
    wlroots0.20 wlr-protocols wayland wayland-protocols libxkbcommon pixman libdrm cairo json-c \
    libxcb xcb-util-wm xorg-xwayland qt6-base qt6-declarative qt6-svg qt6-wayland layer-shell-qt python >/tmp/pacman.log \
    || { tail -30 /tmp/pacman.log; exit 1; }

step "uBlock Origin Lite $UBOL_VERSION"
curl -fsSL --proto '=https' --retry 6 --retry-delay 10 --retry-all-errors -o /tmp/ubol.zip "$UBOL_URL"
echo "$UBOL_SHA256  /tmp/ubol.zip" | sha256sum -c -
mkdir /tmp/ubol && unzip -q /tmp/ubol.zip -d /tmp/ubol

step "komponenty PolarisOS"
cp -r /src /tmp/tree
cd /tmp/tree
dest=/tmp/dest
quiet() { "$@" >/tmp/build.log 2>&1 || { tail -40 /tmp/build.log; exit 1; }; }
quiet meson setup /tmp/b-comp compositor --prefix=/usr --buildtype=release -Dtests=disabled
quiet env DESTDIR=$dest meson install -C /tmp/b-comp
quiet cmake -S shell -B /tmp/b-shell -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=/usr -DBUILD_TESTING=OFF
quiet cmake --build /tmp/b-shell
quiet env DESTDIR=$dest cmake --install /tmp/b-shell
quiet make -C webapps install DESTDIR=$dest UBOL=/tmp/ubol
quiet make -C inputd install DESTDIR=$dest
quiet make -C accounts install DESTDIR=$dest
quiet make -C media install DESTDIR=$dest

step "profil archiso"
releng=/usr/share/archiso/configs/releng
profile=/tmp/profile
mkdir -p $profile/airootfs/etc/mkinitcpio.conf.d
cp -r $releng/{efiboot,grub,syslinux,pacman.conf} $profile/
cp $releng/airootfs/etc/mkinitcpio.conf.d/archiso.conf $profile/airootfs/etc/mkinitcpio.conf.d/
cp $releng/airootfs/etc/{passwd,shadow} $profile/airootfs/etc/
sed -i 's|^root:x:0:0:root:/root:.*|root:x:0:0:root:/root:/usr/bin/bash|' $profile/airootfs/etc/passwd
cp /tmp/tree/iso/packages.x86_64 /tmp/tree/iso/profiledef.sh $profile/
cp -r /tmp/tree/iso/airootfs/. $profile/airootfs/
cp -r $dest/. $profile/airootfs/

rm -f $profile/efiboot/loader/entries/*speech*

# Názvy v zaváděcí nabídce
grep -rl 'Arch Linux' $profile/{efiboot,grub,syslinux} | xargs sed -i \
    -e 's/Arch Linux install medium/PolarisOS/g' -e 's/Arch Linux/PolarisOS/g'

# Parametry jádra:
#  cow_spacesize  zápisy živého systému (instalace aplikací, profily prohlížeče) jdou do
#                 RAM. Výchozích 256 MiB stačilo sotva na přihlášení; tmpfs se navíc může
#                 odkládat do zram.
#  copytoram=n    obraz se nekopíruje do RAM: start nečeká a 2 GB paměti zůstanou volné
#                 (médium musí zůstat zapojené)
#  quiet splash   startovní obrazovka s ukazatelem průběhu
params='cow_spacesize=75% copytoram=n quiet splash loglevel=3'
configs=$(grep -rl 'archisobasedir=' $profile/{efiboot,grub,syslinux})
sed -i "/archisobasedir=/s/archisobasedir=[^ ]*/& $params/" $configs
for file in $configs; do
    if grep 'archisobasedir=' "$file" | grep -qvF "$params"; then
        echo "chybí parametry jádra: $file" >&2; exit 1
    fi
done
# plymouth musí být v initramfs; ovladač obrazu jen pro Intel a virtuály (firmware ostatních
# je velký, ty použijí obraz od firmwaru počítače)
hooks=$profile/airootfs/etc/mkinitcpio.conf.d/archiso.conf
sed -i 's/^HOOKS=(base udev /&plymouth /' $hooks
grep -q '^HOOKS=(base udev plymouth ' $hooks || { echo "plymouth se nepřidal do initramfs" >&2; exit 1; }
echo 'MODULES+=(i915 virtio_gpu)' >>$hooks
theme=$profile/airootfs/usr/share/plymouth/themes/polaris
cp /tmp/tree/branding/out/logo-dark.png $theme/logo.png
python - "$theme" <<'PY'
import struct, sys, zlib
def png(name, rgb):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = (bytes(1) + bytes(rgb) * 4) * 4
    with open(f"{sys.argv[1]}/{name}.png", "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
png("track", (45, 50, 66))
png("fill", (79, 140, 255))
PY
# Steam je v repozitáři multilib
sed -i '/^#\[multilib\]/{s/^#//;n;s/^#//}' $profile/pacman.conf
grep -A1 '^\[multilib\]' $profile/pacman.conf | grep -q '^Include' \
    || { echo "multilib se nepodařilo zapnout" >&2; exit 1; }

# Služby (odkazy se vytvářejí tady, aby repozitář neobsahoval symlinky)
fs=$profile/airootfs
link() { mkdir -p "$(dirname "$fs/$2")"; ln -sf "$1" "$fs/$2"; }
units=/usr/lib/systemd/system
# Bez časového pásma se systemd-firstboot při startu ptá na klávesnici.
link /usr/share/zoneinfo/Europe/Prague  etc/localtime
link /dev/null                          etc/systemd/system/systemd-firstboot.service
# Live systém nesmí sám připojovat oddíly ani zapínat swap na discích počítače.
link /dev/null                          etc/systemd/system-generators/systemd-gpt-auto-generator
link $units/greetd.service            etc/systemd/system/display-manager.service
link $units/NetworkManager.service    etc/systemd/system/multi-user.target.wants/NetworkManager.service
link $units/bluetooth.service         etc/systemd/system/bluetooth.target.wants/bluetooth.service
link $units/bluetooth.service         etc/systemd/system/dbus-org.bluez.service
# účty: soket služby; konfiguraci greetd a zbytek si vyžádá drop-in greetd
link $units/polaris-accounts.socket  etc/systemd/system/sockets.target.wants/polaris-accounts.socket
link $units/graphical.target          etc/systemd/system/default.target
user=/usr/lib/systemd/user
link $user/pipewire.socket            etc/systemd/user/sockets.target.wants/pipewire.socket
link $user/pipewire-pulse.socket      etc/systemd/user/sockets.target.wants/pipewire-pulse.socket
link $user/wireplumber.service        etc/systemd/user/pipewire.service.wants/wireplumber.service
link $user/polaris-inputd.service     etc/systemd/user/default.target.wants/polaris-inputd.service
link $user/polaris-flathub.service    etc/systemd/user/default.target.wants/polaris-flathub.service

# mkarchiso nezachovává práva, spustitelné soubory se musí vyjmenovat
{
    echo 'file_permissions+=('
    (cd $fs && find . -type f -perm -u+x -printf '  ["/%P"]="0:0:755"\n')
    echo '  ["/usr/local/bin/polaris-session"]="0:0:755"'
    echo ')'
} >>$profile/profiledef.sh

step "mkarchiso"
mkarchiso -v -w /tmp/work -o /tmp/iso-out $profile >/tmp/mkarchiso.log 2>&1 \
    || { tail -60 /tmp/mkarchiso.log; exit 1; }

step "kontrola obsahu"
root=/tmp/work/x86_64/airootfs
for binary in polaris-compositor polarisctl polaris-shell polaris-keyboard; do
    missing=$(arch-chroot $root ldd /usr/bin/$binary | grep 'not found' || true)
    [ -z "$missing" ] || { echo "$binary: $missing"; exit 1; }
done
arch-chroot $root python -c 'import evdev, aiohttp'
arch-chroot $root env HOME=/tmp polaris-launch list --json | python -c 'import json,sys; print(len(json.load(sys.stdin)), "aplikací")'
test -x $root/usr/local/bin/polaris-session
# účty a přihlášení (docs/ACCOUNTS.md, kapitola 10)
test -f $root/etc/pam.d/polaris-login
test -f $root/usr/lib/systemd/system/polaris-accounts.socket
test -f $root/usr/lib/systemd/system/greetd.service.d/50-polaris-accounts.conf
test -L $root/etc/systemd/system/sockets.target.wants/polaris-accounts.socket
test -f $root/usr/share/wayland-sessions/polaris.desktop
test -f $root/usr/share/polkit-1/rules.d/51-polaris-accounts.rules
for program in usr/bin/polaris-accounts usr/bin/polaris-greet usr/bin/polaris-session-run \
    usr/bin/polaris-session-ctl usr/bin/polaris-greeter-session usr/bin/polaris-media \
    usr/lib/polaris/accounts/polaris-accountsd usr/lib/polaris/accounts/polaris-pam \
    usr/lib/polaris/accounts/polaris-greetd-config; do
    test -x $root/$program || { echo "chybí nebo není spustitelný: $program"; exit 1; }
done
# nic ze starého živého uživatele nesmí zůstat
for old in etc/greetd/polaris.toml etc/systemd/system/greetd.service.d/polaris.conf \
    etc/systemd/system/polaris-live-user.service usr/share/polkit-1/rules.d/50-polaris.rules; do
    test ! -e $root/$old || { echo "zůstal starý soubor: $old"; exit 1; }
done
# uživatel greeter a skupiny účtů vzniknou ze sysusers.d (hák pacmanu, jinak při startu);
# kontrola jen v pracovním stromu ověří, že definice jsou platné
arch-chroot $root systemd-sysusers
arch-chroot $root getent passwd greeter >/dev/null
for group in polaris-users polaris-admin polaris-child; do
    arch-chroot $root getent group $group >/dev/null
done
arch-chroot $root env HOME=/tmp polaris-media continue --json --no-refresh \
    | python -c 'import json,sys; assert json.load(sys.stdin)["items"] == []'
arch-chroot $root python -I -c 'import sys; sys.path.insert(0, "/usr/lib/polaris/accounts"); import polaris_accounts.daemon'
test -f $root/usr/lib/qt6/qml/QtQuick/Effects/qmldir
test -x $root/usr/bin/wtype
test -f $root/usr/share/polaris/webapps/ubol/manifest.json

test -f $root/etc/systemd/zram-generator.conf
test -x $root/usr/lib/systemd/system-generators/zram-generator
test -x $root/usr/bin/steam
# tmavý režim: výchozí hodnota se přeložila a portál ji aplikacím předá
arch-chroot $root gsettings get org.gnome.desktop.interface color-scheme | grep -q prefer-dark
test -x $root/usr/lib/xdg-desktop-portal-gtk
lsinitcpio /tmp/work/iso/arch/boot/x86_64/initramfs-linux.img >/tmp/initramfs.txt
grep -q 'plymouth/themes/polaris/polaris.script' /tmp/initramfs.txt \
    || { echo "startovní obrazovka není v initramfs" >&2; exit 1; }

name=$(cd /tmp/iso-out && ls *.iso)
# GitHub přijme jako soubor vydání jen necelé 2 GiB
[ "$(stat -c %s /tmp/iso-out/"$name")" -lt 2147483648 ] || echo "POZOR: ISO má přes 2 GiB"
cp /tmp/iso-out/"$name" /out/
(cd /out && sha256sum "$name" >"$name.sha256")
step "hotovo: $name ($(du -h /out/"$name" | cut -f1))"

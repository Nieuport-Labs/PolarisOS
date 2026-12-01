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
pacman -Syu --noconfirm --needed archiso base-devel meson ninja cmake pkgconf unzip curl \
    wlroots0.20 wlr-protocols wayland wayland-protocols libxkbcommon pixman libdrm cairo json-c \
    libxcb xcb-util-wm xorg-xwayland qt6-base qt6-declarative qt6-svg qt6-wayland layer-shell-qt python >/tmp/pacman.log \
    || { tail -30 /tmp/pacman.log; exit 1; }

step "uBlock Origin Lite $UBOL_VERSION"
curl -fsSL --proto '=https' -o /tmp/ubol.zip "$UBOL_URL"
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

# Služby (odkazy se vytvářejí tady, aby repozitář neobsahoval symlinky)
fs=$profile/airootfs
link() { mkdir -p "$(dirname "$fs/$2")"; ln -sf "$1" "$fs/$2"; }
units=/usr/lib/systemd/system
# Bez časového pásma se systemd-firstboot při startu ptá na klávesnici.
link /usr/share/zoneinfo/Europe/Prague  etc/localtime
link /dev/null                          etc/systemd/system/systemd-firstboot.service
link $units/greetd.service            etc/systemd/system/display-manager.service
link $units/NetworkManager.service    etc/systemd/system/multi-user.target.wants/NetworkManager.service
link $units/bluetooth.service         etc/systemd/system/bluetooth.target.wants/bluetooth.service
link $units/bluetooth.service         etc/systemd/system/dbus-org.bluez.service
link /etc/systemd/system/polaris-live-user.service etc/systemd/system/multi-user.target.wants/polaris-live-user.service
link $units/graphical.target          etc/systemd/system/default.target
user=/usr/lib/systemd/user
link $user/pipewire.socket            etc/systemd/user/sockets.target.wants/pipewire.socket
link $user/pipewire-pulse.socket      etc/systemd/user/sockets.target.wants/pipewire-pulse.socket
link $user/wireplumber.service        etc/systemd/user/pipewire.service.wants/wireplumber.service
link $user/polaris-inputd.service     etc/systemd/user/default.target.wants/polaris-inputd.service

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
test -x $root/usr/bin/wtype
test -f $root/usr/share/polaris/webapps/ubol/manifest.json

name=$(cd /tmp/iso-out && ls *.iso)
cp /tmp/iso-out/"$name" /out/
(cd /out && sha256sum "$name" >"$name.sha256")
step "hotovo: $name ($(du -h /out/"$name" | cut -f1))"

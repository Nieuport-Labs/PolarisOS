#!/usr/bin/env bash
# Pro zkoušku aktualizace: z balíčku v /out/repo udělá "novější vydání" 0.4.1 do
# /out/repo-test. Běží v dočasném kontejneru archlinux (viz test-install.py).
#   make-test-update.sh <den archivu pro nové vydání, RRRR/MM/DD>
set -euo pipefail
[ -f /.dockerenv ] && [ "$(id -u)" = 0 ] || { echo "Jen v kontejneru." >&2; exit 2; }
snapshot=$1
pacman -Sy --noconfirm --needed base-devel >/dev/null 2>&1
umask 022
work=$(mktemp -d /tmp/upd.XXXXXX)  # zmizí s kontejnerem
chmod 755 $work
mkdir $work/files $work/pkg
mkdir /out/repo-test  # musí být nová: nic se nepřepisuje
old=$(ls /out/repo/polaris-*.pkg.tar.zst)
# popis balíčku zvlášť, mezi soubory nového vydání nepatří
bsdtar -xOf "$old" .PKGINFO >$work/PKGINFO
bsdtar -xpf "$old" -C $work/files --exclude .PKGINFO --exclude .BUILDINFO --exclude .MTREE
depends=$(sed -n 's/^depend = //p' $work/PKGINFO | tr '\n' ' ')
backup=$(sed -n "s/^backup = \(.*\)/'\1'/p" $work/PKGINFO | tr '\n' ' ')
echo 0.4.1 >$work/files/usr/share/polaris/update-marker
printf '{"version": "0.4.1", "snapshot": "%s"}\n' "$snapshot" >$work/files/usr/share/polaris/release.json
cat >$work/pkg/PKGBUILD <<PKG
pkgname=polaris
pkgver=0.4.1
pkgrel=1
arch=(x86_64)
options=(!strip !debug)
depends=($depends)
backup=($backup)
package() { cp -a --no-preserve=ownership $work/files/. "\$pkgdir/"; }
PKG
chown -R nobody: $work/pkg
mkdir -p $work/repo && chown nobody: $work/repo
(cd $work/pkg && runuser -u nobody -- env HOME=$work/pkg PKGDEST=$work/repo makepkg --nodeps --force >/dev/null)
(cd $work/repo && repo-add polaris.db.tar.zst polaris-*.pkg.tar.zst >/dev/null)
cp $work/files/usr/share/polaris/release.json $work/repo/polaris-release.json
cp $work/repo/polaris-*.pkg.tar.zst $work/repo/polaris-release.json /out/repo-test/
cp -L $work/repo/polaris.db $work/repo/polaris.files /out/repo-test/
ls -l /out/repo-test

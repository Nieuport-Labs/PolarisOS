#!/bin/sh
# Integrační test: všechny části nainstalované do čistého systému běží spolu.
# Spouští se v DOČASNÉM kontejneru polaris-dev jako root (instaluje do /):
#   MSYS_NO_PATHCONV=1 docker run --rm --user root --shm-size=1g \
#     -v "$(cygpath -w "$PWD"):/src:ro" -v "<složka pro snímky>:/out" polaris-dev \
#     sh /src/tests/integration/run.sh
set -eu
[ "$(id -u)" = 0 ] && [ -f /.dockerenv ] || { echo "Spouštět jen v dočasném kontejneru."; exit 2; }
pacman -Sy --noconfirm --needed greetd >/tmp/pacman.log 2>&1 || { tail -20 /tmp/pacman.log; exit 1; }
cp -r /src /tmp/tree
cd /tmp/tree

build() { "$@" > /tmp/build.log 2>&1 || { tail -40 /tmp/build.log; exit 1; }; }
build meson setup /tmp/b-comp compositor --prefix=/usr --buildtype=release -Dtests=disabled
build meson install -C /tmp/b-comp
build cmake -S shell -B /tmp/b-shell -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr -DBUILD_TESTING=OFF
build cmake --build /tmp/b-shell
build cmake --install /tmp/b-shell
# virtuální myš z testů compositoru (neinstaluje se)
build meson setup /tmp/b-vptr compositor -Dtests=enabled
build ninja -C /tmp/b-vptr tests/vptr
build make -C webapps install
build make -C inputd install
build make -C accounts install DESTDIR= PREFIX=/usr
build make -C media install
systemd-sysusers greetd.conf polaris-accounts.conf
systemd-tmpfiles --create polaris-accounts.conf
echo "nainstalováno"

mkdir -p /out
chown dev /out || true
su dev -s /bin/sh -c 'python /tmp/tree/tests/integration/check.py /out'
# login screen, first account, session and media server (needs root for greetd and useradd)
timeout 600 python -u /tmp/tree/tests/integration/greeter.py /out

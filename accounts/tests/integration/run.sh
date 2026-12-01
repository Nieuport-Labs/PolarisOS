#!/bin/sh
# Real useradd/userdel, PAM and greetd. CHANGES THE SYSTEM IT RUNS ON, so it only
# runs as root inside a throw-away container. From the project root (Git Bash):
#
#   MSYS_NO_PATHCONV=1 docker run --rm --user root -v "$(cygpath -w "$PWD"):/src:ro" \
#       polaris-dev sh /src/accounts/tests/integration/run.sh
set -eu
[ -f /.dockerenv ] && [ "$(id -u)" = 0 ] || {
    echo "Jen jako root v dočasném kontejneru." >&2
    exit 2
}

pacman -Sy --noconfirm --needed greetd >/tmp/pacman.log 2>&1 || { tail -20 /tmp/pacman.log; exit 1; }
cp -r /src/accounts /tmp/accounts
make -C /tmp/accounts install DESTDIR= PREFIX=/usr >/tmp/install.log || { cat /tmp/install.log; exit 1; }
systemd-sysusers greetd.conf polaris-accounts.conf
systemd-tmpfiles --create polaris-accounts.conf
systemd-analyze verify /usr/lib/systemd/system/polaris-accounts.socket \
    /usr/lib/systemd/system/polaris-accounts.service \
    /usr/lib/systemd/system/polaris-greetd-config.service 2>&1 | grep -i polaris || echo "systemd-analyze verify: bez hlášek"
exec timeout 400 python -I -u /tmp/accounts/tests/integration/driver.py

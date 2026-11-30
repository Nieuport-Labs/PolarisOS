# Vývojové prostředí Polaris TV (cílem je Arch/CachyOS)
FROM archlinux:latest
RUN pacman -Syu --noconfirm --needed \
    base-devel meson ninja cmake pkgconf git \
    wlroots0.20 wlr-protocols wayland wayland-protocols libxkbcommon pixman cairo libinput seatd xorg-xwayland \
    qt6-base qt6-declarative qt6-wayland qt6-svg qt6-websockets layer-shell-qt \
    grim wtype jq foot imagemagick xorg-xeyes socat \
    python python-pytest python-aiohttp python-evdev python-websockets \
    libcec nodejs npm chromium \
    noto-fonts ttf-dejavu mesa
RUN useradd -m dev
USER dev
WORKDIR /src

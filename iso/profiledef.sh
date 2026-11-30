#!/usr/bin/env bash
# shellcheck disable=SC2034
iso_name="polarisos"
iso_label="POLARIS_$(date +%Y%m)"
iso_publisher="Nieuport Labs"
iso_application="PolarisOS Live"
iso_version="$(date +%Y.%m.%d)"
install_dir="arch"
bootmodes=('bios.syslinux' 'uefi.systemd-boot')
pacman_conf="pacman.conf"
airootfs_image_type="squashfs"
airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '15' '-b' '1M')
file_permissions=(
  ["/etc/shadow"]="0:0:400"
  ["/root"]="0:0:750"
)

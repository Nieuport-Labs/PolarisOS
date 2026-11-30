#!/bin/sh
# Spustí ISO PolarisOS v QEMU s oknem (Linux nebo WSL2 se zobrazením WSLg).
# Potřebuje: qemu-system-x86 (startuje přes BIOS).
set -eu
iso=${1:-$(ls -t "$(dirname "$0")"/out/*.iso | head -1)}
accel="-accel tcg"
[ -w /dev/kvm ] && accel="-enable-kvm -cpu host"
exec qemu-system-x86_64 $accel -m 4096 -smp 4 -cdrom "$iso" -boot d \
    -vga none -device virtio-vga,xres=1920,yres=1080 -display gtk,zoom-to-fit=on \
    -nic user,model=virtio-net-pci -device qemu-xhci -device usb-tablet \
    -audiodev pa,id=snd -device intel-hda -device hda-output,audiodev=snd

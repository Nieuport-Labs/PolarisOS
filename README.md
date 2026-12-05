<p align="center"><img src="branding/out/banner.png" alt="PolarisOS" width="720"></p>

# PolarisOS

A lightweight, TV-first Linux system based on Arch Linux: it boots straight into a living-room interface with your streaming services.

> [!WARNING]
> **Very early, pre-alpha.** Try it **from a USB stick or in a virtual machine**. The installer **erases the whole disk** and has only
> been tried in virtual machines. Use it at your own risk.

<p align="center"><img src="shell/screenshots/home-scrolled-1920x1080.png" alt="Home screen (sample data)" width="720"></p>

## What it does
- **Overscan crop:** the whole picture, including the browser and video, shrinks inwards by any number of pixels on each side, for TVs that cut off the edges. The surround can be black, a colour or blurred.
- Full-screen home with "continue watching" from Jellyfin, Emby and Plex (not yet tested against real servers).
- Accounts with a PIN, a first-run wizard and a session picker.
- Streaming services open as web apps in Chromium with an ad blocker you can turn off. Whether protected video plays, and in what resolution, is **not verified**.
- Steam is included. Brave can be downloaded from the settings (recommended for Netflix and similar).
- An installer and system updates which keep your files, accounts and settings.
- A terminal.
- Flatpak with Flathub; compressed swap in RAM (zram) for weaker devices.
- A settings page with processor load, memory, swap and disk space.
- Leave any app with just a mouse (hot corner) and type into it with an on-screen keyboard.
- Keyboard, air mouse, gamepad and phone remote; TV remote over HDMI-CEC as an experimental option.
- Your own apps as packages, see [docs/PLUGINS.md](docs/PLUGINS.md) (Czech).

## Try it
1. Download the ISO from [Releases](../../releases) and compare its SHA-256 checksum.
2. **Virtual machine:** 4 GB RAM, 4 CPUs, boot the ISO as a CD. Video is slow, because the screen is drawn by the CPU.
3. **USB stick** (at least 4 GB, it will be erased): write it with Rufus (DD mode) or balenaEtcher, disable Secure Boot and boot from the stick.

### Install to a disk
In the running live system open **Settings → Install PolarisOS**, pick a disk and confirm. **Everything on that disk
is erased**; installing next to another system is not possible yet. Afterwards restart, remove the stick and create
an account. Updates are under **Settings → Updates** ([how they work](updater/README.md), Czech).

Until it is installed nothing is saved: after a restart the accounts, settings and installed applications are gone. Everything you install
lives in memory, so 8 GB of RAM or more is advisable for Steam or large Flatpaks. Keep the USB stick plugged in.

### Known limitations
- No dual boot and no manual partitioning; Secure Boot has to be off.
- Update packages are not signed yet: they are trusted because they come over HTTPS from this repository.
- The keyboard layout is fixed to **Czech** (switch the interface language to English in the first-run wizard).
- Signing in to Steam, Netflix and other services has not been tested.
- NVIDIA runs on the open-source driver only.
- The live image has a `root` account without a password on the local console (no SSH).

Feedback and bug reports are welcome in [Issues](../../issues): please include your hardware, how you booted it and what you saw.

## Repository layout
| Directory | Contents |
|---|---|
| `compositor/` | Wayland compositor with the overscan crop (C, wlroots) |
| `shell/` | TV interface (Qt6/QML) |
| `webapps/` | app launcher and service catalog |
| `inputd/` | gamepad, phone remote, CEC |
| `accounts/` | accounts and login |
| `media/` | continue watching from media servers |
| `installer/` | installing to a disk |
| `updater/` | updates of an installed system |
| `iso/` | live image ([build instructions](iso/README.md), Czech) |
| `branding/` | logo and artwork |
| `design/` | clickable interface mockups |
| `docs/` | [roadmap](docs/ROADMAP.md), [status](docs/STATUS.md), interfaces (Czech) |

## Licence
Copyright © 2026 Nieuport Labs. PolarisOS is free software under the [GNU General Public License v3.0](LICENSE), without any warranty.

The licence does not cover third-party service names and logos (`design/logos/`, `webapps/apps/*/logo.svg`). They are trademarks of their owners, shown only to identify the services; the Jellyfin banner is CC BY-SA 4.0 by the Jellyfin project. PolarisOS is not affiliated with or endorsed by any of them. The ISO contains third-party software under its own licences.

<sub>Built with &lt;3 by Nieuport Labs, with a lot of help from Claude (AI).</sub>

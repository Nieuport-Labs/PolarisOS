# PolarisOS compositor

`polaris-compositor` (C, wlroots 0.20) and `polarisctl`. The binding contract with
the other components (config file, IPC, global keys) is `../docs/INTERFACES.md`.

## Build and install

Needs: meson, wlroots 0.20, wayland, wayland-protocols, wlr-protocols, libxkbcommon,
pixman, libdrm, cairo, json-c, libxcb, xcb-util-wm, xorg-xwayland. At run time
`wpctl` (WirePlumber) for the volume keys and an Xcursor theme for the pointer.

```sh
meson setup /tmp/build compositor --prefix=/usr --buildtype=release -Dtests=disabled
ninja -C /tmp/build
DESTDIR=/path/to/root meson install -C /tmp/build
```

## Run

```sh
polaris-compositor [--config PATH] [--mode WxH[@Hz]] [--debug] -- polaris-shell
```

* The compositor **exits when the shell command exits**, with its exit status (128 +
  signal if it was killed, 127 if it could not be started). It does not restart the
  shell: whatever starts the session (systemd unit, display manager autologin) should
  restart the whole session. On SIGTERM/SIGINT it stops the shell and exits with 0.
* The shell is started once Xwayland is ready (10 s at most) and gets
  `WAYLAND_DISPLAY`, `DISPLAY`, `POLARIS_SOCKET`, `XDG_CURRENT_DESKTOP=Polaris`.
* `device.json` (`$POLARIS_DEVICE_CONFIG`, default `/var/lib/polaris/device.json`) is
  read at start as well; its `overscan` and `surround` sections replace those of the
  config file as a whole.
* The config file is only read, at start. Saving is the shell's job; it applies
  changes over IPC.
* Keyboard layout comes from `XKB_DEFAULT_LAYOUT` etc. (e.g. `cz`); cursor from
  `XCURSOR_THEME` / `XCURSOR_SIZE`. `POLARIS_CURSOR_TIMEOUT` is the idle time in ms
  before the pointer hides again (default 5000, 0 = never).
* One screen is used. Further outputs stay disabled until the used one is unplugged.

### Try it nested in a desktop session

Inside any Wayland (or X11) session wlroots opens the compositor as a window:

```sh
mkdir -p /tmp/polaris-try/polaris
echo '{"overscan":{"top":40,"right":60,"bottom":30,"left":50},
       "surround":{"mode":"color","color":"#2a1d14"}}' > /tmp/polaris-try/polaris/config.json
XDG_CONFIG_HOME=/tmp/polaris-try /tmp/build/polaris-compositor -- foot -a polaris-shell
# in that terminal:
/tmp/build/polarisctl set_calibration enabled=true
/tmp/build/polarisctl set_overscan top=80 left=120
```

Resizing the nested window behaves like a screen mode change. The host desktop may
swallow `Super` shortcuts before the nested compositor sees them.

## How the overscan crop works

Client coordinates start at the top left corner of the visible ("inner") rectangle.

1. The physical output sits at `(-left, -top)` in the output layout, so the ordinary
   scene render pass places client pixels 1:1 on the panel. No scaling, no extra
   buffer, no extra pass.
2. Clients are told the screen has the inner size: an extra `wl_output.mode` + `done`
   after the one wlroots sends, and an own `zxdg_output_manager_v1`. Xwayland takes
   its screen size from that.
3. Every window is configured to the inner size; fullscreen requests are granted with
   that same size.
4. The surround is drawn **above** all client content (cursor included), so a client
   that ignores its size, an X override-redirect window or a stubborn popup is cut off
   at the edge. The pointer is confined to the rectangle.
5. Screenshots: a client that binds the screencopy manager before the output (grim does)
   is told the physical size, so `grim` captures what the panel shows, surround included.

`blur` loads the PNG once per image/output size, blurs it into a texture of 1/8 of the
output size and shows that. `set_surround` reloads the file, `set_overscan` does not.

## Window behaviour

* Main windows fill the inner area (state "maximized"; "fullscreen" is reported only
  while the client asks for it, so a browser can tell the two apart). Windows with a
  parent (and X dialogs/modals/splashes) are centred above it and not listed.
* Only the active application is shown; hidden ones are `suspended`.
* A new application comes to the front; closing it returns to the previously used one.
* Layer shell is supported inside the inner area; exclusive zones do not shrink
  application windows. A surface with keyboard interactivity "none" (the
  on-screen keyboard) can be clicked without taking the keyboard from the
  application. Whatever sticks out of the visible area is covered by the surround.
* The pointer does not hide on key presses while it rests on a layer surface, so
  that it stays put while typing on the on-screen keyboard.
* Touch screens: no `wl_touch`; the first finger moves the pointer and holds the
  left button. Touch coordinates span the whole panel and are shifted by the crop.

## Hot corner

`ui.hotCorner` in the config (`top-left` by default, `top-right`, `off`) or
`set_hot_corner` at run time. See "Aktivní roh" in INTERFACES.md for the rules. A
quarter circle drawn by the compositor grows from the corner while the pointer
rests there. `POLARIS_HOT_CORNER_MS` changes the dwell time (default 900, used by
the tests).

## IPC notes

Beyond the table in INTERFACES.md:

* `get_state` also returns `inner {width,height}`; `output` is the physical size
  (0×0 while no screen is connected).
* `overscan` is in the reply of `set_overscan` and in `get_state` after clamping; the
  requested values are kept and applied again when a larger screen appears. Omitted
  sides keep their value.
* The `state` event carries `output`, `inner`, `overscan`, `surround`, `calibration`
  and is also sent after `set_calibration`.
* A subscribed connection that also sends commands can receive the resulting event
  before the reply (replies have `ok`, events have `event`).
* `polarisctl <cmd> [key=value ...]`: exit 0 ok, 1 refused, 2 usage/connection error.
  `polarisctl subscribe` prints events until the compositor exits.
* Menu keys are the keysyms `Menu` (evdev `KEY_COMPOSE`) and `XF86MenuKB`
  (`KEY_MENU`); there is no keysym literally called `XF86Menu`.
* With `POLARIS_DEBUG_IPC` set (tests only): `debug_output_remove` and
  `debug_output_add width height` (headless backend).

## Test

In the `polaris-dev` image, from Git Bash in the repository root:

```sh
MSYS_NO_PATHCONV=1 docker run --rm -v "$(cygpath -w "$PWD/compositor"):/src" polaris-dev \
  sh -c 'cd /tmp && sh /src/tests/run.sh -q'
# with AddressSanitizer + UBSan:  SANITIZE=1 BUILD=/tmp/asan sh /src/tests/run.sh -q
```

The tests start the real compositor headless (pixman) with a scriptable Wayland client,
a virtual pointer driver, an xcb client, `wtype`, foot, xeyes and Chromium (Wayland and
X11), and check `grim` screenshots pixel by pixel.

## Not verified / known limits

* Nothing has run on real DRM/KMS hardware: Intel (Skylake), AMD, NVIDIA, GLES/Vulkan
  rendering, mode selection, hotplug of a real connector, VT switching, libinput
  devices, suspend/GPU reset recovery, explicit sync. Nested mode is tested only with
  PolarisOS itself as the host (headless, pixman), not on a real desktop.
* Holding a volume key gives one step per key press event; the compositor does not
  repeat it.
* Direct scanout is left to the wlroots scene graph and is **not** verified. It can only
  happen with the pointer hidden and a black surround (or no margins); with margins the
  driver must also accept a primary plane smaller than the screen, otherwise the frame
  is composited as usual. A colour or image surround always composites.
* The pointer is drawn in software (to keep it inside the rectangle), so moving it
  costs a repaint of the damaged area.
* On binding `wl_output` a client first receives the physical mode and, in the same
  batch, the inner one. A client that only evaluates the first `done` would see the
  physical size. The tested ones (Chromium, foot, Xwayland) do not.
* A capture tool that binds the output before the screencopy manager would be told the
  inner size. Any client can use screencopy and virtual input; there is no sandboxing.
* No fractional scaling / output scale (scale is 1), no idle/DPMS handling, no
  xdg-activation, pointer constraints, `wl_touch` or tablet support. The touch
  to pointer translation is **not tested at all**: the headless backend has no
  touch devices.
* A game that grabs the pointer cannot be confined (no pointer constraints), so the
  hot corner stays reachable. Should that protocol be added, the corner must keep
  working with a locked pointer.

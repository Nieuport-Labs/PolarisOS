project('polaris-compositor', 'c',
  version: '0.5.0',
  default_options: ['c_std=c11', 'warning_level=2', 'buildtype=debugoptimized'],
)

cc = meson.get_compiler('c')

add_project_arguments(
  '-DWLR_USE_UNSTABLE',
  '-D_GNU_SOURCE',
  '-DPOLARIS_VERSION="@0@"'.format(meson.project_version()),
  '-Wno-unused-parameter',
  language: 'c',
)

wlroots = dependency('wlroots-0.20')
wayland_server = dependency('wayland-server')
xkbcommon = dependency('xkbcommon')
pixman = dependency('pixman-1')
libdrm = dependency('libdrm').partial_dependency(compile_args: true, includes: true)
cairo = dependency('cairo')
jsonc = dependency('json-c')
xcb = dependency('xcb')
xcb_icccm = dependency('xcb-icccm')
math = cc.find_library('m', required: false)

wl_protocols_dir = dependency('wayland-protocols').get_variable('pkgdatadir')
wlr_protocols_dir = dependency('wlr-protocols').get_variable('pkgdatadir')
wayland_scanner = find_program('wayland-scanner')

xdg_shell_xml = wl_protocols_dir / 'stable/xdg-shell/xdg-shell.xml'
xdg_output_xml = wl_protocols_dir / 'unstable/xdg-output/xdg-output-unstable-v1.xml'
cursor_shape_xml = wl_protocols_dir / 'staging/cursor-shape/cursor-shape-v1.xml'
tablet_xml = wl_protocols_dir / 'stable/tablet/tablet-v2.xml'
layer_shell_xml = wlr_protocols_dir / 'unstable/wlr-layer-shell-unstable-v1.xml'
virtual_pointer_xml = wlr_protocols_dir / 'unstable/wlr-virtual-pointer-unstable-v1.xml'

server_header = generator(wayland_scanner,
  output: '@BASENAME@-protocol.h',
  arguments: ['server-header', '@INPUT@', '@OUTPUT@'])
private_code = generator(wayland_scanner,
  output: '@BASENAME@-protocol.c',
  arguments: ['private-code', '@INPUT@', '@OUTPUT@'])

# wlroots public headers include these generated server headers.
server_protocol_headers = server_header.process(
  xdg_shell_xml, xdg_output_xml, cursor_shape_xml, layer_shell_xml)
# xdg-shell and cursor-shape marshalling code is part of libwlroots, but the
# interface symbols are private there, so generate what we reference ourselves.
server_protocol_code = private_code.process(xdg_output_xml)

executable('polaris-compositor',
  'src/main.c',
  'src/config.c',
  'src/output.c',
  'src/decor.c',
  'src/window.c',
  'src/layer.c',
  'src/hotcorner.c',
  'src/osd.c',
  'src/xwayland.c',
  'src/input.c',
  'src/ipc.c',
  server_protocol_headers,
  server_protocol_code,
  dependencies: [wlroots, wayland_server, xkbcommon, pixman, libdrm, cairo, jsonc,
    xcb, xcb_icccm, math],
  install: true,
)

executable('polarisctl',
  'src/polarisctl.c',
  dependencies: [jsonc],
  install: true,
)

subdir('tests')

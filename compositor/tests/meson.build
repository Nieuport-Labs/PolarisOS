# Test clients, only built when the client library is there. They are never installed.
wayland_client = dependency('wayland-client', required: get_option('tests'))
if wayland_client.found()
  client_header = generator(wayland_scanner,
    output: '@BASENAME@-client-protocol.h',
    arguments: ['client-header', '@INPUT@', '@OUTPUT@'])

  testclient = executable('testclient', 'testclient.c',
    client_header.process(xdg_shell_xml, xdg_output_xml, layer_shell_xml),
    private_code.process(xdg_shell_xml, xdg_output_xml, layer_shell_xml),
    dependencies: [wayland_client, xkbcommon],
  )
  vptr = executable('vptr', 'vptr.c',
    client_header.process(virtual_pointer_xml),
    private_code.process(virtual_pointer_xml),
    dependencies: [wayland_client],
  )
  xclient = executable('xclient', 'xclient.c', dependencies: [xcb])

  pytest = find_program('pytest', required: false)
  if pytest.found()
    test('e2e', pytest,
      args: ['-p', 'no:cacheprovider', '-q', meson.current_source_dir()],
      env: ['POLARIS_BUILD=' + meson.project_build_root(), 'PYTHONDONTWRITEBYTECODE=1'],
      depends: [testclient, vptr, xclient],
      timeout: 600,
    )
  endif
endif


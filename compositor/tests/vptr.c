/* Virtual pointer driver for the tests.
 * usage: vptr [abs X Y W H | move DX DY | click | press | release | sleep MS]... */
#include <linux/input-event-codes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <wayland-client.h>

#include "wlr-virtual-pointer-unstable-v1-client-protocol.h"

static struct zwlr_virtual_pointer_manager_v1 *manager;

static void global(void *data, struct wl_registry *registry, uint32_t name,
		const char *interface, uint32_t version) {
	if (!strcmp(interface, zwlr_virtual_pointer_manager_v1_interface.name)) {
		manager = wl_registry_bind(registry, name,
			&zwlr_virtual_pointer_manager_v1_interface, 1);
	}
}

static void global_remove(void *data, struct wl_registry *registry, uint32_t name) {
}

static const struct wl_registry_listener listener = { global, global_remove };

int main(int argc, char *argv[]) {
	struct wl_display *display = wl_display_connect(NULL);
	if (!display) {
		return 1;
	}
	struct wl_registry *registry = wl_display_get_registry(display);
	wl_registry_add_listener(registry, &listener, NULL);
	wl_display_roundtrip(display);
	if (!manager) {
		fprintf(stderr, "no virtual pointer protocol\n");
		return 1;
	}
	struct zwlr_virtual_pointer_v1 *pointer =
		zwlr_virtual_pointer_manager_v1_create_virtual_pointer(manager, NULL);
	uint32_t time = 1;
	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "abs") && i + 4 < argc) {
			zwlr_virtual_pointer_v1_motion_absolute(pointer, time++,
				atoi(argv[i + 1]), atoi(argv[i + 2]),
				atoi(argv[i + 3]), atoi(argv[i + 4]));
			i += 4;
		} else if (!strcmp(argv[i], "move") && i + 2 < argc) {
			zwlr_virtual_pointer_v1_motion(pointer, time++,
				wl_fixed_from_int(atoi(argv[i + 1])),
				wl_fixed_from_int(atoi(argv[i + 2])));
			i += 2;
		} else if (!strcmp(argv[i], "click")) {
			zwlr_virtual_pointer_v1_button(pointer, time++, BTN_LEFT, 1);
			zwlr_virtual_pointer_v1_frame(pointer);
			zwlr_virtual_pointer_v1_button(pointer, time++, BTN_LEFT, 0);
		} else if (!strcmp(argv[i], "press") || !strcmp(argv[i], "release")) {
			zwlr_virtual_pointer_v1_button(pointer, time++, BTN_LEFT,
				argv[i][0] == 'p');
		} else if (!strcmp(argv[i], "sleep") && i + 1 < argc) {
			wl_display_roundtrip(display);
			usleep(atoi(argv[++i]) * 1000);
			continue;
		} else {
			fprintf(stderr, "bad command %s\n", argv[i]);
			return 2;
		}
		zwlr_virtual_pointer_v1_frame(pointer);
		wl_display_roundtrip(display);
	}
	zwlr_virtual_pointer_v1_destroy(pointer);
	wl_display_roundtrip(display);
	wl_display_disconnect(display);
	return 0;
}

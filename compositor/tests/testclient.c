/*
 * Small scriptable Wayland client for the end-to-end tests. Every surface is a
 * solid colour with a 4 px white frame at the edge of its buffer, so that a
 * screenshot shows exactly where a surface begins and ends. Everything the
 * compositor tells it is printed to stdout, one event per line.
 */
#include <getopt.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>

#include "wlr-layer-shell-unstable-v1-client-protocol.h"
#include "xdg-output-unstable-v1-client-protocol.h"
#include "xdg-shell-client-protocol.h"

#define FRAME 4

struct window {
	const char *name;
	struct wl_surface *surface;
	struct xdg_surface *xdg_surface;
	struct xdg_toplevel *toplevel;
	struct xdg_popup *popup;
	struct zwlr_layer_surface_v1 *layer;
	uint32_t color;
	int width, height;     /* size to draw */
	int pref_width, pref_height;
	bool mapped;
};

static struct wl_compositor *compositor;
static struct wl_shm *shm;
static struct wl_seat *seat;
static struct wl_output *output;
static struct wl_pointer *pointer;
static struct wl_keyboard *keyboard;
static struct xdg_wm_base *wm_base;
static struct zxdg_output_manager_v1 *output_manager;
static struct zwlr_layer_shell_v1 *layer_shell;
static struct wl_registry *the_registry;
static uint32_t output_name;
static struct xkb_context *xkb;
static struct xkb_keymap *keymap;
static struct xkb_state *key_state;
static bool running = true;

static struct window windows[4] = {
	{ .name = "main" }, { .name = "dialog" }, { .name = "popup" }, { .name = "layer" },
};
static struct window *const main_window = &windows[0];
static struct window *const dialog = &windows[1];
static struct window *const popup = &windows[2];
static struct window *const layer = &windows[3];

static const char *app_id = "testclient";
static const char *title = "test";
static int oversize;
static bool want_fullscreen, want_dialog, want_popup, popup_adjust, want_layer;
static int popup_x, popup_y;
static uint32_t cursor_color;
static bool want_cursor;

static const char *name_of(struct wl_surface *surface) {
	for (int i = 0; i < 4; i++) {
		if (windows[i].surface == surface) {
			return windows[i].name;
		}
	}
	return "other";
}

static void buffer_release(void *data, struct wl_buffer *buffer) {
	wl_buffer_destroy(buffer);
}

static const struct wl_buffer_listener buffer_listener = { buffer_release };

static struct wl_buffer *make_buffer(int width, int height, uint32_t color) {
	int stride = width * 4;
	size_t size = (size_t)stride * height;
	int fd = memfd_create("testclient", MFD_CLOEXEC);
	if (fd < 0 || ftruncate(fd, size) < 0) {
		perror("memfd");
		exit(1);
	}
	uint32_t *pixels = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	if (pixels == MAP_FAILED) {
		perror("mmap");
		exit(1);
	}
	for (int y = 0; y < height; y++) {
		for (int x = 0; x < width; x++) {
			bool frame = x < FRAME || y < FRAME || x >= width - FRAME ||
				y >= height - FRAME;
			pixels[(size_t)y * width + x] = 0xff000000u | (frame ? 0xffffff : color);
		}
	}
	munmap(pixels, size);
	struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, size);
	struct wl_buffer *buffer = wl_shm_pool_create_buffer(pool, 0, width, height,
		stride, WL_SHM_FORMAT_XRGB8888);
	wl_shm_pool_destroy(pool);
	close(fd);
	wl_buffer_add_listener(buffer, &buffer_listener, NULL);
	return buffer;
}

static void draw(struct window *window) {
	int width = window->width, height = window->height;
	if (window == main_window) {
		width += oversize;
		height += oversize;
	}
	wl_surface_attach(window->surface, make_buffer(width, height, window->color), 0, 0);
	wl_surface_damage_buffer(window->surface, 0, 0, width, height);
	wl_surface_commit(window->surface);
}

static void create_dialog(void);
static void create_popup(void);

/* ----------------------------------------------------------- xdg shell */

static void xdg_surface_configure(void *data, struct xdg_surface *xdg_surface,
		uint32_t serial) {
	struct window *window = data;
	xdg_surface_ack_configure(xdg_surface, serial);
	draw(window);
	if (!window->mapped) {
		window->mapped = true;
		printf("mapped %s\n", window->name);
		if (window == main_window) {
			if (want_dialog) {
				create_dialog();
			}
			if (want_popup) {
				create_popup();
			}
		}
	}
}

static const struct xdg_surface_listener xdg_surface_listener = { xdg_surface_configure };

static void toplevel_configure(void *data, struct xdg_toplevel *toplevel,
		int32_t width, int32_t height, struct wl_array *states) {
	struct window *window = data;
	printf("configure %s %d %d", window->name, width, height);
	uint32_t *state;
	wl_array_for_each(state, states) {
		static const char *names[] = { "?", "maximized", "fullscreen", "resizing",
			"activated", "tiled-left", "tiled-right", "tiled-top", "tiled-bottom",
			"suspended" };
		if (*state < sizeof(names) / sizeof(names[0])) {
			printf(" %s", names[*state]);
		}
	}
	printf("\n");
	window->width = width > 0 ? width : window->pref_width;
	window->height = height > 0 ? height : window->pref_height;
}

static void toplevel_close(void *data, struct xdg_toplevel *toplevel) {
	struct window *window = data;
	printf("close %s\n", window->name);
	if (window == main_window) {
		running = false;
		return;
	}
	xdg_toplevel_destroy(window->toplevel);
	xdg_surface_destroy(window->xdg_surface);
	wl_surface_destroy(window->surface);
	window->surface = NULL;
}

static void toplevel_bounds(void *data, struct xdg_toplevel *toplevel,
		int32_t width, int32_t height) {
	struct window *window = data;
	printf("bounds %s %d %d\n", window->name, width, height);
}

static void toplevel_capabilities(void *data, struct xdg_toplevel *toplevel,
		struct wl_array *capabilities) {
}

static const struct xdg_toplevel_listener toplevel_listener = {
	toplevel_configure, toplevel_close, toplevel_bounds, toplevel_capabilities,
};

static void make_toplevel(struct window *window) {
	window->surface = wl_compositor_create_surface(compositor);
	window->xdg_surface = xdg_wm_base_get_xdg_surface(wm_base, window->surface);
	xdg_surface_add_listener(window->xdg_surface, &xdg_surface_listener, window);
	window->toplevel = xdg_surface_get_toplevel(window->xdg_surface);
	xdg_toplevel_add_listener(window->toplevel, &toplevel_listener, window);
}

static void create_dialog(void) {
	make_toplevel(dialog);
	xdg_toplevel_set_app_id(dialog->toplevel, app_id);
	xdg_toplevel_set_title(dialog->toplevel, "dialog");
	xdg_toplevel_set_parent(dialog->toplevel, main_window->toplevel);
	wl_surface_commit(dialog->surface);
}

static void popup_configure(void *data, struct xdg_popup *xdg_popup, int32_t x,
		int32_t y, int32_t width, int32_t height) {
	printf("configure popup %d %d %d %d\n", x, y, width, height);
	popup->width = width;
	popup->height = height;
}

static void popup_done(void *data, struct xdg_popup *xdg_popup) {
	printf("popup done\n");
	xdg_popup_destroy(popup->popup);
	xdg_surface_destroy(popup->xdg_surface);
	wl_surface_destroy(popup->surface);
	popup->surface = NULL;
}

static void popup_repositioned(void *data, struct xdg_popup *xdg_popup, uint32_t token) {
}

static const struct xdg_popup_listener popup_listener = {
	popup_configure, popup_done, popup_repositioned,
};

static void create_popup(void) {
	struct xdg_positioner *positioner = xdg_wm_base_create_positioner(wm_base);
	xdg_positioner_set_size(positioner, popup->pref_width, popup->pref_height);
	xdg_positioner_set_anchor_rect(positioner, popup_x, popup_y, 1, 1);
	xdg_positioner_set_anchor(positioner, XDG_POSITIONER_ANCHOR_TOP_LEFT);
	xdg_positioner_set_gravity(positioner, XDG_POSITIONER_GRAVITY_BOTTOM_RIGHT);
	if (popup_adjust) {
		xdg_positioner_set_constraint_adjustment(positioner,
			XDG_POSITIONER_CONSTRAINT_ADJUSTMENT_SLIDE_X |
			XDG_POSITIONER_CONSTRAINT_ADJUSTMENT_SLIDE_Y);
	}
	popup->surface = wl_compositor_create_surface(compositor);
	popup->xdg_surface = xdg_wm_base_get_xdg_surface(wm_base, popup->surface);
	xdg_surface_add_listener(popup->xdg_surface, &xdg_surface_listener, popup);
	popup->popup = xdg_surface_get_popup(popup->xdg_surface,
		main_window->xdg_surface, positioner);
	xdg_popup_add_listener(popup->popup, &popup_listener, NULL);
	xdg_positioner_destroy(positioner);
	wl_surface_commit(popup->surface);
}

static void ping(void *data, struct xdg_wm_base *base, uint32_t serial) {
	xdg_wm_base_pong(base, serial);
}

static const struct xdg_wm_base_listener wm_base_listener = { ping };

/* --------------------------------------------------------- layer shell */

static void layer_configure(void *data, struct zwlr_layer_surface_v1 *surface,
		uint32_t serial, uint32_t width, uint32_t height) {
	printf("configure layer %u %u\n", width, height);
	zwlr_layer_surface_v1_ack_configure(surface, serial);
	layer->width = width ? (int)width : layer->pref_width;
	layer->height = height ? (int)height : layer->pref_height;
	draw(layer);
	if (!layer->mapped) {
		layer->mapped = true;
		printf("mapped layer\n");
	}
}

static void layer_closed(void *data, struct zwlr_layer_surface_v1 *surface) {
	printf("close layer\n");
}

static const struct zwlr_layer_surface_v1_listener layer_listener = {
	layer_configure, layer_closed,
};

static void create_layer(void) {
	layer->surface = wl_compositor_create_surface(compositor);
	layer->layer = zwlr_layer_shell_v1_get_layer_surface(layer_shell, layer->surface,
		NULL, ZWLR_LAYER_SHELL_V1_LAYER_TOP, "test");
	zwlr_layer_surface_v1_add_listener(layer->layer, &layer_listener, NULL);
	/* a bar along the whole bottom edge */
	zwlr_layer_surface_v1_set_anchor(layer->layer,
		ZWLR_LAYER_SURFACE_V1_ANCHOR_BOTTOM | ZWLR_LAYER_SURFACE_V1_ANCHOR_LEFT |
		ZWLR_LAYER_SURFACE_V1_ANCHOR_RIGHT);
	zwlr_layer_surface_v1_set_size(layer->layer, 0, layer->pref_height);
	wl_surface_commit(layer->surface);
}

/* --------------------------------------------------------------- input */

static void pointer_enter(void *data, struct wl_pointer *p, uint32_t serial,
		struct wl_surface *surface, wl_fixed_t x, wl_fixed_t y) {
	printf("enter %s %d %d\n", name_of(surface),
		wl_fixed_to_int(x), wl_fixed_to_int(y));
	if (want_cursor) {
		static struct wl_surface *cursor;
		if (!cursor) {
			cursor = wl_compositor_create_surface(compositor);
		}
		wl_pointer_set_cursor(p, serial, cursor, 0, 0);
		wl_surface_attach(cursor, make_buffer(48, 48, cursor_color), 0, 0);
		wl_surface_damage_buffer(cursor, 0, 0, 48, 48);
		wl_surface_commit(cursor);
	}
}

static void pointer_leave(void *data, struct wl_pointer *p, uint32_t serial,
		struct wl_surface *surface) {
}

static void pointer_motion(void *data, struct wl_pointer *p, uint32_t time,
		wl_fixed_t x, wl_fixed_t y) {
	printf("motion %d %d\n", wl_fixed_to_int(x), wl_fixed_to_int(y));
}

static void pointer_button(void *data, struct wl_pointer *p, uint32_t serial,
		uint32_t time, uint32_t button, uint32_t state) {
	printf("button %u %u\n", button, state);
}

static void pointer_axis(void *data, struct wl_pointer *p, uint32_t time,
		uint32_t axis, wl_fixed_t value) {
}

static const struct wl_pointer_listener pointer_listener = {
	.enter = pointer_enter, .leave = pointer_leave, .motion = pointer_motion,
	.button = pointer_button, .axis = pointer_axis,
};

static void keyboard_keymap(void *data, struct wl_keyboard *k, uint32_t format,
		int32_t fd, uint32_t size) {
	char *text = mmap(NULL, size, PROT_READ, MAP_PRIVATE, fd, 0);
	if (text != MAP_FAILED) {
		xkb_state_unref(key_state);
		xkb_keymap_unref(keymap);
		keymap = xkb_keymap_new_from_string(xkb, text, XKB_KEYMAP_FORMAT_TEXT_V1,
			XKB_KEYMAP_COMPILE_NO_FLAGS);
		key_state = keymap ? xkb_state_new(keymap) : NULL;
		munmap(text, size);
	}
	close(fd);
}

static void keyboard_enter(void *data, struct wl_keyboard *k, uint32_t serial,
		struct wl_surface *surface, struct wl_array *keys) {
	printf("kbd-enter %s\n", name_of(surface));
}

static void keyboard_leave(void *data, struct wl_keyboard *k, uint32_t serial,
		struct wl_surface *surface) {
	printf("kbd-leave\n");
}

static void keyboard_key(void *data, struct wl_keyboard *k, uint32_t serial,
		uint32_t time, uint32_t key, uint32_t state) {
	char name[64] = "?";
	if (key_state) {
		xkb_keysym_get_name(xkb_state_key_get_one_sym(key_state, key + 8),
			name, sizeof(name));
	}
	printf("key %s %u\n", name, state);
}

static void keyboard_modifiers(void *data, struct wl_keyboard *k, uint32_t serial,
		uint32_t depressed, uint32_t latched, uint32_t locked, uint32_t group) {
	if (key_state) {
		xkb_state_update_mask(key_state, depressed, latched, locked, 0, 0, group);
	}
}

static void keyboard_repeat(void *data, struct wl_keyboard *k, int32_t rate,
		int32_t delay) {
}

static const struct wl_keyboard_listener keyboard_listener = {
	keyboard_keymap, keyboard_enter, keyboard_leave, keyboard_key,
	keyboard_modifiers, keyboard_repeat,
};

static void seat_capabilities(void *data, struct wl_seat *s, uint32_t capabilities) {
	if ((capabilities & WL_SEAT_CAPABILITY_POINTER) && !pointer) {
		pointer = wl_seat_get_pointer(s);
		wl_pointer_add_listener(pointer, &pointer_listener, NULL);
	}
	if ((capabilities & WL_SEAT_CAPABILITY_KEYBOARD) && !keyboard) {
		keyboard = wl_seat_get_keyboard(s);
		wl_keyboard_add_listener(keyboard, &keyboard_listener, NULL);
	}
}

static void seat_name(void *data, struct wl_seat *s, const char *name) {
}

static const struct wl_seat_listener seat_listener = { seat_capabilities, seat_name };

/* -------------------------------------------------------------- output */

static void output_geometry(void *data, struct wl_output *o, int32_t x, int32_t y,
		int32_t pw, int32_t ph, int32_t subpixel, const char *make,
		const char *model, int32_t transform) {
}

static int mode_width, mode_height, logical_width, logical_height;

static void output_mode(void *data, struct wl_output *o, uint32_t flags,
		int32_t width, int32_t height, int32_t refresh) {
	mode_width = width;
	mode_height = height;
}

static void output_done(void *data, struct wl_output *o) {
	/* the state is only valid after "done" */
	printf("output mode %d %d logical %d %d\n", mode_width, mode_height,
		logical_width, logical_height);
}

static void output_scale(void *data, struct wl_output *o, int32_t factor) {
}

static void output_name_event(void *data, struct wl_output *o, const char *name) {
}

static void output_description(void *data, struct wl_output *o, const char *text) {
}

static const struct wl_output_listener output_listener = {
	output_geometry, output_mode, output_done, output_scale, output_name_event,
	output_description,
};

static void logical_position(void *data, struct zxdg_output_v1 *x, int32_t px,
		int32_t py) {
	printf("logical position %d %d\n", px, py);
}

static void logical_size(void *data, struct zxdg_output_v1 *x, int32_t width,
		int32_t height) {
	logical_width = width;
	logical_height = height;
}

static void xdg_done(void *data, struct zxdg_output_v1 *x) {
}

static void xdg_name(void *data, struct zxdg_output_v1 *x, const char *name) {
}

static const struct zxdg_output_v1_listener xdg_output_listener = {
	logical_position, logical_size, xdg_done, xdg_name, xdg_name,
};

static void watch_output(void) {
	if (output && output_manager) {
		struct zxdg_output_v1 *x =
			zxdg_output_manager_v1_get_xdg_output(output_manager, output);
		zxdg_output_v1_add_listener(x, &xdg_output_listener, NULL);
	}
}

static bool started;

static void global(void *data, struct wl_registry *registry, uint32_t name,
		const char *interface, uint32_t version) {
	if (!strcmp(interface, wl_compositor_interface.name)) {
		compositor = wl_registry_bind(registry, name, &wl_compositor_interface, 4);
	} else if (!strcmp(interface, wl_shm_interface.name)) {
		shm = wl_registry_bind(registry, name, &wl_shm_interface, 1);
	} else if (!strcmp(interface, wl_seat_interface.name)) {
		seat = wl_registry_bind(registry, name, &wl_seat_interface, 4);
		wl_seat_add_listener(seat, &seat_listener, NULL);
	} else if (!strcmp(interface, wl_output_interface.name)) {
		output_name = name;
		output = wl_registry_bind(registry, name, &wl_output_interface, 4);
		wl_output_add_listener(output, &output_listener, NULL);
		if (started) {
			printf("output added\n");
			watch_output();
		}
	} else if (!strcmp(interface, xdg_wm_base_interface.name)) {
		wm_base = wl_registry_bind(registry, name, &xdg_wm_base_interface, 6);
		xdg_wm_base_add_listener(wm_base, &wm_base_listener, NULL);
	} else if (!strcmp(interface, zxdg_output_manager_v1_interface.name)) {
		output_manager = wl_registry_bind(registry, name,
			&zxdg_output_manager_v1_interface, 3);
	} else if (!strcmp(interface, zwlr_layer_shell_v1_interface.name)) {
		layer_shell = wl_registry_bind(registry, name,
			&zwlr_layer_shell_v1_interface, 3);
	}
}

static void global_remove(void *data, struct wl_registry *registry, uint32_t name) {
	if (name == output_name) {
		printf("output removed\n");
		wl_output_destroy(output);
		output = NULL;
	}
}

static const struct wl_registry_listener registry_listener = { global, global_remove };

static void parse_surface(const char *text, struct window *window) {
	if (sscanf(text, "%dx%d:%x", &window->pref_width, &window->pref_height,
			&window->color) != 3) {
		fprintf(stderr, "bad surface spec %s\n", text);
		exit(2);
	}
}

int main(int argc, char *argv[]) {
	static const struct option options[] = {
		{ "app-id", required_argument, NULL, 'a' },
		{ "title", required_argument, NULL, 't' },
		{ "color", required_argument, NULL, 'c' },
		{ "oversize", required_argument, NULL, 'o' },
		{ "fullscreen", no_argument, NULL, 'f' },
		{ "dialog", required_argument, NULL, 'd' },
		{ "popup", required_argument, NULL, 'p' },
		{ "popup-adjust", no_argument, NULL, 'j' },
		{ "layer", required_argument, NULL, 'l' },
		{ "cursor", required_argument, NULL, 'u' },
		{ 0 },
	};
	setvbuf(stdout, NULL, _IOLBF, 0);
	main_window->color = 0xff0000;
	main_window->pref_width = 300;
	main_window->pref_height = 200;
	int option;
	while ((option = getopt_long(argc, argv, "", options, NULL)) != -1) {
		switch (option) {
		case 'a': app_id = optarg; break;
		case 't': title = optarg; break;
		case 'c': main_window->color = strtoul(optarg, NULL, 16); break;
		case 'o': oversize = atoi(optarg); break;
		case 'f': want_fullscreen = true; break;
		case 'd': want_dialog = true; parse_surface(optarg, dialog); break;
		case 'p': {
			char spec[64];
			if (sscanf(optarg, "%d,%d,%63s", &popup_x, &popup_y, spec) != 3) {
				return 2;
			}
			want_popup = true;
			parse_surface(spec, popup);
			break;
		}
		case 'j': popup_adjust = true; break;
		case 'l': want_layer = true; parse_surface(optarg, layer); break;
		case 'u': want_cursor = true; cursor_color = strtoul(optarg, NULL, 16); break;
		default: return 2;
		}
	}

	xkb = xkb_context_new(XKB_CONTEXT_NO_FLAGS);
	struct wl_display *display = wl_display_connect(NULL);
	if (!display) {
		fprintf(stderr, "cannot connect\n");
		return 1;
	}
	the_registry = wl_display_get_registry(display);
	wl_registry_add_listener(the_registry, &registry_listener, NULL);
	wl_display_roundtrip(display);
	watch_output();
	wl_display_roundtrip(display);
	started = true;

	if (want_layer) {
		create_layer();
	} else {
		make_toplevel(main_window);
		xdg_toplevel_set_app_id(main_window->toplevel, app_id);
		xdg_toplevel_set_title(main_window->toplevel, title);
		if (want_fullscreen) {
			xdg_toplevel_set_fullscreen(main_window->toplevel, NULL);
		}
		wl_surface_commit(main_window->surface);
	}
	while (running && wl_display_dispatch(display) >= 0) {
	}
	wl_display_disconnect(display);
	return 0;
}

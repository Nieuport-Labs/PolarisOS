/* Small X11 client for the Xwayland tests.
 * usage: xclient [--color RRGGBB] [--dialog WxH:RRGGBB] [--override X,Y,WxH:RRGGBB]
 * Prints the X screen size and every size the window manager gives it. */
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <xcb/xcb.h>

static xcb_connection_t *c;
static xcb_screen_t *screen;
static xcb_atom_t wm_protocols, wm_delete;

static xcb_atom_t atom(const char *name) {
	xcb_intern_atom_reply_t *reply = xcb_intern_atom_reply(c,
		xcb_intern_atom(c, 0, strlen(name), name), NULL);
	xcb_atom_t result = reply ? reply->atom : XCB_NONE;
	free(reply);
	return result;
}

static xcb_window_t make_window(int x, int y, int width, int height, uint32_t color,
		bool override, xcb_window_t parent) {
	xcb_window_t window = xcb_generate_id(c);
	uint32_t values[] = { color, override,
		XCB_EVENT_MASK_STRUCTURE_NOTIFY };
	xcb_create_window(c, XCB_COPY_FROM_PARENT, window, screen->root, x, y,
		width, height, 0, XCB_WINDOW_CLASS_INPUT_OUTPUT, screen->root_visual,
		XCB_CW_BACK_PIXEL | XCB_CW_OVERRIDE_REDIRECT | XCB_CW_EVENT_MASK, values);
	static const char wm_class[] = "xclient\0XTest";
	xcb_change_property(c, XCB_PROP_MODE_REPLACE, window, XCB_ATOM_WM_CLASS,
		XCB_ATOM_STRING, 8, sizeof(wm_class), wm_class);
	xcb_change_property(c, XCB_PROP_MODE_REPLACE, window, XCB_ATOM_WM_NAME,
		XCB_ATOM_STRING, 8, 6, "x test");
	xcb_change_property(c, XCB_PROP_MODE_REPLACE, window, wm_protocols,
		XCB_ATOM_ATOM, 32, 1, &wm_delete);
	if (parent != XCB_NONE) {
		xcb_change_property(c, XCB_PROP_MODE_REPLACE, window,
			XCB_ATOM_WM_TRANSIENT_FOR, XCB_ATOM_WINDOW, 32, 1, &parent);
	}
	xcb_map_window(c, window);
	return window;
}

int main(int argc, char *argv[]) {
	setvbuf(stdout, NULL, _IOLBF, 0);
	uint32_t color = 0x00ff00;
	int dw = 0, dh = 0, ox = 0, oy = 0, ow = 0, oh = 0;
	uint32_t dcolor = 0, ocolor = 0;
	for (int i = 1; i + 1 < argc; i += 2) {
		if (!strcmp(argv[i], "--color")) {
			color = strtoul(argv[i + 1], NULL, 16);
		} else if (!strcmp(argv[i], "--dialog")) {
			if (sscanf(argv[i + 1], "%dx%d:%x", &dw, &dh, &dcolor) != 3) {
				return 2;
			}
		} else if (!strcmp(argv[i], "--override")) {
			if (sscanf(argv[i + 1], "%d,%d,%dx%d:%x", &ox, &oy, &ow, &oh,
					&ocolor) != 5) {
				return 2;
			}
		}
	}
	c = xcb_connect(NULL, NULL);
	if (xcb_connection_has_error(c)) {
		fprintf(stderr, "cannot connect to X\n");
		return 1;
	}
	screen = xcb_setup_roots_iterator(xcb_get_setup(c)).data;
	printf("screen %d %d\n", screen->width_in_pixels, screen->height_in_pixels);
	wm_protocols = atom("WM_PROTOCOLS");
	wm_delete = atom("WM_DELETE_WINDOW");
	uint32_t root_mask = XCB_EVENT_MASK_STRUCTURE_NOTIFY;
	xcb_change_window_attributes(c, screen->root, XCB_CW_EVENT_MASK, &root_mask);

	xcb_window_t main_window = make_window(10, 10, 200, 150, color, false, XCB_NONE);
	xcb_window_t dialog = XCB_NONE;
	bool extra_done = false;
	xcb_flush(c);

	xcb_generic_event_t *event;
	while ((event = xcb_wait_for_event(c))) {
		uint8_t type = event->response_type & 0x7f;
		if (type == XCB_CONFIGURE_NOTIFY) {
			xcb_configure_notify_event_t *e = (void *)event;
			if (e->window == screen->root) {
				printf("screen %d %d\n", e->width, e->height);
			} else {
				printf("configure %s %d %d %d %d\n",
					e->window == main_window ? "main" :
					e->window == dialog ? "dialog" : "override",
					e->x, e->y, e->width, e->height);
			}
		} else if (type == XCB_MAP_NOTIFY) {
			xcb_map_notify_event_t *e = (void *)event;
			if (e->window == main_window && !extra_done) {
				extra_done = true;
				printf("mapped\n");
				if (dw) {
					dialog = make_window(0, 0, dw, dh, dcolor, false, main_window);
				}
				if (ow) {
					make_window(ox, oy, ow, oh, ocolor, true, XCB_NONE);
				}
				xcb_flush(c);
			}
		} else if (type == XCB_CLIENT_MESSAGE) {
			xcb_client_message_event_t *e = (void *)event;
			if (e->data.data32[0] == wm_delete) {
				printf("close\n");
				if (e->window == main_window) {
					free(event);
					break;
				}
				xcb_destroy_window(c, e->window);
				xcb_flush(c);
			}
		}
		free(event);
	}
	xcb_disconnect(c);
	return 0;
}

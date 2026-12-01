/*
 * Seat, global keys and the pointer.
 *
 * The cursor is drawn as an ordinary scene node below the surround (not on a
 * hardware cursor plane), so it can never show outside the visible area. It is
 * hidden until a pointer moves and hides again after a while or on typing, which
 * also gets it out of the way of direct scanout during video playback.
 */
#include <linux/input-event-codes.h>
#include <string.h>
#include <wlr/backend/libinput.h>
#include <wlr/types/wlr_input_device.h>
#include <wlr/types/wlr_keyboard.h>
#include <wlr/types/wlr_pointer.h>
#include <wlr/types/wlr_subcompositor.h>
#include <wlr/types/wlr_touch.h>
#include <xkbcommon/xkbcommon.h>

#include "server.h"

#define CURSOR_TIMEOUT_MS 5000
#define VOLUME_STEP "5%"
#define KEY_BITS 1024

struct keyboard {
	struct wl_list link;
	struct polaris_server *server;
	struct wlr_keyboard *wlr;
	uint8_t consumed[KEY_BITS / 8]; /* pressed keys the compositor swallowed */
	struct wl_listener key;
	struct wl_listener modifiers;
	struct wl_listener destroy;
};

/* ------------------------------------------------------------- cursor */

static void cursor_update_visibility(struct polaris_server *server) {
	wlr_scene_node_set_enabled(&server->cursor_tree->node, server->cursor_visible);
}

static void cursor_move_nodes(struct polaris_server *server) {
	int x = (int)server->cursor->x, y = (int)server->cursor->y;
	wlr_scene_node_set_position(&server->cursor_tree->node, x, y);
	wlr_scene_node_set_position(&server->drag_tree->node, x, y);
}

static void cursor_clear(struct polaris_server *server) {
	unlisten(&server->cursor_surface_commit);
	unlisten(&server->cursor_surface_destroy);
	server->cursor_surface = NULL;
	if (server->cursor_node) {
		wlr_scene_node_destroy(server->cursor_node);
		server->cursor_node = NULL;
	}
}

static void cursor_set_named(struct polaris_server *server, const char *name) {
	struct wlr_xcursor *cursor =
		wlr_xcursor_theme_get_cursor(server->cursor_theme, name);
	if (!cursor) {
		cursor = wlr_xcursor_theme_get_cursor(server->cursor_theme, "default");
	}
	if (!cursor) {
		cursor = wlr_xcursor_theme_get_cursor(server->cursor_theme, "left_ptr");
	}
	cursor_clear(server);
	if (!cursor) {
		return;
	}
	struct wlr_xcursor_image *image = cursor->images[0];
	struct wlr_scene_buffer *node = wlr_scene_buffer_create(server->cursor_tree,
		wlr_xcursor_image_get_buffer(image));
	if (!node) {
		return;
	}
	server->cursor_node = &node->node;
	wlr_scene_node_set_position(&node->node,
		-(int)image->hotspot_x, -(int)image->hotspot_y);
}

static void handle_cursor_surface_commit(struct wl_listener *listener, void *data) {
	struct polaris_server *server =
		wl_container_of(listener, server, cursor_surface_commit);
	struct wlr_surface *surface = server->cursor_surface;
	server->cursor_hotspot_x -= surface->current.dx;
	server->cursor_hotspot_y -= surface->current.dy;
	if (server->cursor_node) {
		wlr_scene_node_set_position(server->cursor_node,
			-server->cursor_hotspot_x, -server->cursor_hotspot_y);
	}
}

static void handle_cursor_surface_destroy(struct wl_listener *listener, void *data) {
	struct polaris_server *server =
		wl_container_of(listener, server, cursor_surface_destroy);
	cursor_clear(server);
}

static void handle_request_set_cursor(struct wl_listener *listener, void *data) {
	struct polaris_server *server =
		wl_container_of(listener, server, request_set_cursor);
	struct wlr_seat_pointer_request_set_cursor_event *event = data;
	if (event->seat_client != server->seat->pointer_state.focused_client) {
		return;
	}
	cursor_clear(server);
	if (!event->surface) {
		return; /* the client wants no cursor */
	}
	struct wlr_scene_tree *tree =
		wlr_scene_subsurface_tree_create(server->cursor_tree, event->surface);
	if (!tree) {
		return;
	}
	server->cursor_surface = event->surface;
	server->cursor_node = &tree->node;
	server->cursor_hotspot_x = event->hotspot_x;
	server->cursor_hotspot_y = event->hotspot_y;
	wlr_scene_node_set_position(&tree->node, -event->hotspot_x, -event->hotspot_y);
	LISTEN(&event->surface->events.commit, &server->cursor_surface_commit,
		handle_cursor_surface_commit);
	/* the scene tree destroys itself with the surface */
	LISTEN(&event->surface->events.destroy, &server->cursor_surface_destroy,
		handle_cursor_surface_destroy);
}

static void handle_request_set_shape(struct wl_listener *listener, void *data) {
	struct polaris_server *server =
		wl_container_of(listener, server, request_set_shape);
	struct wlr_cursor_shape_manager_v1_request_set_shape_event *event = data;
	if (event->device_type == WLR_CURSOR_SHAPE_MANAGER_V1_DEVICE_TYPE_POINTER &&
			event->seat_client == server->seat->pointer_state.focused_client) {
		cursor_set_named(server, wlr_cursor_shape_v1_name(event->shape));
	}
}

static void cursor_hide(struct polaris_server *server) {
	if (server->cursor_visible) {
		server->cursor_visible = false;
		cursor_update_visibility(server);
	}
}

static int handle_cursor_timeout(void *data) {
	cursor_hide(data);
	return 0;
}

static void cursor_show(struct polaris_server *server) {
	server->pointer_used = true;
	if (!server->cursor_visible) {
		server->cursor_visible = true;
		cursor_update_visibility(server);
	}
	wl_event_source_timer_update(server->cursor_timer, server->cursor_timeout_ms);
}

/* ------------------------------------------------------------ pointer */

static struct wlr_surface *surface_at(struct polaris_server *server,
		double lx, double ly, double *sx, double *sy,
		struct polaris_window **window) {
	*window = NULL;
	struct wlr_scene_node *node =
		wlr_scene_node_at(&server->content->node, lx, ly, sx, sy);
	if (!node || node->type != WLR_SCENE_NODE_BUFFER) {
		return NULL;
	}
	struct wlr_scene_surface *scene_surface =
		wlr_scene_surface_try_from_buffer(wlr_scene_buffer_from_node(node));
	if (!scene_surface) {
		return NULL;
	}
	for (struct wlr_scene_tree *tree = node->parent; tree; tree = tree->node.parent) {
		if (tree->node.data && tree->node.parent == server->layers[LAYER_WINDOWS]) {
			*window = tree->node.data;
			break;
		}
	}
	return scene_surface->surface;
}

/* Point the pointer focus at what is under the cursor. */
static void pointer_update(struct polaris_server *server, uint32_t time) {
	double sx, sy;
	struct polaris_window *window;
	struct wlr_surface *surface = surface_at(server, server->cursor->x,
		server->cursor->y, &sx, &sy, &window);
	if (!surface) {
		if (server->seat->pointer_state.focused_surface) {
			cursor_set_named(server, "default");
		}
		wlr_seat_pointer_notify_clear_focus(server->seat);
		return;
	}
	server->focus_origin_x = server->cursor->x - sx;
	server->focus_origin_y = server->cursor->y - sy;
	wlr_seat_pointer_notify_enter(server->seat, surface, sx, sy);
	wlr_seat_pointer_notify_motion(server->seat, time, sx, sy);
}

/* scene changed under a resting pointer */
void input_rebase(struct polaris_server *server) {
	if (!server->cursor || !server->pointer_used || server->shutting_down ||
			server->seat->pointer_state.button_count > 0) {
		return;
	}
	pointer_update(server, 0);
}

static void process_motion(struct polaris_server *server, uint32_t time) {
	cursor_show(server);
	cursor_move_nodes(server);
	hotcorner_motion(server);
	/* during a button press the surface keeps receiving the motion, even
	 * when the pointer leaves it */
	struct wlr_seat_pointer_state *state = &server->seat->pointer_state;
	if (state->button_count > 0 && state->focused_surface && !server->seat->drag) {
		wlr_seat_pointer_notify_motion(server->seat, time,
			server->cursor->x - server->focus_origin_x,
			server->cursor->y - server->focus_origin_y);
		return;
	}
	pointer_update(server, time);
}

static void handle_cursor_motion(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, cursor_motion);
	struct wlr_pointer_motion_event *event = data;
	wlr_cursor_move(server->cursor, &event->pointer->base,
		event->delta_x, event->delta_y);
	process_motion(server, event->time_msec);
}

static void handle_cursor_motion_absolute(struct wl_listener *listener, void *data) {
	struct polaris_server *server =
		wl_container_of(listener, server, cursor_motion_absolute);
	struct wlr_pointer_motion_absolute_event *event = data;
	/* absolute coordinates span the visible area */
	wlr_cursor_warp_absolute(server->cursor, &event->pointer->base,
		event->x, event->y);
	process_motion(server, event->time_msec);
}

static void process_button(struct polaris_server *server, uint32_t time,
		uint32_t button, enum wl_pointer_button_state button_state) {
	server->super_alone = false;
	cursor_show(server);
	if (button_state == WL_POINTER_BUTTON_STATE_PRESSED) {
		hotcorner_cancel(server);
		input_rebase(server);
		double sx, sy;
		struct polaris_window *window;
		surface_at(server, server->cursor->x, server->cursor->y, &sx, &sy, &window);
		if (window) {
			window_focus(window);
		}
	}
	wlr_seat_pointer_notify_button(server->seat, time, button, button_state);
	if (button_state == WL_POINTER_BUTTON_STATE_RELEASED) {
		input_rebase(server);
	}
}

static void handle_cursor_button(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, cursor_button);
	struct wlr_pointer_button_event *event = data;
	process_button(server, event->time_msec, event->button, event->state);
}

static void handle_cursor_axis(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, cursor_axis);
	struct wlr_pointer_axis_event *event = data;
	server->super_alone = false;
	cursor_show(server);
	input_rebase(server);
	wlr_seat_pointer_notify_axis(server->seat, event->time_msec, event->orientation,
		event->delta, event->delta_discrete, event->source, event->relative_direction);
}

static void handle_cursor_frame(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, cursor_frame);
	wlr_seat_pointer_notify_frame(server->seat);
}

/* ------------------------------------------------------------- touch */

/* There is no wl_touch support: the first finger acts as the pointer with its
 * left button, which is enough to operate applications and the on-screen
 * keyboard. */
static void touch_move(struct polaris_server *server, double x, double y,
		uint32_t time) {
	/* a touch screen spans the whole panel, not just the visible area */
	wlr_cursor_warp_closest(server->cursor, NULL,
		x * server->output_width - server->margins.left,
		y * server->output_height - server->margins.top);
	process_motion(server, time);
}

static void handle_touch_down(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, touch_down);
	struct wlr_touch_down_event *event = data;
	if (server->touch_active) {
		return;
	}
	server->touch_active = true;
	server->touch_id = event->touch_id;
	touch_move(server, event->x, event->y, event->time_msec);
	process_button(server, event->time_msec, BTN_LEFT,
		WL_POINTER_BUTTON_STATE_PRESSED);
	wlr_seat_pointer_notify_frame(server->seat);
}

static void touch_release(struct polaris_server *server, int32_t id, uint32_t time) {
	if (!server->touch_active || id != server->touch_id) {
		return;
	}
	server->touch_active = false;
	process_button(server, time, BTN_LEFT, WL_POINTER_BUTTON_STATE_RELEASED);
	wlr_seat_pointer_notify_frame(server->seat);
}

static void handle_touch_up(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, touch_up);
	struct wlr_touch_up_event *event = data;
	touch_release(server, event->touch_id, event->time_msec);
}

static void handle_touch_cancel(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, touch_cancel);
	struct wlr_touch_cancel_event *event = data;
	touch_release(server, event->touch_id, event->time_msec);
}

static void handle_touch_motion(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, touch_motion);
	struct wlr_touch_motion_event *event = data;
	if (server->touch_active && event->touch_id == server->touch_id) {
		touch_move(server, event->x, event->y, event->time_msec);
		wlr_seat_pointer_notify_frame(server->seat);
	}
}

void input_geometry_changed(struct polaris_server *server) {
	if (!server->cursor) {
		return;
	}
	/* the pointer cannot leave the visible area */
	struct wlr_box box = { 0, 0, server->inner_width, server->inner_height };
	wlr_cursor_map_to_region(server->cursor, &box);
	wlr_cursor_warp_closest(server->cursor, NULL, server->cursor->x, server->cursor->y);
	cursor_move_nodes(server);
	hotcorner_cancel(server);
}

/* ----------------------------------------------------------- keyboard */

static void run_wpctl(const char *verb, const char *argument) {
	char *argv[8];
	int n = 0;
	argv[n++] = "wpctl";
	argv[n++] = (char *)verb;
	if (strcmp(verb, "set-volume") == 0) {
		argv[n++] = "-l";
		argv[n++] = "1.0";
	}
	argv[n++] = "@DEFAULT_AUDIO_SINK@";
	argv[n++] = (char *)argument;
	argv[n] = NULL;
	server_spawn_detached(argv);
}

/* returns true when the key belongs to the compositor */
static bool handle_global_key(struct polaris_server *server, xkb_keysym_t sym,
		uint32_t modifiers) {
	if (sym >= XKB_KEY_XF86Switch_VT_1 && sym <= XKB_KEY_XF86Switch_VT_12) {
		if (server->session) {
			wlr_session_change_vt(server->session, sym - XKB_KEY_XF86Switch_VT_1 + 1);
		}
		return true;
	}
	switch (sym) {
	case XKB_KEY_XF86HomePage:
		if (server_go_home(server)) {
			ipc_event_simple(server, "home");
		}
		return true;
	case XKB_KEY_XF86MenuKB: /* what evdev KEY_MENU produces */
	case XKB_KEY_Menu:
		server_go_home(server);
		ipc_event_simple(server, "menu");
		return true;
	case XKB_KEY_XF86AudioRaiseVolume:
		run_wpctl("set-volume", VOLUME_STEP "+");
		return true;
	case XKB_KEY_XF86AudioLowerVolume:
		run_wpctl("set-volume", VOLUME_STEP "-");
		return true;
	case XKB_KEY_XF86AudioMute:
		run_wpctl("set-mute", "toggle");
		return true;
	case XKB_KEY_q:
	case XKB_KEY_Q:
		if (modifiers & WLR_MODIFIER_LOGO) {
			struct polaris_window *window = window_focused(server);
			if (window && !window_is_home(window)) {
				window_close(window);
			}
			return true;
		}
		return false;
	default:
		return false;
	}
}

static void handle_key(struct wl_listener *listener, void *data) {
	struct keyboard *keyboard = wl_container_of(listener, keyboard, key);
	struct polaris_server *server = keyboard->server;
	struct wlr_keyboard_key_event *event = data;
	bool pressed = event->state == WL_KEYBOARD_KEY_STATE_PRESSED;
	uint32_t code = event->keycode;
	bool consumed = false;

	const xkb_keysym_t *syms = NULL, *base = NULL;
	int count = 0, base_count = 0;
	if (keyboard->wlr->xkb_state && keyboard->wlr->keymap) {
		count = xkb_state_key_get_syms(keyboard->wlr->xkb_state, code + 8, &syms);
		xkb_layout_index_t layout =
			xkb_state_key_get_layout(keyboard->wlr->xkb_state, code + 8);
		/* the unshifted symbol of the first layout, so Super+Q works with
		 * any active layout */
		if (layout != XKB_LAYOUT_INVALID) {
			base_count = xkb_keymap_key_get_syms_by_level(keyboard->wlr->keymap,
				code + 8, 0, 0, &base);
		}
	}

	bool is_super = false;
	for (int i = 0; i < count; i++) {
		if (syms[i] == XKB_KEY_Super_L || syms[i] == XKB_KEY_Super_R) {
			is_super = true;
		}
	}

	if (pressed) {
		if (is_super) {
			/* only a lone tap means "home" */
			server->super_alone = true;
			consumed = true;
		} else {
			server->super_alone = false;
			/* keys typed by the on-screen keyboard under the pointer must
			 * not make the pointer vanish */
			if (!layer_owns_surface(server,
					server->seat->pointer_state.focused_surface)) {
				cursor_hide(server);
			}
			uint32_t modifiers = wlr_keyboard_get_modifiers(keyboard->wlr);
			for (int i = 0; i < count && !consumed; i++) {
				consumed = handle_global_key(server, syms[i], modifiers);
			}
			for (int i = 0; i < base_count && !consumed; i++) {
				consumed = handle_global_key(server, base[i], modifiers);
			}
		}
		if (consumed && code < KEY_BITS) {
			keyboard->consumed[code / 8] |= 1 << (code % 8);
		}
	} else {
		if (code < KEY_BITS && (keyboard->consumed[code / 8] & (1 << (code % 8)))) {
			keyboard->consumed[code / 8] &= ~(1 << (code % 8));
			consumed = true;
		}
		if (is_super && server->super_alone) {
			server->super_alone = false;
			if (server_go_home(server)) {
				ipc_event_simple(server, "home");
			}
		}
	}

	if (!consumed) {
		wlr_seat_set_keyboard(server->seat, keyboard->wlr);
		wlr_seat_keyboard_notify_key(server->seat, event->time_msec,
			event->keycode, event->state);
	}
}

static void handle_modifiers(struct wl_listener *listener, void *data) {
	struct keyboard *keyboard = wl_container_of(listener, keyboard, modifiers);
	wlr_seat_set_keyboard(keyboard->server->seat, keyboard->wlr);
	wlr_seat_keyboard_notify_modifiers(keyboard->server->seat,
		&keyboard->wlr->modifiers);
}

static void keyboard_free(struct keyboard *keyboard) {
	wl_list_remove(&keyboard->key.link);
	wl_list_remove(&keyboard->modifiers.link);
	wl_list_remove(&keyboard->destroy.link);
	wl_list_remove(&keyboard->link);
	free(keyboard);
}

static void handle_keyboard_destroy(struct wl_listener *listener, void *data) {
	struct keyboard *keyboard = wl_container_of(listener, keyboard, destroy);
	struct polaris_server *server = keyboard->server;
	bool was_current = wlr_seat_get_keyboard(server->seat) == keyboard->wlr;
	keyboard_free(keyboard);
	server->super_alone = false;
	if (was_current && !wl_list_empty(&server->keyboards) && !server->shutting_down) {
		struct keyboard *other =
			wl_container_of(server->keyboards.next, other, link);
		wlr_seat_set_keyboard(server->seat, other->wlr);
	}
}

static void add_keyboard(struct polaris_server *server, struct wlr_keyboard *wlr,
		bool is_virtual) {
	struct keyboard *keyboard = calloc(1, sizeof(*keyboard));
	if (!keyboard) {
		return;
	}
	keyboard->server = server;
	keyboard->wlr = wlr;
	wl_list_insert(server->keyboards.prev, &keyboard->link);
	LISTEN(&wlr->events.key, &keyboard->key, handle_key);
	LISTEN(&wlr->events.modifiers, &keyboard->modifiers, handle_modifiers);
	LISTEN(&wlr->base.events.destroy, &keyboard->destroy, handle_keyboard_destroy);

	if (!is_virtual) {
		/* layout from XKB_DEFAULT_* */
		struct xkb_context *context = xkb_context_new(XKB_CONTEXT_NO_FLAGS);
		struct xkb_keymap *keymap = context ? xkb_keymap_new_from_names(context,
			NULL, XKB_KEYMAP_COMPILE_NO_FLAGS) : NULL;
		if (keymap) {
			wlr_keyboard_set_keymap(wlr, keymap);
			xkb_keymap_unref(keymap);
		}
		if (context) {
			xkb_context_unref(context);
		}
		wlr_keyboard_set_repeat_info(wlr, 25, 600);
		wlr_seat_set_keyboard(server->seat, wlr);
		window_refocus(server);
	}
}

/* ------------------------------------------------------------ devices */

static void handle_new_input(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, new_input);
	struct wlr_input_device *device = data;
	switch (device->type) {
	case WLR_INPUT_DEVICE_KEYBOARD:
		add_keyboard(server, wlr_keyboard_from_input_device(device), false);
		break;
	case WLR_INPUT_DEVICE_POINTER:
	case WLR_INPUT_DEVICE_TOUCH:
		wlr_cursor_attach_input_device(server->cursor, device);
		break;
	default:
		break;
	}
}

static void handle_new_virtual_keyboard(struct wl_listener *listener, void *data) {
	struct polaris_server *server =
		wl_container_of(listener, server, new_virtual_keyboard);
	struct wlr_virtual_keyboard_v1 *virtual = data;
	add_keyboard(server, &virtual->keyboard, true);
}

static void handle_new_virtual_pointer(struct wl_listener *listener, void *data) {
	struct polaris_server *server =
		wl_container_of(listener, server, new_virtual_pointer);
	struct wlr_virtual_pointer_v1_new_pointer_event *event = data;
	wlr_cursor_attach_input_device(server->cursor, &event->new_pointer->pointer.base);
}

/* -------------------------------------------------- selection and dnd */

static void handle_request_set_selection(struct wl_listener *listener, void *data) {
	struct polaris_server *server =
		wl_container_of(listener, server, request_set_selection);
	struct wlr_seat_request_set_selection_event *event = data;
	wlr_seat_set_selection(server->seat, event->source, event->serial);
}

static void handle_request_set_primary_selection(struct wl_listener *listener,
		void *data) {
	struct polaris_server *server =
		wl_container_of(listener, server, request_set_primary_selection);
	struct wlr_seat_request_set_primary_selection_event *event = data;
	wlr_seat_set_primary_selection(server->seat, event->source, event->serial);
}

static void handle_request_start_drag(struct wl_listener *listener, void *data) {
	struct polaris_server *server =
		wl_container_of(listener, server, request_start_drag);
	struct wlr_seat_request_start_drag_event *event = data;
	if (wlr_seat_validate_pointer_grab_serial(server->seat, event->origin,
			event->serial)) {
		wlr_seat_start_pointer_drag(server->seat, event->drag, event->serial);
	} else {
		wlr_data_source_destroy(event->drag->source);
	}
}

static void handle_start_drag(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, start_drag);
	struct wlr_drag *drag = data;
	if (drag->icon) {
		wlr_scene_drag_icon_create(server->drag_tree, drag->icon);
	}
}

void input_init(struct polaris_server *server) {
	wl_list_init(&server->keyboards);

	server->cursor = wlr_cursor_create();
	wlr_cursor_attach_output_layout(server->cursor, server->output_layout);
	const char *size_text = getenv("XCURSOR_SIZE");
	int size = size_text ? atoi(size_text) : 0;
	server->cursor_theme = wlr_xcursor_theme_load(getenv("XCURSOR_THEME"),
		size > 0 ? size : 32);
	const char *timeout = getenv("POLARIS_CURSOR_TIMEOUT");
	server->cursor_timeout_ms = timeout ? atoi(timeout) : CURSOR_TIMEOUT_MS;
	server->cursor_timer = wl_event_loop_add_timer(server->loop,
		handle_cursor_timeout, server);

	server->seat = wlr_seat_create(server->display, "seat0");
	/* advertised even without devices: remotes appear at any time */
	wlr_seat_set_capabilities(server->seat,
		WL_SEAT_CAPABILITY_POINTER | WL_SEAT_CAPABILITY_KEYBOARD);
	cursor_set_named(server, "default");
	cursor_update_visibility(server);

	LISTEN(&server->cursor->events.motion, &server->cursor_motion, handle_cursor_motion);
	LISTEN(&server->cursor->events.motion_absolute, &server->cursor_motion_absolute,
		handle_cursor_motion_absolute);
	LISTEN(&server->cursor->events.button, &server->cursor_button, handle_cursor_button);
	LISTEN(&server->cursor->events.axis, &server->cursor_axis, handle_cursor_axis);
	LISTEN(&server->cursor->events.frame, &server->cursor_frame, handle_cursor_frame);
	LISTEN(&server->cursor->events.touch_down, &server->touch_down, handle_touch_down);
	LISTEN(&server->cursor->events.touch_up, &server->touch_up, handle_touch_up);
	LISTEN(&server->cursor->events.touch_motion, &server->touch_motion,
		handle_touch_motion);
	LISTEN(&server->cursor->events.touch_cancel, &server->touch_cancel,
		handle_touch_cancel);

	LISTEN(&server->seat->events.request_set_cursor, &server->request_set_cursor,
		handle_request_set_cursor);
	LISTEN(&server->seat->events.request_set_selection, &server->request_set_selection,
		handle_request_set_selection);
	LISTEN(&server->seat->events.request_set_primary_selection,
		&server->request_set_primary_selection, handle_request_set_primary_selection);
	LISTEN(&server->seat->events.request_start_drag, &server->request_start_drag,
		handle_request_start_drag);
	LISTEN(&server->seat->events.start_drag, &server->start_drag, handle_start_drag);

	struct wlr_cursor_shape_manager_v1 *shapes =
		wlr_cursor_shape_manager_v1_create(server->display, 1);
	LISTEN(&shapes->events.request_set_shape, &server->request_set_shape,
		handle_request_set_shape);

	struct wlr_virtual_keyboard_manager_v1 *keyboards =
		wlr_virtual_keyboard_manager_v1_create(server->display);
	LISTEN(&keyboards->events.new_virtual_keyboard, &server->new_virtual_keyboard,
		handle_new_virtual_keyboard);
	struct wlr_virtual_pointer_manager_v1 *pointers =
		wlr_virtual_pointer_manager_v1_create(server->display);
	LISTEN(&pointers->events.new_virtual_pointer, &server->new_virtual_pointer,
		handle_new_virtual_pointer);

	LISTEN(&server->backend->events.new_input, &server->new_input, handle_new_input);
}

/* detach from long lived objects before they are destroyed */
void input_finish(struct polaris_server *server) {
	struct wl_listener *listeners[] = {
		&server->new_input, &server->new_virtual_keyboard,
		&server->new_virtual_pointer, &server->cursor_motion,
		&server->cursor_motion_absolute, &server->cursor_button,
		&server->cursor_axis, &server->cursor_frame, &server->touch_down,
		&server->touch_up, &server->touch_motion, &server->touch_cancel,
		&server->request_set_cursor,
		&server->request_set_shape, &server->request_set_selection,
		&server->request_set_primary_selection, &server->request_start_drag,
		&server->start_drag,
	};
	for (size_t i = 0; i < sizeof(listeners) / sizeof(listeners[0]); i++) {
		unlisten(listeners[i]);
	}
	cursor_clear(server);
	struct keyboard *keyboard, *tmp;
	wl_list_for_each_safe(keyboard, tmp, &server->keyboards, link) {
		keyboard_free(keyboard);
	}
	wl_event_source_remove(server->cursor_timer);
	wlr_cursor_destroy(server->cursor);
	server->cursor = NULL;
	wlr_xcursor_theme_destroy(server->cursor_theme);
}

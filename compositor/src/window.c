/*
 * Window management. Every main window fills the visible area, windows with a
 * parent are dialogs centred above it. Only the active window and its dialogs
 * are shown; the others are disabled in the scene so they cost nothing.
 */
#include <string.h>

#include "server.h"

static const char *window_app_id(struct polaris_window *window) {
	const char *id = window->kind == WINDOW_XDG ? window->xdg->app_id : window->xw->class;
	return id ? id : "";
}

static const char *window_title(struct polaris_window *window) {
	const char *title = window->kind == WINDOW_XDG ? window->xdg->title : window->xw->title;
	return title ? title : "";
}

static pid_t window_pid(struct polaris_window *window) {
	if (window->kind == WINDOW_XWAYLAND) {
		return window->xw->pid;
	}
	pid_t pid = 0;
	wl_client_get_credentials(wl_resource_get_client(window->xdg->resource),
		&pid, NULL, NULL);
	return pid;
}

struct wlr_surface *window_surface(struct polaris_window *window) {
	if (window->kind == WINDOW_XDG) {
		return window->xdg->base->surface;
	}
	return window->xw->surface;
}

static struct polaris_window *window_parent(struct polaris_window *window) {
	struct polaris_window *other;
	wl_list_for_each(other, &window->server->windows, link) {
		if (other == window || !other->mapped || other->kind != window->kind) {
			continue;
		}
		if ((window->kind == WINDOW_XDG && other->xdg == window->xdg->parent) ||
				(window->kind == WINDOW_XWAYLAND && other->xw == window->xw->parent)) {
			return other;
		}
	}
	return NULL;
}

bool window_is_dialog(struct polaris_window *window) {
	if (window_parent(window)) {
		return true;
	}
	if (window->kind != WINDOW_XWAYLAND) {
		return false;
	}
	struct wlr_xwayland_surface *xw = window->xw;
	return xw->modal ||
		wlr_xwayland_surface_has_window_type(xw, WLR_XWAYLAND_NET_WM_WINDOW_TYPE_DIALOG) ||
		wlr_xwayland_surface_has_window_type(xw, WLR_XWAYLAND_NET_WM_WINDOW_TYPE_SPLASH);
}

/* The main window a dialog belongs to (the window itself for main windows). A
 * dialog without a parent is attached to nothing and is its own root. */
struct polaris_window *window_root(struct polaris_window *window) {
	for (int depth = 0; depth < 32; depth++) {
		struct polaris_window *parent = window_parent(window);
		if (!parent) {
			break;
		}
		window = parent;
	}
	return window;
}

bool window_is_home(struct polaris_window *window) {
	return !window_parent(window) && strcmp(window_app_id(window), HOME_APP_ID) == 0;
}

struct polaris_window *window_by_id(struct polaris_server *server, uint32_t id) {
	struct polaris_window *window;
	wl_list_for_each(window, &server->windows, link) {
		if (window->mapped && window->id == id) {
			return window;
		}
	}
	return NULL;
}

struct polaris_window *window_home(struct polaris_server *server) {
	struct polaris_window *window;
	wl_list_for_each(window, &server->windows, link) {
		if (window->mapped && window_is_home(window)) {
			return window;
		}
	}
	return NULL;
}

/* topmost window of the active group */
struct polaris_window *window_focused(struct polaris_server *server) {
	struct polaris_window *window, *best = NULL;
	wl_list_for_each(window, &server->windows, link) {
		if (window->mapped && window_root(window) == server->active &&
				(!best || window->focus_seq > best->focus_seq)) {
			best = window;
		}
	}
	return best;
}

static void set_activated(struct polaris_window *window, bool activated) {
	if (window->kind == WINDOW_XDG) {
		if (window->xdg->base->initialized) {
			wlr_xdg_toplevel_set_activated(window->xdg, activated);
		}
	} else {
		wlr_xwayland_surface_activate(window->xw, activated);
	}
}

/* Enable exactly the active group and keep dialogs above their parent. */
static void update_stacking(struct polaris_server *server) {
	struct polaris_window *window;
	wl_list_for_each(window, &server->windows, link) {
		if (!window->mapped || !window->tree) {
			continue;
		}
		bool shown = window_root(window) == server->active;
		wlr_scene_node_set_enabled(&window->tree->node, shown);
		if (window->kind == WINDOW_XDG && window->xdg->base->initialized) {
			wlr_xdg_toplevel_set_suspended(window->xdg, !shown);
		}
	}
	if (!server->active) {
		return;
	}
	/* root first, then dialogs from least to most recently focused */
	struct polaris_window *next = server->active;
	uint64_t last = 0;
	while (next) {
		if (next->tree) {
			wlr_scene_node_raise_to_top(&next->tree->node);
		}
		if (next->kind == WINDOW_XWAYLAND) {
			/* X clients overlap at the same spot, the X stack must match */
			wlr_xwayland_surface_restack(next->xw, NULL, XCB_STACK_MODE_ABOVE);
		}
		struct polaris_window *candidate = NULL;
		wl_list_for_each(window, &server->windows, link) {
			if (window->mapped && window != server->active &&
					window_root(window) == server->active &&
					window->focus_seq > last &&
					(!candidate || window->focus_seq < candidate->focus_seq)) {
				candidate = window;
			}
		}
		if (candidate) {
			last = candidate->focus_seq;
		}
		next = candidate;
	}
}

/* Give the keyboard to whoever should have it now. */
void window_refocus(struct polaris_server *server) {
	if (server->shutting_down) {
		return;
	}
	struct polaris_window *focused = window_focused(server);
	struct polaris_window *window;
	wl_list_for_each(window, &server->windows, link) {
		if (window->mapped) {
			set_activated(window, window == focused);
		}
	}
	struct wlr_surface *surface = layer_keyboard_target(server);
	if (!surface && focused) {
		surface = window_surface(focused);
	}
	if (!surface) {
		wlr_seat_keyboard_notify_clear_focus(server->seat);
		return;
	}
	struct wlr_keyboard *keyboard = wlr_seat_get_keyboard(server->seat);
	if (keyboard) {
		wlr_seat_keyboard_notify_enter(server->seat, surface, keyboard->keycodes,
			keyboard->num_keycodes, &keyboard->modifiers);
	} else {
		wlr_seat_keyboard_notify_enter(server->seat, surface, NULL, 0, NULL);
	}
}

void window_changed(struct polaris_server *server) {
	if (server->shutting_down) {
		return;
	}
	json_object *event = json_object_new_object();
	json_object_object_add(event, "event", json_object_new_string("windows"));
	json_object_object_add(event, "windows", window_list_json(server));
	ipc_event(server, event);
}

static void present(struct polaris_server *server) {
	update_stacking(server);
	window_refocus(server);
	input_rebase(server);
}

/* Bring an application to the front, keeping the focus order of its windows (so
 * that an open dialog is focused again). */
void window_activate(struct polaris_window *window) {
	struct polaris_server *server = window->server;
	struct polaris_window *root = window_root(window);
	if (server->active == root) {
		return;
	}
	server->active = root;
	/* renumber the group, oldest first: it is now the most recently used */
	uint64_t base = server->focus_counter, last = 0;
	for (;;) {
		struct polaris_window *other, *oldest = NULL;
		wl_list_for_each(other, &server->windows, link) {
			if (other->mapped && window_root(other) == root &&
					other->focus_seq > last && other->focus_seq <= base &&
					(!oldest || other->focus_seq < oldest->focus_seq)) {
				oldest = other;
			}
		}
		if (!oldest) {
			break;
		}
		last = oldest->focus_seq;
		oldest->focus_seq = ++server->focus_counter;
	}
	present(server);
	window_changed(server);
}

/* Focus one particular window (click, client request). */
void window_focus(struct polaris_window *window) {
	struct polaris_server *server = window->server;
	struct polaris_window *previous = server->active;
	if (window == window_focused(server)) {
		return;
	}
	window->focus_seq = ++server->focus_counter;
	server->active = window_root(window);
	present(server);
	if (server->active != previous) {
		window_changed(server);
	}
}

bool server_go_home(struct polaris_server *server) {
	struct polaris_window *home = window_home(server);
	if (!home) {
		return false;
	}
	window_activate(home);
	return true;
}

void window_close(struct polaris_window *window) {
	if (window->kind == WINDOW_XDG) {
		wlr_xdg_toplevel_send_close(window->xdg);
	} else {
		wlr_xwayland_surface_close(window->xw);
	}
}

static void center(struct polaris_server *server, int width, int height, int *x, int *y) {
	*x = width > 0 && width < server->inner_width ? (server->inner_width - width) / 2 : 0;
	*y = height > 0 && height < server->inner_height ? (server->inner_height - height) / 2 : 0;
}

static void position_xdg(struct polaris_window *window) {
	struct wlr_box *geometry = &window->xdg->base->geometry;
	int x, y;
	center(window->server, geometry->width, geometry->height, &x, &y);
	wlr_scene_node_set_position(&window->tree->node, x, y);
}

/* Send the size and state the window should have now. */
void window_arrange(struct polaris_window *window) {
	struct polaris_server *server = window->server;
	if (window->kind == WINDOW_XWAYLAND) {
		xwayland_arrange(window);
		return;
	}
	struct wlr_xdg_toplevel *toplevel = window->xdg;
	if (!toplevel->base->initialized) {
		return;
	}
	int width = server->inner_width, height = server->inner_height;
	wlr_xdg_toplevel_set_bounds(toplevel, width, height);
	if (toplevel->parent) {
		/* a dialog picks its size, we only stop it from being too large */
		struct wlr_box *geometry = &toplevel->base->geometry;
		wlr_xdg_toplevel_set_maximized(toplevel, false);
		wlr_xdg_toplevel_set_size(toplevel,
			geometry->width > width ? width : 0,
			geometry->height > height ? height : 0);
	} else {
		wlr_xdg_toplevel_set_maximized(toplevel, true);
		wlr_xdg_toplevel_set_size(toplevel, width, height);
	}
	wlr_xdg_toplevel_set_fullscreen(toplevel, toplevel->requested.fullscreen);
	if (window->mapped) {
		position_xdg(window);
	}
}

static void dismiss_popups(struct polaris_window *window) {
	if (window->kind != WINDOW_XDG) {
		return;
	}
	struct wlr_xdg_popup *popup, *tmp;
	wl_list_for_each_safe(popup, tmp, &window->xdg->base->popups, link) {
		wlr_xdg_popup_destroy(popup);
	}
}

void window_arrange_all(struct polaris_server *server) {
	struct polaris_window *window;
	wl_list_for_each(window, &server->windows, link) {
		/* popups were placed for the old size */
		dismiss_popups(window);
		if (window->kind == WINDOW_XDG || window->mapped) {
			window_arrange(window);
		}
	}
	input_rebase(server);
}

void window_handle_map(struct polaris_window *window) {
	struct polaris_server *server = window->server;
	window->mapped = true;
	window->id = ++server->next_window_id;
	window->focus_seq = ++server->focus_counter;
	window_arrange(window);

	/* New applications come to the front. The shell (re)appearing in the
	 * background and dialogs of hidden applications do not steal the screen. */
	struct polaris_window *root = window_root(window);
	bool dialog = root != window;
	if (!server->active || (!dialog && !window_is_home(window))) {
		server->active = root;
	}
	update_stacking(server);
	window_refocus(server);
	input_rebase(server);
	window_changed(server);
}

void window_handle_unmap(struct polaris_window *window) {
	struct polaris_server *server = window->server;
	struct polaris_window *parent = window_parent(window);
	window->mapped = false;
	if (server->shutting_down) {
		server->active = NULL;
		return;
	}
	if (server->active == window) {
		server->active = NULL;
		if (parent) {
			server->active = window_root(parent);
		}
		/* otherwise the most recently used main window, else home */
		struct polaris_window *other, *best = NULL;
		wl_list_for_each(other, &server->windows, link) {
			if (other->mapped && window_root(other) == other &&
					(!best || other->focus_seq > best->focus_seq)) {
				best = other;
			}
		}
		if (!server->active) {
			server->active = best;
			if (best) {
				best->focus_seq = ++server->focus_counter;
			}
		}
	}
	update_stacking(server);
	window_refocus(server);
	input_rebase(server);
	window_changed(server);
}

json_object *window_list_json(struct polaris_server *server) {
	json_object *list = json_object_new_array();
	struct polaris_window *window;
	wl_list_for_each(window, &server->windows, link) {
		if (!window->mapped || window_parent(window)) {
			continue;
		}
		json_object *item = json_object_new_object();
		json_object_object_add(item, "id", json_object_new_int64(window->id));
		json_object_object_add(item, "pid", json_object_new_int64(window_pid(window)));
		json_object_object_add(item, "app_id",
			json_object_new_string(window_app_id(window)));
		json_object_object_add(item, "title",
			json_object_new_string(window_title(window)));
		json_object_object_add(item, "active",
			json_object_new_boolean(window == server->active));
		json_object_object_add(item, "home",
			json_object_new_boolean(window_is_home(window)));
		json_object_array_add(list, item);
	}
	return list;
}

struct polaris_window *window_create(struct polaris_server *server, enum window_kind kind) {
	struct polaris_window *window = calloc(1, sizeof(*window));
	if (!window) {
		return NULL;
	}
	window->server = server;
	window->kind = kind;
	wl_list_insert(server->windows.prev, &window->link);
	return window;
}

void window_destroy(struct polaris_window *window) {
	struct wl_listener *listeners[] = {
		&window->map, &window->unmap, &window->commit, &window->destroy,
		&window->set_title, &window->set_app_id, &window->set_parent,
		&window->request_maximize, &window->request_fullscreen,
		&window->decoration_mode, &window->decoration_destroy,
		&window->associate, &window->dissociate, &window->request_configure,
		&window->request_activate, &window->set_override_redirect,
		&window->set_geometry,
	};
	for (size_t i = 0; i < sizeof(listeners) / sizeof(listeners[0]); i++) {
		unlisten(listeners[i]);
	}
	if (window->server->active == window) {
		window->server->active = NULL;
	}
	if (window->tree) {
		wlr_scene_node_destroy(&window->tree->node);
	}
	wl_list_remove(&window->link);
	free(window);
}

/* ------------------------------------------------------------ xdg-shell */

static void handle_xdg_map(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, map);
	window_handle_map(window);
}

static void handle_xdg_unmap(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, unmap);
	window_handle_unmap(window);
}

static void set_server_side_decoration(struct polaris_window *window) {
	if (window->decoration && window->xdg->base->initialized) {
		wlr_xdg_toplevel_decoration_v1_set_mode(window->decoration,
			WLR_XDG_TOPLEVEL_DECORATION_V1_MODE_SERVER_SIDE);
	}
}

static void handle_xdg_commit(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, commit);
	struct wlr_xdg_toplevel *toplevel = window->xdg;
	if (toplevel->base->initial_commit) {
		set_server_side_decoration(window);
		wlr_xdg_toplevel_set_wm_capabilities(toplevel,
			WLR_XDG_TOPLEVEL_WM_CAPABILITIES_FULLSCREEN);
		window_arrange(window);
		return;
	}
	if (!window->mapped) {
		return;
	}
	if (toplevel->parent) {
		struct wlr_box *geometry = &toplevel->base->geometry;
		if ((geometry->width > window->server->inner_width &&
				toplevel->scheduled.width != window->server->inner_width) ||
				(geometry->height > window->server->inner_height &&
				toplevel->scheduled.height != window->server->inner_height)) {
			window_arrange(window);
		}
	}
	position_xdg(window);
}

static void handle_xdg_destroy(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, destroy);
	window_destroy(window);
}

static void handle_xdg_set_title(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, set_title);
	if (window->mapped) {
		window_changed(window->server);
	}
}

static void handle_xdg_set_app_id(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, set_app_id);
	if (window->mapped) {
		window_changed(window->server);
	}
}

static void handle_xdg_set_parent(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, set_parent);
	if (!window->mapped) {
		window_arrange(window);
		return;
	}
	struct polaris_server *server = window->server;
	if (server->active == window) {
		server->active = window_root(window);
	}
	window_arrange(window);
	update_stacking(server);
	window_refocus(server);
	window_changed(server);
}

static void handle_xdg_request_state(struct polaris_window *window) {
	/* The answer to maximize/fullscreen is always the visible area. A
	 * configure must be sent even if nothing changes. */
	if (window->xdg->base->initialized) {
		window_arrange(window);
		wlr_xdg_surface_schedule_configure(window->xdg->base);
	}
}

static void handle_xdg_request_maximize(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, request_maximize);
	handle_xdg_request_state(window);
}

static void handle_xdg_request_fullscreen(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, request_fullscreen);
	handle_xdg_request_state(window);
}

static void handle_new_toplevel(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, new_toplevel);
	struct wlr_xdg_toplevel *toplevel = data;
	struct polaris_window *window = window_create(server, WINDOW_XDG);
	if (!window) {
		wl_resource_post_no_memory(toplevel->resource);
		return;
	}
	window->xdg = toplevel;
	window->tree = wlr_scene_tree_create(server->layers[LAYER_WINDOWS]);
	window->tree->node.data = window;
	wlr_scene_node_set_enabled(&window->tree->node, false);
	/* popups find their parent tree through base->data */
	toplevel->base->data = wlr_scene_xdg_surface_create(window->tree, toplevel->base);

	struct wlr_surface *surface = toplevel->base->surface;
	LISTEN(&surface->events.map, &window->map, handle_xdg_map);
	LISTEN(&surface->events.unmap, &window->unmap, handle_xdg_unmap);
	LISTEN(&surface->events.commit, &window->commit, handle_xdg_commit);
	LISTEN(&toplevel->events.destroy, &window->destroy, handle_xdg_destroy);
	LISTEN(&toplevel->events.set_title, &window->set_title, handle_xdg_set_title);
	LISTEN(&toplevel->events.set_app_id, &window->set_app_id, handle_xdg_set_app_id);
	LISTEN(&toplevel->events.set_parent, &window->set_parent, handle_xdg_set_parent);
	LISTEN(&toplevel->events.request_maximize, &window->request_maximize,
		handle_xdg_request_maximize);
	LISTEN(&toplevel->events.request_fullscreen, &window->request_fullscreen,
		handle_xdg_request_fullscreen);
}

/* ------------------------------------------------------------- popups */

struct popup {
	struct polaris_server *server;
	struct wlr_xdg_popup *popup;
	struct wl_listener commit;
	struct wl_listener reposition;
	struct wl_listener destroy;
};

static void popup_unconstrain(struct popup *popup) {
	/* find the toplevel this popup chain starts at */
	struct wlr_xdg_popup *current = popup->popup;
	while (current->parent) {
		struct wlr_xdg_surface *parent =
			wlr_xdg_surface_try_from_wlr_surface(current->parent);
		if (!parent) {
			/* rooted at a layer surface */
			layer_popup_unconstrain(popup->server, popup->popup);
			return;
		}
		if (parent->role == WLR_XDG_SURFACE_ROLE_TOPLEVEL) {
			struct polaris_window *window;
			wl_list_for_each(window, &popup->server->windows, link) {
				if (window->kind == WINDOW_XDG && window->xdg->base == parent) {
					/* the visible area relative to the parent window */
					struct wlr_box box = {
						.x = -window->tree->node.x,
						.y = -window->tree->node.y,
						.width = popup->server->inner_width,
						.height = popup->server->inner_height,
					};
					wlr_xdg_popup_unconstrain_from_box(popup->popup, &box);
				}
			}
			return;
		}
		if (parent->role != WLR_XDG_SURFACE_ROLE_POPUP || !parent->popup) {
			return;
		}
		current = parent->popup;
	}
}

static void handle_popup_commit(struct wl_listener *listener, void *data) {
	struct popup *popup = wl_container_of(listener, popup, commit);
	if (popup->popup->base->initial_commit) {
		popup_unconstrain(popup);
		wlr_xdg_surface_schedule_configure(popup->popup->base);
	}
}

static void handle_popup_reposition(struct wl_listener *listener, void *data) {
	struct popup *popup = wl_container_of(listener, popup, reposition);
	popup_unconstrain(popup);
}

static void handle_popup_destroy(struct wl_listener *listener, void *data) {
	struct popup *popup = wl_container_of(listener, popup, destroy);
	wl_list_remove(&popup->commit.link);
	wl_list_remove(&popup->reposition.link);
	wl_list_remove(&popup->destroy.link);
	free(popup);
}

static void handle_new_popup(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, new_popup);
	struct wlr_xdg_popup *wlr_popup = data;
	struct popup *popup = calloc(1, sizeof(*popup));
	if (!popup) {
		return;
	}
	popup->server = server;
	popup->popup = wlr_popup;
	/* layer shell popups get their parent later, see layer.c */
	if (wlr_popup->parent) {
		struct wlr_xdg_surface *parent =
			wlr_xdg_surface_try_from_wlr_surface(wlr_popup->parent);
		if (parent && parent->data) {
			wlr_popup->base->data =
				wlr_scene_xdg_surface_create(parent->data, wlr_popup->base);
		}
	}
	LISTEN(&wlr_popup->base->surface->events.commit, &popup->commit, handle_popup_commit);
	LISTEN(&wlr_popup->events.reposition, &popup->reposition, handle_popup_reposition);
	LISTEN(&wlr_popup->events.destroy, &popup->destroy, handle_popup_destroy);
}

/* --------------------------------------------------------- decorations */

static void handle_decoration_mode(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, decoration_mode);
	set_server_side_decoration(window);
}

static void handle_decoration_destroy(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, decoration_destroy);
	unlisten(&window->decoration_mode);
	unlisten(&window->decoration_destroy);
	window->decoration = NULL;
}

static void handle_new_decoration(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, new_decoration);
	struct wlr_xdg_toplevel_decoration_v1 *decoration = data;
	struct polaris_window *window;
	wl_list_for_each(window, &server->windows, link) {
		if (window->kind != WINDOW_XDG || window->xdg != decoration->toplevel) {
			continue;
		}
		window->decoration = decoration;
		LISTEN(&decoration->events.request_mode, &window->decoration_mode,
			handle_decoration_mode);
		LISTEN(&decoration->events.destroy, &window->decoration_destroy,
			handle_decoration_destroy);
		set_server_side_decoration(window);
		return;
	}
}

void window_init(struct polaris_server *server) {
	wl_list_init(&server->windows);
	server->xdg_shell = wlr_xdg_shell_create(server->display, 6);
	LISTEN(&server->xdg_shell->events.new_toplevel, &server->new_toplevel,
		handle_new_toplevel);
	LISTEN(&server->xdg_shell->events.new_popup, &server->new_popup, handle_new_popup);

	/* no client side decorations: windows are meant to fill the screen */
	struct wlr_xdg_decoration_manager_v1 *decorations =
		wlr_xdg_decoration_manager_v1_create(server->display);
	LISTEN(&decorations->events.new_toplevel_decoration, &server->new_decoration,
		handle_new_decoration);
	struct wlr_server_decoration_manager *kde =
		wlr_server_decoration_manager_create(server->display);
	wlr_server_decoration_manager_set_default_mode(kde,
		WLR_SERVER_DECORATION_MANAGER_MODE_SERVER);
}

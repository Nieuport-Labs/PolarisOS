/* Xwayland. The X screen equals the visible area (Xwayland takes it from
 * xdg-output), so X coordinates and our client coordinates are the same. */
#include <xcb/xcb_icccm.h>

#include "server.h"

void xwayland_arrange(struct polaris_window *window) {
	struct polaris_server *server = window->server;
	struct wlr_xwayland_surface *xw = window->xw;
	int x = 0, y = 0;
	int width = server->inner_width, height = server->inner_height;
	if (window_is_dialog(window)) {
		if (xw->width > 0 && xw->width < width) {
			x = (width - xw->width) / 2;
			width = xw->width;
		}
		if (xw->height > 0 && xw->height < height) {
			y = (height - xw->height) / 2;
			height = xw->height;
		}
	} else {
		wlr_xwayland_surface_set_maximized(xw, true, true);
	}
	wlr_xwayland_surface_configure(xw, x, y, width, height);
	if (window->tree) {
		wlr_scene_node_set_position(&window->tree->node, x, y);
	}
}

void xwayland_update_workarea(struct polaris_server *server) {
	if (!server->xwayland || !wlr_xwayland_get_xwm_connection(server->xwayland)) {
		return;
	}
	struct wlr_box area = { 0, 0, server->inner_width, server->inner_height };
	wlr_xwayland_set_workareas(server->xwayland, &area, 1);
}

static void handle_map(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, map);
	struct polaris_server *server = window->server;
	struct wlr_xwayland_surface *xw = window->xw;
	bool unmanaged = xw->override_redirect;

	window->tree = wlr_scene_tree_create(
		server->layers[unmanaged ? LAYER_UNMANAGED : LAYER_WINDOWS]);
	window->tree->node.data = unmanaged ? NULL : window;
	if (!wlr_scene_subsurface_tree_create(window->tree, xw->surface)) {
		return;
	}
	if (unmanaged) {
		/* menus and tooltips place themselves */
		wlr_scene_node_set_position(&window->tree->node, xw->x, xw->y);
		if (wlr_xwayland_surface_override_redirect_wants_focus(xw)) {
			struct wlr_keyboard *keyboard = wlr_seat_get_keyboard(server->seat);
			wlr_seat_keyboard_notify_enter(server->seat, xw->surface,
				keyboard ? keyboard->keycodes : NULL,
				keyboard ? keyboard->num_keycodes : 0,
				keyboard ? &keyboard->modifiers : NULL);
		}
		input_rebase(server);
		return;
	}
	window_handle_map(window);
}

static void handle_unmap(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, unmap);
	struct polaris_server *server = window->server;
	if (window->mapped) {
		window_handle_unmap(window);
	}
	if (window->tree) {
		wlr_scene_node_destroy(&window->tree->node);
		window->tree = NULL;
	}
	if (!server->shutting_down) {
		window_refocus(server);
		input_rebase(server);
	}
}

static void cancel_late_map(struct polaris_window *window) {
	if (window->late_map) {
		wl_event_source_remove(window->late_map);
		window->late_map = NULL;
	}
}

static void handle_late_map(void *data) {
	struct polaris_window *window = data;
	window->late_map = NULL;
	struct wlr_surface *surface = window->xw->surface;
	if (surface && !surface->mapped && wlr_surface_has_buffer(surface)) {
		wlr_surface_map(surface);
	}
}

static void handle_associate(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, associate);
	LISTEN(&window->xw->surface->events.map, &window->map, handle_map);
	LISTEN(&window->xw->surface->events.unmap, &window->unmap, handle_unmap);
	/* Xwayland may have committed the first buffer before the surface was
	 * paired with its X window. A window that never redraws would then stay
	 * unmapped forever, so check once the pairing is complete. */
	if (!window->late_map && wlr_surface_has_buffer(window->xw->surface)) {
		window->late_map = wl_event_loop_add_idle(window->server->loop,
			handle_late_map, window);
	}
}

static void handle_dissociate(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, dissociate);
	cancel_late_map(window);
	unlisten(&window->map);
	unlisten(&window->unmap);
}

static void handle_request_configure(struct wl_listener *listener, void *data) {
	struct polaris_window *window =
		wl_container_of(listener, window, request_configure);
	struct wlr_xwayland_surface_configure_event *event = data;
	struct wlr_xwayland_surface *xw = window->xw;
	/* Before the window is mapped its properties are not all known, so it is
	 * unclear whether it is a dialog: let it keep the size it wants. The
	 * policy is applied on map. */
	if (xw->override_redirect || !window->mapped) {
		wlr_xwayland_surface_configure(xw, event->x, event->y,
			event->width, event->height);
		return;
	}
	if (window_is_dialog(window)) {
		/* honour the size, choose the position */
		int width = event->width, height = event->height;
		int iw = window->server->inner_width, ih = window->server->inner_height;
		width = width > iw ? iw : width;
		height = height > ih ? ih : height;
		int x = (iw - width) / 2, y = (ih - height) / 2;
		wlr_xwayland_surface_configure(xw, x, y, width, height);
		if (window->tree) {
			wlr_scene_node_set_position(&window->tree->node, x, y);
		}
		return;
	}
	xwayland_arrange(window);
}

static void handle_request_fullscreen(struct wl_listener *listener, void *data) {
	struct polaris_window *window =
		wl_container_of(listener, window, request_fullscreen);
	/* granted, but "full screen" is the visible area */
	wlr_xwayland_surface_set_fullscreen(window->xw, window->xw->fullscreen);
	if (!window->xw->override_redirect) {
		xwayland_arrange(window);
	}
}

static void handle_request_maximize(struct wl_listener *listener, void *data) {
	struct polaris_window *window =
		wl_container_of(listener, window, request_maximize);
	if (!window->xw->override_redirect) {
		xwayland_arrange(window);
	}
}

static void handle_request_activate(struct wl_listener *listener, void *data) {
	struct polaris_window *window =
		wl_container_of(listener, window, request_activate);
	/* only within the application that is already in front */
	if (window->mapped && window_root(window) == window->server->active) {
		window_focus(window);
	}
}

static void handle_set_geometry(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, set_geometry);
	if (window->xw->override_redirect && window->tree) {
		wlr_scene_node_set_position(&window->tree->node, window->xw->x, window->xw->y);
	}
}

static void handle_set_override_redirect(struct wl_listener *listener, void *data) {
	struct polaris_window *window =
		wl_container_of(listener, window, set_override_redirect);
	/* if it is shown right now, move it between managed and unmanaged */
	if (window->xw->surface && window->xw->surface->mapped) {
		handle_unmap(&window->unmap, NULL);
		handle_map(&window->map, NULL);
	}
}

static void handle_set_title(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, set_title);
	if (window->mapped) {
		window_changed(window->server);
	}
}

static void handle_set_class(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, set_app_id);
	if (window->mapped) {
		window_changed(window->server);
	}
}

static void handle_destroy(struct wl_listener *listener, void *data) {
	struct polaris_window *window = wl_container_of(listener, window, destroy);
	cancel_late_map(window);
	window_destroy(window);
}

static void handle_new_surface(struct wl_listener *listener, void *data) {
	struct polaris_server *server =
		wl_container_of(listener, server, new_xwayland_surface);
	struct wlr_xwayland_surface *xw = data;
	struct polaris_window *window = window_create(server, WINDOW_XWAYLAND);
	if (!window) {
		return;
	}
	window->xw = xw;
	LISTEN(&xw->events.associate, &window->associate, handle_associate);
	LISTEN(&xw->events.dissociate, &window->dissociate, handle_dissociate);
	LISTEN(&xw->events.destroy, &window->destroy, handle_destroy);
	LISTEN(&xw->events.request_configure, &window->request_configure,
		handle_request_configure);
	LISTEN(&xw->events.request_fullscreen, &window->request_fullscreen,
		handle_request_fullscreen);
	LISTEN(&xw->events.request_maximize, &window->request_maximize,
		handle_request_maximize);
	LISTEN(&xw->events.request_activate, &window->request_activate,
		handle_request_activate);
	LISTEN(&xw->events.set_geometry, &window->set_geometry, handle_set_geometry);
	LISTEN(&xw->events.set_override_redirect, &window->set_override_redirect,
		handle_set_override_redirect);
	LISTEN(&xw->events.set_title, &window->set_title, handle_set_title);
	LISTEN(&xw->events.set_class, &window->set_app_id, handle_set_class);
}

static void handle_ready(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, xwayland_ready);
	server->xwayland_is_ready = true;
	wlr_xwayland_set_seat(server->xwayland, server->seat);
	struct wlr_xcursor *cursor =
		wlr_xcursor_theme_get_cursor(server->cursor_theme, "default");
	if (cursor) {
		struct wlr_xcursor_image *image = cursor->images[0];
		wlr_xwayland_set_cursor(server->xwayland, wlr_xcursor_image_get_buffer(image),
			image->hotspot_x, image->hotspot_y);
	}
	xwayland_update_workarea(server);
}

void xwayland_init(struct polaris_server *server) {
	/* Not lazy: with lazy start the very first X client can create its window
	 * before the window manager is listening, and that window then never
	 * appears. The shell is only started once Xwayland is ready. */
	server->xwayland = wlr_xwayland_create(server->display, server->compositor, false);
	if (!server->xwayland) {
		wlr_log(WLR_ERROR, "Xwayland unavailable, X11 applications will not work");
		unsetenv("DISPLAY");
		return;
	}
	LISTEN(&server->xwayland->events.new_surface, &server->new_xwayland_surface,
		handle_new_surface);
	LISTEN(&server->xwayland->events.ready, &server->xwayland_ready, handle_ready);
	setenv("DISPLAY", server->xwayland->display_name, true);
}

void xwayland_finish(struct polaris_server *server) {
	if (!server->xwayland) {
		return;
	}
	unlisten(&server->new_xwayland_surface);
	unlisten(&server->xwayland_ready);
	wlr_xwayland_destroy(server->xwayland);
	server->xwayland = NULL;
}

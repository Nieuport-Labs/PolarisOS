/*
 * Outputs and the software overscan geometry.
 *
 * Coordinate model: layout coordinates == scene coordinates == what clients see.
 * (0,0) is the top left corner of the visible (inner) rectangle. The physical
 * output is placed at (-left,-top) in the output layout, so one ordinary scene
 * render pass puts client pixels 1:1 at the right place of the panel. Nothing is
 * scaled and no intermediate buffer exists.
 *
 * Clients must believe the screen is only as large as the inner rectangle:
 *   - wl_output: wlroots sends the physical mode; right after it does (bind
 *     and mode changes) we send a second "mode" event with the inner size,
 *     followed by "done". The last mode wins.
 *   - xdg-output: implemented here instead of using wlroots' manager, because
 *     that one can only report the physical (layout) size.
 * Screen capture clients (grim, ...) need the physical truth, otherwise they
 * would squeeze the captured frame into the inner size. They are recognised by
 * having bound the screencopy manager before the output, which is the order the
 * globals are announced in.
 */
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <wayland-server-protocol.h>

#include "server.h"
#include "xdg-output-unstable-v1-protocol.h"

#define XDG_OUTPUT_VERSION 3

struct xdg_output {
	struct wl_list link;
	struct polaris_server *server;
	struct wl_resource *resource;
	struct wlr_output *output; /* NULL once inert */
};

static void find_capture(struct wl_resource *resource, bool *found) {
	const char *class = wl_resource_get_class(resource);
	if (strcmp(class, "zwlr_screencopy_manager_v1") == 0) {
		*found = true;
	}
}

static enum wl_iterator_result capture_iterator(struct wl_resource *resource, void *data) {
	find_capture(resource, data);
	return *(bool *)data ? WL_ITERATOR_STOP : WL_ITERATOR_CONTINUE;
}

static bool client_is_capture(struct wl_client *client) {
	bool found = false;
	wl_client_for_each_resource(client, capture_iterator, &found);
	return found;
}

static void send_inner_mode(struct polaris_server *server, struct wlr_output *output,
		struct wl_resource *resource) {
	wl_output_send_mode(resource, WL_OUTPUT_MODE_CURRENT,
		server->inner_width, server->inner_height, output->refresh);
}

static void send_done(struct wl_resource *resource) {
	if (wl_resource_get_version(resource) >= WL_OUTPUT_DONE_SINCE_VERSION) {
		wl_output_send_done(resource);
	}
}

static void xdg_output_send_geometry(struct xdg_output *xdg) {
	struct polaris_server *server = xdg->server;
	bool capture = client_is_capture(wl_resource_get_client(xdg->resource));
	zxdg_output_v1_send_logical_position(xdg->resource, 0, 0);
	if (capture) {
		zxdg_output_v1_send_logical_size(xdg->resource,
			xdg->output->width, xdg->output->height);
	} else {
		zxdg_output_v1_send_logical_size(xdg->resource,
			server->inner_width, server->inner_height);
	}
	if (wl_resource_get_version(xdg->resource) < 3) {
		zxdg_output_v1_send_done(xdg->resource);
	}
}

/* Tell every bound client about the current size of the primary output. */
static void broadcast_output_geometry(struct polaris_server *server) {
	struct wlr_output *output = server->primary->wlr_output;
	struct wl_resource *resource;
	wl_resource_for_each(resource, &output->resources) {
		if (!client_is_capture(wl_resource_get_client(resource))) {
			send_inner_mode(server, output, resource);
		}
	}
	struct xdg_output *xdg;
	wl_list_for_each(xdg, &server->xdg_outputs, link) {
		if (xdg->output == output) {
			xdg_output_send_geometry(xdg);
		}
	}
	wl_resource_for_each(resource, &output->resources) {
		send_done(resource);
	}
}

static void xdg_output_resource_destroy(struct wl_resource *resource) {
	struct xdg_output *xdg = wl_resource_get_user_data(resource);
	wl_list_remove(&xdg->link);
	free(xdg);
}

static void handle_destroy_request(struct wl_client *client, struct wl_resource *resource) {
	wl_resource_destroy(resource);
}

static const struct zxdg_output_v1_interface xdg_output_impl = {
	.destroy = handle_destroy_request,
};

static void handle_get_xdg_output(struct wl_client *client, struct wl_resource *manager,
		uint32_t id, struct wl_resource *output_resource) {
	struct polaris_server *server = wl_resource_get_user_data(manager);
	struct xdg_output *xdg = calloc(1, sizeof(*xdg));
	if (!xdg) {
		wl_client_post_no_memory(client);
		return;
	}
	xdg->server = server;
	xdg->resource = wl_resource_create(client, &zxdg_output_v1_interface,
		wl_resource_get_version(manager), id);
	if (!xdg->resource) {
		free(xdg);
		wl_client_post_no_memory(client);
		return;
	}
	wl_resource_set_implementation(xdg->resource, &xdg_output_impl, xdg,
		xdg_output_resource_destroy);
	wl_list_insert(&server->xdg_outputs, &xdg->link);

	xdg->output = wlr_output_from_resource(output_resource);
	if (!xdg->output || !server->primary || xdg->output != server->primary->wlr_output) {
		xdg->output = NULL;
		return;
	}
	uint32_t version = wl_resource_get_version(xdg->resource);
	if (version >= ZXDG_OUTPUT_V1_NAME_SINCE_VERSION) {
		zxdg_output_v1_send_name(xdg->resource, xdg->output->name);
	}
	if (version >= ZXDG_OUTPUT_V1_DESCRIPTION_SINCE_VERSION && xdg->output->description) {
		zxdg_output_v1_send_description(xdg->resource, xdg->output->description);
	}
	xdg_output_send_geometry(xdg);
	if (version >= 3) {
		send_done(output_resource);
	}
}

static const struct zxdg_output_manager_v1_interface xdg_output_manager_impl = {
	.destroy = handle_destroy_request,
	.get_xdg_output = handle_get_xdg_output,
};

static void bind_xdg_output_manager(struct wl_client *client, void *data,
		uint32_t version, uint32_t id) {
	struct wl_resource *resource =
		wl_resource_create(client, &zxdg_output_manager_v1_interface, version, id);
	if (!resource) {
		wl_client_post_no_memory(client);
		return;
	}
	wl_resource_set_implementation(resource, &xdg_output_manager_impl, data, NULL);
}

static int clamp_pair(int *a, int *b, int available) {
	if (available < 0) {
		available = 0;
	}
	long long sum = (long long)*a + *b;
	if (sum > available) {
		/* shrink both sides proportionally */
		*a = (int)((long long)*a * available / sum);
		*b = available - *a;
	}
	return *a + *b;
}

/* Recompute the inner rectangle and push it everywhere. */
void output_apply_geometry(struct polaris_server *server) {
	if (!server->primary || server->shutting_down) {
		decor_update(server);
		return;
	}
	struct wlr_output *output = server->primary->wlr_output;
	int width, height;
	wlr_output_transformed_resolution(output, &width, &height);

	struct polaris_margins m = server->config.overscan;
	int horizontal = clamp_pair(&m.left, &m.right, width - MIN_INNER_WIDTH);
	int vertical = clamp_pair(&m.top, &m.bottom, height - MIN_INNER_HEIGHT);

	server->output_width = width;
	server->output_height = height;
	server->margins = m;
	server->inner_width = width - horizontal;
	server->inner_height = height - vertical;
	wlr_log(WLR_INFO, "output %s %dx%d, visible area %dx%d at %d,%d", output->name,
		width, height, server->inner_width, server->inner_height, m.left, m.top);

	struct wlr_output_layout_output *layout_output =
		wlr_output_layout_add(server->output_layout, output, -m.left, -m.top);
	if (!layout_output) {
		wlr_log(WLR_ERROR, "cannot place output in layout");
		return;
	}
	if (!server->primary->scene_output) {
		server->primary->scene_output = wlr_scene_output_create(server->scene, output);
		if (!server->primary->scene_output) {
			return;
		}
		wlr_scene_output_layout_add_output(server->scene_layout, layout_output,
			server->primary->scene_output);
	}

	broadcast_output_geometry(server);
	decor_update(server);
	input_geometry_changed(server);
	layer_arrange(server);
	window_arrange_all(server);
	xwayland_update_workarea(server);
	wlr_output_schedule_frame(output);
}

static void handle_frame(struct wl_listener *listener, void *data) {
	struct polaris_output *output = wl_container_of(listener, output, frame);
	if (!output->scene_output) {
		return;
	}
	wlr_scene_output_commit(output->scene_output, NULL);
	struct timespec now;
	clock_gettime(CLOCK_MONOTONIC, &now);
	wlr_scene_output_send_frame_done(output->scene_output, &now);
}

static void handle_request_state(struct wl_listener *listener, void *data) {
	struct polaris_output *output = wl_container_of(listener, output, request_state);
	const struct wlr_output_event_request_state *event = data;
	wlr_output_commit_state(output->wlr_output, event->state);
}

static void handle_commit(struct wl_listener *listener, void *data) {
	struct polaris_output *output = wl_container_of(listener, output, commit);
	const struct wlr_output_event_commit *event = data;
	if (output == output->server->primary &&
			(event->state->committed & (WLR_OUTPUT_STATE_MODE |
			WLR_OUTPUT_STATE_TRANSFORM))) {
		output_apply_geometry(output->server);
	}
}

static void handle_bind(struct wl_listener *listener, void *data) {
	struct polaris_output *output = wl_container_of(listener, output, bind);
	const struct wlr_output_event_bind *event = data;
	if (output != output->server->primary ||
			client_is_capture(wl_resource_get_client(event->resource))) {
		return;
	}
	send_inner_mode(output->server, output->wlr_output, event->resource);
	send_done(event->resource);
}

static bool parse_requested_mode(const char *text, int *width, int *height, int *refresh) {
	float hz = 0;
	int n = sscanf(text, "%dx%d@%f", width, height, &hz);
	*refresh = (int)(hz * 1000);
	return n >= 2 && *width > 0 && *height > 0;
}

static bool try_enable(struct wlr_output *wlr_output, struct wlr_output_mode *mode,
		int width, int height, int refresh) {
	struct wlr_output_state state;
	wlr_output_state_init(&state);
	wlr_output_state_set_enabled(&state, true);
	if (mode) {
		wlr_output_state_set_mode(&state, mode);
	} else if (width > 0) {
		wlr_output_state_set_custom_mode(&state, width, height, refresh);
	}
	bool ok = wlr_output_commit_state(wlr_output, &state);
	wlr_output_state_finish(&state);
	return ok;
}

static bool enable_output(struct polaris_server *server, struct wlr_output *wlr_output) {
	int width = 0, height = 0, refresh = 0;
	if (server->requested_mode &&
			parse_requested_mode(server->requested_mode, &width, &height, &refresh)) {
		struct wlr_output_mode *mode, *best = NULL;
		wl_list_for_each(mode, &wlr_output->modes, link) {
			if (mode->width != width || mode->height != height) {
				continue;
			}
			if (!best || (refresh && abs(mode->refresh - refresh) <
					abs(best->refresh - refresh))) {
				best = mode;
			}
		}
		if (try_enable(wlr_output, best, width, height, refresh)) {
			return true;
		}
		wlr_log(WLR_ERROR, "mode %s rejected, using the preferred one",
			server->requested_mode);
	}
	struct wlr_output_mode *preferred = wlr_output_preferred_mode(wlr_output);
	if (try_enable(wlr_output, preferred, 0, 0, 0)) {
		return true;
	}
	struct wlr_output_mode *mode;
	wl_list_for_each(mode, &wlr_output->modes, link) {
		if (mode != preferred && try_enable(wlr_output, mode, 0, 0, 0)) {
			return true;
		}
	}
	return false;
}

static bool make_primary(struct polaris_output *output) {
	struct polaris_server *server = output->server;
	if (!enable_output(server, output->wlr_output)) {
		wlr_log(WLR_ERROR, "cannot enable output %s", output->wlr_output->name);
		return false;
	}
	server->primary = output;
	output_apply_geometry(server);
	return true;
}

static void output_remove(struct polaris_output *output) {
	wl_list_remove(&output->frame.link);
	wl_list_remove(&output->request_state.link);
	wl_list_remove(&output->commit.link);
	wl_list_remove(&output->bind.link);
	wl_list_remove(&output->destroy.link);
	wl_list_remove(&output->link);
	free(output);
}

static void handle_destroy(struct wl_listener *listener, void *data) {
	struct polaris_output *output = wl_container_of(listener, output, destroy);
	struct polaris_server *server = output->server;
	bool was_primary = output == server->primary;

	struct xdg_output *xdg;
	wl_list_for_each(xdg, &server->xdg_outputs, link) {
		if (xdg->output == output->wlr_output) {
			xdg->output = NULL;
		}
	}
	if (was_primary) {
		wlr_log(WLR_INFO, "primary output %s removed", output->wlr_output->name);
		if (!server->shutting_down) {
			layer_close_all(server);
		}
		server->primary = NULL;
	}
	/* the scene output and the layout entry go away with the wlr_output */
	output_remove(output);

	if (was_primary && !server->shutting_down) {
		struct polaris_output *next;
		wl_list_for_each(next, &server->outputs, link) {
			if (make_primary(next)) {
				break;
			}
		}
		if (!server->primary) {
			/* keep clients running, they keep their last size */
			server->output_width = 0;
			server->output_height = 0;
			decor_update(server);
		}
	}
}

static void handle_new_output(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, new_output);
	struct wlr_output *wlr_output = data;

	if (wlr_output->non_desktop) {
		return;
	}
	if (!wlr_output_init_render(wlr_output, server->allocator, server->renderer)) {
		wlr_log(WLR_ERROR, "cannot initialise rendering for %s", wlr_output->name);
		return;
	}
	struct polaris_output *output = calloc(1, sizeof(*output));
	if (!output) {
		return;
	}
	output->server = server;
	output->wlr_output = wlr_output;
	wl_list_insert(server->outputs.prev, &output->link);
	LISTEN(&wlr_output->events.frame, &output->frame, handle_frame);
	LISTEN(&wlr_output->events.request_state, &output->request_state, handle_request_state);
	LISTEN(&wlr_output->events.commit, &output->commit, handle_commit);
	LISTEN(&wlr_output->events.bind, &output->bind, handle_bind);
	LISTEN(&wlr_output->events.destroy, &output->destroy, handle_destroy);

	if (!server->primary) {
		make_primary(output);
	} else {
		/* TV box: a single screen. Further outputs stay dark. */
		wlr_log(WLR_INFO, "ignoring additional output %s", wlr_output->name);
		struct wlr_output_state state;
		wlr_output_state_init(&state);
		wlr_output_state_set_enabled(&state, false);
		wlr_output_commit_state(wlr_output, &state);
		wlr_output_state_finish(&state);
	}
}

void output_init(struct polaris_server *server) {
	wl_list_init(&server->outputs);
	wl_list_init(&server->xdg_outputs);
	server->inner_width = 1280;
	server->inner_height = 720;
	server->output_layout = wlr_output_layout_create(server->display);
	server->scene_layout =
		wlr_scene_attach_output_layout(server->scene, server->output_layout);
	wl_global_create(server->display, &zxdg_output_manager_v1_interface,
		XDG_OUTPUT_VERSION, server, bind_xdg_output_manager);
	LISTEN(&server->backend->events.new_output, &server->new_output, handle_new_output);
}

void output_finish(struct polaris_server *server) {
	unlisten(&server->new_output);
}

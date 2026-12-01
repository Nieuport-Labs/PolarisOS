/* wlr-layer-shell, arranged inside the visible area. Exclusive zones only affect
 * other layer surfaces: application windows always fill the whole area. */
#include "server.h"

struct layer_surface {
	struct wl_list link;
	struct polaris_server *server;
	struct wlr_layer_surface_v1 *surface;
	struct wlr_scene_layer_surface_v1 *scene;
	struct wl_listener map;
	struct wl_listener unmap;
	struct wl_listener commit;
	struct wl_listener new_popup;
	struct wl_listener destroy;
};

static struct wlr_scene_tree *tree_for(struct polaris_server *server,
		enum zwlr_layer_shell_v1_layer layer) {
	switch (layer) {
	case ZWLR_LAYER_SHELL_V1_LAYER_BACKGROUND:
		return server->layers[LAYER_BACKGROUND];
	case ZWLR_LAYER_SHELL_V1_LAYER_BOTTOM:
		return server->layers[LAYER_BOTTOM];
	case ZWLR_LAYER_SHELL_V1_LAYER_TOP:
		return server->layers[LAYER_TOP];
	default:
		return server->layers[LAYER_OVERLAY];
	}
}

void layer_arrange(struct polaris_server *server) {
	struct wlr_box full = { 0, 0, server->inner_width, server->inner_height };
	struct wlr_box usable = full;
	/* surfaces reserving space go first */
	for (int exclusive = 1; exclusive >= 0; exclusive--) {
		struct layer_surface *layer;
		wl_list_for_each(layer, &server->layer_surfaces, link) {
			if (layer->surface->initialized &&
					(layer->surface->current.exclusive_zone > 0) == exclusive) {
				wlr_scene_layer_surface_v1_configure(layer->scene, &full, &usable);
			}
		}
	}
}

/* an exclusive top/overlay surface (e.g. an on-screen keyboard) owns the keys */
struct wlr_surface *layer_keyboard_target(struct polaris_server *server) {
	struct layer_surface *layer;
	wl_list_for_each(layer, &server->layer_surfaces, link) {
		struct wlr_layer_surface_v1 *surface = layer->surface;
		if (surface->surface->mapped &&
				surface->current.layer >= ZWLR_LAYER_SHELL_V1_LAYER_TOP &&
				surface->current.keyboard_interactive ==
				ZWLR_LAYER_SURFACE_V1_KEYBOARD_INTERACTIVITY_EXCLUSIVE) {
			return surface->surface;
		}
	}
	return NULL;
}

bool layer_owns_surface(struct polaris_server *server, struct wlr_surface *surface) {
	if (!surface) {
		return false;
	}
	struct wlr_surface *root = wlr_surface_get_root_surface(surface);
	struct layer_surface *layer;
	wl_list_for_each(layer, &server->layer_surfaces, link) {
		if (layer->surface->surface == root) {
			return true;
		}
	}
	return false;
}

void layer_popup_unconstrain(struct polaris_server *server, struct wlr_xdg_popup *popup) {
	struct wlr_xdg_popup *root = popup;
	while (root->parent) {
		struct wlr_xdg_surface *parent =
			wlr_xdg_surface_try_from_wlr_surface(root->parent);
		if (!parent || !parent->popup) {
			break;
		}
		root = parent->popup;
	}
	struct layer_surface *layer;
	wl_list_for_each(layer, &server->layer_surfaces, link) {
		if (layer->surface->surface == root->parent) {
			struct wlr_box box = {
				.x = -layer->scene->tree->node.x,
				.y = -layer->scene->tree->node.y,
				.width = server->inner_width,
				.height = server->inner_height,
			};
			wlr_xdg_popup_unconstrain_from_box(popup, &box);
		}
	}
}

void layer_close_all(struct polaris_server *server) {
	struct layer_surface *layer, *tmp;
	wl_list_for_each_safe(layer, tmp, &server->layer_surfaces, link) {
		wlr_layer_surface_v1_destroy(layer->surface);
	}
}

static void handle_map(struct wl_listener *listener, void *data) {
	struct layer_surface *layer = wl_container_of(listener, layer, map);
	layer_arrange(layer->server);
	window_refocus(layer->server);
	input_rebase(layer->server);
}

static void handle_unmap(struct wl_listener *listener, void *data) {
	struct layer_surface *layer = wl_container_of(listener, layer, unmap);
	window_refocus(layer->server);
	input_rebase(layer->server);
}

static void handle_commit(struct wl_listener *listener, void *data) {
	struct layer_surface *layer = wl_container_of(listener, layer, commit);
	struct wlr_layer_surface_v1 *surface = layer->surface;
	if (!surface->initial_commit && !surface->current.committed) {
		return;
	}
	wlr_scene_node_reparent(&layer->scene->tree->node,
		tree_for(layer->server, surface->current.layer));
	layer_arrange(layer->server);
	if (surface->surface->mapped) {
		window_refocus(layer->server);
	}
}

static void handle_new_popup(struct wl_listener *listener, void *data) {
	struct layer_surface *layer = wl_container_of(listener, layer, new_popup);
	struct wlr_xdg_popup *popup = data;
	popup->base->data = wlr_scene_xdg_surface_create(layer->scene->tree, popup->base);
	/* if the popup's first commit is still to come, window.c unconstrains it */
	if (popup->base->initialized) {
		layer_popup_unconstrain(layer->server, popup);
	}
}

static void handle_destroy(struct wl_listener *listener, void *data) {
	struct layer_surface *layer = wl_container_of(listener, layer, destroy);
	struct polaris_server *server = layer->server;
	wl_list_remove(&layer->map.link);
	wl_list_remove(&layer->unmap.link);
	wl_list_remove(&layer->commit.link);
	wl_list_remove(&layer->new_popup.link);
	wl_list_remove(&layer->destroy.link);
	wl_list_remove(&layer->link);
	free(layer);
	if (!server->shutting_down) {
		layer_arrange(server);
		window_refocus(server);
	}
}

static void handle_new_layer_surface(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, new_layer_surface);
	struct wlr_layer_surface_v1 *surface = data;
	if (!surface->output) {
		if (!server->primary) {
			wlr_layer_surface_v1_destroy(surface);
			return;
		}
		surface->output = server->primary->wlr_output;
	}
	struct layer_surface *layer = calloc(1, sizeof(*layer));
	if (!layer) {
		wlr_layer_surface_v1_destroy(surface);
		return;
	}
	layer->server = server;
	layer->surface = surface;
	layer->scene = wlr_scene_layer_surface_v1_create(
		tree_for(server, surface->pending.layer), surface);
	if (!layer->scene) {
		free(layer);
		wlr_layer_surface_v1_destroy(surface);
		return;
	}
	wl_list_insert(server->layer_surfaces.prev, &layer->link);
	LISTEN(&surface->surface->events.map, &layer->map, handle_map);
	LISTEN(&surface->surface->events.unmap, &layer->unmap, handle_unmap);
	LISTEN(&surface->surface->events.commit, &layer->commit, handle_commit);
	LISTEN(&surface->events.new_popup, &layer->new_popup, handle_new_popup);
	LISTEN(&surface->events.destroy, &layer->destroy, handle_destroy);
}

void layer_init(struct polaris_server *server) {
	wl_list_init(&server->layer_surfaces);
	server->layer_shell = wlr_layer_shell_v1_create(server->display, 4);
	LISTEN(&server->layer_shell->events.new_surface, &server->new_layer_surface,
		handle_new_layer_surface);
}

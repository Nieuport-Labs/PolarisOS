/*
 * The hot corner: resting the pointer in a corner of the visible area leads to
 * the shell and its overview of running applications. It lives in the compositor
 * so that it works above any application, with nothing but a mouse.
 *
 * Only pointer motion starts the countdown. Whatever else puts the pointer into
 * the corner (a smaller visible area, another corner being chosen) does not, and
 * after it fired or was cancelled by a button the pointer has to leave first.
 */
#include <cairo/cairo.h>
#include <math.h>
#include <string.h>
#include <time.h>

#include "server.h"

#define ZONE 12              /* side of the sensitive square, in pixels */
#define DWELL_MS 900
#define TICK_MS 16
#define OVERVIEW_DELAY_MS 90
#define INDICATOR_RADIUS 64  /* at 720 rows, scaled with the visible height */
#define INDICATOR_START 0.2  /* fraction of the radius when it appears */

enum hotcorner_state {
	HOTCORNER_IDLE,    /* the pointer is elsewhere */
	HOTCORNER_DWELL,   /* counting down, indicator shown */
	HOTCORNER_SPENT,   /* nothing happens until the pointer leaves */
};

struct hotcorner {
	enum hotcorner_state state;
	int dwell_ms;
	int64_t started;
	struct wl_event_source *timer;
	struct wl_event_source *overview_timer; /* brings the shell forward a moment after the event */
	struct wlr_scene_buffer *target; /* faint: how far it has to grow */
	struct wlr_scene_buffer *fill;
	int radius; /* the buffers were drawn for this radius, 0 = none */
};

static int64_t now_ms(void) {
	struct timespec now;
	clock_gettime(CLOCK_MONOTONIC, &now);
	return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

/* also what the Windows and Menu keys do */
void server_show_overview(struct polaris_server *server) {
	struct polaris_window *from = server->active;
	if (from && window_is_home(from)) {
		from = NULL;
	}
	uint32_t from_id = from ? from->id : 0;
	if (!window_home(server)) {
		return;
	}
	/* The shell learns about it first and has its overview ready when its window
	 * appears; the other way round the home page would flash for a moment. */
	json_object *event = json_object_new_object();
	json_object_object_add(event, "event", json_object_new_string("overview"));
	json_object_object_add(event, "from",
		from_id ? json_object_new_int64(from_id) : NULL);
	ipc_event(server, event);
	if (server->hotcorner && server->hotcorner->overview_timer) {
		wl_event_source_timer_update(server->hotcorner->overview_timer, OVERVIEW_DELAY_MS);
	} else {
		server_go_home(server);
	}
}

static int handle_overview_delay(void *data) {
	server_go_home(data);
	return 0;
}

static bool pointer_in_zone(struct polaris_server *server) {
	if (server->config.hot_corner == HOT_CORNER_OFF) {
		return false;
	}
	bool top = server->cursor->y < ZONE;
	if (server->config.hot_corner == HOT_CORNER_TOP_LEFT) {
		return top && server->cursor->x < ZONE;
	}
	return top && server->cursor->x >= server->inner_width - ZONE;
}

/* A quarter disc around the top left corner of a radius x radius buffer. */
static struct wlr_buffer *quarter_disc(int radius, double fill, double edge) {
	cairo_surface_t *surface =
		cairo_image_surface_create(CAIRO_FORMAT_ARGB32, radius, radius);
	cairo_t *cr = cairo_create(surface);
	cairo_arc(cr, 0, 0, radius - 1.5, 0, M_PI / 2);
	cairo_line_to(cr, 0, 0);
	cairo_close_path(cr);
	cairo_set_source_rgba(cr, 1, 1, 1, fill);
	cairo_fill(cr);
	/* a dark and a light ring stay visible on any background */
	cairo_set_line_width(cr, 1.5);
	cairo_arc(cr, 0, 0, radius - 1, 0, M_PI / 2);
	cairo_set_source_rgba(cr, 0, 0, 0, edge);
	cairo_stroke(cr);
	cairo_arc(cr, 0, 0, radius - 2.5, 0, M_PI / 2);
	cairo_set_source_rgba(cr, 1, 1, 1, edge);
	cairo_stroke(cr);
	cairo_destroy(cr);
	struct wlr_buffer *buffer = decor_buffer_from_cairo(surface);
	cairo_surface_destroy(surface);
	return buffer;
}

static void hide(struct polaris_server *server) {
	struct hotcorner *corner = server->hotcorner;
	wlr_scene_node_set_enabled(&server->hotcorner_tree->node, false);
	wl_event_source_timer_update(corner->timer, 0);
}

static void place(struct polaris_server *server, struct wlr_scene_buffer *node, int size) {
	bool right = server->config.hot_corner == HOT_CORNER_TOP_RIGHT;
	wlr_scene_buffer_set_transform(node,
		right ? WL_OUTPUT_TRANSFORM_FLIPPED : WL_OUTPUT_TRANSFORM_NORMAL);
	wlr_scene_buffer_set_dest_size(node, size, size);
	wlr_scene_node_set_position(&node->node, right ? server->inner_width - size : 0, 0);
}

static void draw(struct polaris_server *server, double progress) {
	struct hotcorner *corner = server->hotcorner;
	int radius = INDICATOR_RADIUS * server->inner_height / 720;
	radius = radius < 48 ? 48 : radius;
	if (radius != corner->radius) {
		struct wlr_buffer *target = quarter_disc(radius, 0.18, 0.35);
		struct wlr_buffer *fill = quarter_disc(radius, 0.85, 0.8);
		if (target && fill) {
			wlr_scene_buffer_set_buffer(corner->target, target);
			wlr_scene_buffer_set_buffer(corner->fill, fill);
			corner->radius = radius;
		}
		/* the scene keeps its own reference */
		if (target) {
			wlr_buffer_drop(target);
		}
		if (fill) {
			wlr_buffer_drop(fill);
		}
	}
	int size = (int)(radius * (INDICATOR_START + (1 - INDICATOR_START) * progress));
	place(server, corner->target, radius);
	place(server, corner->fill, size < 1 ? 1 : size);
	wlr_scene_node_set_enabled(&server->hotcorner_tree->node, true);
}

static int handle_tick(void *data) {
	struct polaris_server *server = data;
	struct hotcorner *corner = server->hotcorner;
	if (corner->state != HOTCORNER_DWELL) {
		return 0;
	}
	int64_t elapsed = now_ms() - corner->started;
	if (elapsed >= corner->dwell_ms) {
		corner->state = HOTCORNER_SPENT;
		hide(server);
		server_show_overview(server);
		return 0;
	}
	draw(server, (double)elapsed / corner->dwell_ms);
	wl_event_source_timer_update(corner->timer, TICK_MS);
	return 0;
}

void hotcorner_motion(struct polaris_server *server) {
	struct hotcorner *corner = server->hotcorner;
	if (!pointer_in_zone(server)) {
		if (corner->state != HOTCORNER_IDLE) {
			corner->state = HOTCORNER_IDLE;
			hide(server);
		}
		return;
	}
	if (corner->state != HOTCORNER_IDLE) {
		return;
	}
	/* not while something is dragged, nor over the calibration pattern */
	if (server->seat->pointer_state.button_count > 0 || server->calibration ||
			!window_home(server)) {
		corner->state = HOTCORNER_SPENT;
		return;
	}
	corner->state = HOTCORNER_DWELL;
	corner->started = now_ms();
	corner->radius = 0; /* draw anew: the renderer may have been replaced */
	draw(server, 0);
	wl_event_source_timer_update(corner->timer, TICK_MS);
}

/* a click or a change of the surroundings: forget the countdown */
void hotcorner_cancel(struct polaris_server *server) {
	struct hotcorner *corner = server->hotcorner;
	if (!corner || !server->cursor) {
		return;
	}
	hide(server);
	corner->state = pointer_in_zone(server) ? HOTCORNER_SPENT : HOTCORNER_IDLE;
}

void hotcorner_init(struct polaris_server *server) {
	struct hotcorner *corner = calloc(1, sizeof(*corner));
	if (!corner) {
		abort();
	}
	const char *dwell = getenv("POLARIS_HOT_CORNER_MS");
	corner->dwell_ms = dwell && atoi(dwell) > 0 ? atoi(dwell) : DWELL_MS;
	corner->timer = wl_event_loop_add_timer(server->loop, handle_tick, server);
	corner->overview_timer = wl_event_loop_add_timer(server->loop, handle_overview_delay, server);
	corner->target = wlr_scene_buffer_create(server->hotcorner_tree, NULL);
	corner->fill = wlr_scene_buffer_create(server->hotcorner_tree, NULL);
	wlr_scene_node_set_enabled(&server->hotcorner_tree->node, false);
	server->hotcorner = corner;
}

/* the scene nodes go away with the scene */
void hotcorner_finish(struct polaris_server *server) {
	if (!server->hotcorner) {
		return;
	}
	wl_event_source_remove(server->hotcorner->timer);
	wl_event_source_remove(server->hotcorner->overview_timer);
	free(server->hotcorner);
	server->hotcorner = NULL;
}

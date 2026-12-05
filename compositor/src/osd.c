/*
 * The volume indicator. The volume keys are handled here, so that they work above any
 * application; the bar is drawn here as well, for the same reason. The new level is read
 * back from WirePlumber, so the bar shows what the system really did (a limit, a muted output).
 */
#include <cairo/cairo.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#include "server.h"

#define SHOW_MS 1800
#define WIDTH 320   /* at 720 rows, scaled with the visible height */
#define HEIGHT 52

struct osd {
	struct wlr_scene_buffer *node;
	struct wl_event_source *hide_timer;
	struct wl_event_source *reader; /* the answer of the helper */
	int fd;
	char text[160];
	size_t length;
	int last_height; /* the bar was drawn for this visible height */
};

static void hide(struct polaris_server *server) {
	wlr_scene_node_set_enabled(&server->osd->node->node, false);
	wl_event_source_timer_update(server->osd->hide_timer, 0);
}

static void rounded(cairo_t *cr, double x, double y, double w, double h, double r) {
	cairo_new_sub_path(cr);
	cairo_arc(cr, x + w - r, y + r, r, -M_PI / 2, 0);
	cairo_arc(cr, x + w - r, y + h - r, r, 0, M_PI / 2);
	cairo_arc(cr, x + r, y + h - r, r, M_PI / 2, M_PI);
	cairo_arc(cr, x + r, y + r, r, M_PI, 3 * M_PI / 2);
	cairo_close_path(cr);
}

static void show(struct polaris_server *server, double level, bool muted) {
	struct osd *osd = server->osd;
	int height = server->inner_height;
	double s = height / 720.0;
	if (s < 0.5) {
		s = 0.5;
	}
	int w = (int)(WIDTH * s), h = (int)(HEIGHT * s);
	cairo_surface_t *surface = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, w, h);
	cairo_t *cr = cairo_create(surface);

	/* a calm dark capsule with a hairline edge, no heavy outline */
	rounded(cr, 0.5, 0.5, w - 1, h - 1, h / 2.0);
	cairo_set_source_rgba(cr, 0.09, 0.10, 0.12, 0.94);
	cairo_fill_preserve(cr);
	cairo_set_source_rgba(cr, 1, 1, 1, 0.08);
	cairo_set_line_width(cr, 1);
	cairo_stroke(cr);

	/* the loudspeaker */
	double ix = h * 0.40, iy = h / 2.0, k = h * 0.11;
	cairo_set_source_rgba(cr, 1, 1, 1, muted ? 0.55 : 1);
	cairo_move_to(cr, ix - k * 1.5, iy - k);
	cairo_line_to(cr, ix - k * 0.4, iy - k);
	cairo_line_to(cr, ix + k * 0.9, iy - k * 2);
	cairo_line_to(cr, ix + k * 0.9, iy + k * 2);
	cairo_line_to(cr, ix - k * 0.4, iy + k);
	cairo_line_to(cr, ix - k * 1.5, iy + k);
	cairo_close_path(cr);
	cairo_fill(cr);
	cairo_set_line_width(cr, k * 0.55);
	cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND);
	if (muted) {
		cairo_move_to(cr, ix + k * 1.7, iy - k * 1.2);
		cairo_line_to(cr, ix + k * 3.7, iy + k * 1.2);
		cairo_move_to(cr, ix + k * 3.7, iy - k * 1.2);
		cairo_line_to(cr, ix + k * 1.7, iy + k * 1.2);
		cairo_stroke(cr);
	} else {
		cairo_arc(cr, ix + k * 0.9, iy, k * 1.9, -M_PI / 4, M_PI / 4);
		cairo_stroke(cr);
		if (level > 0.5) {
			cairo_arc(cr, ix + k * 0.9, iy, k * 3.1, -M_PI / 4, M_PI / 4);
			cairo_stroke(cr);
		}
	}

	/* the bar */
	double left = h * 1.0, right = w - h * 1.3, bar = h * 0.12;
	double top = (h - bar) / 2;
	if (level < 0) {
		level = 0;
	} else if (level > 1) {
		level = 1;
	}
	rounded(cr, left, top, right - left, bar, bar / 2);
	cairo_set_source_rgba(cr, 1, 1, 1, 0.2);
	cairo_fill(cr);
	if (level > 0.001) {
		double fill = (right - left) * level;
		rounded(cr, left, top, fill < bar ? bar : fill, bar, bar / 2);
		cairo_set_source_rgba(cr, 1, 1, 1, muted ? 0.45 : 1);
		cairo_fill(cr);
	}

	/* the number */
	char number[16];
	snprintf(number, sizeof(number), "%d", (int)floor(level * 100 + 0.5));
	cairo_select_font_face(cr, "sans-serif", CAIRO_FONT_SLANT_NORMAL, CAIRO_FONT_WEIGHT_NORMAL);
	cairo_set_font_size(cr, h * 0.32);
	cairo_text_extents_t extents;
	cairo_text_extents(cr, number, &extents);
	cairo_set_source_rgba(cr, 1, 1, 1, muted ? 0.55 : 1);
	cairo_move_to(cr, w - h * 0.5 - extents.width - extents.x_bearing, h / 2.0 + extents.height / 2);
	cairo_show_text(cr, number);

	cairo_destroy(cr);
	struct wlr_buffer *buffer = decor_buffer_from_cairo(surface);
	cairo_surface_destroy(surface);
	if (!buffer) {
		return;
	}
	wlr_scene_buffer_set_buffer(osd->node, buffer);
	wlr_buffer_drop(buffer);
	wlr_scene_buffer_set_dest_size(osd->node, w, h);
	wlr_scene_node_set_position(&osd->node->node, (server->inner_width - w) / 2,
		server->inner_height - h - (int)(48 * s));
	wlr_scene_node_set_enabled(&osd->node->node, true);
	wl_event_source_timer_update(osd->hide_timer, SHOW_MS);
}

static void stop_reading(struct osd *osd) {
	if (osd->reader) {
		wl_event_source_remove(osd->reader);
		osd->reader = NULL;
	}
	if (osd->fd >= 0) {
		close(osd->fd);
		osd->fd = -1;
	}
	osd->length = 0;
}

/* "Volume: 0.45" or "Volume: 0.45 [MUTED]" */
static bool parse(const char *text, double *level, bool *muted) {
	const char *at = strstr(text, "Volume:");
	if (!at) {
		return false;
	}
	char *end = NULL;
	double value = strtod(at + 7, &end);
	if (end == at + 7) {
		return false;
	}
	*level = value;
	*muted = strstr(text, "[MUTED]") != NULL;
	return true;
}

static int handle_answer(int fd, uint32_t mask, void *data) {
	struct polaris_server *server = data;
	struct osd *osd = server->osd;
	bool done = (mask & (WL_EVENT_HANGUP | WL_EVENT_ERROR)) != 0;
	if (mask & WL_EVENT_READABLE) {
		ssize_t n = read(fd, osd->text + osd->length, sizeof(osd->text) - 1 - osd->length);
		if (n > 0) {
			osd->length += (size_t)n;
		} else if (n == 0 || (errno != EAGAIN && errno != EINTR)) {
			done = true;
		}
		if (osd->length >= sizeof(osd->text) - 1) {
			done = true;
		}
	}
	if (done) {
		osd->text[osd->length] = '\0';
		double level;
		bool muted;
		if (parse(osd->text, &level, &muted)) {
			show(server, level, muted);
		}
		stop_reading(osd);
	}
	return 0;
}

/* Runs wpctl with the arguments, then asks for the level; the answer comes back on a pipe.
 * The helper is not waited for (it is started the way server_spawn_detached does). */
void osd_volume(struct polaris_server *server, const char *verb, const char *argument) {
	struct osd *osd = server->osd;
	if (!osd) {
		return;
	}
	int fds[2];
	if (pipe2(fds, O_CLOEXEC) != 0) {
		return;
	}
	pid_t pid = fork();
	if (pid == 0) {
		server_prepare_child();
		if (fork() == 0) {
			dup2(fds[1], STDOUT_FILENO);
			const char *script = "wpctl \"$@\" && exec wpctl get-volume @DEFAULT_AUDIO_SINK@";
			if (strcmp(verb, "set-volume") == 0) {
				execlp("sh", "sh", "-c", script, "sh", verb, "-l", "1.0",
					"@DEFAULT_AUDIO_SINK@", argument, (char *)NULL);
			} else {
				execlp("sh", "sh", "-c", script, "sh", verb,
					"@DEFAULT_AUDIO_SINK@", argument, (char *)NULL);
			}
			_exit(127);
		}
		_exit(0);
	}
	close(fds[1]);
	if (pid > 0) {
		waitpid(pid, NULL, 0);
	} else {
		close(fds[0]);
		return;
	}
	stop_reading(osd); /* a newer key press wins */
	fcntl(fds[0], F_SETFL, fcntl(fds[0], F_GETFL) | O_NONBLOCK);
	osd->fd = fds[0];
	osd->reader = wl_event_loop_add_fd(server->loop, fds[0], WL_EVENT_READABLE, handle_answer, server);
}

static int handle_hide(void *data) {
	hide(data);
	return 0;
}

void osd_init(struct polaris_server *server) {
	struct osd *osd = calloc(1, sizeof(*osd));
	if (!osd) {
		abort();
	}
	osd->fd = -1;
	osd->hide_timer = wl_event_loop_add_timer(server->loop, handle_hide, server);
	osd->node = wlr_scene_buffer_create(server->osd_tree, NULL);
	wlr_scene_node_set_enabled(&osd->node->node, false);
	server->osd = osd;
}

void osd_finish(struct polaris_server *server) {
	struct osd *osd = server->osd;
	if (!osd) {
		return;
	}
	stop_reading(osd);
	wl_event_source_remove(osd->hide_timer);
	free(osd);
	server->osd = NULL;
}

#ifndef POLARIS_SERVER_H
#define POLARIS_SERVER_H

#include <json-c/json.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/types.h>
#include <wayland-server-core.h>
#include <wlr/backend.h>
#include <wlr/backend/session.h>
#include <wlr/render/allocator.h>
#include <wlr/render/wlr_renderer.h>
#include <wlr/types/wlr_compositor.h>
#include <wlr/types/wlr_cursor.h>
#include <wlr/types/wlr_cursor_shape_v1.h>
#include <wlr/types/wlr_data_device.h>
#include <wlr/types/wlr_layer_shell_v1.h>
#include <wlr/types/wlr_output.h>
#include <wlr/types/wlr_output_layout.h>
#include <wlr/types/wlr_primary_selection.h>
#include <wlr/types/wlr_scene.h>
#include <wlr/types/wlr_seat.h>
#include <wlr/types/wlr_server_decoration.h>
#include <wlr/types/wlr_virtual_keyboard_v1.h>
#include <wlr/types/wlr_virtual_pointer_v1.h>
#include <wlr/types/wlr_xdg_decoration_v1.h>
#include <wlr/types/wlr_xdg_shell.h>
#include <wlr/util/box.h>
#include <wlr/util/log.h>
#include <wlr/xcursor.h>
#include <wlr/xwayland.h>

#define HOME_APP_ID "polaris-shell"
#define MIN_INNER_WIDTH 640
#define MIN_INNER_HEIGHT 360

/* ---------------------------------------------------------------- config */

struct polaris_margins {
	int top, right, bottom, left;
};

enum surround_mode {
	SURROUND_BLACK,
	SURROUND_COLOR,
	SURROUND_BLUR,
};

enum hot_corner {
	HOT_CORNER_TOP_LEFT,
	HOT_CORNER_TOP_RIGHT,
	HOT_CORNER_OFF,
};

struct polaris_config {
	struct polaris_margins overscan; /* requested, in physical pixels */
	enum surround_mode surround_mode;
	char color[8];                   /* "#rrggbb" */
	char *image;                     /* never NULL after config_load */
	enum hot_corner hot_corner;      /* ui.hotCorner */
};

void config_load(struct polaris_config *config, const char *path);
void config_finish(struct polaris_config *config);
bool config_valid_color(const char *text);
bool config_parse_mode(const char *text, enum surround_mode *mode);
const char *config_mode_name(enum surround_mode mode);
bool config_parse_hot_corner(const char *text, enum hot_corner *corner);
const char *config_hot_corner_name(enum hot_corner corner);

/* ---------------------------------------------------------------- server */

struct polaris_output {
	struct polaris_server *server;
	struct wl_list link;
	struct wlr_output *wlr_output;
	struct wlr_scene_output *scene_output; /* only set for the primary one */
	struct wl_listener frame;
	struct wl_listener request_state;
	struct wl_listener commit;
	struct wl_listener bind;
	struct wl_listener destroy;
};

enum window_kind {
	WINDOW_XDG,
	WINDOW_XWAYLAND,
};

struct polaris_window {
	struct polaris_server *server;
	struct wl_list link; /* server.windows, creation order */
	uint32_t id;
	enum window_kind kind;
	struct wlr_xdg_toplevel *xdg;
	struct wlr_xwayland_surface *xw;
	struct wlr_scene_tree *tree; /* positioned container in the windows tree */
	struct wlr_xdg_toplevel_decoration_v1 *decoration;
	bool mapped;
	uint64_t focus_seq;

	struct wl_listener map;
	struct wl_listener unmap;
	struct wl_listener commit;
	struct wl_listener destroy;
	struct wl_listener set_title;
	struct wl_listener set_app_id;
	struct wl_listener set_parent;
	struct wl_listener request_maximize;
	struct wl_listener request_fullscreen;
	struct wl_listener decoration_mode;
	struct wl_listener decoration_destroy;
	/* Xwayland only */
	struct wl_listener associate;
	struct wl_listener dissociate;
	struct wl_listener request_configure;
	struct wl_listener request_activate;
	struct wl_listener set_override_redirect;
	struct wl_listener set_geometry;
	struct wl_event_source *late_map;
};

enum scene_layer {
	/* bottom to top, everything here receives input */
	LAYER_BACKGROUND,
	LAYER_BOTTOM,
	LAYER_WINDOWS,
	LAYER_UNMANAGED,
	LAYER_TOP,
	LAYER_OVERLAY,
	LAYER_COUNT,
};

struct _cairo_surface;
struct ipc;
struct decor;
struct hotcorner;
struct osd;

struct polaris_server {
	struct wl_display *display;
	struct wl_event_loop *loop;
	struct wlr_backend *backend;
	struct wlr_session *session;
	struct wlr_renderer *renderer;
	struct wlr_allocator *allocator;
	struct wlr_compositor *compositor;
	struct wlr_scene *scene;
	struct wlr_scene_output_layout *scene_layout;
	struct wlr_scene_tree *content; /* all client content */
	struct wlr_scene_tree *layers[LAYER_COUNT];
	struct wlr_scene_tree *drag_tree;
	struct wlr_scene_tree *hotcorner_tree;
	struct wlr_scene_tree *osd_tree;
	struct wlr_scene_tree *cursor_tree;
	struct wlr_scene_tree *surround_tree;
	struct wlr_scene_tree *calibration_tree;
	struct wlr_output_layout *output_layout;

	struct wlr_xdg_shell *xdg_shell;
	struct wlr_layer_shell_v1 *layer_shell;
	struct wlr_seat *seat;
	struct wlr_cursor *cursor;
	struct wlr_xwayland *xwayland;
	bool xwayland_is_ready;

	struct wl_list outputs;      /* polaris_output.link */
	struct polaris_output *primary;
	int output_width, output_height; /* physical size of the primary output */
	struct polaris_margins margins;  /* applied (clamped) overscan */
	int inner_width, inner_height;   /* what clients get to see */
	const char *requested_mode;      /* --mode WxH[@Hz] */

	struct wl_list windows; /* polaris_window.link */
	struct wl_list layer_surfaces;
	struct polaris_window *active; /* active main window */
	uint32_t next_window_id;
	uint64_t focus_counter;

	struct polaris_config config;
	bool calibration;
	struct decor *decor;
	struct ipc *ipc;
	struct hotcorner *hotcorner;
	struct osd *osd;

	/* input */
	struct wl_list keyboards;
	struct wlr_xcursor_theme *cursor_theme;
	struct wl_event_source *cursor_timer;
	int cursor_timeout_ms;
	bool pointer_used;   /* a pointer has moved at least once */
	bool cursor_visible;
	struct wlr_surface *cursor_surface; /* client provided cursor */
	int cursor_hotspot_x, cursor_hotspot_y;
	struct wlr_scene_node *cursor_node;
	struct wl_listener cursor_surface_commit;
	struct wl_listener cursor_surface_destroy;
	double focus_origin_x, focus_origin_y; /* of the pointer focus surface */
	bool super_alone;

	pid_t shell_pid;
	bool terminating;
	int exit_status;
	bool shutting_down;

	struct wl_list xdg_outputs;

	/* listeners on long lived objects, all removed before teardown */
	struct wl_listener new_output;
	struct wl_listener renderer_lost;
	struct wl_listener new_toplevel;
	struct wl_listener new_popup;
	struct wl_listener new_decoration;
	struct wl_listener new_layer_surface;
	struct wl_listener new_input;
	struct wl_listener new_virtual_keyboard;
	struct wl_listener new_virtual_pointer;
	struct wl_listener cursor_motion;
	struct wl_listener cursor_motion_absolute;
	struct wl_listener cursor_button;
	struct wl_listener cursor_axis;
	struct wl_listener cursor_frame;
	struct wl_listener touch_down;
	struct wl_listener touch_up;
	struct wl_listener touch_motion;
	struct wl_listener touch_cancel;
	bool touch_active;
	int32_t touch_id; /* the finger acting as the pointer */
	struct wl_listener request_set_cursor;
	struct wl_listener request_set_shape;
	struct wl_listener request_set_selection;
	struct wl_listener request_set_primary_selection;
	struct wl_listener request_start_drag;
	struct wl_listener start_drag;
	struct wl_listener new_xwayland_surface;
	struct wl_listener xwayland_ready;
};

#define LISTEN(signal, listener, handler) do { \
		(listener)->notify = (handler); \
		wl_signal_add((signal), (listener)); \
	} while (0)

/* remove a listener that may not be attached */
static inline void unlisten(struct wl_listener *listener) {
	if (listener->link.next != NULL) {
		wl_list_remove(&listener->link);
		listener->link.next = NULL;
		listener->link.prev = NULL;
	}
}

/* output.c */
void output_init(struct polaris_server *server);
void output_finish(struct polaris_server *server);
void output_apply_geometry(struct polaris_server *server);

/* decor.c */
void decor_init(struct polaris_server *server);
void decor_finish(struct polaris_server *server);
void decor_update(struct polaris_server *server);
void decor_invalidate_image(struct polaris_server *server);
/* copies an ARGB32 image surface; the caller drops the buffer */
struct wlr_buffer *decor_buffer_from_cairo(struct _cairo_surface *surface);

/* osd.c */
void osd_init(struct polaris_server *server);
void osd_finish(struct polaris_server *server);
void osd_volume(struct polaris_server *server, const char *verb, const char *argument);

/* hotcorner.c */
void hotcorner_init(struct polaris_server *server);
void hotcorner_finish(struct polaris_server *server);
void hotcorner_motion(struct polaris_server *server);
void hotcorner_cancel(struct polaris_server *server);
/* the shell comes to the front and shows the running applications */
void server_show_overview(struct polaris_server *server);

/* window.c */
void window_init(struct polaris_server *server);
struct polaris_window *window_create(struct polaris_server *server, enum window_kind kind);
void window_destroy(struct polaris_window *window);
void window_handle_map(struct polaris_window *window);
void window_handle_unmap(struct polaris_window *window);
void window_arrange(struct polaris_window *window);
void window_arrange_all(struct polaris_server *server);
bool window_is_dialog(struct polaris_window *window);
bool window_is_home(struct polaris_window *window);
struct polaris_window *window_root(struct polaris_window *window);
struct polaris_window *window_by_id(struct polaris_server *server, uint32_t id);
struct polaris_window *window_home(struct polaris_server *server);
struct polaris_window *window_focused(struct polaris_server *server);
struct wlr_surface *window_surface(struct polaris_window *window);
void window_focus(struct polaris_window *window);
void window_activate(struct polaris_window *window);
void window_refocus(struct polaris_server *server);
void window_close(struct polaris_window *window);
void window_changed(struct polaris_server *server);
bool server_go_home(struct polaris_server *server);
json_object *window_list_json(struct polaris_server *server);

/* layer.c */
void layer_init(struct polaris_server *server);
void layer_arrange(struct polaris_server *server);
void layer_close_all(struct polaris_server *server);
struct wlr_surface *layer_keyboard_target(struct polaris_server *server);
bool layer_owns_surface(struct polaris_server *server, struct wlr_surface *surface);
void layer_popup_unconstrain(struct polaris_server *server, struct wlr_xdg_popup *popup);

/* xwayland.c */
void xwayland_init(struct polaris_server *server);
void xwayland_finish(struct polaris_server *server);
void xwayland_arrange(struct polaris_window *window);
void xwayland_update_workarea(struct polaris_server *server);

/* input.c */
void input_init(struct polaris_server *server);
void input_finish(struct polaris_server *server);
void input_geometry_changed(struct polaris_server *server);
void input_rebase(struct polaris_server *server);

/* ipc.c */
bool ipc_init(struct polaris_server *server);
void ipc_finish(struct polaris_server *server);
const char *ipc_path(struct polaris_server *server);
void ipc_event(struct polaris_server *server, json_object *event); /* takes ownership */
void ipc_event_simple(struct polaris_server *server, const char *name);
void ipc_event_state(struct polaris_server *server);

/* main.c */
void server_spawn_detached(char *const argv[]);
void server_prepare_child(void);

#endif

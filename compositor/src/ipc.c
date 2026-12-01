/* Line based JSON protocol on $XDG_RUNTIME_DIR/polaris-compositor.sock, see
 * docs/INTERFACES.md. Everything is non blocking: a client that does not read
 * is disconnected instead of stalling the compositor. */
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>
#include <wlr/backend/headless.h>
#include <wlr/backend/multi.h>

#include "server.h"

#define MAX_LINE (64 * 1024)
#define MAX_PENDING (1024 * 1024)
#define MAX_CLIENTS 64

struct ipc_client {
	struct wl_list link;
	struct ipc *ipc;
	int fd;
	struct wl_event_source *source;
	bool subscribed;
	bool dead;
	char *in;
	size_t in_len;
	char *out;
	size_t out_len;
};

struct ipc {
	struct polaris_server *server;
	int fd;
	char path[sizeof(((struct sockaddr_un *)0)->sun_path)];
	struct wl_event_source *source;
	struct wl_list clients;
	int client_count;
};

static void client_destroy(struct ipc_client *client) {
	client->ipc->client_count--;
	wl_list_remove(&client->link);
	wl_event_source_remove(client->source);
	close(client->fd);
	free(client->in);
	free(client->out);
	free(client);
}

static void client_flush(struct ipc_client *client) {
	while (client->out_len > 0 && !client->dead) {
		ssize_t n = send(client->fd, client->out, client->out_len, MSG_NOSIGNAL);
		if (n > 0) {
			client->out_len -= n;
			memmove(client->out, client->out + n, client->out_len);
		} else if (n < 0 && errno == EINTR) {
			continue;
		} else if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
			break;
		} else {
			client->dead = true;
		}
	}
	wl_event_source_fd_update(client->source,
		WL_EVENT_READABLE | (client->out_len ? WL_EVENT_WRITABLE : 0));
}

static void client_send(struct ipc_client *client, json_object *message) {
	const char *text = json_object_to_json_string_ext(message,
		JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE);
	size_t len = strlen(text);
	char *out = NULL;
	if (client->out_len + len + 1 <= MAX_PENDING) {
		out = realloc(client->out, client->out_len + len + 1);
	}
	if (!out) {
		/* destroyed from its own event handler once the hangup arrives */
		client->dead = true;
		shutdown(client->fd, SHUT_RDWR);
		return;
	}
	client->out = out;
	memcpy(out + client->out_len, text, len);
	out[client->out_len + len] = '\n';
	client->out_len += len + 1;
	client_flush(client);
}

void ipc_event(struct polaris_server *server, json_object *event) {
	if (server->ipc) {
		struct ipc_client *client;
		wl_list_for_each(client, &server->ipc->clients, link) {
			if (client->subscribed && !client->dead) {
				client_send(client, event);
			}
		}
	}
	json_object_put(event);
}

void ipc_event_simple(struct polaris_server *server, const char *name) {
	json_object *event = json_object_new_object();
	json_object_object_add(event, "event", json_object_new_string(name));
	ipc_event(server, event);
}

/* ------------------------------------------------------------ replies */

static void add_int(json_object *object, const char *key, int value) {
	json_object_object_add(object, key, json_object_new_int(value));
}

static json_object *size_json(int width, int height) {
	json_object *size = json_object_new_object();
	add_int(size, "width", width);
	add_int(size, "height", height);
	return size;
}

static json_object *overscan_json(struct polaris_server *server) {
	/* without an output nothing can be clamped yet */
	struct polaris_margins m = server->primary ? server->margins : server->config.overscan;
	json_object *overscan = json_object_new_object();
	add_int(overscan, "top", m.top);
	add_int(overscan, "right", m.right);
	add_int(overscan, "bottom", m.bottom);
	add_int(overscan, "left", m.left);
	return overscan;
}

static json_object *surround_json(struct polaris_server *server) {
	json_object *surround = json_object_new_object();
	json_object_object_add(surround, "mode",
		json_object_new_string(config_mode_name(server->config.surround_mode)));
	json_object_object_add(surround, "color",
		json_object_new_string(server->config.color));
	json_object_object_add(surround, "image",
		json_object_new_string(server->config.image));
	return surround;
}

static void add_state(struct polaris_server *server, json_object *object) {
	json_object_object_add(object, "output",
		size_json(server->output_width, server->output_height));
	json_object_object_add(object, "inner",
		size_json(server->inner_width, server->inner_height));
	json_object_object_add(object, "overscan", overscan_json(server));
	json_object_object_add(object, "surround", surround_json(server));
	json_object_object_add(object, "calibration",
		json_object_new_boolean(server->calibration));
	json_object_object_add(object, "hot_corner", json_object_new_string(
		config_hot_corner_name(server->config.hot_corner)));
}

void ipc_event_state(struct polaris_server *server) {
	json_object *event = json_object_new_object();
	json_object_object_add(event, "event", json_object_new_string("state"));
	add_state(server, event);
	ipc_event(server, event);
}

static json_object *reply_ok(void) {
	json_object *reply = json_object_new_object();
	json_object_object_add(reply, "ok", json_object_new_boolean(true));
	return reply;
}

static json_object *reply_error(const char *error) {
	json_object *reply = json_object_new_object();
	json_object_object_add(reply, "ok", json_object_new_boolean(false));
	json_object_object_add(reply, "error", json_object_new_string(error));
	return reply;
}

/* 1 = present and valid, 0 = absent, -1 = wrong type */
static int get_int(json_object *request, const char *key, int *value) {
	json_object *field;
	if (!json_object_object_get_ex(request, key, &field)) {
		return 0;
	}
	if (!json_object_is_type(field, json_type_int)) {
		return -1;
	}
	int64_t v = json_object_get_int64(field);
	if (v > INT_MAX / 4) {
		v = INT_MAX / 4;
	}
	*value = v < 0 ? 0 : (int)v;
	return 1;
}

static int get_text(json_object *request, const char *key, const char **value) {
	json_object *field;
	if (!json_object_object_get_ex(request, key, &field)) {
		return 0;
	}
	if (!json_object_is_type(field, json_type_string)) {
		return -1;
	}
	*value = json_object_get_string(field);
	return 1;
}

static json_object *cmd_set_overscan(struct polaris_server *server, json_object *request) {
	struct polaris_margins m = server->config.overscan;
	if (get_int(request, "top", &m.top) < 0 ||
			get_int(request, "right", &m.right) < 0 ||
			get_int(request, "bottom", &m.bottom) < 0 ||
			get_int(request, "left", &m.left) < 0) {
		return reply_error("top, right, bottom and left must be integers");
	}
	server->config.overscan = m;
	output_apply_geometry(server);
	ipc_event_state(server);
	json_object *reply = reply_ok();
	json_object_object_add(reply, "overscan", overscan_json(server));
	return reply;
}

static json_object *cmd_set_surround(struct polaris_server *server, json_object *request) {
	const char *mode_text = NULL, *color = NULL, *image = NULL;
	enum surround_mode mode;
	if (get_text(request, "mode", &mode_text) != 1 ||
			!config_parse_mode(mode_text, &mode)) {
		return reply_error("mode must be black, color or blur");
	}
	int has_color = get_text(request, "color", &color);
	if (has_color < 0 || (has_color && !config_valid_color(color))) {
		return reply_error("color must look like #rrggbb");
	}
	int has_image = get_text(request, "image", &image);
	if (has_image < 0) {
		return reply_error("image must be a path");
	}
	if (has_image) {
		char *copy = strdup(image);
		if (!copy) {
			return reply_error("out of memory");
		}
		free(server->config.image);
		server->config.image = copy;
	}
	if (has_color) {
		memcpy(server->config.color, color, sizeof(server->config.color));
	}
	server->config.surround_mode = mode;
	/* the file behind the same path may have changed */
	decor_invalidate_image(server);
	decor_update(server);
	ipc_event_state(server);
	json_object *reply = reply_ok();
	json_object_object_add(reply, "surround", surround_json(server));
	return reply;
}

static json_object *cmd_set_calibration(struct polaris_server *server,
		json_object *request) {
	json_object *enabled;
	if (!json_object_object_get_ex(request, "enabled", &enabled) ||
			!json_object_is_type(enabled, json_type_boolean)) {
		return reply_error("enabled must be true or false");
	}
	server->calibration = json_object_get_boolean(enabled);
	hotcorner_cancel(server);
	decor_update(server);
	ipc_event_state(server);
	return reply_ok();
}

static json_object *cmd_set_hot_corner(struct polaris_server *server,
		json_object *request) {
	const char *text = NULL;
	enum hot_corner corner;
	if (get_text(request, "corner", &text) != 1 ||
			!config_parse_hot_corner(text, &corner)) {
		return reply_error("corner must be top-left, top-right or off");
	}
	if (corner != server->config.hot_corner) {
		server->config.hot_corner = corner;
		hotcorner_cancel(server);
		ipc_event_state(server);
	}
	json_object *reply = reply_ok();
	json_object_object_add(reply, "corner",
		json_object_new_string(config_hot_corner_name(corner)));
	return reply;
}

static json_object *cmd_activate(struct polaris_server *server, json_object *request) {
	int id = 0;
	if (get_int(request, "id", &id) != 1) {
		return reply_error("id is required");
	}
	struct polaris_window *window = window_by_id(server, id);
	if (!window) {
		return reply_error("no window with this id");
	}
	window_activate(window);
	return reply_ok();
}

static json_object *cmd_close(struct polaris_server *server, json_object *request) {
	int id = 0;
	int has_id = get_int(request, "id", &id);
	if (has_id < 0) {
		return reply_error("id must be an integer");
	}
	struct polaris_window *window =
		has_id ? window_by_id(server, id) : window_focused(server);
	if (!window) {
		return reply_error(has_id ? "no window with this id" : "no active window");
	}
	if (window_is_home(window)) {
		return reply_error("the home window cannot be closed");
	}
	window_close(window);
	return reply_ok();
}

/* ---- hooks for the test suite, only with POLARIS_DEBUG_IPC=1 ---- */

static void find_headless(struct wlr_backend *backend, void *data) {
	if (wlr_backend_is_headless(backend)) {
		*(struct wlr_backend **)data = backend;
	}
}

static json_object *cmd_debug_output(struct polaris_server *server, const char *cmd,
		json_object *request) {
	if (strcmp(cmd, "debug_output_remove") == 0) {
		if (!server->primary) {
			return reply_error("no output");
		}
		wlr_output_destroy(server->primary->wlr_output);
		return reply_ok();
	}
	struct wlr_backend *headless = NULL;
	if (wlr_backend_is_multi(server->backend)) {
		wlr_multi_for_each_backend(server->backend, find_headless, &headless);
	} else {
		find_headless(server->backend, &headless);
	}
	int width = 1280, height = 720;
	get_int(request, "width", &width);
	get_int(request, "height", &height);
	if (!headless || !wlr_headless_add_output(headless, width, height)) {
		return reply_error("needs the headless backend");
	}
	return reply_ok();
}

static json_object *handle_request(struct ipc_client *client, const char *line) {
	struct polaris_server *server = client->ipc->server;
	json_object *request = json_tokener_parse(line);
	const char *cmd = NULL;
	json_object *reply;
	if (!request || !json_object_is_type(request, json_type_object) ||
			get_text(request, "cmd", &cmd) != 1) {
		reply = reply_error("expected a JSON object with \"cmd\"");
	} else if (strcmp(cmd, "get_state") == 0) {
		reply = reply_ok();
		add_state(server, reply);
		json_object_object_add(reply, "windows", window_list_json(server));
		json_object_object_add(reply, "active", server->active ?
			json_object_new_int64(server->active->id) : NULL);
	} else if (strcmp(cmd, "set_overscan") == 0) {
		reply = cmd_set_overscan(server, request);
	} else if (strcmp(cmd, "set_surround") == 0) {
		reply = cmd_set_surround(server, request);
	} else if (strcmp(cmd, "set_calibration") == 0) {
		reply = cmd_set_calibration(server, request);
	} else if (strcmp(cmd, "set_hot_corner") == 0) {
		reply = cmd_set_hot_corner(server, request);
	} else if (strcmp(cmd, "list_windows") == 0) {
		reply = reply_ok();
		json_object_object_add(reply, "windows", window_list_json(server));
	} else if (strcmp(cmd, "activate") == 0) {
		reply = cmd_activate(server, request);
	} else if (strcmp(cmd, "close") == 0) {
		reply = cmd_close(server, request);
	} else if (strcmp(cmd, "home") == 0) {
		if (server_go_home(server)) {
			ipc_event_simple(server, "home");
			reply = reply_ok();
		} else {
			reply = reply_error("there is no home window");
		}
	} else if (strcmp(cmd, "subscribe") == 0) {
		client->subscribed = true;
		reply = reply_ok();
	} else if (strncmp(cmd, "debug_output_", 13) == 0 &&
			getenv("POLARIS_DEBUG_IPC")) {
		reply = cmd_debug_output(server, cmd, request);
	} else {
		reply = reply_error("unknown command");
	}
	if (request) {
		json_object_put(request);
	}
	return reply;
}

static int handle_client(int fd, uint32_t mask, void *data) {
	struct ipc_client *client = data;
	if (mask & WL_EVENT_WRITABLE) {
		client_flush(client);
	}
	bool eof = false;
	if (mask & WL_EVENT_READABLE) {
		char chunk[4096];
		ssize_t n = recv(fd, chunk, sizeof(chunk), 0);
		if (n > 0) {
			char *in = realloc(client->in, client->in_len + n + 1);
			if (!in) {
				client->dead = true;
			} else {
				client->in = in;
				memcpy(in + client->in_len, chunk, n);
				client->in_len += n;
				char *newline;
				while (!client->dead && (newline =
						memchr(client->in, '\n', client->in_len))) {
					*newline = '\0';
					if (client->in[0] != '\0') {
						json_object *reply = handle_request(client, client->in);
						client_send(client, reply);
						json_object_put(reply);
					}
					size_t used = newline - client->in + 1;
					client->in_len -= used;
					memmove(client->in, client->in + used, client->in_len);
				}
				if (client->in_len > MAX_LINE) {
					client->dead = true;
				}
			}
		} else if (n == 0 || (errno != EAGAIN && errno != EINTR)) {
			eof = true;
		}
	} else if (mask & (WL_EVENT_HANGUP | WL_EVENT_ERROR)) {
		eof = true;
	}
	if (client->dead || eof || (mask & WL_EVENT_ERROR)) {
		client_destroy(client);
	}
	return 0;
}

static int handle_connection(int fd, uint32_t mask, void *data) {
	struct ipc *ipc = data;
	int client_fd = accept4(fd, NULL, NULL, SOCK_CLOEXEC | SOCK_NONBLOCK);
	if (client_fd < 0) {
		return 0;
	}
	struct ipc_client *client = calloc(1, sizeof(*client));
	if (!client || ipc->client_count >= MAX_CLIENTS) {
		free(client);
		close(client_fd);
		return 0;
	}
	client->ipc = ipc;
	client->fd = client_fd;
	client->source = wl_event_loop_add_fd(ipc->server->loop, client_fd,
		WL_EVENT_READABLE, handle_client, client);
	if (!client->source) {
		free(client);
		close(client_fd);
		return 0;
	}
	ipc->client_count++;
	wl_list_insert(&ipc->clients, &client->link);
	return 0;
}

const char *ipc_path(struct polaris_server *server) {
	return server->ipc->path;
}

bool ipc_init(struct polaris_server *server) {
	const char *runtime = getenv("XDG_RUNTIME_DIR");
	struct sockaddr_un address = { .sun_family = AF_UNIX };
	if (!runtime || snprintf(address.sun_path, sizeof(address.sun_path),
			"%s/polaris-compositor.sock", runtime) >= (int)sizeof(address.sun_path)) {
		wlr_log(WLR_ERROR, "XDG_RUNTIME_DIR is unset or too long");
		return false;
	}
	/* remove a stale socket, but never take over a running instance */
	int probe = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	if (probe >= 0) {
		bool alive = connect(probe, (struct sockaddr *)&address, sizeof(address)) == 0;
		close(probe);
		if (alive) {
			wlr_log(WLR_ERROR, "another compositor is listening on %s",
				address.sun_path);
			return false;
		}
	}
	unlink(address.sun_path);

	struct ipc *ipc = calloc(1, sizeof(*ipc));
	if (!ipc) {
		return false;
	}
	ipc->server = server;
	wl_list_init(&ipc->clients);
	memcpy(ipc->path, address.sun_path, sizeof(ipc->path));
	ipc->fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
	mode_t old = umask(0177);
	bool ok = ipc->fd >= 0 &&
		bind(ipc->fd, (struct sockaddr *)&address, sizeof(address)) == 0 &&
		listen(ipc->fd, 16) == 0;
	umask(old);
	if (ok) {
		ipc->source = wl_event_loop_add_fd(server->loop, ipc->fd,
			WL_EVENT_READABLE, handle_connection, ipc);
	}
	if (!ok || !ipc->source) {
		wlr_log_errno(WLR_ERROR, "cannot listen on %s", ipc->path);
		if (ipc->fd >= 0) {
			close(ipc->fd);
		}
		free(ipc);
		return false;
	}
	server->ipc = ipc;
	setenv("POLARIS_SOCKET", ipc->path, true);
	return true;
}

void ipc_finish(struct polaris_server *server) {
	struct ipc *ipc = server->ipc;
	if (!ipc) {
		return;
	}
	struct ipc_client *client, *tmp;
	wl_list_for_each_safe(client, tmp, &ipc->clients, link) {
		client_destroy(client);
	}
	wl_event_source_remove(ipc->source);
	close(ipc->fd);
	unlink(ipc->path);
	free(ipc);
	server->ipc = NULL;
}

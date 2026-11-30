/* polarisctl <cmd> [key=value ...]: send one request, print the JSON reply.
 * "subscribe" keeps printing events until the compositor goes away.
 * Exit status: 0 ok, 1 the compositor said no, 2 usage or connection error. */
#include <errno.h>
#include <json-c/json.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

/* these are always text, even if they look like a number */
static bool is_text_key(const char *key) {
	return strcmp(key, "mode") == 0 || strcmp(key, "color") == 0 ||
		strcmp(key, "image") == 0;
}

static json_object *parse_value(const char *key, const char *value) {
	if (!is_text_key(key)) {
		if (strcmp(value, "true") == 0 || strcmp(value, "false") == 0) {
			return json_object_new_boolean(value[0] == 't');
		}
		char *end;
		errno = 0;
		long long number = strtoll(value, &end, 10);
		if (value[0] != '\0' && *end == '\0' && errno == 0) {
			return json_object_new_int64(number);
		}
	}
	return json_object_new_string(value);
}

static int connect_socket(void) {
	struct sockaddr_un address = { .sun_family = AF_UNIX };
	const char *path = getenv("POLARIS_SOCKET");
	const char *runtime = getenv("XDG_RUNTIME_DIR");
	int len;
	if (path && path[0]) {
		len = snprintf(address.sun_path, sizeof(address.sun_path), "%s", path);
	} else if (runtime) {
		len = snprintf(address.sun_path, sizeof(address.sun_path),
			"%s/polaris-compositor.sock", runtime);
	} else {
		fprintf(stderr, "polarisctl: neither POLARIS_SOCKET nor XDG_RUNTIME_DIR is set\n");
		return -1;
	}
	if (len >= (int)sizeof(address.sun_path)) {
		fprintf(stderr, "polarisctl: socket path too long\n");
		return -1;
	}
	int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	if (fd < 0 || connect(fd, (struct sockaddr *)&address, sizeof(address)) != 0) {
		fprintf(stderr, "polarisctl: cannot connect to %s: %s\n",
			address.sun_path, strerror(errno));
		if (fd >= 0) {
			close(fd);
		}
		return -1;
	}
	return fd;
}

int main(int argc, char *argv[]) {
	if (argc < 2 || strcmp(argv[1], "-h") == 0 || strcmp(argv[1], "--help") == 0) {
		fprintf(stderr, "usage: polarisctl <cmd> [key=value ...]\n"
			"commands: get_state set_overscan set_surround set_calibration\n"
			"          list_windows activate close home subscribe\n");
		return 2;
	}
	json_object *request = json_object_new_object();
	json_object_object_add(request, "cmd", json_object_new_string(argv[1]));
	for (int i = 2; i < argc; i++) {
		char *equals = strchr(argv[i], '=');
		if (!equals || equals == argv[i]) {
			fprintf(stderr, "polarisctl: expected key=value, got \"%s\"\n", argv[i]);
			json_object_put(request);
			return 2;
		}
		*equals = '\0';
		json_object_object_add(request, argv[i], parse_value(argv[i], equals + 1));
	}
	bool subscribe = strcmp(argv[1], "subscribe") == 0;

	int fd = connect_socket();
	if (fd < 0) {
		json_object_put(request);
		return 2;
	}
	FILE *stream = fdopen(fd, "r+");
	if (!stream) {
		perror("polarisctl");
		return 2;
	}
	const char *text = json_object_to_json_string_ext(request,
		JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE);
	if (dprintf(fd, "%s\n", text) < 0) {
		perror("polarisctl");
		return 2;
	}
	json_object_put(request);

	char *line = NULL;
	size_t size = 0;
	int status = 2;
	bool first = true;
	while (getline(&line, &size, stream) > 0) {
		fputs(line, stdout);
		fflush(stdout);
		if (first) {
			json_object *reply = json_tokener_parse(line), *ok = NULL;
			status = reply && json_object_object_get_ex(reply, "ok", &ok) &&
				json_object_get_boolean(ok) ? 0 : 1;
			if (reply) {
				json_object_put(reply);
			}
			first = false;
			if (!subscribe || status != 0) {
				break;
			}
		}
	}
	if (first) {
		fprintf(stderr, "polarisctl: no reply\n");
	}
	free(line);
	fclose(stream);
	return status;
}

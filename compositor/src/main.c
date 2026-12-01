#include <errno.h>
#include <fcntl.h>
#include <getopt.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <wlr/types/wlr_content_type_v1.h>
#include <wlr/types/wlr_linux_dmabuf_v1.h>
#include <wlr/types/wlr_linux_drm_syncobj_v1.h>
#include <wlr/types/wlr_presentation_time.h>
#include <wlr/types/wlr_primary_selection_v1.h>
#include <wlr/types/wlr_screencopy_v1.h>
#include <wlr/types/wlr_single_pixel_buffer_v1.h>
#include <wlr/types/wlr_subcompositor.h>
#include <wlr/types/wlr_viewporter.h>

#include "server.h"

#define XWAYLAND_WAIT_SECONDS 10

static void stop_running(struct polaris_server *server) {
	server->terminating = true;
	wl_display_terminate(server->display);
}

/* the signal mask we started with, restored in children */
static sigset_t original_signals;

static void prepare_child(void) {
	sigprocmask(SIG_SETMASK, &original_signals, NULL);
	signal(SIGPIPE, SIG_DFL);
}

void server_prepare_child(void) {
	prepare_child();
}

/* run a helper without ever having to wait for it */
void server_spawn_detached(char *const argv[]) {
	pid_t pid = fork();
	if (pid == 0) {
		prepare_child();
		if (fork() == 0) {
			execvp(argv[0], argv);
			fprintf(stderr, "polaris-compositor: cannot run %s: %s\n",
				argv[0], strerror(errno));
			_exit(127);
		}
		_exit(0);
	}
	if (pid > 0) {
		waitpid(pid, NULL, 0);
	}
}

static pid_t spawn_shell(char *const argv[]) {
	pid_t pid = fork();
	if (pid == 0) {
		prepare_child();
		setsid();
		execvp(argv[0], argv);
		fprintf(stderr, "polaris-compositor: cannot run %s: %s\n",
			argv[0], strerror(errno));
		_exit(127);
	}
	return pid;
}

static int handle_sigchld(int signal_number, void *data) {
	struct polaris_server *server = data;
	int status;
	pid_t pid;
	while ((pid = waitpid(-1, &status, WNOHANG)) > 0) {
		if (pid != server->shell_pid) {
			continue;
		}
		/* The session ends with the shell. Restarting it is left to
		 * whatever started the session (systemd, login manager). */
		server->shell_pid = 0;
		server->exit_status = WIFEXITED(status) ?
			WEXITSTATUS(status) : 128 + WTERMSIG(status);
		wlr_log(WLR_INFO, "shell exited with status %d", server->exit_status);
		stop_running(server);
	}
	return 0;
}

static int handle_terminate(int signal_number, void *data) {
	stop_running(data);
	return 0;
}

/* Serve events until Xwayland can manage windows, so that no X application
 * started by the shell can be faster than the window manager. */
static void wait_for_xwayland(struct polaris_server *server) {
	struct timespec start, now;
	clock_gettime(CLOCK_MONOTONIC, &start);
	while (server->xwayland && !server->xwayland_is_ready && !server->terminating) {
		clock_gettime(CLOCK_MONOTONIC, &now);
		if (now.tv_sec - start.tv_sec >= XWAYLAND_WAIT_SECONDS) {
			wlr_log(WLR_ERROR, "Xwayland is not ready, starting the shell anyway");
			return;
		}
		wl_display_flush_clients(server->display);
		if (wl_event_loop_dispatch(server->loop, 100) < 0) {
			return;
		}
	}
}

static void stop_shell(struct polaris_server *server) {
	if (server->shell_pid <= 0) {
		return;
	}
	kill(-server->shell_pid, SIGTERM);
	for (int i = 0; i < 100; i++) {
		if (waitpid(server->shell_pid, NULL, WNOHANG) != 0) {
			server->shell_pid = 0;
			return;
		}
		usleep(10000);
	}
	kill(-server->shell_pid, SIGKILL);
	waitpid(server->shell_pid, NULL, 0);
	server->shell_pid = 0;
}

/* GPU reset (e.g. NVIDIA after suspend): start over with a new renderer. */
static void handle_renderer_lost(struct wl_listener *listener, void *data) {
	struct polaris_server *server = wl_container_of(listener, server, renderer_lost);
	wlr_log(WLR_ERROR, "renderer lost, recreating");
	struct wlr_renderer *renderer = wlr_renderer_autocreate(server->backend);
	struct wlr_allocator *allocator = renderer ?
		wlr_allocator_autocreate(server->backend, renderer) : NULL;
	if (!allocator) {
		if (renderer) {
			wlr_renderer_destroy(renderer);
		}
		stop_running(server);
		server->exit_status = EXIT_FAILURE;
		return;
	}
	struct wlr_renderer *old_renderer = server->renderer;
	struct wlr_allocator *old_allocator = server->allocator;
	server->renderer = renderer;
	server->allocator = allocator;
	wl_list_remove(&server->renderer_lost.link);
	wl_signal_add(&renderer->events.lost, &server->renderer_lost);
	wlr_compositor_set_renderer(server->compositor, renderer);
	struct polaris_output *output;
	wl_list_for_each(output, &server->outputs, link) {
		wlr_output_init_render(output->wlr_output, allocator, renderer);
		wlr_output_schedule_frame(output->wlr_output);
	}
	/* the blurred texture belonged to the old renderer */
	decor_invalidate_image(server);
	decor_update(server);
	wlr_allocator_destroy(old_allocator);
	wlr_renderer_destroy(old_renderer);
}

static bool server_init(struct polaris_server *server) {
	server->display = wl_display_create();
	if (!server->display) {
		return false;
	}
	server->loop = wl_display_get_event_loop(server->display);
	server->backend = wlr_backend_autocreate(server->loop, &server->session);
	if (!server->backend) {
		wlr_log(WLR_ERROR, "cannot create a backend");
		return false;
	}
	server->renderer = wlr_renderer_autocreate(server->backend);
	if (!server->renderer) {
		wlr_log(WLR_ERROR, "cannot create a renderer");
		return false;
	}
	wlr_renderer_init_wl_shm(server->renderer, server->display);
	server->allocator = wlr_allocator_autocreate(server->backend, server->renderer);
	if (!server->allocator) {
		wlr_log(WLR_ERROR, "cannot create an allocator");
		return false;
	}
	LISTEN(&server->renderer->events.lost, &server->renderer_lost, handle_renderer_lost);

	server->compositor = wlr_compositor_create(server->display, 6, server->renderer);
	wlr_subcompositor_create(server->display);
	wlr_data_device_manager_create(server->display);
	wlr_primary_selection_v1_device_manager_create(server->display);
	wlr_viewporter_create(server->display);
	wlr_single_pixel_buffer_manager_v1_create(server->display);
	wlr_content_type_manager_v1_create(server->display, 1);
	wlr_presentation_create(server->display, server->backend, 2);
	/* must exist before any output, see output.c */
	wlr_screencopy_manager_v1_create(server->display);

	/* explicit sync, needed by the NVIDIA driver in particular */
	int drm_fd = wlr_renderer_get_drm_fd(server->renderer);
	if (drm_fd >= 0 && server->renderer->features.timeline &&
			server->backend->features.timeline) {
		wlr_linux_drm_syncobj_manager_v1_create(server->display, 1, drm_fd);
	}

	/* bottom to top */
	server->scene = wlr_scene_create();
	server->content = wlr_scene_tree_create(&server->scene->tree);
	for (int i = 0; i < LAYER_COUNT; i++) {
		server->layers[i] = wlr_scene_tree_create(server->content);
	}
	server->drag_tree = wlr_scene_tree_create(&server->scene->tree);
	server->hotcorner_tree = wlr_scene_tree_create(&server->scene->tree);
	server->osd_tree = wlr_scene_tree_create(&server->scene->tree);
	server->cursor_tree = wlr_scene_tree_create(&server->scene->tree);
	server->surround_tree = wlr_scene_tree_create(&server->scene->tree);
	server->calibration_tree = wlr_scene_tree_create(&server->scene->tree);

	/* GPU buffers; the scene sends feedback so that video players can
	 * allocate buffers fit for direct scanout */
	if (wlr_renderer_get_texture_formats(server->renderer, WLR_BUFFER_CAP_DMABUF)) {
		struct wlr_linux_dmabuf_v1 *dmabuf = wlr_linux_dmabuf_v1_create_with_renderer(
			server->display, 4, server->renderer);
		if (dmabuf) {
			wlr_scene_set_linux_dmabuf_v1(server->scene, dmabuf);
		}
	}

	output_init(server);
	window_init(server);
	layer_init(server);
	input_init(server);
	decor_init(server);
	hotcorner_init(server);
	osd_init(server);
	return true;
}

static void server_finish(struct polaris_server *server) {
	server->shutting_down = true;
	xwayland_finish(server);
	wl_display_destroy_clients(server->display);

	struct wl_listener *listeners[] = {
		&server->new_toplevel, &server->new_popup, &server->new_decoration,
		&server->new_layer_surface, &server->renderer_lost,
	};
	for (size_t i = 0; i < sizeof(listeners) / sizeof(listeners[0]); i++) {
		unlisten(listeners[i]);
	}
	osd_finish(server);
	hotcorner_finish(server);
	input_finish(server);
	output_finish(server);
	decor_finish(server);
	wlr_scene_node_destroy(&server->scene->tree.node);
	struct polaris_output *output;
	wl_list_for_each(output, &server->outputs, link) {
		output->scene_output = NULL;
	}
	wlr_backend_destroy(server->backend);
	wlr_allocator_destroy(server->allocator);
	wlr_renderer_destroy(server->renderer);
	wl_display_destroy(server->display);
}

static void usage(FILE *out) {
	fprintf(out,
		"usage: polaris-compositor [options] [-- shell-command [args...]]\n"
		"  -c, --config PATH     config file (default $XDG_CONFIG_HOME/polaris/config.json)\n"
		"  -m, --mode WxH[@Hz]   output mode instead of the preferred one\n"
		"  -d, --debug           verbose logging\n"
		"  -V, --version\n"
		"The compositor exits when the shell command exits, with its status.\n");
}

int main(int argc, char *argv[]) {
	static const struct option options[] = {
		{ "config", required_argument, NULL, 'c' },
		{ "mode", required_argument, NULL, 'm' },
		{ "debug", no_argument, NULL, 'd' },
		{ "help", no_argument, NULL, 'h' },
		{ "version", no_argument, NULL, 'V' },
		{ 0 },
	};
	const char *config_path = NULL, *mode = NULL;
	enum wlr_log_importance verbosity = WLR_INFO;
	int option;
	/* "+": stop at the first non-option, the rest is the shell command */
	while ((option = getopt_long(argc, argv, "+c:m:dhV", options, NULL)) != -1) {
		switch (option) {
		case 'c':
			config_path = optarg;
			break;
		case 'm':
			mode = optarg;
			break;
		case 'd':
			verbosity = WLR_DEBUG;
			break;
		case 'h':
			usage(stdout);
			return EXIT_SUCCESS;
		case 'V':
			puts("polaris-compositor " POLARIS_VERSION);
			return EXIT_SUCCESS;
		default:
			usage(stderr);
			return 2;
		}
	}
	char **command = optind < argc ? &argv[optind] : NULL;

	wlr_log_init(verbosity, NULL);
	signal(SIGPIPE, SIG_IGN);
	sigprocmask(SIG_SETMASK, NULL, &original_signals);
	if (!getenv("XDG_RUNTIME_DIR")) {
		wlr_log(WLR_ERROR, "XDG_RUNTIME_DIR is not set");
		return EXIT_FAILURE;
	}

	static struct polaris_server server;
	server.requested_mode = mode;
	config_load(&server.config, config_path);
	if (!server_init(&server)) {
		return EXIT_FAILURE;
	}

	struct wl_event_source *signals[] = {
		wl_event_loop_add_signal(server.loop, SIGCHLD, handle_sigchld, &server),
		wl_event_loop_add_signal(server.loop, SIGINT, handle_terminate, &server),
		wl_event_loop_add_signal(server.loop, SIGTERM, handle_terminate, &server),
	};

	server.exit_status = EXIT_FAILURE;
	const char *socket = wl_display_add_socket_auto(server.display);
	if (!socket) {
		wlr_log(WLR_ERROR, "cannot create the Wayland socket");
	} else if (ipc_init(&server)) {
		/* Xwayland must be set up before DISPLAY is passed on. A DISPLAY
		 * inherited from a surrounding session is never handed down. */
		bool backend_started = wlr_backend_start(server.backend);
		setenv("WAYLAND_DISPLAY", socket, true);
		unsetenv("DISPLAY");
		setenv("XDG_CURRENT_DESKTOP", "Polaris", true);
		setenv("XDG_SESSION_TYPE", "wayland", true);
		if (backend_started) {
			xwayland_init(&server);
			server.exit_status = EXIT_SUCCESS;
			wlr_log(WLR_INFO, "running on WAYLAND_DISPLAY=%s", socket);
			wait_for_xwayland(&server);
			if (command && !server.terminating) {
				server.shell_pid = spawn_shell(command);
				if (server.shell_pid < 0) {
					wlr_log_errno(WLR_ERROR, "cannot start the shell");
					server.exit_status = EXIT_FAILURE;
				}
			}
			if (server.shell_pid >= 0 && !server.terminating) {
				wl_display_run(server.display);
			}
		} else {
			wlr_log(WLR_ERROR, "cannot start the backend");
		}
	}

	server.shutting_down = true;
	stop_shell(&server);
	ipc_finish(&server);
	for (size_t i = 0; i < sizeof(signals) / sizeof(signals[0]); i++) {
		wl_event_source_remove(signals[i]);
	}
	server_finish(&server);
	config_finish(&server.config);
	return server.exit_status;
}

/* Reads $XDG_CONFIG_HOME/polaris/config.json. Read only: a missing file, a
 * missing key, a wrong type or broken JSON silently falls back to defaults. */
#include <ctype.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>

#include "server.h"

static const char *const mode_names[] = {
	[SURROUND_BLACK] = "black",
	[SURROUND_COLOR] = "color",
	[SURROUND_BLUR] = "blur",
};

static const char *const corner_names[] = {
	[HOT_CORNER_TOP_LEFT] = "top-left",
	[HOT_CORNER_TOP_RIGHT] = "top-right",
	[HOT_CORNER_OFF] = "off",
};

const char *config_hot_corner_name(enum hot_corner corner) {
	return corner_names[corner];
}

bool config_parse_hot_corner(const char *text, enum hot_corner *corner) {
	for (size_t i = 0; i < sizeof(corner_names) / sizeof(corner_names[0]); i++) {
		if (strcmp(text, corner_names[i]) == 0) {
			*corner = i;
			return true;
		}
	}
	return false;
}

const char *config_mode_name(enum surround_mode mode) {
	return mode_names[mode];
}

bool config_parse_mode(const char *text, enum surround_mode *mode) {
	for (size_t i = 0; i < sizeof(mode_names) / sizeof(mode_names[0]); i++) {
		if (strcmp(text, mode_names[i]) == 0) {
			*mode = i;
			return true;
		}
	}
	return false;
}

bool config_valid_color(const char *text) {
	if (strlen(text) != 7 || text[0] != '#') {
		return false;
	}
	for (int i = 1; i < 7; i++) {
		if (!isxdigit((unsigned char)text[i])) {
			return false;
		}
	}
	return true;
}

static json_object *get_object(json_object *parent, const char *key) {
	json_object *child = NULL;
	if (parent && json_object_object_get_ex(parent, key, &child) &&
			json_object_is_type(child, json_type_object)) {
		return child;
	}
	return NULL;
}

static const char *get_string(json_object *parent, const char *key) {
	json_object *child = NULL;
	if (parent && json_object_object_get_ex(parent, key, &child) &&
			json_object_is_type(child, json_type_string)) {
		return json_object_get_string(child);
	}
	return NULL;
}

static int get_margin(json_object *parent, const char *key) {
	json_object *child = NULL;
	if (!parent || !json_object_object_get_ex(parent, key, &child) ||
			(!json_object_is_type(child, json_type_int) &&
			!json_object_is_type(child, json_type_double))) {
		return 0;
	}
	double value = json_object_get_double(child);
	if (!(value > 0)) {
		return 0;
	}
	return value > INT_MAX / 4 ? INT_MAX / 4 : (int)value;
}

void config_load(struct polaris_config *config, const char *path) {
	*config = (struct polaris_config){
		.surround_mode = SURROUND_BLACK,
		.color = "#2a1d14",
		.hot_corner = HOT_CORNER_TOP_LEFT,
	};

	char default_path[PATH_MAX];
	if (!path) {
		const char *xdg = getenv("XDG_CONFIG_HOME");
		const char *home = getenv("HOME");
		if (xdg && xdg[0] == '/') {
			snprintf(default_path, sizeof(default_path), "%s/polaris/config.json", xdg);
			path = default_path;
		} else if (home) {
			snprintf(default_path, sizeof(default_path),
				"%s/.config/polaris/config.json", home);
			path = default_path;
		}
	}

	json_object *root = path ? json_object_from_file(path) : NULL;
	if (root && !json_object_is_type(root, json_type_object)) {
		json_object_put(root);
		root = NULL;
	}
	if (!root) {
		wlr_log(WLR_INFO, "no usable config at %s, using defaults",
			path ? path : "(none)");
	}

	json_object *overscan = get_object(root, "overscan");
	config->overscan.top = get_margin(overscan, "top");
	config->overscan.right = get_margin(overscan, "right");
	config->overscan.bottom = get_margin(overscan, "bottom");
	config->overscan.left = get_margin(overscan, "left");

	json_object *surround = get_object(root, "surround");
	const char *mode = get_string(surround, "mode");
	if (mode) {
		config_parse_mode(mode, &config->surround_mode);
	}
	const char *color = get_string(surround, "color");
	if (color && config_valid_color(color)) {
		memcpy(config->color, color, sizeof(config->color));
	}
	const char *image = get_string(surround, "image");
	config->image = strdup(image ? image : "");

	const char *corner = get_string(get_object(root, "ui"), "hotCorner");
	if (corner) {
		config_parse_hot_corner(corner, &config->hot_corner);
	}

	if (root) {
		json_object_put(root);
	}
}

void config_finish(struct polaris_config *config) {
	free(config->image);
	config->image = NULL;
}

/*
 * Everything the compositor draws itself: the surround outside the visible
 * rectangle and the calibration pattern.
 *
 * The surround sits above all client content in the scene graph, so it is also
 * what guarantees that no client pixel can leave the visible rectangle. wlroots
 * leaves opaque black rects out of the render list, so a black surround does not
 * get in the way of direct scanout.
 *
 * The blurred surround is computed once per image and output size into a small
 * texture; showing it is a plain textured quad per border.
 */
#include <cairo/cairo.h>
#include <drm_fourcc.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <wlr/interfaces/wlr_buffer.h>

#include "server.h"

#define BORDERS 4
#define BLUR_DOWNSCALE 8
#define BLUR_PAD 2
#define MAX_IMAGE_SIDE 16384
#define CALIBRATION_STEPS 24
#define CALIBRATION_RECTS (4 + 4 * (2 + CALIBRATION_STEPS))

struct pixel_buffer {
	struct wlr_buffer base;
	uint32_t *data;
	size_t stride;
	uint32_t format;
};

struct decor {
	struct wlr_scene_rect *rects[BORDERS];
	struct wlr_scene_buffer *images[BORDERS];
	struct wlr_scene_rect *calibration[CALIBRATION_RECTS];
	/* cached blurred image; width/height exclude the padding */
	struct pixel_buffer *blur;
	int blur_width, blur_height;
	int blur_for_width, blur_for_height;
	bool blur_failed;
};

static void pixel_buffer_destroy(struct wlr_buffer *base) {
	struct pixel_buffer *buffer = wl_container_of(base, buffer, base);
	wlr_buffer_finish(base);
	free(buffer->data);
	free(buffer);
}

static bool pixel_buffer_begin_access(struct wlr_buffer *base, uint32_t flags,
		void **data, uint32_t *format, size_t *stride) {
	struct pixel_buffer *buffer = wl_container_of(base, buffer, base);
	if (flags & WLR_BUFFER_DATA_PTR_ACCESS_WRITE) {
		return false;
	}
	*data = buffer->data;
	*format = buffer->format;
	*stride = buffer->stride;
	return true;
}

static void pixel_buffer_end_access(struct wlr_buffer *base) {
}

static const struct wlr_buffer_impl pixel_buffer_impl = {
	.destroy = pixel_buffer_destroy,
	.begin_data_ptr_access = pixel_buffer_begin_access,
	.end_data_ptr_access = pixel_buffer_end_access,
};

/* One box blur pass along a line of `count` pixels spaced `step` apart. */
static void blur_line(const uint32_t *in, uint32_t *out, int count, int step, int radius) {
	int sum[3] = {0};
	int window = 2 * radius + 1;
	for (int i = -radius; i <= radius; i++) {
		int j = i < 0 ? 0 : (i >= count ? count - 1 : i);
		uint32_t p = in[(size_t)j * step];
		sum[0] += (p >> 16) & 0xff;
		sum[1] += (p >> 8) & 0xff;
		sum[2] += p & 0xff;
	}
	for (int i = 0; i < count; i++) {
		out[(size_t)i * step] = 0xff000000u |
			(uint32_t)((sum[0] + window / 2) / window) << 16 |
			(uint32_t)((sum[1] + window / 2) / window) << 8 |
			(uint32_t)((sum[2] + window / 2) / window);
		int add = i + radius + 1, sub = i - radius;
		add = add >= count ? count - 1 : add;
		sub = sub < 0 ? 0 : sub;
		uint32_t a = in[(size_t)add * step], s = in[(size_t)sub * step];
		sum[0] += (int)((a >> 16) & 0xff) - (int)((s >> 16) & 0xff);
		sum[1] += (int)((a >> 8) & 0xff) - (int)((s >> 8) & 0xff);
		sum[2] += (int)(a & 0xff) - (int)(s & 0xff);
	}
}

static struct pixel_buffer *blur_image(const char *path, int width, int height,
		int *small_width, int *small_height) {
	struct stat st;
	if (path[0] == '\0' || stat(path, &st) != 0 || !S_ISREG(st.st_mode)) {
		return NULL;
	}
	cairo_surface_t *source = cairo_image_surface_create_from_png(path);
	if (cairo_surface_status(source) != CAIRO_STATUS_SUCCESS) {
		cairo_surface_destroy(source);
		return NULL;
	}
	int sw = cairo_image_surface_get_width(source);
	int sh = cairo_image_surface_get_height(source);
	if (sw <= 0 || sh <= 0 || sw > MAX_IMAGE_SIDE || sh > MAX_IMAGE_SIDE) {
		cairo_surface_destroy(source);
		return NULL;
	}

	int w = width / BLUR_DOWNSCALE, h = height / BLUR_DOWNSCALE;
	w = w < 1 ? 1 : w;
	h = h < 1 ? 1 : h;
	cairo_surface_t *small = cairo_image_surface_create(CAIRO_FORMAT_RGB24, w, h);
	cairo_t *cr = cairo_create(small);
	/* scale to cover the whole output, centred */
	double scale_x = (double)w / sw, scale_y = (double)h / sh;
	double scale = scale_x > scale_y ? scale_x : scale_y;
	cairo_translate(cr, (w - sw * scale) / 2, (h - sh * scale) / 2);
	cairo_scale(cr, scale, scale);
	cairo_set_source_surface(cr, source, 0, 0);
	cairo_pattern_set_filter(cairo_get_source(cr), CAIRO_FILTER_GOOD);
	cairo_pattern_set_extend(cairo_get_source(cr), CAIRO_EXTEND_PAD);
	cairo_paint(cr);
	bool ok = cairo_status(cr) == CAIRO_STATUS_SUCCESS;
	cairo_destroy(cr);
	cairo_surface_destroy(source);
	cairo_surface_flush(small);

	uint32_t *a = calloc((size_t)w * h, 4);
	uint32_t *b = calloc((size_t)w * h, 4);
	struct pixel_buffer *buffer = calloc(1, sizeof(*buffer));
	int bw = w + 2 * BLUR_PAD, bh = h + 2 * BLUR_PAD;
	uint32_t *padded = calloc((size_t)bw * bh, 4);
	if (!ok || !a || !b || !buffer || !padded) {
		free(a);
		free(b);
		free(buffer);
		free(padded);
		cairo_surface_destroy(small);
		return NULL;
	}
	const unsigned char *pixels = cairo_image_surface_get_data(small);
	int stride = cairo_image_surface_get_stride(small);
	for (int y = 0; y < h; y++) {
		memcpy(a + (size_t)y * w, pixels + (size_t)y * stride, (size_t)w * 4);
	}
	cairo_surface_destroy(small);

	/* three box passes approximate a gaussian */
	int radius = w / 40 < 2 ? 2 : w / 40;
	for (int pass = 0; pass < 3; pass++) {
		for (int y = 0; y < h; y++) {
			blur_line(a + (size_t)y * w, b + (size_t)y * w, w, 1, radius);
		}
		for (int x = 0; x < w; x++) {
			blur_line(b + x, a + x, h, w, radius);
		}
	}
	/* replicate the edges so bilinear sampling never reads outside */
	for (int y = 0; y < bh; y++) {
		int sy = y - BLUR_PAD;
		sy = sy < 0 ? 0 : (sy >= h ? h - 1 : sy);
		for (int x = 0; x < bw; x++) {
			int sx = x - BLUR_PAD;
			sx = sx < 0 ? 0 : (sx >= w ? w - 1 : sx);
			padded[(size_t)y * bw + x] = a[(size_t)sy * w + sx];
		}
	}
	free(a);
	free(b);

	wlr_buffer_init(&buffer->base, &pixel_buffer_impl, bw, bh);
	buffer->data = padded;
	buffer->stride = (size_t)bw * 4;
	buffer->format = DRM_FORMAT_XRGB8888;
	*small_width = w;
	*small_height = h;
	return buffer;
}

struct wlr_buffer *decor_buffer_from_cairo(cairo_surface_t *surface) {
	cairo_surface_flush(surface);
	const unsigned char *pixels = cairo_image_surface_get_data(surface);
	if (!pixels) {
		return NULL;
	}
	int width = cairo_image_surface_get_width(surface);
	int height = cairo_image_surface_get_height(surface);
	int stride = cairo_image_surface_get_stride(surface);
	struct pixel_buffer *buffer = calloc(1, sizeof(*buffer));
	uint32_t *data = calloc((size_t)width * height, 4);
	if (!buffer || !data) {
		free(buffer);
		free(data);
		return NULL;
	}
	for (int y = 0; y < height; y++) {
		memcpy(data + (size_t)y * width, pixels + (size_t)y * stride,
			(size_t)width * 4);
	}
	/* cairo and wlroots both expect premultiplied alpha */
	wlr_buffer_init(&buffer->base, &pixel_buffer_impl, width, height);
	buffer->data = data;
	buffer->stride = (size_t)width * 4;
	buffer->format = DRM_FORMAT_ARGB8888;
	return &buffer->base;
}

static void drop_blur(struct polaris_server *server) {
	struct decor *decor = server->decor;
	for (int i = 0; i < BORDERS; i++) {
		wlr_scene_buffer_set_buffer(decor->images[i], NULL);
		wlr_scene_node_set_enabled(&decor->images[i]->node, false);
	}
	if (decor->blur) {
		wlr_buffer_drop(&decor->blur->base);
		decor->blur = NULL;
	}
	decor->blur_failed = false;
	decor->blur_for_width = 0;
	decor->blur_for_height = 0;
}

void decor_invalidate_image(struct polaris_server *server) {
	drop_blur(server);
}

static void ensure_blur(struct polaris_server *server) {
	struct decor *decor = server->decor;
	int width = server->output_width, height = server->output_height;
	if (decor->blur_for_width == width && decor->blur_for_height == height &&
			(decor->blur || decor->blur_failed)) {
		return;
	}
	drop_blur(server);
	decor->blur = blur_image(server->config.image, width, height,
		&decor->blur_width, &decor->blur_height);
	decor->blur_failed = !decor->blur;
	decor->blur_for_width = width;
	decor->blur_for_height = height;
	if (decor->blur_failed) {
		wlr_log(WLR_INFO, "surround image \"%s\" not usable, showing black",
			server->config.image);
	} else {
		wlr_log(WLR_INFO, "surround image blurred for %dx%d", width, height);
	}
}

static void place_rect(struct wlr_scene_rect *rect, int x, int y, int width, int height) {
	bool visible = width > 0 && height > 0;
	wlr_scene_node_set_enabled(&rect->node, visible);
	if (visible) {
		wlr_scene_rect_set_size(rect, width, height);
		wlr_scene_node_set_position(&rect->node, x, y);
	}
}

static void parse_color(const char *text, float color[static 4]) {
	unsigned int r = 0, g = 0, b = 0;
	sscanf(text, "#%2x%2x%2x", &r, &g, &b);
	color[0] = r / 255.0f;
	color[1] = g / 255.0f;
	color[2] = b / 255.0f;
	color[3] = 1.0f;
}

static void update_surround(struct polaris_server *server) {
	struct decor *decor = server->decor;
	struct polaris_margins m = server->margins;
	int ow = server->output_width, oh = server->output_height;
	int iw = server->inner_width, ih = server->inner_height;
	/* top, bottom, left, right in client (layout) coordinates */
	const struct wlr_box borders[BORDERS] = {
		{ -m.left, -m.top, ow, m.top },
		{ -m.left, ih, ow, m.bottom },
		{ -m.left, 0, m.left, ih },
		{ iw, 0, m.right, ih },
	};
	bool any = m.top || m.right || m.bottom || m.left;
	bool blur = false;
	if (server->config.surround_mode == SURROUND_BLUR && any) {
		ensure_blur(server);
		blur = decor->blur != NULL;
	}
	float color[4] = {0, 0, 0, 1};
	if (server->config.surround_mode == SURROUND_COLOR) {
		parse_color(server->config.color, color);
	}

	for (int i = 0; i < BORDERS; i++) {
		const struct wlr_box *box = &borders[i];
		bool visible = box->width > 0 && box->height > 0;
		/* the rect stays below the image as an opaque base */
		wlr_scene_rect_set_color(decor->rects[i], color);
		place_rect(decor->rects[i], box->x, box->y, box->width, box->height);
		struct wlr_scene_buffer *image = decor->images[i];
		wlr_scene_node_set_enabled(&image->node, blur && visible);
		if (!blur || !visible) {
			continue;
		}
		double fx = (double)decor->blur_width / ow;
		double fy = (double)decor->blur_height / oh;
		struct wlr_fbox source = {
			.x = BLUR_PAD + (box->x + m.left) * fx,
			.y = BLUR_PAD + (box->y + m.top) * fy,
			.width = box->width * fx,
			.height = box->height * fy,
		};
		wlr_scene_buffer_set_buffer(image, &decor->blur->base);
		wlr_scene_buffer_set_source_box(image, &source);
		wlr_scene_buffer_set_dest_size(image, box->width, box->height);
		wlr_scene_node_set_position(&image->node, box->x, box->y);
	}
}

static void update_calibration(struct polaris_server *server) {
	struct decor *decor = server->decor;
	int w = server->inner_width, h = server->inner_height;
	int shorter = w < h ? w : h;
	int frame = shorter / 240 < 2 ? 2 : shorter / 240;
	int length = shorter / 8;
	int thick = frame * 3;
	struct wlr_scene_rect **r = decor->calibration;
	int n = 0;

	place_rect(r[n++], 0, 0, w, frame);
	place_rect(r[n++], 0, h - frame, w, frame);
	place_rect(r[n++], 0, 0, frame, h);
	place_rect(r[n++], w - frame, 0, frame, h);

	/* one arrow per corner, its tip exactly in the corner */
	for (int corner = 0; corner < 4; corner++) {
		bool right = corner & 1, bottom = corner & 2;
		place_rect(r[n++], right ? w - length : 0, bottom ? h - thick : 0, length, thick);
		place_rect(r[n++], right ? w - thick : 0, bottom ? h - length : 0, thick, length);
		int size = thick;
		for (int i = 0; i < CALIBRATION_STEPS; i++) {
			int offset = i * length / CALIBRATION_STEPS;
			place_rect(r[n++], right ? w - offset - size : offset,
				bottom ? h - offset - size : offset, size, size);
		}
	}
}

void decor_update(struct polaris_server *server) {
	if (!server->decor || server->shutting_down) {
		return;
	}
	bool have_output = server->primary && server->output_width > 0;
	wlr_scene_node_set_enabled(&server->surround_tree->node, have_output);
	wlr_scene_node_set_enabled(&server->calibration_tree->node,
		have_output && server->calibration);
	if (!have_output) {
		return;
	}
	update_surround(server);
	if (server->calibration) {
		update_calibration(server);
	}
}

void decor_init(struct polaris_server *server) {
	struct decor *decor = calloc(1, sizeof(*decor));
	if (!decor) {
		abort();
	}
	const float black[4] = {0, 0, 0, 1};
	const float green[4] = {0, 1, 0, 1};
	const float yellow[4] = {1, 1, 0, 1};
	for (int i = 0; i < BORDERS; i++) {
		decor->rects[i] = wlr_scene_rect_create(server->surround_tree, 0, 0, black);
	}
	for (int i = 0; i < BORDERS; i++) {
		decor->images[i] = wlr_scene_buffer_create(server->surround_tree, NULL);
		wlr_scene_node_set_enabled(&decor->images[i]->node, false);
	}
	for (int i = 0; i < CALIBRATION_RECTS; i++) {
		decor->calibration[i] = wlr_scene_rect_create(server->calibration_tree,
			0, 0, i < 4 ? green : yellow);
	}
	server->decor = decor;
	wlr_scene_node_set_enabled(&server->calibration_tree->node, false);
}

/* must run before the scene is destroyed */
void decor_finish(struct polaris_server *server) {
	if (!server->decor) {
		return;
	}
	drop_blur(server);
	free(server->decor);
	server->decor = NULL;
}

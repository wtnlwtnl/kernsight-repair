/*
 * CPU harness for trusted Pillow-SIMD source snapshots. The caller owns
 * the returned native images. No codec or display logic is linked here.
 */
#include "Imaging.h"
#include <stdint.h>
#include <string.h>
#include <time.h>

#define API __attribute__((visibility("default")))
#define SIDE 17

static INT16 cube[3 * SIDE * SIDE * SIDE + 2];
static int failure = 0;

/* PyDLL retains the GIL. No parallel region in this single-thread trial. */
void ImagingSectionEnter(ImagingSectionCookie *cookie) { *cookie = NULL; }
void ImagingSectionLeave(ImagingSectionCookie *cookie) { (void)cookie; }
void ImagingError_Clear(void) { failure = 0; }
void *ImagingError_ValueError(const char *message) {
    (void)message;
    failure = 1;
    return NULL;
}
void *ImagingError_OSError(void) { return ImagingError_ValueError(NULL); }
void *ImagingError_MemoryError(void) { return ImagingError_ValueError(NULL); }
void *ImagingError_ModeError(void) { return ImagingError_ValueError(NULL); }
void *ImagingError_Mismatch(void) { return ImagingError_ValueError(NULL); }

API size_t prepare(void) {
    size_t i = 0;
    /* Warm color transform, in the fixed point representation of _imaging.c.
     * The two zero padding elements match the integrated caller's allocation. */
    for (int b = 0; b < SIDE; b++)
        for (int g = 0; g < SIDE; g++)
            for (int r = 0; r < SIDE; r++) {
                cube[i++] = (INT16)(((9 * r + g) * (255 << 6) + 80) / 160);
                cube[i++] = (INT16)(((9 * g + b) * (255 << 6) + 80) / 160);
                cube[i++] = (INT16)(((9 * b + r) * (255 << 6) + 80) / 160);
            }
    return sizeof(struct ImagingMemoryInstance);
}

static int valid(Imaging x) {
    return x && x->type == IMAGING_TYPE_UINT8 && x->pixelsize == 4 &&
           x->bands == 4 && x->xsize > 0 && x->ysize > 0 &&
           strcmp(x->mode, "RGBA") == 0;
}

API Imaging input_rgba(int width, int height, const uint8_t *data, size_t n) {
    if (width < 16 || height < 16 || width > 1024 || height > 1024 ||
        n != (size_t)4 * width * height)
        return NULL;
    failure = 0;
    Imaging image = ImagingNewDirty("RGBA", width, height);
    if (!valid(image) || failure) {
        if (image) ImagingDelete(image);
        return NULL;
    }
    for (int y = 0; y < height; y++) {
        uint8_t *line = (uint8_t *)image->image[y];
        if (data) {
            memcpy(line, data + (size_t)y * width * 4, (size_t)width * 4);
        } else {
            for (int x = 0; x < width; x++) {
                line[4 * x] = 25;
                line[4 * x + 1] = 80;
                line[4 * x + 2] = 121;
                line[4 * x + 3] = (uint8_t)((x + 3 * y) & 127);
            }
        }
    }
    return image;
}

static uint64_t nanos(void) {
    struct timespec value;
    if (clock_gettime(CLOCK_MONOTONIC, &value)) return 0;
    return (uint64_t)value.tv_sec * 1000000000ULL + (uint64_t)value.tv_nsec;
}

API Imaging operation(int op, Imaging input, Imaging overlay, uint64_t *elapsed) {
    const float sharpen[9] = {0, -1, 0, -1, 5, -1, 0, -1, 0};
    if (op < 0 || op > 5 || !valid(input) || !elapsed) return NULL;
    int w = input->xsize, h = input->ysize;
    if (w < 8 || h < 8 ||
        (op == 0 && (!valid(overlay) || overlay->xsize != w || overlay->ysize != h)))
        return NULL;
    int box[] = {0, 0, w, h};
    float full[] = {0, 0, (float)w, (float)h};
    failure = 0;
    Imaging result = NULL, pre = NULL;
    uint64_t start = nanos();
    switch (op) {
    case 0:
        result = ImagingAlphaComposite(input, overlay);
        break;
    case 1:
        pre = ImagingNewDirty("RGBA", w, h);
        if (pre) result = ImagingColorLUT3D_linear(pre, input, 3, SIDE, SIDE, SIDE, cube);
        break;
    case 2:
        result = ImagingFilter(input, 3, 3, sharpen, 0);
        break;
    case 3:
        pre = ImagingNewDirty("RGBA", w, h);
        if (pre) result = ImagingGaussianBlur(pre, input, 2.0f, 3);
        break;
    case 4:
        result = ImagingResample(input, w / 2, h / 2, IMAGING_TRANSFORM_BICUBIC, full);
        break;
    case 5:
        result = ImagingReduce(input, 2, 2, box);
        break;
    }
    uint64_t stop = nanos();
    int expected_w = (op < 4) ? w : (w + (op == 5)) / 2;
    int expected_h = (op < 4) ? h : (h + (op == 5)) / 2;
    if (!valid(result) || failure || result->xsize != expected_w ||
        result->ysize != expected_h || !start || stop <= start || result == input) {
        if (result && result != input) ImagingDelete(result);
        if (pre && pre != result) ImagingDelete(pre);
        return NULL;
    }
    *elapsed = stop - start;
    return result;
}

API int difference(Imaging a, Imaging b) {
    if (!valid(a) || !valid(b) || a->xsize != b->xsize || a->ysize != b->ysize)
        return 256;
    uint8_t worst = 0;
    for (int y = 0; y < a->ysize; ++y) {
        const uint8_t *x = (uint8_t *)a->image[y], *z = (uint8_t *)b->image[y];
        int bytes = a->xsize * 4;
        if (memcmp(x, z, (size_t)bytes) == 0) continue;
        for (int i = 0; i < bytes; ++i) {
            uint8_t v = x[i] > z[i] ? x[i] - z[i] : z[i] - x[i];
            if (v > worst) worst = v;
        }
    }
    return worst;
}

API void dispose(Imaging image) {
    if (image) ImagingDelete(image);
}


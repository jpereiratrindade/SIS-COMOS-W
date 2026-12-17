// SPDX-License-Identifier: GPL-3.0-only
#ifndef SIS_SHELL_RENDER_H
#define SIS_SHELL_RENDER_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
#define SIS_BAR_HEIGHT 32
#define SIS_ROW_HEIGHT 28
#define SIS_MENU_WIDTH 360
/* kind=0: panel; kind=1: menu. Output is packed opaque XRGB8888. */
int sis_shell_render(uint32_t *pixels, int w, int h, int kind,
    const char *const *rows, int n, const char *status);
#ifdef __cplusplus
}
#endif
#endif

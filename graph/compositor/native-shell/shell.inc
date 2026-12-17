/* SPDX-License-Identifier: GPL-3.0-only
 * Included by the pinned C reference after focus_toplevel is declared.
 * One output, scale 1: experimental native shell. No client shell surface. */
#include <wlr/interfaces/wlr_buffer.h>
#include <drm_fourcc.h>
#include <gio/gdesktopappinfo.h>
#include "shell-render.h"
#include <string.h>

struct sis_pixels { struct wlr_buffer base; uint32_t *pixels; };
static void sis_pixels_destroy(struct wlr_buffer *base) {
    struct sis_pixels *b = wl_container_of(base,b,base);
    free(b->pixels); free(b);
}
static bool sis_pixels_access(struct wlr_buffer *base, uint32_t flags,
        void **data, uint32_t *format, size_t *stride) {
    struct sis_pixels *b = wl_container_of(base,b,base);
    if (flags & WLR_BUFFER_DATA_PTR_ACCESS_WRITE) return false;
    *data=b->pixels; *format=DRM_FORMAT_XRGB8888; *stride=(size_t)base->width*4;
    return true;
}
static void sis_pixels_end(struct wlr_buffer *base) {(void)base;}
static const struct wlr_buffer_impl sis_pixels_impl = {
    .destroy=sis_pixels_destroy, .begin_data_ptr_access=sis_pixels_access,
    .end_data_ptr_access=sis_pixels_end,
};
static struct {
    struct wlr_scene_tree *apps, *overlay;
    struct wlr_scene_buffer *bar, *menu;
    GList *catalog;
    int width,height,page,rows,count;
    bool open,dirty,pressed;
    int press_target;
    char status[128];
} sis_shell;

static void sis_catalog_free(void) {
    g_list_free_full(sis_shell.catalog,g_object_unref); sis_shell.catalog=NULL;
}
static gint sis_app_compare(gconstpointer a,gconstpointer b) {
    return g_utf8_collate(g_app_info_get_display_name(G_APP_INFO((void*)a)),
                          g_app_info_get_display_name(G_APP_INFO((void*)b)));
}
static void sis_catalog_refresh(void) {
    sis_catalog_free();
    GList *all=g_app_info_get_all();
    for(GList *p=all;p;p=p->next) {
        GAppInfo *app=p->data; const char *id=g_app_info_get_id(app);
        /* The former SIS-GRAPH desktop is not a real desktop inside B2. */
        if (id && g_str_has_suffix(id,".desktop") && g_app_info_should_show(app) &&
                strcmp(id,"org.sis.Graph.desktop")!=0)
            sis_shell.catalog=g_list_prepend(sis_shell.catalog,g_object_ref(app));
    }
    g_list_free_full(all,g_object_unref);
    sis_shell.catalog=g_list_sort(sis_shell.catalog,sis_app_compare);
}
static void sis_status(struct tinywl_server *server,const char *status) {
    snprintf(sis_shell.status,sizeof(sis_shell.status),"%s",status);
    sis_shell.dirty=true;
    struct tinywl_output *out;
    wl_list_for_each(out,&server->outputs,link) wlr_output_schedule_frame(out->wlr_output);
}
static void sis_launch(struct tinywl_server *server,const char *id) {
    /* Resolve the exact currently visible desktop entry; never run a shell string. */
    GDesktopAppInfo *app=g_desktop_app_info_new(id);
    if(!app || !g_app_info_should_show(G_APP_INFO(app))) {
        if(app) g_object_unref(app);
        sis_status(server,"App unavailable"); return;
    }
    GAppLaunchContext *ctx=g_app_launch_context_new();
    g_app_launch_context_unsetenv(ctx,"DISPLAY");
    g_app_launch_context_unsetenv(ctx,"SWAYSOCK");
    g_app_launch_context_setenv(ctx,"MOZ_ENABLE_WAYLAND","1");
    g_app_launch_context_setenv(ctx,"GDK_BACKEND","wayland");
    GError *err=NULL;
    bool ok=g_app_info_launch(G_APP_INFO(app),NULL,ctx,&err);
    if(err) {wlr_log(WLR_ERROR,"SIS launch: %s",err->message);g_error_free(err);}
    g_object_unref(ctx);g_object_unref(app);
    sis_status(server,ok?"App launch requested":"App launch failed (see log)");
}
static struct wlr_scene_buffer *sis_draw(int w,int h,int kind,const char *const *rows,int n,const char *status) {
    if(w<1 || h<1 || w>4096 || h>4096) return NULL;
    struct sis_pixels *b=calloc(1,sizeof(*b)); if(!b) return NULL;
    b->pixels=calloc((size_t)w*h,sizeof(uint32_t));
    if(!b->pixels || !sis_shell_render(b->pixels,w,h,kind,rows,n,status)) {free(b->pixels);free(b);return NULL;}
    wlr_buffer_init(&b->base,&sis_pixels_impl,w,h);
    struct wlr_scene_buffer *node=wlr_scene_buffer_create(sis_shell.overlay,&b->base);
    wlr_buffer_drop(&b->base); return node;
}
static void sis_destroy_node(struct wlr_scene_buffer **p) {
    if(*p) {wlr_scene_node_destroy(&(*p)->node);*p=NULL;}
}
static void sis_shell_init(struct tinywl_server *server) {
    const float background[]={0.91f,0.93f,0.91f,1.f};
    wlr_scene_rect_create(&server->scene->tree,4096,4096,background);
    sis_shell.apps=wlr_scene_tree_create(&server->scene->tree);
    sis_shell.overlay=wlr_scene_tree_create(&server->scene->tree);
    sis_shell.dirty=true;
    snprintf(sis_shell.status,sizeof(sis_shell.status),"FreeBSD / SIS-WINDOWS");
}
static void sis_shell_frame(struct tinywl_output *out) {
    int w,h; wlr_output_effective_resolution(out->wlr_output,&w,&h);
    int count=wl_list_length(&out->server->toplevels);
    if(!sis_shell.dirty && w==sis_shell.width && h==sis_shell.height && count==sis_shell.count) return;
    sis_shell.width=w; sis_shell.height=h; sis_shell.count=count;
    sis_shell.dirty=false;
    sis_destroy_node(&sis_shell.bar);sis_destroy_node(&sis_shell.menu);
    char status[160];snprintf(status,sizeof(status),"%d windows | %s",count,sis_shell.status);
    sis_shell.bar=sis_draw(w,SIS_BAR_HEIGHT,0,NULL,0,status);
    sis_shell.rows=0;
    if(sis_shell.open) {
        int capacity=(h-SIS_BAR_HEIGHT)/SIS_ROW_HEIGHT-2;
        if(capacity>20) capacity=20;
        if(capacity<1) return;
        int total=g_list_length(sis_shell.catalog);
        if(sis_shell.page>=total) sis_shell.page=0;
        const char *rows[22];int n=0;
        GList *p=g_list_nth(sis_shell.catalog,sis_shell.page);
        while(p && n<capacity) {rows[n++]=g_app_info_get_display_name(p->data);p=p->next;}
        sis_shell.rows=n;
        rows[n++]="< Previous page"; rows[n++]="> Next page";
        int mw=w<SIS_MENU_WIDTH?w:SIS_MENU_WIDTH;
        sis_shell.menu=sis_draw(mw,n*SIS_ROW_HEIGHT,1,rows,n,NULL);
        if(sis_shell.menu) wlr_scene_node_set_position(&sis_shell.menu->node,0,SIS_BAR_HEIGHT);
    }
}
static int sis_target(double x,double y) {
    if(x<0 || y<0 || x>=sis_shell.width || y>=sis_shell.height) return 0;
    if(y<SIS_BAR_HEIGHT && sis_shell.bar) {
        if(x<132)return 1;if(x<204)return 2;if(x<312)return 3;
        if(x<384)return 4;if(x<456)return 5;if(x<528)return 6;
        return 7; /* status area consumes clicks */
    }
    if(sis_shell.open && sis_shell.menu && x<SIS_MENU_WIDTH &&
            y<SIS_BAR_HEIGHT+(sis_shell.rows+2)*SIS_ROW_HEIGHT)
        return 100+(int)(y-SIS_BAR_HEIGHT)/SIS_ROW_HEIGHT;
    return 0;
}
static void sis_shell_action(struct tinywl_server *server,int target) {
    if(target==1) {
        sis_shell.open=!sis_shell.open;sis_shell.page=0;
        if(sis_shell.open) sis_catalog_refresh();
        sis_status(server,"FreeBSD / SIS-WINDOWS");return;
    }
    if(target==2 || target==3) {
        sis_shell.open=false;
        sis_launch(server,target==2?"org.sis.Chat.desktop":"foot.desktop");return;
    }
    if(target==4 && !wl_list_empty(&server->toplevels)) {
        struct tinywl_toplevel *top=wl_container_of(server->toplevels.prev,top,link);
        focus_toplevel(top);sis_status(server,"Focus changed");return;
    }
    if(target==5 && !wl_list_empty(&server->toplevels)) {
        struct tinywl_toplevel *top=wl_container_of(server->toplevels.next,top,link);
        wlr_xdg_toplevel_send_close(top->xdg_toplevel);sis_status(server,"Close requested");return;
    }
    if(target==6) {wl_display_terminate(server->wl_display);return;}
    if(target>=100) {
        int row=target-100;
        if(row<sis_shell.rows) {
            GAppInfo *app=g_list_nth_data(sis_shell.catalog,sis_shell.page+row);
            if(app) {sis_shell.open=false;sis_launch(server,g_app_info_get_id(app));}
        } else if(row==sis_shell.rows) {
            int cap=(sis_shell.height-SIS_BAR_HEIGHT)/SIS_ROW_HEIGHT-2;
            if(cap>20)cap=20;
            sis_shell.page=sis_shell.page>cap?sis_shell.page-cap:0;
            sis_status(server,"Applications");
        } else if(row==sis_shell.rows+1) {
            if(sis_shell.page+sis_shell.rows<(int)g_list_length(sis_shell.catalog))sis_shell.page+=sis_shell.rows;
            sis_status(server,"Applications");
        }
    }
}
static bool sis_shell_button(struct tinywl_server *server,struct wlr_pointer_button_event *event) {
    if(event->button!=0x110u /* BTN_LEFT (evdev) */)return false;
    int target=sis_target(server->cursor->x,server->cursor->y);
    if(event->state==WL_POINTER_BUTTON_STATE_PRESSED) {
        if(!target || server->cursor_mode!=TINYWL_CURSOR_PASSTHROUGH)return false;
        sis_shell.pressed=true;sis_shell.press_target=target;return true;
    }
    if(sis_shell.pressed) {
        sis_shell.pressed=false;
        if(target==sis_shell.press_target) sis_shell_action(server,target);
        return true;
    }
    return false;
}

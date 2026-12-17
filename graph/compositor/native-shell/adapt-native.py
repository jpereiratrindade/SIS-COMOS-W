#!/usr/bin/env python3
"""Apply the native SIS shell to the verified B1-derived TinyWL source."""
from pathlib import Path
import sys


def adapt(source):
    def once(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError('Native shell anchor missing or ambiguous: ' + old)
        source = source.replace(old, new, 1)
    once('static struct tinywl_toplevel *desktop_toplevel_at(',
         '#include "shell.inc"\n\nstatic struct tinywl_toplevel *desktop_toplevel_at(')
    once('server.scene = wlr_scene_create();',
         'server.scene = wlr_scene_create();\n\tsis_shell_init(&server);')
    once('wlr_scene_xdg_surface_create(&toplevel->server->scene->tree, xdg_toplevel->base)',
         'wlr_scene_xdg_surface_create(sis_shell.apps, xdg_toplevel->base)')
    once('wlr_scene_output_commit(scene_output, NULL);',
         'sis_shell_frame(output);\n\twlr_scene_output_commit(scene_output, NULL);')
    once('struct wlr_pointer_button_event *event = data;',
         'struct wlr_pointer_button_event *event = data;\n\tif (sis_shell_button(server, event)) return;')
    once('wl_list_insert(&toplevel->server->toplevels, &toplevel->link);',
         '''wl_list_insert(&toplevel->server->toplevels, &toplevel->link);
    int offset = (wl_list_length(&toplevel->server->toplevels) - 1) % 6 * 22;
    wlr_scene_node_set_position(&toplevel->scene_tree->node, 12 + offset, SIS_BAR_HEIGHT + 12 + offset);''')
    once('wlr_scene_node_destroy(&server.scene->tree.node);',
         'sis_catalog_free();\n\twlr_scene_node_destroy(&server.scene->tree.node);')
    return source

if __name__ == '__main__':
    if len(sys.argv)!=3:
        raise SystemExit('usage: adapt-native.py INPUT OUTPUT')
    source,output=map(Path,sys.argv[1:])
    output.write_text(adapt(source.read_text()))

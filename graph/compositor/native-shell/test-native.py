#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('native',Path(__file__).with_name('adapt-native.py'))
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
fixture='''static struct tinywl_toplevel *desktop_toplevel_at(
server.scene = wlr_scene_create();
wlr_scene_xdg_surface_create(&toplevel->server->scene->tree, xdg_toplevel->base)
wlr_scene_output_commit(scene_output, NULL);
struct wlr_pointer_button_event *event = data;
wl_list_insert(&toplevel->server->toplevels, &toplevel->link);
wlr_scene_node_destroy(&server.scene->tree.node);'''
class Tests(unittest.TestCase):
    def test_native_scene(self):
        result=mod.adapt(fixture)
        for s in ('#include "shell.inc"','sis_shell_init(&server)','sis_shell.apps','sis_shell_frame(output)','sis_shell_button(server, event)','SIS_BAR_HEIGHT + 12','sis_catalog_free()'):
            self.assertIn(s,result)
        self.assertNotIn('wlr_scene_xdg_surface_create(&toplevel->server->scene->tree',result)
    def test_reject_missing(self):
        with self.assertRaises(ValueError):mod.adapt(fixture.replace('server.scene = wlr_scene_create();',''))
    def test_reject_duplicate(self):
        with self.assertRaises(ValueError):mod.adapt(fixture+'\nstruct wlr_pointer_button_event *event = data;')
    def test_shell_contract(self):
        code=Path(__file__).with_name('shell.inc').read_text()
        for token in ('g_app_info_get_all','g_app_info_should_show','g_app_info_launch','wlr_scene_buffer_create','wlr_buffer_drop','wlr_xdg_toplevel_send_close','wl_display_terminate'):
            self.assertIn(token,code)
        for token in ('system(', 'swaymsg', 'wofi', 'swaybar'):
            self.assertNotIn(token,code)
if __name__=='__main__':unittest.main(verbosity=2)

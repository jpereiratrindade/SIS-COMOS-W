#!/usr/bin/env python3
"""Small, auditable SIS increment over the pinned CC0 TinyWL reference."""
from pathlib import Path
import sys


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError('Reference anchor missing or ambiguous: ' + old)
    return source.replace(old, new, 1)


def adapt(source):
    source = replace_once(source, 'case XKB_KEY_F1:', '''case XKB_KEY_F4: {
        /* SIS: ask the focused client to close; never kill its process. */
        if (!wl_list_empty(&server->toplevels)) {
            struct tinywl_toplevel *top =
                wl_container_of(server->toplevels.next, top, link);
            wlr_log(WLR_INFO, "SIS close request");
            wlr_xdg_toplevel_send_close(top->xdg_toplevel);
        }
        break;
    }
    case XKB_KEY_F1:''')
    source = replace_once(source,
        'wl_list_insert(&toplevel->server->toplevels, &toplevel->link);',
        '''wl_list_insert(&toplevel->server->toplevels, &toplevel->link);
    wlr_log(WLR_INFO, "SIS map: %d managed surfaces",
        wl_list_length(&toplevel->server->toplevels));''')
    source = replace_once(source,
        'wl_list_remove(&toplevel->link);\n}',
        '''wl_list_remove(&toplevel->link);
    wlr_log(WLR_INFO, "SIS unmap: %d managed surfaces",
        wl_list_length(&toplevel->server->toplevels));
}''')
    return source


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('usage: adapt-reference.py INPUT OUTPUT')
    source, output = map(Path, sys.argv[1:])
    output.write_text('/* CC0 reference: wlroots 0.20.2 TinyWL; SIS experimental adaptation. */\n' + adapt(source.read_text()))

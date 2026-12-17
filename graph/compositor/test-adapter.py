#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('adapter', Path(__file__).with_name('adapt-reference.py'))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
fixture = '''case XKB_KEY_F1:
wl_list_insert(&toplevel->server->toplevels, &toplevel->link);
wl_list_remove(&toplevel->link);
}'''

class Tests(unittest.TestCase):
    def test_close_and_evidence(self):
        result = mod.adapt(fixture)
        for token in ('XKB_KEY_F4', 'wlr_xdg_toplevel_send_close', 'SIS map:', 'SIS unmap:'):
            self.assertIn(token, result)
        self.assertNotIn('kill(', result)

    def test_missing_anchor(self):
        with self.assertRaises(ValueError):
            mod.adapt('wrong version')

    def test_ambiguous_anchor(self):
        with self.assertRaises(ValueError):
            mod.adapt(fixture + '\ncase XKB_KEY_F1:')

if __name__ == '__main__':
    unittest.main(verbosity=2)

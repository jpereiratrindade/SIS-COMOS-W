#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Host regression: GRAPH launcher policy and store mount policy (not a boot test)."""
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


class LauncherTests(unittest.TestCase):
    def test_legacy_output_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            env = dict(os.environ, OUTPUT_DIR=t)
            p = subprocess.run(['bash', str(ROOT/'scripts/native-w-qemu.sh')],
                               env=env, capture_output=True, text=True, timeout=10)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn('Refusing non-GRAPH output', p.stderr)

    def test_launcher_policy(self):
        text = (ROOT/'scripts/live-w-qemu.sh').read_text()
        for token in ('-nic none', 'snapshot=on', 'COMOS-W-BOOT-MANIFEST.json',
                      'Image lacks GRAPH provenance', 'control disk modified'):
            self.assertIn(token, text)

class StoreMountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT/'workstation'))
        from pkg_manager import _require_executable_store
        cls.guard = staticmethod(_require_executable_store)

    def test_noexec_rejected(self):
        with tempfile.TemporaryDirectory() as t, patch('pkg_manager.os.statvfs', return_value=SimpleNamespace(f_flag=os.ST_NOEXEC)):
            with self.assertRaises(ValueError):
                self.guard(Path(t)/'store')

    def test_readonly_rejected(self):
        with tempfile.TemporaryDirectory() as t, patch('pkg_manager.os.statvfs', return_value=SimpleNamespace(f_flag=os.ST_RDONLY)):
            with self.assertRaises(ValueError):
                self.guard(Path(t)/'store')

    def test_executable_volume_allowed(self):
        with tempfile.TemporaryDirectory() as t, patch('pkg_manager.os.statvfs', return_value=SimpleNamespace(f_flag=0)):
            self.guard(Path(t)/'store')


if __name__ == '__main__':
    unittest.main(verbosity=2)

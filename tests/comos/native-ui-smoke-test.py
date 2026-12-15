#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Two-session end-to-end smoke + restart recovery test for native Qt6 Dev UI."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI_BIN = ROOT / 'build/native-ui/comos-w-ui'
BRIDGE = ROOT / 'workstation/native_bridge.py'


@unittest.skipUnless(UI_BIN.is_file(), 'build/native-ui/comos-w-ui not compiled')
class NativeUiSmokeTests(unittest.TestCase):
    def test_two_session_dev_workflow_and_pty(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            dev_root = base / 'dev'
            state_dir = base / 'state'
            dev_root.mkdir(mode=0o755)
            state_dir.mkdir(mode=0o700)

            env = os.environ.copy()
            env['QT_QPA_PLATFORM'] = 'offscreen'
            env['COMOS_W_DEV_ROOT'] = str(dev_root)
            env['XDG_STATE_HOME'] = str(state_dir)
            env['COMOS_W_BRIDGE'] = str(BRIDGE)
            env['COMOS_W_PYTHON'] = sys.executable

            # Session 1: create project, edit & save file, run command, test real PTY, save session
            r1 = subprocess.run([str(UI_BIN), '--smoke'], env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual(r1.returncode, 0, msg=r1.stderr + r1.stdout)

            main_py = dev_root / 'projects/smoke_proj/main.py'
            self.assertIn('COMOS_SMOKE_EDITED', main_py.read_text(encoding='utf-8'))

            sess_file = state_dir / 'sis-comos-w/dev_session.json'
            sess = json.loads(sess_file.read_text(encoding='utf-8'))
            self.assertEqual(sess['active_project'], 'smoke_proj')
            self.assertEqual(sess['open_file'], 'projects/smoke_proj/main.py')

            # Session 2: restart Qt6 UI against same workspace and verify restored open project & file
            r2 = subprocess.run([str(UI_BIN), '--smoke-restore'], env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual(r2.returncode, 0, msg=r2.stderr + r2.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)


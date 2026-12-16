#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Host-only integration regressions. No compiler, Buildroot or device writes."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'dependencies/SIS-COMOS/foundation/python'))
import build_state as state


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT/path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


manifest = module('manifest', 'board/comos-w-live/boot-manifest.py')
import parts_build as driver
image = module('image', 'tests/comos/live-image-verify.py')


class Integration(unittest.TestCase):
    def test_graph_default_and_compatibility_recovery(self):
        template = (ROOT/'board/comos-w-live/grub-efi.cfg.in').read_text()
        text = template.replace('@ROOT_PARTUUID@', 'root').replace('@DATA_PARTUUID@', 'data')
        image.grub_policy(text, 'root', 'data', 'graph')
        with self.assertRaises(ValueError): image.grub_policy(text.replace('set default="1"', 'set default="0"'), 'root', 'data', 'graph')

    def test_image_marker_rejected_before_reading_disk(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, 'profile marker'): image.verify(root, 'graph')
            (root/'COMOS-W-LIVE-PROFILE.txt').write_text('qt-live\n')
            with self.assertRaisesRegex(ValueError, 'profile marker'): image.verify(root, 'graph')

    def test_launcher_refuses_legacy_output_for_graph(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp); (out/'images').mkdir()
            (out/'images/COMOS-W-LIVE-PROFILE.txt').write_text('qt-live\n')
            result = subprocess.run(['bash', str(ROOT/'scripts/live-w-qemu.sh')],
                                    env=dict(os.environ, OUTPUT_DIR=temp), capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('expected graph', result.stderr)

    def test_manifest_tracks_untracked_graph_sources(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); subprocess.run(['git', 'init', '-q', temp], check=True)
            for name in ['graph/src/new.cpp', 'board/comos-w-graph/comos-graph-session', 'configs/comos_w_graph_live_x86_64_defconfig']:
                p = root/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('new')
            build = root/'output/build'; build.mkdir(parents=True)
            config = root/'output/.config'; config.write_text('BR2_PACKAGE_SIS_GRAPH=y\n')
            images = root/'output/images'; images.mkdir()
            (images/'COMOS-W-LIVE-SHA256SUMS').write_text('abc  disk.img\nold  COMOS-W-BOOT-MANIFEST.json\n')
            with patch.object(state, 'revision', return_value={'commit': 'one', 'dirty': True}):
                result = manifest.generate(root, build, config, images)
            self.assertEqual(result['profile'], 'graph')
            self.assertEqual(result['defconfig'], 'configs/comos_w_graph_live_x86_64_defconfig')
            self.assertTrue(result['workstation_dirty'])
            self.assertIn('graph/src/new.cpp', result['source_inputs'])
            self.assertNotIn('COMOS-W-BOOT-MANIFEST.json', result['artifacts'])

    def test_conflicting_composition_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)/'config'
            for text in ('', 'BR2_PACKAGE_SIS_GRAPH=y\nBR2_PACKAGE_COMOS_W_UI=y\n'):
                p.write_text(text)
                with self.assertRaises(ValueError): manifest.active_profile(p)

    def test_requested_targets_do_not_clean_base(self):
        self.assertEqual(driver.commands_for('assembly', ['make']), [['make']])
        graph = driver.commands_for('graph', ['make'])
        self.assertEqual(graph, [['make', 'sis-graph-dirclean'], ['make', 'sis-graph']])
        self.assertNotIn(['make', 'clean'], graph)

    def test_failure_does_not_create_success_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            spec = {'protected': [], 'parts': {'session': {'sources': [], 'depends_on': []}}}
            with self.assertRaises(subprocess.CalledProcessError):
                driver.execute_logged(ROOT, out, spec, 'session', [[sys.executable, '-c', 'raise SystemExit(7)']], lambda: None)
            record = json.loads(next((out/'comos-build-evidence').glob('*.json')).read_text())
            self.assertEqual(record['exit_code'], 7)
            self.assertFalse((out/'.comos-session-receipt.json').exists())


class Session(unittest.TestCase):
    def run_session(self, exit_code=41, compositor_fails=False, client_mode="sis-graph"):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            runtime = base/'runtime'; runtime.mkdir()
            home = base/'home'; home.mkdir()
            font = base/'font'; font.touch()
            tools = base/'bin'; tools.mkdir()
            def executable(name, text):
                path = tools/name; path.write_text(text); path.chmod(0o755); return path
            executable('id', '#!/bin/sh\nprintf 1000\n')
            executable('stat', '#!/bin/sh\nprintf 1000:1000:700\n')
            executable('weston', '#!'+sys.executable+'\nimport os,socket,time\n'
                       + ('raise SystemExit(5)\n' if compositor_fails else
                          's=socket.socket(socket.AF_UNIX); s.bind(os.environ["XDG_RUNTIME_DIR"]+"/comos-graph"); s.listen(); time.sleep(30)\n'))
            client = executable('client', '#!/bin/sh\nexit '+str(exit_code)+'\n')
            text = (ROOT/'board/comos-w-graph/comos-graph-session').read_text()
            for old, new in [('/data/workstation', str(home)), ('/run/comos-w/user', str(runtime)),
                             ('/usr/share/fonts/dejavu/DejaVuSans.ttf', str(font)),
                             ('/usr/bin/sis-graph-wayland', str(client)),
                             ('/usr/bin/weston-simple-shm', str(client))]:
                text = text.replace(old, new)
            script = base/'session'; script.write_text(text)
            return subprocess.run(['sh', str(script), client_mode], env=dict(os.environ, PATH=str(tools)+':'+os.environ['PATH']),
                                  capture_output=True, text=True, timeout=15)

    def test_lifecycle_codes_survive_supervision(self):
        for code in (40, 41, 42, 43):
            result = self.run_session(code)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertIn('client exit='+str(code), result.stderr)

    def test_reference_client_uses_same_unprivileged_session(self):
        result = self.run_session(exit_code=0, client_mode='reference')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('launching reference', result.stderr)

    def test_unknown_client_refused(self):
        result = self.run_session(client_mode='arbitrary-command')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('invalid client', result.stderr)

    def test_compositor_failure_is_diagnosed(self):
        result = self.run_session(compositor_fails=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('Weston exited before socket readiness', result.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)

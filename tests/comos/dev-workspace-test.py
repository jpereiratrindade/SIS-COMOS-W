#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Tests for dev_workspace, Bridge dev ops, comos-cdk CLI, and comos-dev-policy."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'workstation'))

from dev_workspace import DevFileStore, ProcessRunner, SessionStore
from native_bridge import Bridge, serve


class DevWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.state_dir = self.base / 'state'
        self.dev_root = self.base / 'dev_root'
        self.outside = self.base / 'outside'
        self.state_dir.mkdir(mode=0o700)
        self.dev_root.mkdir(mode=0o755)
        self.outside.mkdir(mode=0o755)
        (self.outside / 'secret.txt').write_text('do-not-read\n', encoding='utf-8')
        self.bridge = Bridge(self.state_dir, dev_root=self.dev_root)

    def test_file_confinement_and_compare_before_replace(self):
        store = self.bridge.dev_store
        os.symlink(self.outside, self.dev_root / 'projects/escape')

        for bad in ('../outside/secret.txt', '/etc/passwd', 'projects/escape/secret.txt', 'a\x00b'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                store.read_file(bad)
        with self.assertRaises(ValueError):
            store.write_file('projects/escape/pwn.txt', 'hi')

        proj = store.create_project('demo_py', template='python')
        self.assertEqual(proj['entry_file'], 'projects/demo_py/main.py')
        f1 = store.read_file('projects/demo_py/main.py')
        w1 = store.write_file('projects/demo_py/main.py', 'print("v2")\n', expected_sha256=f1['sha256'])
        self.assertNotEqual(w1['sha256'], f1['sha256'])
        # Stale expected_sha256 must fail closed
        with self.assertRaises(ValueError):
            store.write_file('projects/demo_py/main.py', 'print("v3")\n', expected_sha256=f1['sha256'])

    def test_dev_namespace_and_ai_slot(self):
        self.bridge.call({'op': 'project_create', 'name': 'alpha', 'template': 'c'})
        paths = [row['path'] for row in self.bridge.call({'op': 'list'})]
        for expected in ('/dev', '/dev/projects', '/dev/projects/alpha', '/dev/toolchains', '/dev/runs', '/dev/ai'):
            self.assertIn(expected, paths)

        ai = self.bridge.call({'op': 'inspect', 'path': '/dev/ai'})
        self.assertEqual(ai['status'], 'disabled')
        self.assertEqual(ai['authority'], 'none')

        proj_info = self.bridge.call({'op': 'inspect', 'path': '/dev/projects/alpha'})
        self.assertIn('Makefile', proj_info['build_markers'])

    def test_explicit_execution_refusal_timeout_and_stop(self):
        # Refuse implicit/non-explicit execution source
        with self.assertRaises(ValueError):
            self.bridge.call({
                'op': 'run_start',
                'command': ['python3', '-c', 'print(1)'],
                'cwd_rel': 'projects',
                'source': 'document-text',
            })

        # Create C or Python project and run explicitly
        if shutil.which('cc') and shutil.which('make'):
            self.bridge.call({'op': 'project_create', 'name': 'c_app', 'template': 'c'})
            run = self.bridge.call({
                'op': 'run_start',
                'command': ['make', 'run'],
                'cwd_rel': 'projects/c_app',
                'mode': 'argv',
                'timeout_secs': 30,
                'source': 'explicit-user-action',
            })
            expected_text = 'COMOS-W C project ready'
        else:
            self.bridge.call({'op': 'project_create', 'name': 'py_app', 'template': 'python'})
            run = self.bridge.call({
                'op': 'run_start',
                'command': ['python3', 'main.py'],
                'cwd_rel': 'projects/py_app',
                'mode': 'argv',
                'timeout_secs': 30,
                'source': 'explicit-user-action',
            })
            expected_text = 'COMOS-W Python project ready'

        rid = run['run_id']
        deadline = time.monotonic() + 10.0
        polled = None
        while time.monotonic() < deadline:
            polled = self.bridge.call({'op': 'run_poll', 'run_id': rid})
            if polled['status'] != 'running':
                break
            time.sleep(0.05)
        self.assertEqual(polled['status'], 'exited')
        self.assertEqual(polled['exit_code'], 0)
        self.assertIn(expected_text, polled['output'])

        # Explicit stop test
        long_run = self.bridge.call({
            'op': 'run_start',
            'command': 'sleep 30',
            'cwd_rel': 'projects',
            'mode': 'shell',
            'timeout_secs': 30,
            'source': 'explicit-user-action',
        })
        stopped = self.bridge.call({'op': 'run_stop', 'run_id': long_run['run_id']})
        self.assertEqual(stopped['status'], 'killed')

        # Timeout test
        timeout_run = self.bridge.call({
            'op': 'run_start',
            'command': 'sleep 10',
            'cwd_rel': 'projects',
            'mode': 'shell',
            'timeout_secs': 1,
            'source': 'explicit-user-action',
        })
        time.sleep(1.3)
        timed = self.bridge.call({'op': 'run_poll', 'run_id': timeout_run['run_id']})
        self.assertEqual(timed['status'], 'timed_out')

    def test_session_persistence_and_job_plan(self):
        self.bridge.call({'op': 'project_create', 'name': 'sess_p', 'template': 'cpp'})
        saved = self.bridge.call({
            'op': 'session_save',
            'session': {
                'active_project': 'sess_p',
                'open_file': 'projects/sess_p/main.cpp',
                'last_cwd': 'projects/sess_p',
                'recent_commands': ['make all'],
            },
        })
        self.assertEqual(saved['active_project'], 'sess_p')

        # Reload in fresh Bridge instance
        reloaded = Bridge(self.state_dir, dev_root=self.dev_root).call({'op': 'session_load'})
        self.assertEqual(reloaded['open_file'], 'projects/sess_p/main.cpp')
        self.assertEqual(reloaded['recent_commands'], ['make all'])

        plan = self.bridge.call({
            'op': 'job_plan',
            'project_rel': 'projects/sess_p',
            'argv': ['make', 'all'],
        })
        self.assertEqual(plan['schema'], 'comos.job.plan.v1')
        self.assertEqual(plan['remote_delegation']['target'], 'COMOS-S')
        self.assertTrue(any(item['file'] == 'main.cpp' for item in plan['inputs']))

    def test_cdk_cli_and_rust_policy_binary(self):
        cdk = ROOT / 'tools/comos-cdk'
        st = subprocess.run([sys.executable, str(cdk), '--dev-root', str(self.dev_root), 'status'],
                            capture_output=True, text=True, check=True)
        st_obj = json.loads(st.stdout)
        self.assertEqual(st_obj['schema'], 'comos.cdk.status.v1')

        subprocess.run([sys.executable, str(cdk), '--dev-root', str(self.dev_root), 'init', 'cdk_p', '--template', 'c'],
                       capture_output=True, text=True, check=True)
        pl = subprocess.run([sys.executable, str(cdk), '--dev-root', str(self.dev_root), 'plan', 'cdk_p', '--', 'make', 'all'],
                            capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(pl.stdout)['schema'], 'comos.job.plan.v1')

        policy_bin = ROOT / 'build/comos-dev-policy'
        if policy_bin.is_file():
            req_ok = self.base / 'exec_ok.json'
            req_ok.write_text(json.dumps({
                'schema': 'comos.exec.request.v1',
                'source': 'explicit-user-action',
                'cwd': 'projects/cdk_p',
                'argv': ['make', 'all'],
                'timeout_secs': 60,
                'target': 'local',
            }))
            subprocess.run([str(policy_bin), 'exec-request', str(req_ok)], check=True, capture_output=True)

            req_bad = self.base / 'exec_bad.json'
            req_bad.write_text(json.dumps({
                'schema': 'comos.exec.request.v1',
                'source': 'document-text',
                'cwd': 'projects/cdk_p',
                'argv': ['id'],
                'timeout_secs': 10,
                'target': 'local',
            }))
            r = subprocess.run([str(policy_bin), 'exec-request', str(req_bad)], capture_output=True)
            self.assertNotEqual(r.returncode, 0)

            os.symlink(self.outside, self.dev_root / 'projects/cdk_p/esc')
            r_esc = subprocess.run([str(policy_bin), 'check-path', str(self.dev_root), 'projects/cdk_p/esc/secret.txt'],
                                   capture_output=True)
            self.assertNotEqual(r_esc.returncode, 0)


if __name__ == '__main__':
    unittest.main()


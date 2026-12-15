#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Host regression: QEMU argv/alias policy and store mount policy (not a boot test)."""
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
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.images = self.root / 'output/images'
        self.images.mkdir(parents=True)
        lines = []
        for name in ('bzImage', 'rootfs.ext4', 'comos-w-data.ext4'):
            p = self.images / name
            p.write_bytes(name.encode())
            if name != 'comos-w-data.ext4':
                lines.append(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {name}\n')
        (self.images / 'COMOS-W-SHA256SUMS').write_text(''.join(lines))
        bindir = self.root / 'bin'; bindir.mkdir()
        fake = bindir / 'qemu-system-x86_64'
        fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$COMOS_TEST_ARGV"\n')
        fake.chmod(0o755)
        self.out = self.root / 'argv'
        self.env = dict(os.environ, OUTPUT_DIR=str(self.images.parent),
                        COMOS_TEST_ARGV=str(self.out), PATH=str(bindir)+':'+os.environ['PATH'])

    def run_launcher(self):
        return subprocess.run(['bash', str(ROOT/'scripts/native-w-qemu.sh')],
                              env=self.env, capture_output=True, text=True, timeout=10)

    def test_without_dev_disk(self):
        self.assertEqual(self.run_launcher().returncode, 0)
        argv = self.out.read_text()
        self.assertIn('-nic\nnone\n', argv)
        self.assertIn('file=rootfs.ext4,format=raw,if=virtio,snapshot=on', argv)
        self.assertNotIn('comos-dev.ext4', argv)

    def test_with_dev_disk(self):
        (self.images/'comos-dev.ext4').write_bytes(b'dev')
        self.assertEqual(self.run_launcher().returncode, 0)
        self.assertIn('file=comos-dev.ext4,format=raw,if=virtio,snapshot=off', self.out.read_text())

    def test_alias_rejected(self):
        os.link(self.images/'comos-w-data.ext4', self.images/'comos-dev.ext4')
        self.assertNotEqual(self.run_launcher().returncode, 0)
        self.assertFalse(self.out.exists())

    def test_symlink_rejected(self):
        (self.images/'comos-dev.ext4').symlink_to(self.images/'rootfs.ext4')
        self.assertNotEqual(self.run_launcher().returncode, 0)
        self.assertFalse(self.out.exists())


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

#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Positive and negative tests for COMOS-PKG (Ed25519, Rust verifier, rollback, isolation)."""
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'workstation'))

from native_bridge import Bridge
from pkg_manager import PkgStore, build_repo_index, keygen, pack_package, verify_package


def _rewrite_outer_tar(src_tar: Path, dst_tar: Path, mutate_fn):
    blobs = {}
    with tarfile.open(src_tar, 'r:*') as tf:
        for m in tf.getmembers():
            with tf.extractfile(m) as f:
                blobs[m.name] = f.read()
    mutate_fn(blobs)
    with tarfile.open(dst_tar, 'w', format=tarfile.USTAR_FORMAT) as tf:
        for name, data in blobs.items():
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(data))


class PkgManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.keys_dir = self.base / 'keys'
        self.pkg_root = self.base / 'pkg_root'
        self.repo_dir = self.base / 'repo'
        self.state_dir = self.base / 'state'
        self.dev_root = self.base / 'dev_root'
        self.repo_dir.mkdir(mode=0o755)
        self.state_dir.mkdir(mode=0o700)
        self.dev_root.mkdir(mode=0o755)

        kp = keygen('comos-local-test', self.keys_dir)
        self.priv_key = Path(kp['private_key'])
        self.pub_key = Path(kp['public_key'])

        self.store = PkgStore(self.pkg_root, abi='comos-abi-1', arch='x86_64', role='workstation')
        self.store._ensure_dirs()
        (self.store.trust_dir / 'comos-local-test.pub.pem').write_bytes(self.pub_key.read_bytes())

    def _build_cdk(self, version: str) -> Path:
        subprocess.run(
            [str(ROOT / 'scripts/comos-pkg-build-cdk.sh'), version, 'comos-local-test', str(self.priv_key), str(self.repo_dir)],
            check=True,
            capture_output=True,
            text=True,
        )
        return self.repo_dir / f'comos-cdk-core-{version}.comos-pkg.tar'

    def test_01_cdk_install_upgrade_rollback_deactivate_and_namespace(self):
        pkg_v1 = self._build_cdk('0.1.0')
        pkg_v2 = self._build_cdk('0.2.0')

        # Build offline local repository index
        idx = build_repo_index(self.repo_dir, self.store.trust_dir)
        self.assertEqual(idx['schema'], 'comos.pkg.index.v1')
        self.assertEqual(len(idx['packages']), 2)

        # Install v0.1.0 -> generation 1
        r1 = self.store.install(pkg_v1, activate=True)
        self.assertEqual(r1['generation'], 1)
        ext_bin = self.pkg_root / 'current/bin/comos-cdk-ext'
        self.assertTrue(ext_bin.is_file())
        out1 = json.loads(subprocess.check_output([str(ext_bin)], text=True))
        self.assertEqual(out1['version'], '0.1.0')

        # Upgrade to v0.2.0 -> generation 2
        r2 = self.store.install(pkg_v2, activate=True)
        self.assertEqual(r2['generation'], 2)
        out2 = json.loads(subprocess.check_output([str(ext_bin)], text=True))
        self.assertEqual(out2['version'], '0.2.0')

        # Rollback to generation 1 -> v0.1.0 active again
        rb = self.store.rollback()
        self.assertEqual(rb['generation'], 1)
        out_rb = json.loads(subprocess.check_output([str(ext_bin)], text=True))
        self.assertEqual(out_rb['version'], '0.1.0')

        # Deactivate -> generation 3 without export
        deact = self.store.deactivate('comos-cdk-core')
        self.assertEqual(deact['generation'], 3)
        self.assertFalse(ext_bin.exists())

        # Re-activate v0.2.0 -> generation 4
        act = self.store.activate(r2['store_id'])
        self.assertEqual(act['generation'], 4)
        out_act = json.loads(subprocess.check_output([str(ext_bin)], text=True))
        self.assertEqual(out_act['version'], '0.2.0')

        # Verify /pkg observational namespace via Bridge
        bridge = Bridge(self.state_dir, dev_root=self.dev_root, pkg_root=self.pkg_root)
        paths = [row['path'] for row in bridge.call({'op': 'list'})]
        for p in ('/pkg', '/pkg/installed', '/pkg/generations'):
            self.assertIn(p, paths)
        st = bridge.call({'op': 'inspect', 'path': '/pkg'})
        self.assertEqual(st['current_generation'], 4)
        self.assertEqual(st['installed_count'], 2)

    def test_02_negative_tampering_untrusted_and_abi_mismatch(self):
        pkg_v1 = self._build_cdk('0.1.0')

        # 1. Tampered manifest.json -> Ed25519 fails
        tampered_man = self.base / 'tampered-man.comos-pkg.tar'
        def _mut_man(blobs):
            m = json.loads(blobs['manifest.json'])
            m['version'] = '9.9.9'
            blobs['manifest.json'] = (json.dumps(m, indent=2) + '\n').encode('utf-8')
        _rewrite_outer_tar(pkg_v1, tampered_man, _mut_man)
        with self.assertRaises(ValueError):
            self.store.install(tampered_man)

        # 2. Tampered payload.tar.gz -> SHA-256 fails
        tampered_pay = self.base / 'tampered-pay.comos-pkg.tar'
        def _mut_pay(blobs):
            blobs['payload.tar.gz'] = blobs['payload.tar.gz'][:-1] + bytes([blobs['payload.tar.gz'][-1] ^ 0xff])
        _rewrite_outer_tar(pkg_v1, tampered_pay, _mut_pay)
        with self.assertRaises(ValueError):
            self.store.install(tampered_pay)

        # 3. Untrusted signer
        untrusted_trust = self.base / 'empty_trust'
        untrusted_trust.mkdir()
        with self.assertRaises(ValueError):
            verify_package(pkg_v1, untrusted_trust)

        # 4. Incompatible ABI, role, and arch
        with self.assertRaises(ValueError):
            verify_package(pkg_v1, self.store.trust_dir, expect_abi='comos-abi-999')

        src_srv = self.base / 'src_srv'
        (src_srv / 'bin').mkdir(parents=True)
        (src_srv / 'bin/tool').write_text('#!/bin/sh\necho hi\n')
        srv_tar = self.base / 'srv.comos-pkg.tar'
        pack_package({
            'name': 'srv-tool',
            'version': '0.1.0',
            'arch': 'x86_64',
            'abi': 'comos-abi-1',
            'role': 'server',
            'category': 'tool',
            'license': 'GPL-3.0-only',
            'signer': 'comos-local-test',
            'exports': ['bin/tool'],
        }, src_srv, self.priv_key, srv_tar)
        # Server-only package must be rejected for workstation role
        with self.assertRaises(ValueError):
            self.store.install(srv_tar)
        # x86_64 package must be rejected when expecting riscv64
        with self.assertRaises(ValueError):
            verify_package(srv_tar, self.store.trust_dir, expect_arch='riscv64', expect_role='server')

    def test_03_negative_malicious_payload_scripts_and_conflict(self):
        # 1. Script field in manifest (postinst) must be rejected
        pkg_v1 = self._build_cdk('0.1.0')
        with_script = self.base / 'script-man.comos-pkg.tar'
        def _add_script(blobs):
            m = json.loads(blobs['manifest.json'])
            m['postinst'] = 'id'
            blobs['manifest.json'] = (json.dumps(m) + '\n').encode('utf-8')
        _rewrite_outer_tar(pkg_v1, with_script, _add_script)
        with self.assertRaises(ValueError):
            verify_package(with_script, self.store.trust_dir)

        # 2. Malicious payload entries (symlink, traversal, setuid)
        for bad_kind in ('symlink', 'traversal', 'setuid'):
            pbuf = io.BytesIO()
            with tarfile.open(fileobj=pbuf, mode='w:gz', format=tarfile.USTAR_FORMAT) as ptf:
                ok = tarfile.TarInfo('bin/x')
                data = b'#!/bin/sh\n'
                ok.size = len(data)
                ok.mode = 0o4755 if bad_kind == 'setuid' else 0o755
                ptf.addfile(ok, io.BytesIO(data))
                if bad_kind == 'symlink':
                    sym = tarfile.TarInfo('bin/link')
                    sym.type = tarfile.SYMTYPE
                    sym.linkname = '/etc/passwd'
                    ptf.addfile(sym)
                elif bad_kind == 'traversal':
                    tr = tarfile.TarInfo('../escape')
                    tr.size = 1
                    ptf.addfile(tr, io.BytesIO(b'x'))

            pbytes = pbuf.getvalue()
            man = {
                'schema': 'comos.pkg.manifest.v1',
                'name': f'bad-{bad_kind}',
                'version': '0.1.0',
                'arch': 'noarch',
                'abi': 'comos-abi-1',
                'role': 'shared',
                'category': 'tool',
                'license': 'GPL-3.0-only',
                'payload_sha256': hashlib.sha256(pbytes).hexdigest(),
                'payload_bytes': len(pbytes),
                'signer': 'comos-local-test',
                'exports': ['bin/x'],
            }
            mbytes = (json.dumps(man, indent=2) + '\n').encode('utf-8')
            mfile = self.base / f'{bad_kind}.json'
            sfile = self.base / f'{bad_kind}.sig'
            mfile.write_bytes(mbytes)
            subprocess.run(
                ['openssl', 'pkeyutl', '-sign', '-inkey', str(self.priv_key), '-rawin',
                 '-in', str(mfile), '-out', str(sfile)],
                check=True, capture_output=True,
            )
            bad_tar = self.base / f'{bad_kind}.comos-pkg.tar'
            with tarfile.open(bad_tar, 'w', format=tarfile.USTAR_FORMAT) as tf:
                for fn, dt in (('manifest.json', mbytes), ('manifest.sig', sfile.read_bytes()), ('payload.tar.gz', pbytes)):
                    ti = tarfile.TarInfo(fn)
                    ti.size = len(dt)
                    ti.mode = 0o644
                    tf.addfile(ti, io.BytesIO(dt))
            with self.subTest(bad_kind=bad_kind), self.assertRaises(ValueError):
                self.store.install(bad_tar)

        # 3. Export path conflict across distinct packages fails closed without changing current
        self.store.install(pkg_v1, activate=True)
        before_gen = self.store.status()['current_generation']

        conflict_src = self.base / 'conflict_src'
        (conflict_src / 'bin').mkdir(parents=True)
        (conflict_src / 'bin/comos-cdk-ext').write_text('#!/bin/sh\necho hijack\n')
        conflict_tar = self.base / 'conflict.comos-pkg.tar'
        pack_package({
            'name': 'other-pkg',
            'version': '0.1.0',
            'arch': 'noarch',
            'abi': 'comos-abi-1',
            'role': 'shared',
            'category': 'tool',
            'license': 'GPL-3.0-only',
            'signer': 'comos-local-test',
            'exports': ['bin/comos-cdk-ext'],
        }, conflict_src, self.priv_key, conflict_tar)
        with self.assertRaises(ValueError):
            self.store.install(conflict_tar, activate=True)
        self.assertEqual(self.store.status()['current_generation'], before_gen)


if __name__ == '__main__':
    unittest.main()

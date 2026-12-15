#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Positive and adversarial tests for COMOS-PKG (Ed25519, Rust verifier, rollback, lock, corruption)."""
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
from pkg_manager import PkgStore, build_repo_index, init_store, keygen, pack_package, verify_package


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

        init_store(self.pkg_root, self.pub_key, 'comos-local-test', abi='comos-abi-1')
        self.store = PkgStore(self.pkg_root, arch='x86_64', role='workstation')

    def _build_cdk(self, version: str) -> Path:
        subprocess.run(
            [str(ROOT / 'scripts/comos-pkg-build-cdk.sh'), version, 'comos-local-test', str(self.priv_key), str(self.repo_dir)],
            check=True,
            capture_output=True,
            text=True,
        )
        return self.repo_dir / f'comos-cdk-core-{version}.comos-pkg.tar'

    def test_01_cdk_init_install_upgrade_append_only_rollback_and_namespace(self):
        pkg_v1 = self._build_cdk('0.1.0')
        pkg_v2 = self._build_cdk('0.2.0')

        # Build offline local repository index
        idx = build_repo_index(self.repo_dir, self.store.trust_dir)
        self.assertEqual(idx['schema'], 'comos.pkg.index.v1')
        self.assertEqual(len(idx['packages']), 2)

        # Default installation must not grant activation.
        r1_noact = self.store.install(pkg_v1)
        self.assertFalse(r1_noact['activated'])
        self.assertIsNone(r1_noact['generation'])
        ext_bin = self.pkg_root / 'current/bin/comos-cdk-ext'
        self.assertFalse(ext_bin.exists())

        # Activate v0.1.0 -> generation 1
        act1 = self.store.activate(r1_noact['store_id'])
        self.assertEqual(act1['generation'], 1)
        self.assertTrue(ext_bin.is_file())
        out1 = json.loads(subprocess.check_output([str(ext_bin)], text=True))
        self.assertEqual(out1['version'], '0.1.0')

        # Upgrade to v0.2.0 -> generation 2
        r2 = self.store.install(pkg_v2, activate=True)
        self.assertEqual(r2['generation'], 2)
        out2 = json.loads(subprocess.check_output([str(ext_bin)], text=True))
        self.assertEqual(out2['version'], '0.2.0')

        # Append-only rollback to generation 1 -> creates generation 3 with v0.1.0 active
        rb = self.store.rollback(1)
        self.assertEqual(rb['restored_from_generation'], 1)
        self.assertEqual(rb['generation'], 3)
        out_rb = json.loads(subprocess.check_output([str(ext_bin)], text=True))
        self.assertEqual(out_rb['version'], '0.1.0')

        # Verify installed store object integrity
        self.assertEqual(self.store.verify_installed(r1_noact['store_id'])['version'], '0.1.0')

        # Deactivate -> generation 4 without export
        deact = self.store.deactivate('comos-cdk-core')
        self.assertEqual(deact['generation'], 4)
        self.assertFalse(ext_bin.exists())

        # Re-activate v0.2.0 -> generation 5
        act = self.store.activate(r2['store_id'])
        self.assertEqual(act['generation'], 5)
        out_act = json.loads(subprocess.check_output([str(ext_bin)], text=True))
        self.assertEqual(out_act['version'], '0.2.0')

        # Verify /pkg observational namespace via Bridge
        bridge = Bridge(self.state_dir, dev_root=self.dev_root, pkg_root=self.pkg_root)
        paths = [row['path'] for row in bridge.call({'op': 'list'})]
        for p in ('/pkg', '/pkg/installed', '/pkg/generations'):
            self.assertIn(p, paths)
        st = bridge.call({'op': 'inspect', 'path': '/pkg'})
        self.assertEqual(st['current_generation'], 5)
        self.assertEqual(st['installed_count'], 2)

    def test_02_negative_tampering_untrusted_bad_pubkey_and_abi_mismatch(self):
        # 1. Non-Ed25519 key rejected at init_store
        bad_pub = self.base / 'not-ed25519.pub.pem'
        bad_pub.write_text('not a valid pem key\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            init_store(self.base / 'bad_store', bad_pub, 'comos-local-test', abi='comos-abi-1')

        pkg_v1 = self._build_cdk('0.1.0')

        # 2. Tampered manifest.json -> Ed25519 fails
        tampered_man = self.base / 'tampered-man.comos-pkg.tar'
        def _mut_man(blobs):
            m = json.loads(blobs['manifest.json'])
            m['version'] = '9.9.9'
            blobs['manifest.json'] = (json.dumps(m, indent=2) + '\n').encode('utf-8')
        _rewrite_outer_tar(pkg_v1, tampered_man, _mut_man)
        with self.assertRaises(ValueError):
            self.store.install(tampered_man)

        # 3. Tampered payload.tar.gz -> SHA-256 fails
        tampered_pay = self.base / 'tampered-pay.comos-pkg.tar'
        def _mut_pay(blobs):
            blobs['payload.tar.gz'] = blobs['payload.tar.gz'][:-1] + bytes([blobs['payload.tar.gz'][-1] ^ 0xff])
        _rewrite_outer_tar(pkg_v1, tampered_pay, _mut_pay)
        with self.assertRaises(ValueError):
            self.store.install(tampered_pay)

        # 4. Untrusted signer
        untrusted_trust = self.base / 'empty_trust'
        untrusted_trust.mkdir()
        with self.assertRaises(ValueError):
            verify_package(pkg_v1, untrusted_trust)

        # 5. Incompatible ABI, role, and arch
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
        with self.assertRaises(ValueError):
            self.store.install(srv_tar)
        with self.assertRaises(ValueError):
            verify_package(srv_tar, self.store.trust_dir, expect_arch='riscv64', expect_role='server')

    def test_03_negative_scripts_deps_data_exec_malicious_tar_and_conflict(self):
        pkg_v1 = self._build_cdk('0.1.0')

        # 1. Script field in manifest (postinst) must be rejected
        with_script = self.base / 'script-man.comos-pkg.tar'
        def _add_script(blobs):
            m = json.loads(blobs['manifest.json'])
            m['postinst'] = 'id'
            blobs['manifest.json'] = (json.dumps(m) + '\n').encode('utf-8')
        _rewrite_outer_tar(pkg_v1, with_script, _add_script)
        with self.assertRaises(ValueError):
            verify_package(with_script, self.store.trust_dir)

        # 2. Non-empty dependencies refused in v1
        with_deps = self.base / 'deps-man.comos-pkg.tar'
        def _add_deps(blobs):
            m = json.loads(blobs['manifest.json'])
            m['dependencies'] = ['foo']
            blobs['manifest.json'] = (json.dumps(m) + '\n').encode('utf-8')
        _rewrite_outer_tar(pkg_v1, with_deps, _add_deps)
        with self.assertRaises(ValueError):
            verify_package(with_deps, self.store.trust_dir)

        # 3. Dataset/model with executable file refused
        ds_src = self.base / 'ds_src'
        (ds_src / 'share').mkdir(parents=True)
        (ds_src / 'share/data.bin').write_bytes(b'1234')
        os.chmod(ds_src / 'share/data.bin', 0o755)
        with self.assertRaises(ValueError):
            pack_package({
                'name': 'bad-dataset',
                'version': '0.1.0',
                'arch': 'noarch',
                'abi': 'comos-abi-1',
                'role': 'shared',
                'category': 'dataset',
                'license': 'GPL-3.0-only',
                'signer': 'comos-local-test',
                'exports': [],
            }, ds_src, self.priv_key, self.base / 'ds.comos-pkg.tar')

        # 4. Symlink to package archive rejected
        link_pkg = self.base / 'alias.comos-pkg.tar'
        link_pkg.symlink_to(pkg_v1)
        with self.assertRaises(ValueError):
            self.store.install(link_pkg)

        # 5. Malicious payload entries (symlink, traversal, setuid)
        for bad_kind in ('symlink', 'traversal', 'setuid'):
            pbuf = io.BytesIO()
            data = b'#!/bin/sh\n'
            with tarfile.open(fileobj=pbuf, mode='w:gz', format=tarfile.USTAR_FORMAT) as ptf:
                ok = tarfile.TarInfo('bin/x')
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
                'dependencies': [],
                'files': [{'path': 'bin/x', 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest(), 'executable': True}],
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

        # 6. Export path conflict across distinct packages fails closed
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

    def test_04_reissued_version_and_corruption_blocks_activation(self):
        src1 = self.base / 're1'
        (src1 / 'bin').mkdir(parents=True)
        (src1 / 'bin/hello').write_text('#!/bin/sh\necho one\n')
        tar1 = self.base / 're1.comos-pkg.tar'
        res1 = pack_package({
            'name': 'hello-sis',
            'version': '1.0.0',
            'arch': 'noarch',
            'abi': 'comos-abi-1',
            'role': 'shared',
            'category': 'app',
            'license': 'GPL-3.0-only',
            'signer': 'comos-local-test',
            'exports': ['bin/hello'],
        }, src1, self.priv_key, tar1)

        src2 = self.base / 're2'
        (src2 / 'bin').mkdir(parents=True)
        (src2 / 'bin/hello').write_text('#!/bin/sh\necho DIFFERENT\n')
        tar2 = self.base / 're2.comos-pkg.tar'
        pack_package({
            'name': 'hello-sis',
            'version': '1.0.0',
            'arch': 'noarch',
            'abi': 'comos-abi-1',
            'role': 'shared',
            'category': 'app',
            'license': 'GPL-3.0-only',
            'signer': 'comos-local-test',
            'exports': ['bin/hello'],
        }, src2, self.priv_key, tar2)

        self.store.install(tar1, activate=False)
        # Reissuing same (name, version) with different manifest must fail
        with self.assertRaises(ValueError):
            self.store.install(tar2, activate=False)

        # On-disk tampering inside store must block verify_installed and activate
        stored_bin = self.pkg_root / 'store' / res1['store_id'] / 'root/bin/hello'
        stored_bin.chmod(0o755)
        stored_bin.write_text('#!/bin/sh\necho CORRUPTED\n')
        stored_bin.chmod(0o555)
        with self.assertRaises(ValueError):
            self.store.verify_installed(res1['store_id'])
        with self.assertRaises(ValueError):
            self.store.activate(res1['store_id'])
        self.assertIsNone(self.store.status()['current_generation'])

    def test_05_never_execute_and_concurrent_lock(self):
        marker = self.base / 'executed_during_install'
        src_a = self.base / 'src_a'
        (src_a / 'bin').mkdir(parents=True)
        (src_a / 'bin/a').write_text(f'#!/bin/sh\ntouch {marker}\n')
        tar_a = self.base / 'a.comos-pkg.tar'
        res_a = pack_package({
            'name': 'pkg-a',
            'version': '1.0.0',
            'arch': 'noarch',
            'abi': 'comos-abi-1',
            'role': 'shared',
            'category': 'tool',
            'license': 'GPL-3.0-only',
            'signer': 'comos-local-test',
            'exports': ['bin/a'],
        }, src_a, self.priv_key, tar_a)

        src_b = self.base / 'src_b'
        (src_b / 'bin').mkdir(parents=True)
        (src_b / 'bin/b').write_text('#!/bin/sh\necho b\n')
        tar_b = self.base / 'b.comos-pkg.tar'
        res_b = pack_package({
            'name': 'pkg-b',
            'version': '1.0.0',
            'arch': 'noarch',
            'abi': 'comos-abi-1',
            'role': 'shared',
            'category': 'tool',
            'license': 'GPL-3.0-only',
            'signer': 'comos-local-test',
            'exports': ['bin/b'],
        }, src_b, self.priv_key, tar_b)

        self.store.install(tar_a, activate=False)
        self.store.install(tar_b, activate=False)
        self.assertFalse(marker.exists())

        cli = [sys.executable, '-B', str(ROOT / 'tools/comos-pkg'), '--pkg-root', str(self.pkg_root), 'activate']
        p = subprocess.Popen(cli + [res_a['store_id']], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        q = subprocess.Popen(cli + [res_b['store_id']], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for proc in (p, q):
            out, err = proc.communicate(timeout=20)
            self.assertEqual(proc.returncode, 0, msg=(out, err))

        self.assertFalse(marker.exists())
        self.assertEqual(self.store.status()['current_generation'], 2)
        self.assertEqual(len(self.store.status()['active_packages']), 2)


if __name__ == '__main__':
    unittest.main()

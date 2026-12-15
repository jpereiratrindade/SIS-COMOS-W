#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
import importlib.util
import pathlib
import tempfile
import unittest

p = pathlib.Path(__file__).with_name('graph-live-policy.py')
spec = importlib.util.spec_from_file_location('policy', p)
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)

class Policy(unittest.TestCase):
    def test_required(self):
        policy.validate(policy.REQUIRED.copy())
        for flag in policy.REQUIRED:
            with self.assertRaises(ValueError): policy.validate(policy.REQUIRED - {flag})
    def test_forbidden(self):
        for flag in ('BR2_PACKAGE_QT6=y', 'BR2_PACKAGE_XWAYLAND=y', 'BR2_PACKAGE_WESTON_RDP=y', 'BR2_PACKAGE_COMOS_W_UI=y', 'BR2_SYSTEM_DHCP="eth0"'):
            with self.assertRaises(ValueError): policy.validate(policy.REQUIRED | {flag})
    def test_kconfig_capabilities(self):
        capabilities = {
            'BR2_PACKAGE_QT5_JSCORE_AVAILABLE=y',
            'BR2_PACKAGE_QT6_ARCH_SUPPORTS=y',
        }
        policy.validate(policy.REQUIRED | capabilities)
        for flag in ('BR2_PACKAGE_QT5=y', 'BR2_PACKAGE_QT6=y',
                     'BR2_PACKAGE_QT6BASE=y', 'BR2_PACKAGE_QT6BASE_WIDGETS=y',
                     'BR2_PACKAGE_XORG7=y', 'BR2_PACKAGE_XWAYLAND=y',
                     'BR2_PACKAGE_COMOS_W_UI=y', 'BR2_PACKAGE_QT_UNKNOWN=y'):
            with self.assertRaises(ValueError):
                policy.validate(policy.REQUIRED | capabilities | {flag})
    def test_password_file(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d); repo = root/'repo'; repo.mkdir()
            f = root/'hash'; f.write_text('$6$synthetic$not-a-real-password-hash\n'); f.chmod(0o600)
            policy.validate_hash(f, repo)
            f.chmod(0o644)
            with self.assertRaises(ValueError): policy.validate_hash(f, repo)
            f.chmod(0o600); f.write_text('not a hash')
            with self.assertRaises(ValueError): policy.validate_hash(f, repo)
            inside = repo/'hash'; inside.write_text('$6$synthetic$test'); inside.chmod(0o600)
            with self.assertRaises(ValueError): policy.validate_hash(inside, repo)
if __name__ == '__main__': unittest.main(verbosity=2)

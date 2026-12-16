#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fail-closed static gates for a graph image. Not proof of bootability."""
import argparse
import re
import stat
from pathlib import Path

REQUIRED = {
    'BR2_x86_64=y', 'BR2_INSTALL_LIBSTDCPP=y',
    'BR2_LINUX_KERNEL_CUSTOM_VERSION_VALUE="6.18.55"',
    'BR2_ROOTFS_DEVICE_CREATION_DYNAMIC_EUDEV=y',
    '# BR2_TARGET_ENABLE_ROOT_LOGIN is not set',
    '# BR2_TARGET_GENERIC_REMOUNT_ROOTFS_RW is not set',
    'BR2_DOWNLOAD_FORCE_CHECK_HASHES=y',
    'BR2_TARGET_GRUB2_X86_64_EFI=y', 'BR2_TARGET_ROOTFS_EXT2_4=y',
    'BR2_PACKAGE_WESTON=y', 'BR2_PACKAGE_WESTON_DRM=y',
    'BR2_PACKAGE_WESTON_SIMPLE_CLIENTS=y',
    'BR2_PACKAGE_EUDEV_MODULE_LOADING=y', 'BR2_PACKAGE_KMOD=y',
    'BR2_PACKAGE_KMOD_TOOLS=y', 'BR2_PACKAGE_LINUX_FIRMWARE_AMDGPU=y',
    'BR2_PACKAGE_WESTON_SHELL_KIOSK=y', 'BR2_PACKAGE_SEATD_DAEMON=y',
    'BR2_PACKAGE_WAYLAND=y', 'BR2_PACKAGE_WAYLAND_PROTOCOLS=y',
    'BR2_PACKAGE_LIBXKBCOMMON=y', 'BR2_PACKAGE_HARFBUZZ=y',
    'BR2_PACKAGE_DEJAVU=y', 'BR2_PACKAGE_SIS_GRAPH=y',
    'BR2_PACKAGE_PYTHON3=y', 'BR2_PACKAGE_COMOS_PKG=y', 'BR2_PACKAGE_COMOS_CDK=y',
}
FORBIDDEN = ('BR2_PACKAGE_QT', 'BR2_PACKAGE_XORG', 'BR2_PACKAGE_XWAYLAND',
             'BR2_PACKAGE_COMOS_W_UI', 'BR2_PACKAGE_DROPBEAR', 'BR2_PACKAGE_OPENSSH',
             'BR2_PACKAGE_WESTON_X11', 'BR2_PACKAGE_WESTON_XWAYLAND',
             'BR2_PACKAGE_WESTON_RDP', 'BR2_PACKAGE_WESTON_SCREENSHARE')

# Hidden Kconfig capability symbols, not installed Qt packages.
# Keep the exception list exact: unknown Qt symbols still fail closed.
ALLOWED_CAPABILITIES = frozenset({
    'BR2_PACKAGE_QT5_JSCORE_AVAILABLE=y',
    'BR2_PACKAGE_QT6_ARCH_SUPPORTS=y',
})

def validate(lines):
    missing = REQUIRED - lines
    forbidden = [s for s in lines if s.endswith('=y') and s.startswith(FORBIDDEN)
                 and s not in ALLOWED_CAPABILITIES]
    if missing or forbidden:
        raise ValueError(f'missing: {sorted(missing)}; forbidden: {sorted(forbidden)}')
    if any(s.startswith('BR2_SYSTEM_DHCP=') and s != 'BR2_SYSTEM_DHCP=""' for s in lines):
        raise ValueError('DHCP not permitted for this offline profile')

def validate_hash(path, repo):
    if path.is_symlink() or not path.is_file() or stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise ValueError('operator hash must be a regular external mode-0600 file')
    if path.resolve().is_relative_to(repo.resolve()):
        raise ValueError('operator hash file must be outside Git repository')
    # Enforce exactly one nonempty crypt hash; never emit its contents.
    lines = path.read_text().splitlines()
    if len(lines) != 1 or not re.fullmatch(r'\$(?:6|y)\$[^:\s]+', lines[0]):
        raise ValueError('invalid operator password hash')

if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('config', type=Path)
    p.add_argument('--hash-file', type=Path); p.add_argument('--repo', type=Path)
    a = p.parse_args()
    try:
        validate(set(a.config.read_text().splitlines()))
        if a.hash_file:
            if a.repo is None: raise ValueError('--repo required with --hash-file')
            validate_hash(a.hash_file, a.repo)
    except (OSError, ValueError) as e:
        raise SystemExit(str(e))
    print('PASS: native graph profile policy (static)')

#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fail closed if effective live kernel/BusyBox symbols are not built in."""
import argparse
from pathlib import Path

KERNEL = ('BLK_DEV_INITRD', 'RD_GZIP', 'BLK_DEV_LOOP', 'DEVTMPFS', 'TMPFS',
          'EXT4_FS', 'EFI', 'EFI_PARTITION', 'USB', 'USB_XHCI_HCD',
          'USB_XHCI_PCI', 'USB_EHCI_HCD', 'USB_STORAGE', 'BLK_DEV_SD',
          'VT', 'VT_CONSOLE', 'FRAMEBUFFER_CONSOLE')
BUSYBOX = ('ASH', 'MOUNT', 'FEATURE_MOUNT_FLAGS', 'LOSETUP', 'SWITCH_ROOT',
           'POWEROFF', 'SLEEP')


def require(path, symbols):
    lines = set(path.read_text().splitlines())
    missing = [s for s in symbols if f'CONFIG_{s}=y' not in lines]
    if missing:
        raise SystemExit(f'{path}: missing built-in symbols: {", ".join(missing)}')


def find_config(build, pattern):
    matches = list(build.glob(pattern))
    if len(matches) != 1:
        raise SystemExit(f'Expected exactly one {pattern} under {build}, got {matches}')
    return matches[0]


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--build-dir', type=Path, required=True)
    a = p.parse_args()
    require(find_config(a.build_dir, 'linux-*/.config'), KERNEL)
    require(find_config(a.build_dir, 'busybox-*/.config'), BUSYBOX)
    config = find_config(a.build_dir, 'linux-*/.config').read_text().splitlines()
    if 'CONFIG_BLK_DEV_LOOP_MIN_COUNT=8' not in config:
        raise SystemExit('Expected preallocated loop devices for early userspace')
    print('PASS: effective Live kernel and BusyBox boot config')

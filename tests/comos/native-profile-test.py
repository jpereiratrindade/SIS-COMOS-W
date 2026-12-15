#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Static GRAPH source policy and optional expanded Kconfig gate."""
import argparse
import subprocess
import sys
from pathlib import Path

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--profile', choices=('graph',), default='graph')
    p.add_argument('--config', type=Path)
    p.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    a = p.parse_args()
    root = a.root
    configs = list((root/'configs').glob('comos_w_*_defconfig'))
    if sorted(x.name for x in configs) != ['comos_w_graph_live_x86_64_defconfig']:
        raise SystemExit('GRAPH must be the only workstation defconfig')
    lines = set(configs[0].read_text().splitlines())
    required = {'BR2_PACKAGE_SIS_GRAPH=y', 'BR2_PACKAGE_WESTON=y',
                'BR2_PACKAGE_WESTON_DEFAULT_DRM=y', 'BR2_PACKAGE_WESTON_SHELL_KIOSK=y',
                'BR2_PACKAGE_SEATD_DAEMON=y', '# BR2_TARGET_ENABLE_ROOT_LOGIN is not set',
                '# BR2_TARGET_GENERIC_REMOUNT_ROOTFS_RW is not set'}
    if not required <= lines:
        raise SystemExit('Missing native GRAPH source selections: ' + repr(sorted(required-lines)))
    if any(x.startswith(('BR2_PACKAGE_QT','BR2_PACKAGE_COMOS_W_UI','BR2_PACKAGE_XORG','BR2_PACKAGE_XWAYLAND')) and x.endswith('=y') for x in lines):
        raise SystemExit('Forbidden legacy package selection')
    if (root/'native').exists() or (root/'package/comos-w-ui').exists():
        raise SystemExit('Retired Qt source/package must be absent')
    if 'busybox-boot.fragment' not in configs[0].read_text():
        raise SystemExit('Missing RAM boot applets')
    for path, tokens in {
        'scripts/live-w-qemu.sh': ('-nic none', 'snapshot=on', 'OVMF_CODE.fd', 'COMOS-W-LIVE-SHA256SUMS'),
        'board/comos-w-live/rootfs-overlay/etc/comos/profile.conf': ('COMOS_STORAGE_MODE=partuuid-explicit', 'COMOS_ALLOW_PASSWORDLESS_ROOT=no'),
        'Config.in': ('package/sis-graph/Config.in',),
    }.items():
        text = (root/path).read_text()
        for token in tokens:
            if token not in text:
                raise SystemExit(f'{path}: missing {token}')
    if a.config:
        subprocess.run([sys.executable, '-B', str(root/'tests/comos/graph-live-policy.py'), str(a.config)], check=True)
    print('PASS: GRAPH-only source policy (not a boot test)')

if __name__ == '__main__':
    main()

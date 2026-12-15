#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Static profile/expanded Kconfig policy gate; not a boot test."""
import argparse
from pathlib import Path

REQUIRED = (
    'BR2_x86_64=y', 'BR2_LINUX_KERNEL_CUSTOM_VERSION_VALUE="6.18.7"',
    'BR2_TARGET_GENERIC_GETTY_PORT="ttyS0"', 'BR2_DOWNLOAD_FORCE_CHECK_HASHES=y',
    '# BR2_TARGET_GENERIC_REMOUNT_ROOTFS_RW is not set',
    'BR2_TARGET_ROOTFS_EXT2_4=y', 'BR2_PACKAGE_QT6BASE_WIDGETS=y',
    'BR2_PACKAGE_QT6BASE_LINUXFB=y', 'BR2_PACKAGE_PYTHON3=y',
    'BR2_PACKAGE_PYTHON3_PY_ONLY=y', 'BR2_PACKAGE_LIBDRM=y',
    'BR2_PACKAGE_DEJAVU=y', 'BR2_PACKAGE_COMOS_W_UI=y',
)
FORBIDDEN = ('BR2_PACKAGE_DROPBEAR=y','BR2_PACKAGE_OPENSSH=y',
             'BR2_PACKAGE_DOCKER_ENGINE=y','BR2_PACKAGE_XORG7=y',
             'BR2_PACKAGE_QT6DECLARATIVE=y','BR2_PACKAGE_NVIDIA_DRIVER=y')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--config',type=Path)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2])
    args=parser.parse_args()
    root=args.root
    config=args.config or root/'configs/comos_w_qemu_x86_64_defconfig'
    lines=set(config.read_text().splitlines())
    for line in REQUIRED:
        if line not in lines: raise SystemExit('missing configuration: '+line)
    for line in FORBIDDEN:
        if line in lines: raise SystemExit('unexpected configuration: '+line)
    if any(s.startswith('BR2_SYSTEM_DHCP=') and s != 'BR2_SYSTEM_DHCP=""' for s in lines):
        raise SystemExit('DHCP forbidden in EXP02-W-A')
    script=(root/'scripts/native-w-qemu.sh').read_text()
    for token in ('-nic none','snapshot=on','snapshot=off','console=ttyS0 ro'):
        if token not in script: raise SystemExit('missing VM restriction: '+token)
    print('PASS: native W profile policy ('+str(config)+')')

if __name__=='__main__':main()

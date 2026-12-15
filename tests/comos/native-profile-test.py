#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Static profile/expanded Kconfig policy gate; not a boot test."""
import argparse
from pathlib import Path

PKG_REQUIRED = (
    'BR2_PACKAGE_COMOS_PKG=y', 'BR2_PACKAGE_OPENSSL=y',
    'BR2_PACKAGE_LIBOPENSSL=y', 'BR2_PACKAGE_LIBOPENSSL_BIN=y',
    'BR2_PACKAGE_LIBOPENSSL_ENABLE_ECX=y',
)

QEMU_REQUIRED = PKG_REQUIRED + (
    'BR2_x86_64=y', 'BR2_LINUX_KERNEL_CUSTOM_VERSION_VALUE="6.18.7"',
    'BR2_TARGET_GENERIC_GETTY_PORT="ttyS0"', 'BR2_DOWNLOAD_FORCE_CHECK_HASHES=y',
    '# BR2_TARGET_GENERIC_REMOUNT_ROOTFS_RW is not set',
    'BR2_TARGET_ROOTFS_EXT2_4=y', 'BR2_PACKAGE_QT6BASE_WIDGETS=y',
    'BR2_PACKAGE_QT6BASE_LINUXFB=y', 'BR2_PACKAGE_PYTHON3=y',
    'BR2_PACKAGE_PYTHON3_PY_ONLY=y', 'BR2_PACKAGE_LIBDRM=y',
    'BR2_PACKAGE_DEJAVU=y', 'BR2_PACKAGE_COMOS_W_UI=y',
)
QEMU_FORBIDDEN = (
    'BR2_PACKAGE_DROPBEAR=y', 'BR2_PACKAGE_OPENSSH=y',
    'BR2_PACKAGE_DOCKER_ENGINE=y', 'BR2_PACKAGE_XORG7=y',
    'BR2_PACKAGE_QT6DECLARATIVE=y', 'BR2_PACKAGE_NVIDIA_DRIVER=y',
)

LIVE_REQUIRED = PKG_REQUIRED + (
    'BR2_x86_64=y', 'BR2_LINUX_KERNEL_CUSTOM_VERSION_VALUE="6.18.55"',
    'BR2_ROOTFS_DEVICE_CREATION_DYNAMIC_EUDEV=y',
    '# BR2_TARGET_ENABLE_ROOT_LOGIN is not set',
    'BR2_TARGET_GENERIC_GETTY_PORT="ttyS0"',
    'BR2_DOWNLOAD_FORCE_CHECK_HASHES=y',
    '# BR2_TARGET_GENERIC_REMOUNT_ROOTFS_RW is not set',
    'BR2_TARGET_ROOTFS_EXT2_4=y',
    'BR2_TARGET_GRUB2=y', 'BR2_TARGET_GRUB2_X86_64_EFI=y',
    'BR2_PACKAGE_HOST_DOSFSTOOLS=y', 'BR2_PACKAGE_HOST_GENIMAGE=y',
    'BR2_PACKAGE_HOST_MTOOLS=y',
    'BR2_PACKAGE_QT6BASE_WIDGETS=y', 'BR2_PACKAGE_QT6BASE_LINUXFB=y',
    'BR2_PACKAGE_PYTHON3=y', 'BR2_PACKAGE_PYTHON3_PY_ONLY=y',
    'BR2_PACKAGE_LIBDRM=y', 'BR2_PACKAGE_DEJAVU=y',
    'BR2_PACKAGE_COMOS_W_UI=y',
)
LIVE_FORBIDDEN = (
    'BR2_PACKAGE_DROPBEAR=y', 'BR2_PACKAGE_OPENSSH=y',
    'BR2_PACKAGE_DOCKER_ENGINE=y', 'BR2_PACKAGE_XORG7=y',
    'BR2_PACKAGE_QT6DECLARATIVE=y', 'BR2_PACKAGE_NVIDIA_DRIVER=y',
    'BR2_PACKAGE_LINUX_FIRMWARE=y', 'BR2_TARGET_ENABLE_ROOT_LOGIN=y',
)


def check_qemu(root: Path, config: Path, lines: set[str]):
    for line in QEMU_REQUIRED:
        if line not in lines:
            raise SystemExit('missing configuration: ' + line)
    for line in QEMU_FORBIDDEN:
        if line in lines:
            raise SystemExit('unexpected configuration: ' + line)
    if any(s.startswith('BR2_SYSTEM_DHCP=') and s != 'BR2_SYSTEM_DHCP=""' for s in lines):
        raise SystemExit('DHCP forbidden in EXP02-W-A')
    script = (root / 'scripts/native-w-qemu.sh').read_text()
    for token in ('-nic none', 'snapshot=on', 'snapshot=off', 'console=ttyS0 ro'):
        if token not in script:
            raise SystemExit('missing VM restriction: ' + token)
    profile_conf = (root / 'board/comos-w/rootfs-overlay/etc/comos/profile.conf').read_text()
    if 'COMOS_STORAGE_MODE=virtio-dedicated' not in profile_conf:
        raise SystemExit('missing QEMU storage mode in profile.conf')


def check_live(root: Path, config: Path, lines: set[str]):
    for line in LIVE_REQUIRED:
        if line not in lines:
            raise SystemExit('missing live configuration: ' + line)
    for line in LIVE_FORBIDDEN:
        if line in lines:
            raise SystemExit('unexpected live configuration: ' + line)
    if any(s.startswith('BR2_SYSTEM_DHCP=') and s != 'BR2_SYSTEM_DHCP=""' for s in lines):
        raise SystemExit('DHCP forbidden in Live UEFI bootstrap')
    kfrag = set((root / 'board/comos-w-live/linux.fragment').read_text().splitlines())
    for sym in (
        'CONFIG_EFI=y', 'CONFIG_EFI_STUB=y', 'CONFIG_EFI_PARTITION=y',
        'CONFIG_USB_XHCI_HCD=y', 'CONFIG_USB_EHCI_HCD=y', 'CONFIG_USB_STORAGE=y',
        'CONFIG_SATA_AHCI=y', 'CONFIG_BLK_DEV_NVME=y', 'CONFIG_EXT4_FS=y',
        'CONFIG_VFAT_FS=y', 'CONFIG_DRM_I915=y', 'CONFIG_INPUT_EVDEV=y',
        'CONFIG_USB_HID=y', '# CONFIG_DRM_AMDGPU is not set',
        '# CONFIG_DRM_RADEON is not set', '# CONFIG_DRM_NOUVEAU is not set',
    ):
        if sym not in kfrag:
            raise SystemExit('missing live kernel fragment symbol: ' + sym)
    launcher = (root / 'scripts/live-w-qemu.sh').read_text()
    for token in ('-nic none', 'snapshot=on', 'OVMF_CODE.fd', 'COMOS-W-LIVE-SHA256SUMS'):
        if token not in launcher:
            raise SystemExit('missing live OVMF restriction: ' + token)
    profile_conf = (root / 'board/comos-w-live/rootfs-overlay/etc/comos/profile.conf').read_text()
    for token in ('COMOS_STORAGE_MODE=partuuid-explicit', 'COMOS_ALLOW_PASSWORDLESS_ROOT=no'):
        if token not in profile_conf:
            raise SystemExit('missing live profile policy: ' + token)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', choices=('qemu', 'live'), default='qemu')
    parser.add_argument('--config', type=Path)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    root = args.root
    if args.config is not None:
        config = args.config
    elif args.profile == 'qemu':
        config = root / 'configs/comos_w_qemu_x86_64_defconfig'
    else:
        config = root / 'configs/comos_w_live_x86_64_defconfig'
    lines = set(config.read_text().splitlines())
    if args.profile == 'qemu':
        check_qemu(root, config, lines)
        print('PASS: native W profile policy (' + str(config) + ')')
    else:
        check_live(root, config, lines)
        print('PASS: live UEFI W profile policy (' + str(config) + ')')


if __name__ == '__main__':
    main()

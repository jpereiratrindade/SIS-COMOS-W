#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu
TARGET=$1
BOARD_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

mkdir -p "$TARGET/data" "$TARGET/dev/shm" "$TARGET/run" "$TARGET/var/lib"
"$BR2_EXTERNAL_ELO_OS_PATH/board/comos-common/install-foundation.sh" "$TARGET" "comos-w-live-uefi"
# Local seat lifecycle is workstation-only, not a general server UID policy.
for name in comos-seat-cleanup comos-seat-loop; do
    install -m 0755 "$BR2_EXTERNAL_COMOS_W_PATH/board/comos-w-seat/rootfs/usr/sbin/$name" "$TARGET/usr/sbin/$name"
done
install -m 0755 "$BR2_EXTERNAL_COMOS_W_PATH/board/comos-w-seat/rootfs/etc/init.d/S90comos-seat" "$TARGET/etc/init.d/S90comos-seat"

[ -x "$TARGET/usr/bin/comos-w-ui" ]
[ -x "$TARGET/usr/bin/python3" ]
[ -f "$TARGET/usr/lib/comos-w/native_bridge.py" ]
[ -x "$TARGET/usr/bin/comos-pkg" ]
[ -f "$TARGET/usr/lib/comos/pkg_manager.py" ]
[ -x "$TARGET/usr/bin/openssl" ]
[ -x "$TARGET/usr/sbin/comos-devarea-mount" ]
[ -f "$TARGET/usr/share/fonts/dejavu/DejaVuSansMono.ttf" ]
[ -x "$TARGET/usr/sbin/comos-storage-mount" ]
[ -x "$TARGET/usr/sbin/comos-node-identity" ]
[ -x "$TARGET/usr/sbin/comos-w-live-start" ]
[ -x "$TARGET/usr/bin/comos-status" ]
[ -x "$TARGET/etc/init.d/S35comos-data" ]
[ -x "$TARGET/etc/init.d/S99comos-report" ]

grep -q '^# BR2_TARGET_GENERIC_REMOUNT_ROOTFS_RW is not set$' "$BR2_CONFIG"
grep -q '^# BR2_TARGET_ENABLE_ROOT_LOGIN is not set$' "$BR2_CONFIG"


if ! grep -q '^tty1::once:/usr/sbin/comos-w-live-start$' "$TARGET/etc/inittab"; then
    printf '\ntty1::once:/usr/sbin/comos-w-live-start\n' >> "$TARGET/etc/inittab"
fi
if ! grep -q '^tty2::respawn:/sbin/getty -L tty2 0 vt100$' "$TARGET/etc/inittab"; then
    printf 'tty2::respawn:/sbin/getty -L tty2 0 vt100\n' >> "$TARGET/etc/inittab"
fi

if [ -d "$BINARIES_DIR/efi-part/EFI/BOOT" ]; then
    cp -f "$BOARD_DIR/grub-efi.cfg.in" "$BINARIES_DIR/efi-part/EFI/BOOT/grub.cfg.in"
fi


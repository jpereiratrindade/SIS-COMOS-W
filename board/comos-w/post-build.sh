#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu
TARGET=$1
mkdir -p "$TARGET/data" "$TARGET/dev/shm" "$TARGET/run" "$TARGET/var/lib"
# Buildroot may create the home directory in the immutable root; the actual home
# will be under the mounted, validated data filesystem.
[ -x "$TARGET/usr/bin/comos-w-ui" ]
[ -x "$TARGET/usr/bin/python3" ]
[ -f "$TARGET/usr/lib/comos-w/native_bridge.py" ]
[ -f "$TARGET/usr/share/fonts/dejavu/DejaVuSansMono.ttf" ]
grep -q '^# BR2_TARGET_GENERIC_REMOUNT_ROOTFS_RW is not set$' "$BR2_CONFIG"
# BusyBox starts once on the virtual graphical VT; ttyS0 stays available.
if ! grep -q '^tty1::once:/usr/sbin/comos-w-start$' "$TARGET/etc/inittab"; then
    printf '\ntty1::once:/usr/sbin/comos-w-start\n' >> "$TARGET/etc/inittab"
fi

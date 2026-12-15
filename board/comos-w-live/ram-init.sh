#!/bin/busybox sh
# SPDX-License-Identifier: GPL-3.0-only
# PID 1 in the initial filesystem. No unauthenticated recovery shell.
export PATH=/bin
export LD_LIBRARY_PATH=/lib:/lib64:/usr/lib:/usr/lib64
bb=/bin/busybox
fail() {
    echo "COMOS-BOOT: FAIL $*; no automatic disk fallback"
    "$bb" poweroff -f || :
    while :; do "$bb" sleep 60; done
}
"$bb" mount -t devtmpfs devtmpfs /dev || fail devtmpfs
"$bb" losetup -r /dev/loop0 /rootfs.ext4 || fail loop
"$bb" mount -t ext4 -o ro,noload /dev/loop0 /newroot || fail ext4
[ -x /newroot/sbin/init ] && [ -d /newroot/dev ] || fail root-layout
# The loop device holds the unlinked backing file in RAM. No USB block
# device is consulted by this path, including during switch_root.
"$bb" mount -o move /dev /newroot/dev || fail move-dev
unset LD_LIBRARY_PATH
# The inherited stdout/stderr remain attached to the original console.
echo 'COMOS-BOOT: RAM root mounted read-only; switching to init'
exec "$bb" switch_root /newroot /sbin/init

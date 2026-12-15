#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -Eeuo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
OUT=$(realpath -m "${OUTPUT_DIR:-$ROOT/output/qemu-x86_64-comos-w}")
[[ $# == 0 ]] || { echo 'No extra QEMU options: offline VM only'; exit 2; }
cd "$OUT/images"
sha256sum -c COMOS-W-SHA256SUMS
for path in bzImage rootfs.ext4 comos-w-data.ext4; do
    [[ -f "$path" && -s "$path" ]] || { echo "Missing regular image: $path"; exit 1; }
done
[[ ! -L comos-w-data.ext4 && ! comos-w-data.ext4 -ef rootfs.ext4 ]] || exit 1
ACCEL=tcg
if [[ -r /dev/kvm && -w /dev/kvm ]]; then ACCEL=kvm; fi
exec qemu-system-x86_64 -accel "$ACCEL" -m 2048 -smp 2 -vga std \
    -kernel bzImage -append 'rootwait root=/dev/vda console=tty0 console=ttyS0 ro' \
    -drive file=rootfs.ext4,format=raw,if=virtio,snapshot=on \
    -drive file=comos-w-data.ext4,format=raw,if=virtio,snapshot=off \
    -nic none -display gtk -serial mon:stdio

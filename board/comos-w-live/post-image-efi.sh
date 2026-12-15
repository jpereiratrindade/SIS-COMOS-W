#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu

BOARD_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PATH="$HOST_DIR/bin:$HOST_DIR/sbin:$PATH"
export PATH

[ -f "$BINARIES_DIR/rootfs.ext2" ] || { echo "Missing rootfs.ext2" >&2; exit 1; }
[ -f "$BINARIES_DIR/bzImage" ] || { echo "Missing bzImage" >&2; exit 1; }
[ -d "$BINARIES_DIR/efi-part/EFI/BOOT" ] || { echo "Missing efi-part/EFI/BOOT" >&2; exit 1; }

ROOT_PARTUUID=$(tr 'A-F' 'a-f' < /proc/sys/kernel/random/uuid)
DATA_PARTUUID=$(tr 'A-F' 'a-f' < /proc/sys/kernel/random/uuid)
[ -n "$ROOT_PARTUUID" ] && [ -n "$DATA_PARTUUID" ]
[ "$ROOT_PARTUUID" != "$DATA_PARTUUID" ] || { echo "PARTUUID collision detected" >&2; exit 1; }

DATA_STAGE=$(mktemp -d "$BINARIES_DIR/.live-data-tree.XXXXXX")
DATA_TMP=$(mktemp "$BINARIES_DIR/.live-data-img.XXXXXX")
trap 'rm -rf -- "$DATA_STAGE"; rm -f -- "$DATA_TMP"' EXIT

chmod 0755 "$DATA_STAGE"
printf 'COMOS_W_DATA_V1\n' > "$DATA_STAGE/.comos-w-layout"
truncate -s 256M "$DATA_TMP"
mkfs.ext4 -q -F -m 0 -L COMOS_W_DATA -E root_owner=0:0 -d "$DATA_STAGE" "$DATA_TMP"
mv -f "$DATA_TMP" "$BINARIES_DIR/comos-w-live-data.ext4"
rm -rf -- "$DATA_STAGE"

sed -e "s/@ROOT_PARTUUID@/${ROOT_PARTUUID}/g" \
    -e "s/@DATA_PARTUUID@/${DATA_PARTUUID}/g" \
    "$BOARD_DIR/grub-efi.cfg.in" > "$BINARIES_DIR/efi-part/EFI/BOOT/grub.cfg"

sed -e "s/@ROOT_PARTUUID@/${ROOT_PARTUUID}/g" \
    -e "s/@DATA_PARTUUID@/${DATA_PARTUUID}/g" \
    "$BOARD_DIR/genimage-efi.cfg.in" > "$BINARIES_DIR/genimage-efi.cfg"

support/scripts/genimage.sh -c "$BINARIES_DIR/genimage-efi.cfg"

[ -s "$BINARIES_DIR/disk.img" ] || { echo "genimage failed to produce disk.img" >&2; exit 1; }

cat > "$BINARIES_DIR/LIVE-PARTUUIDS.txt" <<EOF
ROOT_PARTUUID=${ROOT_PARTUUID}
DATA_PARTUUID=${DATA_PARTUUID}
EOF

(
    cd "$BINARIES_DIR"
    sha256sum bzImage rootfs.ext4 comos-w-live-data.ext4 disk.img > COMOS-W-LIVE-SHA256SUMS
)


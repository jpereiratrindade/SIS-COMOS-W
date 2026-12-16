#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu

BOARD_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT_DIR=$(CDPATH= cd -- "$BOARD_DIR/../.." && pwd)
PATH="$HOST_DIR/bin:$HOST_DIR/sbin:$PATH"
export PATH

PROFILE=graph
BOOT_DEFAULT=1
python3 -B "$ROOT_DIR/tests/comos/graph-live-policy.py" "$BR2_CONFIG"
printf '%s\n' "$PROFILE" > "$BINARIES_DIR/COMOS-W-LIVE-PROFILE.txt"

[ -f "$BINARIES_DIR/rootfs.ext2" ] || { echo "Missing rootfs.ext2" >&2; exit 1; }
[ -f "$BINARIES_DIR/bzImage" ] || { echo "Missing bzImage" >&2; exit 1; }
[ -d "$BINARIES_DIR/efi-part/EFI/BOOT" ] || { echo "Missing efi-part/EFI/BOOT" >&2; exit 1; }

# Validate the actual compiled Kconfig, not merely the source fragment.
python3 "$ROOT_DIR/tests/comos/live-boot-config-test.py" \
    --build-dir "$BUILD_DIR"
grep -qx 'BR2_PACKAGE_LINUX_FIRMWARE_AMDGPU=y' "$BR2_CONFIG" || { echo "Missing AMDGPU firmware selection" >&2; exit 1; }
python3 "$ROOT_DIR/tests/comos/graph-amdgpu-artifact-test.py" \
    "$BUILD_DIR" "$TARGET_DIR" --manifest "$BINARIES_DIR/COMOS-W-AMDGPU-MANIFEST.json"
python3 "$BOARD_DIR/build-ram-initramfs.py" --target "$TARGET_DIR" \
    --rootfs "$BINARIES_DIR/rootfs.ext2" --init "$BOARD_DIR/ram-init.sh" \
    --output "$BINARIES_DIR/comos-w-ram.cpio.gz"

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
    -e "s/set default=\"0\"/set default=\"${BOOT_DEFAULT}\"/" \
    "$BOARD_DIR/grub-efi.cfg.in" > "$BINARIES_DIR/efi-part/EFI/BOOT/grub.cfg"

# Size the FAT image for both kernel and compressed RAM root, with headroom.
EFI_BYTES=$(du -sb "$BINARIES_DIR/efi-part/EFI" | cut -f1)
KERNEL_BYTES=$(stat -c %s "$BINARIES_DIR/bzImage")
RAM_BYTES=$(stat -c %s "$BINARIES_DIR/comos-w-ram.cpio.gz")
EFI_SIZE=$(( (EFI_BYTES + KERNEL_BYTES + RAM_BYTES + 16777216 + 1048575) / 1048576 ))
[ "$EFI_SIZE" -ge 64 ] || EFI_SIZE=64
sed -e "s/@ROOT_PARTUUID@/${ROOT_PARTUUID}/g" \
    -e "s/@DATA_PARTUUID@/${DATA_PARTUUID}/g" \
    -e "s/@EFI_SIZE@/${EFI_SIZE}/g" \
    "$BOARD_DIR/genimage-efi.cfg.in" > "$BINARIES_DIR/genimage-efi.cfg"

support/scripts/genimage.sh -c "$BINARIES_DIR/genimage-efi.cfg"

[ -s "$BINARIES_DIR/disk.img" ] || { echo "genimage failed to produce disk.img" >&2; exit 1; }

cat > "$BINARIES_DIR/LIVE-PARTUUIDS.txt" <<EOF
ROOT_PARTUUID=${ROOT_PARTUUID}
DATA_PARTUUID=${DATA_PARTUUID}
EOF

(
    cd "$BINARIES_DIR"
    sha256sum bzImage rootfs.ext4 comos-w-live-data.ext4 comos-w-ram.cpio.gz disk.img LIVE-PARTUUIDS.txt COMOS-W-LIVE-PROFILE.txt COMOS-W-AMDGPU-MANIFEST.json > COMOS-W-LIVE-SHA256SUMS
)

# Read the generated disk, not just the staging directory.
python3 "$ROOT_DIR/tests/comos/live-image-verify.py" "$BINARIES_DIR" --profile "$PROFILE"
python3 "$BOARD_DIR/boot-manifest.py" --root "$ROOT_DIR" --build "$BUILD_DIR" \
    --config "$BR2_CONFIG" --images "$BINARIES_DIR"
(cd "$BINARIES_DIR" && sha256sum COMOS-W-BOOT-MANIFEST.json >> COMOS-W-LIVE-SHA256SUMS)

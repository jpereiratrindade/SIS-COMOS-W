#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -Eeuo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
VERSION=2026.08.1
BR=$(realpath -m "${BUILDROOT_DIR:-$ROOT/.cache/buildroot-$VERSION}")

PROFILE="${PROFILE:-qemu}"
if [[ "${1:-}" == "--profile" ]]; then
    PROFILE="${2:-}"
    shift 2 || { echo "Usage: $0 [--profile qemu|live] {config|source|build}" >&2; exit 2; }
fi

case "$PROFILE" in
qemu)
    DEFCONFIG=comos_w_qemu_x86_64_defconfig
    DEFAULT_OUT="$ROOT/output/qemu-x86_64-comos-w"
    ;;
live)
    DEFCONFIG=comos_w_live_x86_64_defconfig
    DEFAULT_OUT="$ROOT/output/live-uefi-x86_64-comos-w"
    ;;
*)
    echo "Unsupported profile: $PROFILE (expected qemu or live)" >&2
    exit 2
    ;;
esac

OUT=$(realpath -m "${OUTPUT_DIR:-$DEFAULT_OUT}")
[[ "$OUT" != "$ROOT" && "$OUT" != "$BR" && "$OUT" != / ]] || exit 2
if [[ ! -f "$BR/Makefile" ]]; then
    [[ ! -e "$BR" ]] || { echo "Not a Buildroot source directory: $BR" >&2; exit 1; }
    mkdir -p "$(dirname "$BR")"
    git clone --depth 1 --branch "$VERSION" https://gitlab.com/buildroot.org/buildroot.git "$BR"
fi
grep -qx "export BR2_VERSION := $VERSION" "$BR/Makefile" || { echo "Buildroot $VERSION required" >&2; exit 1; }
COMMON="$ROOT/dependencies/SIS-COMOS"
PIN=$("$ROOT/scripts/check-foundation.sh")
STAMP="$OUT/.comos-foundation-pin"
if [[ -e "$OUT/.config" ]]; then
    [[ -f "$STAMP" && $(cat "$STAMP") == "$PIN" ]] || { echo 'Choose a fresh OUTPUT_DIR for this foundation commit' >&2; exit 1; }
fi
# A changed live kernel/BusyBox/defconfig must never reuse an older output.
LIVE_STAMP="$OUT/.comos-live-config-inputs"
if [[ "$PROFILE" == live ]]; then
    LIVE_INPUTS=$(cd "$ROOT" && sha256sum "configs/$DEFCONFIG" \
        board/comos-w-live/linux.fragment board/comos-w/busybox.fragment \
        board/comos-w-live/busybox-boot.fragment | sha256sum | awk '{print $1}')
    if [[ -e "$OUT/.config" ]]; then
        [[ -f "$LIVE_STAMP" && $(cat "$LIVE_STAMP") == "$LIVE_INPUTS" ]] || {
            echo 'Live boot configuration changed: choose a fresh OUTPUT_DIR' >&2; exit 1;
        }
    fi
fi
args=(-C "$BR" "O=$OUT" "BR2_EXTERNAL=$COMMON:$ROOT")
check() {
    python3 "$ROOT/tests/comos/native-profile-test.py" --profile "$PROFILE" --config "$OUT/.config" --root "$ROOT"
}
case "${1:-}" in
config)
    [[ ! -e "$OUT/.config" ]] || { echo 'Existing config: validate or choose fresh OUTPUT_DIR'; check; exit; }
    make "${args[@]}" "$DEFCONFIG"
    check
    printf "%s\n" "$PIN" > "$STAMP"
    if [[ "$PROFILE" == live ]]; then printf "%s\n" "$LIVE_INPUTS" > "$LIVE_STAMP"; fi
    ;;
source)
    check
    make "${args[@]}" source
    ;;
build)
    check
    make "${args[@]}" -j"${JOBS:-4}"
    check
    if [[ "$PROFILE" == "qemu" ]]; then
        test -s "$OUT/images/bzImage"
        test -s "$OUT/images/rootfs.ext4"
        (cd "$OUT/images" && sha256sum bzImage rootfs.ext4 > COMOS-W-SHA256SUMS)
    else
        test -s "$OUT/images/bzImage"
        test -s "$OUT/images/rootfs.ext4"
        test -s "$OUT/images/disk.img"
        test -s "$OUT/images/comos-w-ram.cpio.gz"
        test -s "$OUT/images/COMOS-W-BOOT-MANIFEST.json"
        (cd "$OUT/images" && sha256sum -c COMOS-W-LIVE-SHA256SUMS)
        PATH="$OUT/host/bin:$OUT/host/sbin:$PATH" python3 "$ROOT/tests/comos/live-image-verify.py" "$OUT/images"
        test -s "$OUT/images/COMOS-W-LIVE-SHA256SUMS"
    fi
    echo "Images ($PROFILE): $OUT/images"
    ;;
*)
    echo "Usage: $0 [--profile qemu|live] {config|source|build}" >&2
    exit 2
    ;;
esac

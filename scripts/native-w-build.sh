#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -Eeuo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
VERSION=2026.08.1
BR=$(realpath -m "${BUILDROOT_DIR:-$ROOT/.cache/buildroot-$VERSION}")
OUT=$(realpath -m "${OUTPUT_DIR:-$ROOT/output/qemu-x86_64-comos-w}")
[[ "$OUT" != "$ROOT" && "$OUT" != "$BR" && "$OUT" != / ]] || exit 2
if [[ ! -f "$BR/Makefile" ]]; then
    [[ ! -e "$BR" ]] || { echo "Not a Buildroot source directory: $BR" >&2; exit 1; }
    mkdir -p "$(dirname "$BR")"
    git clone --depth 1 --branch "$VERSION" https://gitlab.com/buildroot.org/buildroot.git "$BR"
fi
grep -qx "export BR2_VERSION := $VERSION" "$BR/Makefile" || { echo "Buildroot $VERSION required" >&2; exit 1; }
args=(-C "$BR" "O=$OUT" "BR2_EXTERNAL=$ROOT")
check() {
    python3 "$ROOT/tests/comos/native-profile-test.py" --config "$OUT/.config" --root "$ROOT"
}
case "${1:-}" in
config) [[ ! -e "$OUT/.config" ]] || { echo 'Existing config: validate or choose fresh OUTPUT_DIR'; check; exit; }; make "${args[@]}" comos_w_qemu_x86_64_defconfig; check ;;
source) check; make "${args[@]}" source ;;
build) check; make "${args[@]}" -j"${JOBS:-4}"; check; test -s "$OUT/images/bzImage"; test -s "$OUT/images/rootfs.ext4"; (cd "$OUT/images" && sha256sum bzImage rootfs.ext4 > COMOS-W-SHA256SUMS); echo "Images: $OUT/images" ;;
*) echo "Usage: $0 {config|source|build}" >&2; exit 2 ;;
esac

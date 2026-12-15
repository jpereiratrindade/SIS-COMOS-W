#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# New isolated Live profile. No disk writes to devices; never reuse Qt output.
set -Eeuo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
VERSION=2026.08.1
BR=$(realpath -m "${BUILDROOT_DIR:-$ROOT/.cache/buildroot-$VERSION}")
OUT=$(realpath -m "${OUTPUT_DIR:-$ROOT/output/live-uefi-x86_64-comos-w-graph}")
[[ "$OUT" == "$ROOT/output/live-uefi-x86_64-comos-w-graph" ]] || { echo 'Use the dedicated graph output directory' >&2; exit 1; }
[[ -f "$BR/Makefile" ]] && grep -qx "export BR2_VERSION := $VERSION" "$BR/Makefile" || { echo "Set BUILDROOT_DIR to existing Buildroot $VERSION source" >&2; exit 1; }
COMMON="$ROOT/dependencies/SIS-COMOS"
PIN=$("$ROOT/scripts/check-foundation.sh")
STAMP="$OUT/.comos-graph-profile"
check() {
    [[ -f "$STAMP" && $(cat "$STAMP") == "$PIN" ]] || { echo 'Missing/mismatched graph profile stamp; do not reuse older output' >&2; exit 1; }
    python3 -B "$ROOT/tests/comos/graph-live-policy.py" "$OUT/.config"
}
args=(-C "$BR" "O=$OUT" "BR2_EXTERNAL=$COMMON:$ROOT")
case "${1:-}" in
config)
    if [[ -e "$OUT/.config" ]]; then check; exit; fi
    [[ ! -e "$OUT" ]] || { echo 'Graph output exists without config; inspect it before proceeding' >&2; exit 1; }
    make "${args[@]}" comos_w_graph_live_x86_64_defconfig
    python3 -B "$ROOT/tests/comos/graph-live-policy.py" "$OUT/.config"
    printf '%s\n' "$PIN" > "$STAMP"
    ;;
source)
    check; make "${args[@]}" source;;
build)
    check
    : "${COMOS_LIVE_OPERATOR_HASH_FILE:?Set external operator hash file before build}"
    python3 -B "$ROOT/tests/comos/graph-live-policy.py" "$OUT/.config" --hash-file "$COMOS_LIVE_OPERATOR_HASH_FILE" --repo "$ROOT"
    # Do not leave stale checksums that could be mistaken for a new image.
    rm -f "$OUT/images/COMOS-W-LIVE-SHA256SUMS"
    make "${args[@]}" -j"${JOBS:-4}"
    check
    (cd "$OUT/images" && sha256sum -c COMOS-W-LIVE-SHA256SUMS)
    test -x "$OUT/target/usr/bin/sis-graph-wayland"
    test ! -e "$OUT/target/usr/bin/comos-w-ui"
    echo "Candidate image: $OUT/images/disk.img (QEMU validation required)"
    ;;
*) echo "Usage: $0 {config|source|build}" >&2; exit 2;;
esac

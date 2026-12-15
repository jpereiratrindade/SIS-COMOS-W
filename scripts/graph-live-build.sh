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
INPUT_STAMP="$OUT/.comos-graph-config-inputs"
INPUTS=$(cd "$ROOT" && sha256sum configs/comos_w_graph_live_x86_64_defconfig board/comos-w-live/linux.fragment board/comos-w/busybox.fragment board/comos-w-live/busybox-boot.fragment | sha256sum | awk '{print $1}')
check() {
    [[ -f "$STAMP" && $(cat "$STAMP") == "$PIN" ]] || { echo 'Missing/mismatched graph profile stamp; do not reuse older output' >&2; exit 1; }
    python3 -B "$ROOT/tests/comos/graph-live-policy.py" "$OUT/.config"
}
args=(-C "$BR" "O=$OUT" "BR2_EXTERNAL=$COMMON:$ROOT")
check_inputs() {
    [[ -f "$INPUT_STAMP" && $(cat "$INPUT_STAMP") == "$INPUTS" ]] || {
        echo 'GRAPH config inputs are not attested for this cache; preserve it and explicitly reconcile effective Kconfig before reuse' >&2
        exit 1
    }
}
build_image() {
    check; check_inputs
    : "${COMOS_LIVE_OPERATOR_HASH_FILE:?Set external operator hash file before build}"
    python3 -B "$ROOT/tests/comos/graph-live-policy.py" "$OUT/.config" --hash-file "$COMOS_LIVE_OPERATOR_HASH_FILE" --repo "$ROOT"
    rm -f "$OUT/images/COMOS-W-LIVE-SHA256SUMS"
    make "${args[@]}" -j"${JOBS:-4}"
    check; check_inputs
    (cd "$OUT/images" && sha256sum -c COMOS-W-LIVE-SHA256SUMS)
    test -x "$OUT/target/usr/bin/sis-graph-wayland"
    test ! -e "$OUT/target/usr/bin/comos-w-ui"
    echo "Candidate image: $OUT/images/disk.img (QEMU validation required)"
}
case "${1:-}" in
config)
    if [[ -e "$OUT/.config" ]]; then check; check_inputs; exit; fi
    [[ ! -e "$OUT" ]] || { echo 'Graph output exists without config; inspect it before proceeding' >&2; exit 1; }
    make "${args[@]}" comos_w_graph_live_x86_64_defconfig
    python3 -B "$ROOT/tests/comos/graph-live-policy.py" "$OUT/.config"
    printf '%s\n' "$PIN" > "$STAMP"
    printf '%s\n' "$INPUTS" > "$INPUT_STAMP"
    ;;
source)
    check; check_inputs; make "${args[@]}" source;;
inspect)
    check
    printf 'profile=graph\nfoundation=%s\noutput=%s\nconfig_inputs=%s\n' "$PIN" "$OUT" "$INPUTS"
    if [[ -f "$INPUT_STAMP" ]]; then printf 'cache_inputs=%s\n' "$(cat "$INPUT_STAMP")"; else echo 'cache_inputs=unattested'; fi
    grep -E '^BR2_PACKAGE_(SIS_GRAPH|WESTON|WAYLAND|PIXMAN|SEATD|QT6|COMOS_W_UI)=' "$OUT/.config" || :
    ;;
build) build_image;;
rebuild-graph)
    check; check_inputs
    : "${COMOS_LIVE_OPERATOR_HASH_FILE:?Set external operator hash file before build}"
    python3 -B "$ROOT/tests/comos/graph-live-policy.py" "$OUT/.config" --hash-file "$COMOS_LIVE_OPERATOR_HASH_FILE" --repo "$ROOT"
    rm -f "$OUT/images/COMOS-W-LIVE-SHA256SUMS"
    # Local SITE_METHOD sources are copied into the package build dir.
    # Re-extract this one package so changed sources cannot be missed.
    make "${args[@]}" sis-graph-dirclean
    make "${args[@]}" -j"${JOBS:-4}" sis-graph
    build_image
    ;;
*) echo "Usage: $0 {config|source|inspect|build|rebuild-graph}" >&2; exit 2;;
esac

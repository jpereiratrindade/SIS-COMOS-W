#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# OVMF UEFI launcher for COMOS-W Live image (offline, non-destructive).
set -Eeuo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
PROFILE=graph

HEADLESS=0
CONTROL_DISK=0
TRANSPORT=virtio
while [[ $# -gt 0 ]]; do
    case "$1" in
        --profile)
            [[ $# -ge 2 ]] || { echo 'Missing --profile graph' >&2; exit 2; }
            PROFILE=$2; shift ;;
        --headless) HEADLESS=1 ;;
        --control-disk) CONTROL_DISK=1 ;;
        --usb2) TRANSPORT=usb2 ;;
        --usb3) TRANSPORT=usb3 ;;
        *) echo "Unsupported option: $1 (allowed: --profile graph, --headless, --control-disk, --usb2, --usb3)" >&2; exit 2 ;;
    esac
    shift
done
case "$PROFILE" in
    graph) DEFAULT_OUT="$ROOT/output/live-uefi-x86_64-comos-w-graph" ;;
    *) echo 'Qt retired; only graph profile is active' >&2; exit 2 ;;
esac
OUT=$(realpath -m "${OUTPUT_DIR:-$DEFAULT_OUT}")
[[ -f "$OUT/images/COMOS-W-LIVE-PROFILE.txt" && $(cat "$OUT/images/COMOS-W-LIVE-PROFILE.txt") == "$PROFILE" ]] || {
    echo "Refusing non-GRAPH output: expected graph profile marker in $OUT/images" >&2; exit 1;
}
python3 -B - "$OUT/images/COMOS-W-BOOT-MANIFEST.json" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
if not p.is_file() or json.loads(p.read_text()).get('profile') != 'graph':
    sys.exit('Image lacks GRAPH provenance')
PY

find_ovmf_pair() {
    for pair in \
        "/usr/share/edk2/ovmf/OVMF_CODE.fd:/usr/share/edk2/ovmf/OVMF_VARS.fd" \
        "/usr/share/OVMF/OVMF_CODE.fd:/usr/share/OVMF/OVMF_VARS.fd"; do
        code=${pair%%:*}
        vars=${pair#*:}
        if [[ -r "$code" && -r "$vars" ]]; then
            printf '%s:%s\n' "$code" "$vars"
            return 0
        fi
    done
    return 1
}

PAIR=$(find_ovmf_pair) || { echo "OVMF_CODE.fd / OVMF_VARS.fd not found" >&2; exit 1; }
OVMF_CODE=${PAIR%%:*}
OVMF_VARS_SRC=${PAIR#*:}

cd "$OUT/images"
sha256sum -c COMOS-W-LIVE-SHA256SUMS
PATH="$OUT/host/bin:$OUT/host/sbin:$PATH" python3 -B "$ROOT/tests/comos/live-image-verify.py" "$OUT/images" --profile "$PROFILE"
[[ -f disk.img && -s disk.img && ! -L disk.img ]] || { echo "Missing regular disk.img" >&2; exit 1; }

TMP_VARS=$(mktemp "$OUT/images/.ovmf-vars.XXXXXX.fd")
TMP_CTRL=""
cleanup() {
    rm -f -- "$TMP_VARS"
    if [[ -n "$TMP_CTRL" ]]; then
        rm -f -- "$TMP_CTRL"
    fi
}
trap cleanup EXIT
cp -f "$OVMF_VARS_SRC" "$TMP_VARS"

ACCEL=tcg
if [[ -r /dev/kvm && -w /dev/kvm ]]; then ACCEL=kvm; fi

DISPLAY_ARGS=(-display gtk -serial mon:stdio)
if [[ "$HEADLESS" -eq 1 ]]; then
    DISPLAY_ARGS=(-display none -serial stdio)
    echo "Select the last GRUB entry (serial diagnostics) before timeout for kernel logs." >&2
fi

EXTRA_DRIVES=()
CTRL_HASH_BEFORE=""
if [[ "$CONTROL_DISK" -eq 1 ]]; then
    TMP_CTRL=$(mktemp "$OUT/images/.control-disk.XXXXXX.img")
    truncate -s 64M "$TMP_CTRL"
    CTRL_HASH_BEFORE=$(sha256sum "$TMP_CTRL" | awk '{print $1}')
    EXTRA_DRIVES=(-drive "file=$TMP_CTRL,format=raw,if=virtio,snapshot=off")
fi

case "$TRANSPORT" in
    virtio) BOOT_DRIVE=(-drive "file=disk.img,format=raw,if=virtio,snapshot=on") ;;
    usb2) BOOT_DRIVE=(-device ich9-usb-ehci1,id=ehci
        -drive "file=disk.img,format=raw,if=none,id=stick,snapshot=on"
        -device usb-storage,bus=ehci.0,drive=stick,id=bootusb) ;;
    usb3) BOOT_DRIVE=(-device qemu-xhci,id=xhci
        -drive "file=disk.img,format=raw,if=none,id=stick,snapshot=on"
        -device usb-storage,bus=xhci.0,drive=stick,id=bootusb) ;;
esac

qemu-system-x86_64 \
    -machine q35 -accel "$ACCEL" -m 2048 -smp 2 -vga std \
    -drive "if=pflash,format=raw,readonly=on,file=$OVMF_CODE" \
    -drive "if=pflash,format=raw,file=$TMP_VARS" \
    "${BOOT_DRIVE[@]}" \
    "${EXTRA_DRIVES[@]}" \
    -nic none "${DISPLAY_ARGS[@]}"

if [[ "$CONTROL_DISK" -eq 1 ]]; then
    CTRL_HASH_AFTER=$(sha256sum "$TMP_CTRL" | awk '{print $1}')
    if [[ "$CTRL_HASH_BEFORE" != "$CTRL_HASH_AFTER" ]]; then
        echo "FAIL: control disk modified during Live UEFI boot!" >&2
        exit 1
    fi
    echo "PASS: control disk untouched (SHA-256 $CTRL_HASH_AFTER)"
fi


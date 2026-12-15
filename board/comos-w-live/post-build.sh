#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu
TARGET=$1
BOARD_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

mkdir -p "$TARGET/data" "$TARGET/dev/shm" "$TARGET/run" "$TARGET/var/lib"
"$BR2_EXTERNAL_COMOS_W_PATH/board/comos-common/install-foundation.sh" "$TARGET" "comos-w-live-uefi"
# Local seat lifecycle is workstation-only, not a general server UID policy.
for name in comos-seat-cleanup comos-seat-loop; do
    install -m 0755 "$BR2_EXTERNAL_COMOS_W_PATH/board/comos-common/rootfs/usr/sbin/$name" "$TARGET/usr/sbin/$name"
done
install -m 0755 "$BR2_EXTERNAL_COMOS_W_PATH/board/comos-common/rootfs/etc/init.d/S90comos-seat" "$TARGET/etc/init.d/S90comos-seat"

[ -x "$TARGET/usr/bin/comos-w-ui" ]
[ -x "$TARGET/usr/bin/python3" ]
[ -f "$TARGET/usr/lib/comos-w/native_bridge.py" ]
[ -x "$TARGET/usr/bin/comos-pkg" ]
[ -f "$TARGET/usr/lib/comos-w/pkg_manager.py" ]
[ -x "$TARGET/usr/bin/openssl" ]
[ -x "$TARGET/usr/sbin/comos-devarea-mount" ]
[ -f "$TARGET/usr/share/fonts/dejavu/DejaVuSansMono.ttf" ]
[ -x "$TARGET/usr/sbin/comos-storage-mount" ]
[ -x "$TARGET/usr/sbin/comos-node-identity" ]
[ -x "$TARGET/usr/sbin/comos-w-live-start" ]
[ -x "$TARGET/usr/bin/comos-status" ]
[ -x "$TARGET/etc/init.d/S35comos-data" ]
[ -x "$TARGET/etc/init.d/S99comos-report" ]

grep -q '^# BR2_TARGET_GENERIC_REMOUNT_ROOTFS_RW is not set$' "$BR2_CONFIG"
grep -q '^# BR2_TARGET_ENABLE_ROOT_LOGIN is not set$' "$BR2_CONFIG"

if [ -n "${COMOS_LIVE_OPERATOR_HASH_FILE:-}" ]; then
    HASH_FILE=$COMOS_LIVE_OPERATOR_HASH_FILE
    case "$HASH_FILE" in
        "$BR2_EXTERNAL_COMOS_W_PATH"/*)
            echo "Refusing operator hash file inside git repository" >&2
            exit 1
            ;;
    esac
    [ -f "$HASH_FILE" ] && [ ! -L "$HASH_FILE" ] || { echo "Invalid operator hash file" >&2; exit 1; }
    [ "$(stat -c '%a' "$HASH_FILE")" = "600" ] || { echo "Operator hash file must be mode 0600" >&2; exit 1; }
    OP_HASH=$(head -n 1 "$HASH_FILE")
    case "$OP_HASH" in
        \$6\$*|\$y\$*) ;;
        *) echo "Operator hash must use SHA-512 (\$6\$) or yescrypt (\$y\$)" >&2; exit 1 ;;
    esac
    case "$OP_HASH" in
        *:*|*[[:space:]]*) echo "Invalid characters in operator hash" >&2; exit 1 ;;
    esac
    python3 - "$TARGET/etc/shadow" "$OP_HASH" <<'PY'
import sys
from pathlib import Path
shadow = Path(sys.argv[1])
op_hash = sys.argv[2]
lines = shadow.read_text(encoding='utf-8').splitlines()
updated = []
found = False
for line in lines:
    parts = line.split(':')
    if parts and parts[0] == 'operator':
        parts[1] = op_hash
        found = True
        updated.append(':'.join(parts))
    else:
        updated.append(line)
if not found:
    raise SystemExit('operator account missing from shadow')
shadow.write_text('\n'.join(updated) + '\n', encoding='utf-8')
PY
fi

if ! grep -q '^tty1::once:/usr/sbin/comos-w-live-start$' "$TARGET/etc/inittab"; then
    printf '\ntty1::once:/usr/sbin/comos-w-live-start\n' >> "$TARGET/etc/inittab"
fi
if ! grep -q '^tty2::respawn:/sbin/getty -L tty2 0 vt100$' "$TARGET/etc/inittab"; then
    printf 'tty2::respawn:/sbin/getty -L tty2 0 vt100\n' >> "$TARGET/etc/inittab"
fi

if [ -d "$BINARIES_DIR/efi-part/EFI/BOOT" ]; then
    cp -f "$BOARD_DIR/grub-efi.cfg.in" "$BINARIES_DIR/efi-part/EFI/BOOT/grub.cfg.in"
fi


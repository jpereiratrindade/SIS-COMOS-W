#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu
TARGET=$1
ROOT=$BR2_EXTERNAL_COMOS_W_PATH
mkdir -p "$TARGET/data" "$TARGET/dev/shm" "$TARGET/run" "$TARGET/var/lib"
"$BR2_EXTERNAL_ELO_OS_PATH/board/comos-common/install-foundation.sh" "$TARGET" comos-w-live-uefi
for name in comos-seat-cleanup; do
    install -m 0755 "$ROOT/board/comos-w-seat/rootfs/usr/sbin/$name" "$TARGET/usr/sbin/$name"
done
install -m 0755 "$ROOT/board/comos-w-seat/rootfs/etc/init.d/S90comos-seat" "$TARGET/etc/init.d/S90comos-seat"
install -m 0755 "$ROOT/board/comos-w-graph/comos-graph-start" "$TARGET/usr/sbin/comos-w-live-start"
install -m 0755 "$ROOT/board/comos-w-graph/comos-graph-session" "$TARGET/usr/bin/comos-w-session"
# The root launcher owns the seatd instance, not an independent init service.
rm -f "$TARGET/etc/init.d/S70seatd"
for f in usr/bin/sis-graph-wayland usr/bin/weston usr/bin/weston-simple-shm usr/bin/python3 usr/bin/comos-pkg usr/bin/comos-status usr/sbin/comos-storage-mount etc/init.d/S35comos-data etc/init.d/S99comos-report; do
    test -x "$TARGET/$f"
done
[ -x "$TARGET/usr/bin/seatd" ] || [ -x "$TARGET/usr/sbin/seatd" ]
[ -f "$TARGET/usr/share/fonts/dejavu/DejaVuSans.ttf" ]
[ -f "$TARGET/usr/lib/comos-w/native_bridge.py" ]
[ ! -e "$TARGET/usr/bin/comos-w-ui" ]
# File presence alone did not catch uninstalled shared SIS-GRAPH libraries.
python3 -B "$BR2_EXTERNAL_ELO_OS_PATH/scripts/check-target-elf.py" --target "$TARGET" \
    --entry /usr/bin/sis-graph-wayland --entry /usr/bin/weston \
    --entry /usr/bin/weston-simple-shm --entry /sbin/udevd
# tty2 is always available; tty1 is reserved for the graphical seat.
# Keep foundation's serial login and shutdown actions.
if ! grep -q '^tty2::respawn:/sbin/getty -L tty2 0 vt100$' "$TARGET/etc/inittab"; then
    printf '\ntty2::respawn:/sbin/getty -L tty2 0 vt100\n' >> "$TARGET/etc/inittab"
fi
if ! grep -q '^tty1::once:/usr/sbin/comos-w-live-start$' "$TARGET/etc/inittab"; then
    printf '\ntty1::once:/usr/sbin/comos-w-live-start\n' >> "$TARGET/etc/inittab"
fi
# Make the actual authenticated recovery account discoverable on the console.
printf '%s\n' 'SIS-COMOS-W | Console de recuperacao: comosop' \
    'Root login desabilitado. Use a senha do operador definida no build.' > "$TARGET/etc/issue"
printf '%s\n' 'SIS-GRAPH alpha.5 native candidate' > "$TARGET/etc/comos/graph-release"

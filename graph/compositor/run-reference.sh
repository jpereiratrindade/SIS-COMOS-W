#!/bin/sh
# Experimental Xorg transport, no Sway and no X11 window manager.
set -eu
fail() { printf '%s\n' "$*" >&2; exit 1; }
[ "$(uname -s)" = FreeBSD ] || fail 'FreeBSD only.'
[ "$(id -u)" -ne 0 ] || fail 'Use a normal user.'
[ -z "${SSH_CONNECTION:-}${SSH_TTY:-}" ] || fail 'Start from the local VM console, not SSH.'
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(CDPATH= cd -- "$here/../.." && pwd -P)
bin="$repo/build-bsd-compositor-exp04-b1/sis-windows-compositor"
[ -x "$bin" ] || fail 'Build the reference compositor first.'
case "$#:${1:-}" in
    0:)
        [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || fail 'Exit the previous graphics session.'
        if pgrep -x Xorg >/dev/null || pgrep -x sway >/dev/null; then fail 'Previous graphics process still running.'; fi
        unset SWAYSOCK
        exec startx "$here/run-reference.sh" --session -- :0
        ;;
    1:--session) ;;
    *) fail 'Usage: run-reference.sh [--session]' ;;
esac
[ -n "${DISPLAY:-}" ] && [ -z "${WAYLAND_DISPLAY:-}" ] || fail 'Requires Xorg transport.'
unset SWAYSOCK
umask 077
runtime=$(mktemp -d /tmp/sis-compositor.XXXXXX)
trap 'rm -rf "$runtime"' EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
export XDG_RUNTIME_DIR="$runtime"
export WLR_BACKENDS=x11 WLR_RENDERER=pixman
export XKB_DEFAULT_LAYOUT=br XKB_DEFAULT_MODEL=abnt2
export MOZ_ENABLE_WAYLAND=1 GDK_BACKEND=wayland
mkdir -p "$HOME/sis-reports"
log="$HOME/sis-reports/bsd-exp04-b1-$(date +%Y%m%d-%H%M%S).log"
printf 'B1 log: %s\n' "$log"
# Fixed startup command, no external user input passed to the shell.
dbus-run-session "$bin" -s 'exec env -u DISPLAY foot' > "$log" 2>&1

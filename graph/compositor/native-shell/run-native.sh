#!/bin/sh
# Experimental Xorg transport, no Sway and no X11 window manager.
set -eu
fail() { printf '%s\n' "$*" >&2; exit 1; }
[ "$(uname -s)" = FreeBSD ] || fail 'FreeBSD only.'
[ "$(id -u)" -ne 0 ] || fail 'Use a normal user.'
[ -z "${SSH_CONNECTION:-}${SSH_TTY:-}" ] || fail 'Start from the local VM console, not SSH.'
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(CDPATH= cd -- "$here/../../.." && pwd -P)
bin="$repo/build-bsd-compositor-exp04-b2/sis-windows-native"
[ -x "$bin" ] || fail 'Build the native compositor first.'
case "$#:${1:-}" in
    0:)
        [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || fail 'Exit the previous graphics session.'
        if pgrep -x Xorg >/dev/null || pgrep -x sway >/dev/null; then fail 'Previous graphics process still running.'; fi
        unset SWAYSOCK
        exec startx "$here/run-native.sh" --session -- :0
        ;;
    1:--session) ;;
    *) fail 'Usage: run-native.sh [--session]' ;;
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
export XDG_CURRENT_DESKTOP=SIS XDG_SESSION_TYPE=wayland
export XDG_DATA_DIRS="${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
export SIS_GRAPH_FONT="${SIS_GRAPH_FONT:-$(fc-match -f '%{file}' 'DejaVu Sans')}"
[ -r "$SIS_GRAPH_FONT" ] || fail 'Missing outline font.'
mkdir -p "$HOME/sis-reports"
log="$HOME/sis-reports/bsd-exp04-b2-$(date +%Y%m%d-%H%M%S).log"
printf 'B2 log: %s\n' "$log"
# Fixed startup command, no external user input passed to the shell.
dbus-run-session "$bin" -s 'exec env -u DISPLAY foot' > "$log" 2>&1

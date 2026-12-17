#!/bin/sh
set -eu
fail() { printf '%s\n' "$*" >&2; exit 1; }
[ "$(id -u)" -ne 0 ] || fail 'Use a normal user.'
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(CDPATH= cd -- "$here/../.." && pwd -P)
build="$repo/build-bsd-compositor-exp04-b1"
for cmd in curl cmake pkg-config python3 tar cc; do
    command -v "$cmd" >/dev/null || fail "Missing: $cmd"
done
[ "$(pkg-config --modversion wlroots-0.20)" = 0.20.2 ] || fail 'Requires wlroots 0.20.2 exactly.'
pkg-config --exists wayland-server xkbcommon || fail 'Missing Wayland/XKB development files.'
umask 077
mkdir -p "$build/reference"
ref="$build/reference"
archive="$ref/wlroots-0.20.2.tar.bz2"
expected=20c37b521dc3054b6e9627b79bdd45fc716db9ebc58bdf97e57e84d04b04610f
hash() { if command -v sha256 >/dev/null 2>&1; then sha256 -q "$1"; else sha256sum "$1" | awk '{print $1}'; fi; }
if [ ! -f "$archive" ]; then
    url=https://gitlab.freedesktop.org/wlroots/wlroots/-/archive/0.20.2/wlroots-0.20.2.tar.bz2
    if ! curl -fL --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 120 -o "$archive.part" "$url"; then
        curl -fL --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 120 -o "$archive.part" https://distcache.FreeBSD.org/ports-distfiles/wlroots-0.20.2.tar.bz2
    fi
    [ "$(hash "$archive.part")" = "$expected" ] || fail 'Archive checksum mismatch; refusing build.'
    mv "$archive.part" "$archive"
fi
[ "$(hash "$archive")" = "$expected" ] || fail 'Cached archive checksum mismatch; refusing build.'
for name in tinywl.c LICENSE; do
    tar -xOf "$archive" "wlroots-0.20.2/tinywl/$name" > "$ref/$name"
    [ -s "$ref/$name" ] || fail "Missing upstream $name"
done
python3 -B "$here/adapt-reference.py" "$ref/tinywl.c" "$ref/sis-compositor.c"
cmake -S "$here" -B "$build" -DCMAKE_BUILD_TYPE=Debug -DSIS_REFERENCE_SOURCE="$ref/sis-compositor.c"
cmake --build "$build" -j4
{
    printf 'archive_sha256=%s\n' "$expected"
    printf 'upstream_source_sha256=%s\n' "$(hash "$ref/tinywl.c")"
    printf 'derived_source_sha256=%s\n' "$(hash "$ref/sis-compositor.c")"
    printf 'binary_sha256=%s\n' "$(hash "$build/sis-windows-compositor")"
    pkg-config --modversion wlroots-0.20 wayland-server xkbcommon
} > "$build/provenance.txt"
cat "$build/provenance.txt"

#!/bin/sh
set -eu
fail() { printf '%s\n' "$*" >&2; exit 1; }
[ "$(id -u)" -ne 0 ] || fail 'Use normal user.'
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
repo=$(CDPATH= cd -- "$here/../../.." && pwd -P)
base="$repo/build-bsd-compositor-exp04-b1/reference/tinywl.c"
build="$repo/build-bsd-compositor-exp04-b2"
[ -f "$base" ] || fail 'Build B1 first.'
hash() { if command -v sha256 >/dev/null 2>&1; then sha256 -q "$1"; else sha256sum "$1" | awk '{print $1}'; fi; }
expected=2d2036ae3c34afbf770309407f1c58585a7ae20ac68f8cba23561e2b8cf30411
[ "$(hash "$base")" = "$expected" ] || fail 'Unexpected TinyWL source hash.'
pkg-config --exists 'wlroots-0.20 = 0.20.2' wayland-server xkbcommon gio-unix-2.0 harfbuzz || fail 'Missing build contract.'
export SIS_GRAPH_FONT="${SIS_GRAPH_FONT:-$(fc-match -f '%{file}' 'DejaVu Sans')}"
[ -r "$SIS_GRAPH_FONT" ] || fail 'Missing outline font.'
python3 -B "$here/test-native.py"
mkdir -p "$build/reference"
python3 -B "$here/../adapt-reference.py" "$base" "$build/reference/b1.c"
python3 -B "$here/adapt-native.py" "$build/reference/b1.c" "$build/reference/b2.c"
cmake -S "$here" -B "$build" -DCMAKE_BUILD_TYPE=Release -DSIS_REFERENCE_SOURCE="$build/reference/b2.c"
cmake --build "$build" -j4
{
    printf 'upstream_sha256=%s\n' "$expected"
    printf 'derived_sha256=%s\n' "$(hash "$build/reference/b2.c")"
    printf 'binary_sha256=%s\n' "$(hash "$build/sis-windows-native")"
    pkg-config --modversion wlroots-0.20 wayland-server xkbcommon gio-unix-2.0 harfbuzz
} > "$build/provenance.txt"
cat "$build/provenance.txt"

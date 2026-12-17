#!/bin/sh
# Installation scoped to the experimental user session, no sudo, no pkg changes.
set -eu
fail() { printf '%s\n' "$*" >&2; exit 1; }
[ "$(uname -s)" = FreeBSD ] || fail 'Execute no FreeBSD.'
[ "$(id -u)" -ne 0 ] || fail 'Use uma conta normal.'
[ "$#" -eq 1 ] || fail 'Uso: install.sh /caminho/sis-graph-wayland compilado e testado'
[ -f "$1" ] && [ -x "$1" ] || fail 'Executável SIS-GRAPH ausente.'
for cmd in python3 sway swaymsg swaybar swaynag wofi alacritty firefox startx fc-match dbus-run-session; do
    command -v "$cmd" >/dev/null || fail "Dependência ausente: $cmd"
done
[ -x /usr/local/bin/sis ] || fail 'Comando sis ausente (SIS-OS-BSD).'
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
python3 "$here/test.py"
XDG_DATA_DIRS="${XDG_DATA_DIRS:-/usr/local/share:/usr/share}" python3 "$here/sis-windows" apps >/dev/null
sway -C -c "$here/sway.conf"
data=${XDG_DATA_HOME:-$HOME/.local/share}
case "$data" in /*) ;; *) fail 'XDG_DATA_HOME deve ser absoluto.';; esac
conf="$HOME/.config/sis-windows-exp04"
dest="$HOME/.local/libexec/sis-windows-exp04"
# Never overwrite a different existing user's command or entry.
for file in "$HOME/.local/bin/sis-windows" "$HOME/.local/bin/sis-windows-session" "$HOME/.local/bin/sis-graph-workspace" "$data/applications/org.sis.Chat.desktop" "$data/applications/org.sis.Graph.desktop" "$conf/sway.conf" "$dest/sis-graph-wayland"; do
    [ ! -e "$file" ] && [ ! -L "$file" ] || fail "Já existe: $file (revise ou faça backup antes)."
done
install -d -m 0755 "$HOME/.local/bin" "$data/applications" "$conf" "$dest"
install -m 0755 "$1" "$dest/sis-graph-wayland"
for f in sis-windows sis-windows-session sis-graph-workspace; do install -m 0755 "$here/$f" "$HOME/.local/bin/$f"; done
for f in org.sis.Chat.desktop org.sis.Graph.desktop; do install -m 0644 "$here/$f" "$data/applications/$f"; done
install -m 0644 "$here/sway.conf" "$conf/sway.conf"
printf '%s\n' 'Instalado. Fora da sessão gráfica: ~/.local/bin/sis-windows-session'

# BSD-EXP04-B1 — independent compositor reference

This is an experimental reference gate, not the final SIS window manager. TinyWL
(CC0) supplies the initial compositor implementation. The SIS adaptation adds a
close request and map/unmap evidence. No Sway process is required. The installed
EXP04-A remains untouched. The generated source, upstream license and hashes are
retained in the build directory; do not commit build artifacts.

Provenance: wlroots 0.20.2, FreeBSD ports commit
00cf69fed09fcd0f7a7d0b63f376c392b0bfdfc8, distinfo SHA256
20c37b521dc3054b6e9627b79bdd45fc716db9ebc58bdf97e57e84d04b04610f.

## Build on FreeBSD (normal user, SSH allowed)

    python3 -B graph/compositor/test-adapter.py
    sh graph/compositor/build-reference.sh

## Run on the local VM console after saving work and exiting EXP04-A

    unset SWAYSOCK DISPLAY WAYLAND_DISPLAY
    ~/dev/SIS-COMOS-W/graph/compositor/run-reference.sh

Xorg serves only as transport; wlroots uses its X11 backend and Pixman.
The initial foot terminal is a real Wayland client. In it:

    echo "$WAYLAND_DISPLAY"
    mkdir -p "$XDG_RUNTIME_DIR/firefox-test"
    env -u DISPLAY MOZ_ENABLE_WAYLAND=1 firefox --no-remote \
        --profile "$XDG_RUNTIME_DIR/firefox-test" https://chatgpt.com/ &

Do not sign in with this temporary profile: the private runtime directory is
removed when the compositor exits. Normal Firefox data is not modified.

Test click focus, Alt+F1 cycle, move/resize via client decorations where
available, Alt+F4 close request, and Alt+Escape compositor exit. TinyWL does not
provide server-side decorations, maximizing, a SIS shell or the app catalog.
A client may refuse a close request. It is a trusted local lab reference, not a
hardened production compositor; upstream move/resize authorization needs review.

From SSH inspect the process and recent log while the compositor is running:

    pgrep -fl sis-windows-compositor
    pgrep -x sway
    ls -t ~/sis-reports/bsd-exp04-b1-*.log

An empty Sway process list, a new Wayland socket, successful mapping of two
clients, visible rendering and input, move/resize, close/unmap and normal exit
are the acceptance gates. Do not claim validation merely from compilation.
After exit the previous session can be started with ~/.local/bin/sis-windows-session.

Next: replace reference policy incrementally, with a separate SIS window model
and SIS-GRAPH shell rendered by the compositor, not as a regular client.

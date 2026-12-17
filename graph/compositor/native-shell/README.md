# BSD-EXP04-B2 — native SIS shell on B1

Experimental single-output (scale 1) compositor. B1 remains unchanged. The
native shell is a compositor-owned scene tree with SIS-GRAPH raster buffers;
no SIS-GRAPH client, Sway, Wofi, or Swaybar is launched. Windows occupy a
separate scene tree below the shell. The bar is drawn by SIS-GRAPH, not GTK.
The background is a compositor-owned solid scene rectangle.

Build with the already verified B1 source and installed libraries:

    sh graph/compositor/native-shell/build-native.sh

On the local VM console, exit B1 with Alt+Escape after saving work. Then:

    unset DISPLAY WAYLAND_DISPLAY SWAYSOCK
    cd ~/dev/SIS-COMOS-W
    sh graph/compositor/native-shell/run-native.sh

A Foot terminal opens automatically; the permanent bar offers Apps (refresh
and page through visible XDG desktop entries), Chat (registered SIS Chat),
Terminal, Next (cycle focus), Close (request close), and Exit (terminate the
compositor). Save work before Exit. The menu deliberately excludes the old
SIS Graph demo desktop entry, because it is not the B2 desktop. The Chat
button uses the existing org.sis.Chat.desktop registration from EXP04-A.
GIO launches desktop entries with the Wayland session environment and without
DISPLAY; X11-only or D-Bus-activated applications may fail or not behave as
expected. No privileged install or package changes are performed.

Acceptance: bar and menu visible independently of real windows; launch Foot
and Chat from bar; open an additional app from catalog; switch focus via Next;
move and resize via client decorations; Close requests client shutdown; exit
returns to console. Confirm no Sway and no sis-graph-wayland processes; keep
B1 and B2 logs. Existing browser profile may be used only if not locked by a
previous session; no profile is created or deleted by the shell itself.

This is a laboratory milestone, not a finished production desktop. Client-side
decorations and TinyWL move/resize policy remain; maximize/fullscreen policy,
server-side decorations, internal Resources/Research windows, multi-output,
Xwayland, direct DRM/KMS, input hardening and package management UI remain open.
The tests validate adapter anchors/contracts, not rendering or real input.
Do not mark the experiment validated before the local acceptance gate passes.

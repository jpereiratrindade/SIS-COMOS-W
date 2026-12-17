# BSD-EXP04-A — SIS-WINDOWS operational desktop

Status: implemented proposal; FreeBSD/Wayland acceptance pending. Baseline reviewed:
SIS-COMOS-W `experiment/bsd-exp03-workspace`, commit
`c98d7a77507e4ee26dce8f1a6b0f3592e8a01bae`; SIS-OS-BSD
`experiment/bsd-exp01-b`, commit `ac88c340d839969158feebd99a4f303c396a1a5e`.
No changes to earlier internal-window implementation or system installation.

## Architecture

SIS-WINDOWS now has an experimental desktop-session layer. Sway/wlroots
composes real Wayland clients; swaybar and Wofi are replaceable presentation
adapters. `sis-windows` owns app discovery and the mapping from user actions to
Sway container IDs. The existing SIS-GRAPH client runs as one real application
in the same workspace. This is not embedding external surfaces in the existing
`SurfaceWindow` model; no screenshot capture or input injection. All applications
retain their normal user process identity and input/clipboard support from the
compositor. Native SIS-GRAPH shell rendering is a subsequent milestone.

GIO discovers launchable XDG entries (including user overrides, visibility and
TryExec) and launches them using the standard desktop-entry rules. The `packages`
command lists pkg inventory separately; libraries and command-line tools without
entries do not become fake GUI applications. No execution via a shell constructed
from application names or window titles. Application entries are trusted at the
normal user level, not a sandbox. Python uses the stable GLib C ABI via ctypes
rather than introducing a GUI toolkit binding. The catalog is read afresh on each
menu open. The bar refreshes the real Sway tree approximately once per second.
SIS Chat is a local desktop entry for the already versioned `/usr/local/bin/sis
chat` command; Firefox uses the existing user profile and web login. The actual
browser window is managed as a Firefox window (not a fabricated app_id).

## Build and install on FreeBSD

Start from the tested VM and review existing local changes; do not delete
untracked `graph/desktop/` or overwrite earlier installed session. Make sure the
existing FreeBSD `sis` command has its `chat` action. Dependencies: the previous
Sway/Xorg/Firefox setup, plus python3, glib (GIO shared libraries), wofi and
alacritty. Check `pkg info` and install missing packages as administrator only
if needed (e.g. `pkg install wofi alacritty glib python3`). The installer does
not install or upgrade packages and does not use root.

From the SIS-COMOS-W repository:

```sh
cmake -S graph -B build-bsd-desktop-exp04-a \
  -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
  -DBUILD_SHARED_LIBS=OFF -DSIS_GRAPH_CXX26=OFF \
  -DSIS_GRAPH_TYPOGRAPHY=ON -DSIS_GRAPH_X11=OFF \
  -DSIS_GRAPH_WAYLAND=ON -DSIS_GRAPH_NATIVE_SEAT=OFF
cmake --build build-bsd-desktop-exp04-a -j4
ctest --test-dir build-bsd-desktop-exp04-a --output-on-failure --no-tests=error
python3 -B graph/integration/bsd-exp04-desktop/test.py
sh graph/integration/bsd-exp04-desktop/install.sh \
  build-bsd-desktop-exp04-a/sis-graph-wayland
```

Leave the previous graphical session. From the local console (not SSH):

```sh
~/.local/bin/sis-windows-session
```

Default transport matches the earlier integration: Xorg + nested Sway with
pixman, no Xwayland and no TWM. `--native` is opt-in for direct DRM/KMS/seat
and needs its own validation. The existing session remains untouched. On exit,
`~/sis-reports/bsd-exp04-desktop.log` contains the Sway diagnostics. If the
installer refuses because an earlier file exists, review/back up that file;
do not force overwrite. Installation is intentionally separate, not a system
upgrade. A partial installation must be reviewed before another attempt.

## Use

- Click SIS · Aplicativos, or Super+D, to search the XDG catalog.
- SIS Chat opens the actual ChatGPT site through the current Firefox profile.
- Super+Enter opens a real Alacritty terminal.
- Click a window in the top bar to focus; right click for actions.
- Super+W lists all real windows; Super+Tab cycles them.
- Super+drag moves floating windows; Super+right drag resizes; Super+F toggles
  fullscreen. Super+Shift+Space toggles floating/tiling.
- Super+Shift+Q closes the focused window; Super+Shift+E asks to end the session.
- `sis-windows apps`, `sis-windows packages`, `sis-windows windows` are
  read-only inspection commands (the last requires the active session).

## Acceptance gate

1. All existing CTest cases and the new Python tests pass on FreeBSD; Sway
   config validates using `sway -C`.
2. Start the experimental session from console, verify panel and SIS-GRAPH.
3. Menu shows existing Firefox/terminal and SIS Chat; launch Chat and terminal
   without leaving the workspace. If Firefox already runs, its normal remote
   handling can reuse a window: verify on the target, do not assume distinct PID.
4. `sis-windows windows` reports distinct real windows by compositor ID. Move,
   resize, focus, close and reopen; test clipboard and browser login manually.
5. Install/remove an optional application with a visible desktop entry (after
   approval); reopening menu reflects the change without rebuilding SIS.
6. Verify hidden entries not shown, stale IDs fail safely, no root required,
   session exit returns to console, original SIS session still starts.
7. Record FreeBSD version, graph commit, pkg versions, results and sanitized
   screenshots (no account/chat content, tokens, cookies or full environment).
   Do not mark validated until the VM test is complete.

Limits: no Xwayland-only applications in this profile; GIO launch success is not
a guarantee that an app created a window; browser login/network depend on the
actual installation. Native rendering for panel/menu/decorations, richer package
metadata, window persistence, and direct DRM validation are deliberately not
claimed. No new server or package manager.

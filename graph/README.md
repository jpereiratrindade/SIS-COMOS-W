# SIS-GRAPH — COMOS-W graphical architecture

SIS-GRAPH is the primary graphical development path of SIS-COMOS-W as of
2026-12-15. The alpha.4 baseline (df3609f) is preserved. Qt sources, package and native profiles are retired to Git history.
The active native image uses GRAPH only. Native runtime acceptance is pending;
see [COMOS-INTEGRATION-EXP01](../docs/comos/workstation/COMOS-INTEGRATION-EXP01.md).

Principles: console before GUI; passive vector representation; explicit
requests are not authorization; reproducible interaction; recoverable session;
no Qt dependency in graph. The X11 adapter is temporary compatibility.

## Build from the repository root (Fedora Toolbox)

```sh
cmake -S graph -B /tmp/comos-w-graph-presentation-build \
  -DCMAKE_BUILD_TYPE=Release -DSIS_GRAPH_CXX26=ON -DSIS_GRAPH_TYPOGRAPHY=ON
cmake --build /tmp/comos-w-graph-presentation-build -j"$(nproc)"
ctest --test-dir /tmp/comos-w-graph-presentation-build --output-on-failure
export SIS_GRAPH_FONT="$(fc-match -f '%{file}' 'DejaVu Sans')"
/tmp/comos-w-graph-presentation-build/sis-graph-window --desktop
```

Dependencies for full host tests: CMake, C++ compiler, HarfBuzz development
headers (>=7), DejaVu Sans, X11 development headers, Xvfb/xauth, Python/PyCairo.
Explicit recovery build: `-DSIS_GRAPH_TYPOGRAPHY=OFF`; omit X11 with
`-DSIS_GRAPH_X11=OFF`. Tests for optional dependencies are conditional.

F1 menu, F2 resources, F3 research, F4 console, F6 cycle, Esc cancel,
Ctrl+Q quit. The console is still a request display, not a shell.

## Presentation foundation

`FrameHistory` retains the latest CPU image. Damage is computed by comparing
complete consecutive images, returning the exact changed pixel count and a
single enclosing rectangle (not a minimum set of rectangles). First frame and
resize require full transfer. The X11 adapter reuses its XImage and updates
only the enclosing rectangle; Expose repaints the cached full image. This
reduces transfer work, not scene rasterization: the CPU still rasterizes the
whole dirty scene and scans pixels. No timing or performance benefit is claimed.

Native Wayland support is implemented in the candidate described below.
Output scaling and expanded input handling remain incomplete. Damage history alone is NOT a Wayland buffer manager;
multiple in-flight buffers must be tracked independently. Subsequent native
integration must preserve authenticated console recovery, UID boundaries,
logging and boot compatibility. Weston is the temporary native compositor; its operational integration remains
an acceptance gate.

Historical alpha.1–alpha.4 instructions and evidence gates:
[docs/HISTORY-alpha1-alpha4.md](docs/HISTORY-alpha1-alpha4.md) (paths and prior
parallel-development policies in that document are historical, not current).

## Native Wayland candidate (pre-alpha.5)

Build on Fedora with wayland-devel, wayland-protocols-devel, libxkbcommon-devel
and the existing typography dependencies. This uses xdg-shell v1, wl_shm XRGB8888,
three bounded buffers, compositor release events and frame callbacks. It retains
full CPU rasterization and buffer copies, with damage rectangles on commits.
No X11 linkage is required when configured with SIS_GRAPH_X11=OFF.

```
cmake -S graph -B /tmp/comos-graph-wayland -DSIS_GRAPH_CXX26=ON \
  -DSIS_GRAPH_TYPOGRAPHY=ON -DSIS_GRAPH_WAYLAND=ON -DSIS_GRAPH_X11=OFF
cmake --build /tmp/comos-graph-wayland -j"$(nproc)"
ctest --test-dir /tmp/comos-graph-wayland --output-on-failure
/tmp/comos-graph-wayland/sis-graph-wayland --smoke
/tmp/comos-graph-wayland/sis-graph-wayland --desktop
```

F1 menu, F2/F3/F4 open internal windows, F6 cycle, Ctrl+Q close. Host operations
are restricted as described below. The smoke test requires a
running Wayland compositor and waits for one frame callback (not an input test).
Full-screen is optional. Integer/fractional output scaling, cursor themes,
seat hotplug, native image integration and physical validation remain pending.
The new controller has a headless regression test; the Wayland adapter itself
requires compilation against the official headers and a compositor smoke test.
Do not tag alpha.5 or write a USB image before these gates.

## System operations and native seat contract

System now exposes six operations, with distinct confirmations for exit to
console, workspace restart, computer reboot and poweroff. A confirmation only
emits a typed request; Escape, lost focus, resize or No cancel it. Enter never
implicitly confirms. Mouse and Y/N use the same reducer. There is no shell
execution, sudo, D-Bus power command or direct reboot syscall in SIS-GRAPH.

Default Wayland host build: system information uses uname; display information
reports current logical surface dimensions (not physical monitor resolution).
Restart workspace resets the local model/windows, not the process; exit to
console closes the client, returning to its launching shell if foreground.
Reboot and poweroff are blocked, including after confirmation. The X11 adapter
remains request-only. The console pane is not yet a terminal emulator.

Native build option `SIS_GRAPH_NATIVE_SEAT=ON` enables explicit `--comos-seat`
for the dedicated UID 1000, excluding smoke mode. The program returns the
existing COMOS lifecycle codes 40 (restart workspace), 41 (console), 42 (reboot),
43 (poweroff). Only the trusted root supervisor may interpret these statuses;
the option and UID are not authentication or an authority boundary. Never run
this under a generic host supervisor that interprets these codes as power actions.
Native integration must ensure cleanup, storage sync and normal init shutdown,
including compositor lifecycle and loss of the Wayland connection. The GRAPH-only native composition installs that supervisor and boot profile;
see [native boot](docs/NATIVE-BOOT.md). Exit code
mapping is tested independently; native power operations require QEMU and
physical validation before use. A host build rejects `--comos-seat`.

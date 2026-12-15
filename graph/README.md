# SIS-GRAPH — COMOS-W graphical architecture

SIS-GRAPH is the primary graphical development path of SIS-COMOS-W as of
2026-12-15. The alpha.4 baseline (df3609f) is preserved. Qt is legacy, not the
active target; its removal from the native image requires a working replacement.
The COMOS Foundation and existing boot/recovery policy are not changed here.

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

Next: native Wayland client, wl_shm buffer ownership/release, frame callbacks,
output scaling and input. Damage history alone is NOT a Wayland buffer manager;
multiple in-flight buffers must be tracked independently. Subsequent native
integration must preserve authenticated console recovery, UID boundaries,
logging and boot compatibility. No native compositor or Wayland support yet.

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

F1 menu, F2/F3/F4 open internal windows, F6 cycle, Ctrl+Q close. Requests are
logged only; no operational authority is added. The smoke test requires a
running Wayland compositor and waits for one frame callback (not an input test).
Full-screen is optional. Integer/fractional output scaling, cursor themes,
seat hotplug, native image integration and physical validation remain pending.
The new controller has a headless regression test; the Wayland adapter itself
requires compilation against the official headers and a compositor smoke test.
Do not tag alpha.5 or write a USB image before these gates.

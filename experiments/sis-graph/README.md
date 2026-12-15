# SIS-GRAPH — Vector and Window Foundation (v0.1.0-alpha.2)

Incremental development of the SIS interaction core. This patch requires the
six files from graph-v0.1.0-alpha.1 (user commit a582b5d). All changes stay in
`experiments/sis-graph/` to avoid touching the parallel COMOS-W hardening work.
The directory name is retained for compatibility; no new experimental branch
is required. No Qt or privileged operations.

## Architecture and current capabilities

The interaction reducer feeds a passive display list: closed or open filled
paths (move, line, cubic Bezier, close), RGBA, even-odd fill and ordered
source-over compositing on opaque white. The same list is rasterized by the
SIS CPU renderer, serialized as JSON and SVG, or consumed by an optional
PyCairo reference adapter producing PNG, PDF and SVG. The native X11 host
presents SIS raster output in one resizable window on X11 or XWayland, with
mouse presses/releases, focus-loss events, keyboard navigation and menu
confirmation. It is not a window manager or compositor. The OS hosts this
window; internal panels are still tiled regions, not independently managed
windows. Requests are printed only; no real operations are executed.

The current text is a small built-in uppercase geometric alphabet; no
Unicode shaping, editor, ANSI terminal, GPU or native Wayland/DRM backend.
The CPU renderer uses fixed-step curve flattening and pixel-center sampling
without antialiasing. Bounded dimensions and command counts are not a guarantee
of real-time execution for arbitrary complex scenes. Do not expose it to
untrusted remote content. The X11 smoke sends synthetic X events under Xvfb;
physical input, XWayland, multi-monitor, performance and recovery remain to be
validated separately. Cairo is a reference adapter, not the default renderer.

## Build on Fedora

Install missing development dependencies in the development environment, not
in the immutable base OS: `gcc-c++ cmake libX11-devel python3-cairo xorg-x11-server-Xvfb xorg-x11-xauth`.
Run the following from the repository root in a graphical user session:

```sh
cmake -S experiments/sis-graph -B /tmp/sis-graph-alpha2-build -DCMAKE_BUILD_TYPE=Release -DSIS_GRAPH_CXX26=ON
cmake --build /tmp/sis-graph-alpha2-build -j2
ctest --test-dir /tmp/sis-graph-alpha2-build --output-on-failure
/tmp/sis-graph-alpha2-build/sis-graph-window
```

Click SYSTEM repeatedly, use F1, Esc, Tab, arrows, Enter, Y/N; Ctrl+Q closes
the host window. On a Wayland desktop this host requires XWayland and DISPLAY.
For a headless build use `-DSIS_GRAPH_X11=OFF`. The Xvfb and PyCairo tests are
registered only when dependencies are present; inspect CTest's actual test count.

```sh
/tmp/sis-graph-alpha2-build/sis-graph-export /tmp/sis-graph-output menu
python3 -B experiments/sis-graph/tools/cairo_export.py /tmp/sis-graph-output/workspace.json /tmp/sis-graph-output
```

Outputs: workspace.json, workspace.svg, workspace.ppm, cairo.png, cairo.svg,
cairo.pdf. Export to a dedicated directory; existing output filenames are
replaced. The reference adapter uses the same vector paths, but raster edge
antialiasing differs. Next: explicit window/surface registry, stacking,
focus, moving/resizing, native Wayland adapter, typography and COMOS integration.

## Historical foundation (alpha.1)


Experimental interaction core, independent of Qt, graphics, network, storage and COMOS Foundation. Additive patch for SIS-COMOS-W; no changes to existing source, Buildroot, submodules or runtime. Based on remote `main` inspected at `5bad3f7ec4b44e0c07172c4904bf0a01359f8304`; no dependency on that commit's files.

## Hypothesis

A small deterministic interaction core shared by text and graphical adapters can make focus, menu lifecycle, geometry and operation requests observable and reproducible. This experiment does NOT demonstrate that it is more reliable than Qt on physical hardware.

## Contract

`State + Event -> Transition{State, optional<Request>}`. The reducer is pure, nonblocking, with no I/O, shell, graphics calls, callbacks or time dependency. Logical cell coordinates are bounded. Pointer activation requires matching press/release; focus loss, keyboard input and resize cancel unfinished pointer gestures. Menus consume outside dismissal (no click-through); confirmation blocks underlying targets. Lifecycle requests need explicit confirmation; no effects are executed. The external policy boundary must independently authenticate, authorize, validate and execute any future operation. Neither selecting text nor emitting a request grants authority.

The current focus model is logical panel focus, not OS keyboard focus; the adapter must deliver FocusLost on compositor/seat loss. Tiny viewports have no pointer targets. All events must be serialized by the future adapter. This is a single-seat prototype and not a desktop, VT emulator, compositor or renderer. It does not replace or fix the Qt GUI.

## Build and evaluate (from repository root)

```sh
cmake -S experiments/sis-graph -B /tmp/sis-graph-exp00a-build -DCMAKE_BUILD_TYPE=Release -DSIS_GRAPH_CXX26=ON
cmake --build /tmp/sis-graph-exp00a-build -j2
ctest --test-dir /tmp/sis-graph-exp00a-build --output-on-failure
/tmp/sis-graph-exp00a-build/sis-graph-demo
```

Default build uses portable C++23; the optional C++26 flag requests experimental compiler support via `-std=c++2c`. This does not claim complete C++26 language or library support. No Qt/Python/Rust/Wayland dependency. Build directories should remain outside the repository. Use GCC/Clang with C++23 support and CMake 3.25+.

Try `menu`, `esc`, `menu`, `next`, `next`, `enter`, `no`, `menu`, `click 1 1`, `quit`. The demo reads lines and presents logical state; it does not consume raw keyboard/mouse events or invoke real COMOS operations. `click X Y` simulates a pointer gesture. No privileged operations are performed.

## Evidence gates

- A: tests for repeated menu lifecycle, focus, pointer capture cancellation, bounded layout, typed request/confirmation, deterministic randomized replay and demo smoke. A passed test is not proof of real input handling.
- B: CPU renderer and text shaping; bounded surfaces, geometry and pixel tests; compare memory and CPU cost.
- C: Wayland client with native input and software presentation; run on Fedora then Weston/QEMU; validate popup/focus behavior and recovery with real compositor events.
- D: read-only consumption of actual Foundation observation contracts, then policy-gated typed requests; separate presentation from authority. No duplication of shared code.
- E: Buildroot opt-in image, physical regression and side-by-side comparison with stabilized Qt baseline. No default switch before validation.

Keep the current Gemini work in its own checkout. Use a dedicated Git worktree/branch for this experiment, apply with `git apply --check`, test, and commit only `experiments/sis-graph`. Avoid changing the original branch, caches or boot media. Do not merge automatically. Record commit, compiler, architecture, test outputs and failures. The next patch should extend this tree only.

## alpha.3 — internal window system

`./build/sis-graph-window --desktop` (adjust build path) selects the new
in-process desktop; no flag preserves the alpha.2 workspace. F2/F3/F4 open
resource/research/console surfaces, F6 cycles their stacking order, F1 opens
System. Drag title bars to move, bottom-right corners to resize; O maximizes
or restores and X closes. Ctrl+Q exits the host window. Windows are bounded,
with a maximum of 12. The original request confirmation and no-authority
contract are preserved. Console content is still a request display, not a PTY.
The external window is still provided by X11/XWayland; this is NOT an X11
window manager or Wayland compositor for independent clients. No changes to
COMOS Foundation, Buildroot or the Qt implementation. Typography is still
the alpha.2 geometric alphabet; FreeType/HarfBuzz and antialiasing are pending.

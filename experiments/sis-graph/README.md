# SIS-GRAPH — GRAPH-EXP00-A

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

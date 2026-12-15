# COMOS-W — EXP00-W / 0.1.0-alpha.1-w1

Linux is non-negotiable. One common COMOS Foundation, distinct Server and
Workstation experiments. Workstation is an autonomous local computer, not a
thin client dependent on network, display streaming, cloud or remote login.
Resource visibility and execution authority are distinct. Remote resources are
explicit (latency, provenance, freshness, partial failure); no transparent
remote execution in this experiment.

Inspired by Plan 9 namespaces/9P and Acme's textual graphical workspace,
Oberon's small comprehensible system, Lisp Machines' interactive development,
Inferno's distributed resource interfaces and Linda's indirect communication.
Reference document COMOS-DOC-ARCH-001 v1.0.0. Do not implement a new kernel,
replace Linux/POSIX, or assume compatibility with those historical systems.

## First prototype: text GUI on Linux

Python standard library and optional Tk (host development only). Text panes:
resource names, structured observations, editable research notes, explicit
command input. Text and imported snapshots never execute. Keyboard and pointer
selection; later experiment with Acme-style command selection, explicit
confirmation, richer editors, and compare native Wayland/Qt alternatives.
No external network, daemon, HTTP, shell executor, LLM, or FUSE. No modification
of installed COMOS rootfs. Notes are session-only; no implied saving.

```sh
python3 tests/comos/workstation-test.py
python3 workstation/comos_w.py --cli
python3 workstation/comos_w.py
```

Requires Python 3 on a Linux graphical host; GUI requires Python Tk (on Fedora
package commonly named python3-tkinter). Run CLI without graphical dependencies.
For graphical smoke under a test X server: `xvfb-run -a python3 workstation/comos_w.py --smoke-gui`.

Server interoperability: manually capture JSON from `comos-node snapshot DIR`
and import it via `--snapshot FILE` or the GUI. Both patches independently apply
to EXP00+C0. Workstation also runs without server, using local observation.
Imported data is never proof of identity, liveness, trust or authorization.
No automatic refresh: timestamps are node-reported; display availability UNKNOWN.
Duplicate IDs refused; explicit forget permits new observation. Do not import
sensitive observations without review. No credentials in protocol. Limit 16KiB,
strict schema, no duplicate fields or control characters. Snapshots are untrusted.

## Research roadmap

W0 local-first text GUI and offline observational namespace; W1 compare local
files, Unix sockets, FUSE and 9P with explicit origin and failure; W2 restricted
remote job requests, local fallback, authorization by server; W3 cognitive
namespace and local LLM as optional OS function; W4 Linux graphics and compatible
applications, development, geospatial/scientific tools; W5 independent native
boot profile after drivers, display/input, persistence and recovery qualification.
Measure latency, RAM, complexity, startup and behavior under disconnected
network. No GPU or OS migration gate yet. Rust remains open for protocol parser
and authority boundaries after toolchain qualification. This prototype uses
Python/Tk to cheaply test interaction; not a permanent GUI stack decision.

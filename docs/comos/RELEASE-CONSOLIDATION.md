# SIS-COMOS-W — Release consolidation M0 / M1 increment

Target base reviewed: `integration/operational`, `b7d82893e80703ab0b7cc078d7eef8fe9d875d10`.
Do not create another experiment. Keep the active integration directory and existing
Buildroot output/cache paths. Do not merge the server repository into W.

## Lifecycle contract v1

The local seat is the dedicated UID 1000, not root. The immutable root launcher
maps the GUI exit status: 0/41 = console, 40 = restart workspace, 42 = system
reboot, 43 = system poweroff. All other exit codes are errors, never commands.
This grants the local seat operator authority over these four lifecycle actions;
it is not an authentication mechanism or an isolation boundary against its own UID.
No shell string, sudo, setuid helper, remote endpoint or model action is accepted.
`S90comos-seat stop` runs before `S35comos-data stop`; it marks shutdown and
terminates all processes belonging exclusively to the dedicated seat UID using
Linux pidfds (Python support required). This includes detached seat jobs.
A separate root-owned supervisor handles system actions via BusyBox init without -f.
A failed save or runner cleanup cancels the normal GUI lifecycle request.

## Usability changes

Native System/File/Edit/View/Tools/Help menus. Terminal transcript accepts direct
keys, control characters, arrows and UTF-8; PTY gets resize notifications and
per-event output budget. It remains TERM=dumb, *not* a full-screen ANSI/VT
emulator; escape sequences are filtered, not rendered. Evaluate libvterm or
QTermWidget with Qt6/LinuxFB and verified Buildroot packaging before choosing.
Do not claim vim/top/curses support yet. The QEMU launcher is deliberately not
modified here: preserve locally validated mouse settings. Hidden run pane polling
is suspended; independent per-run timeout remains. Other synchronous backend
requests still need migration to an asynchronous, bounded queue. Reload no longer
silently clears the dirty flag. Tools menu exposes existing package/toolchain
inspection, not a complete package administration GUI.

## Required acceptance on actual target

- Native unit/host UI tests, lifecycle tests, build QEMU and inspect version/menu.
- Mouse clicks and keyboard on editor and terminal, including Ctrl+C, Tab and
  Portuguese UTF-8. Validate ABNT2 separately; no automatic keymap change here.
- Create Python project, save, run, stop; leave a detached process; use each System
  action, Save/Discard/Cancel, and ensure files and sessions survive restart/reboot.
- Verify GUI UID1000 and root RO, /data noexec, /opt/comos-dev executable; no
  busy storage unmount at normal poweroff; inspect serial log. Verify pidfd support.
- Exit to tty2 console, restart from authorized recovery console; validate Live
  UEFI separately. Do not use physical disk until explicit authorization.
- Terminal full ANSI, asynchronous backend, mouse latency and physical Live tests
  remain release gates, not claimed done. Record source commit, image SHA256 and
  evidence. Tag v0.1.0 only once gates and remaining release scope are satisfied.

Simples e leve. Sempre pronto. Sempre incompleto.

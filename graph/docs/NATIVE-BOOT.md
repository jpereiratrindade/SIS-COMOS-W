# COMOS-W native graph candidate (alpha.5)

SIS-GRAPH is the principal graphics architecture. Legacy Qt profiles are removed from the active tree and retained in Git history. The shared
Foundation and existing kernel/storage/image generation are unchanged. Weston
is a temporary DRM/KMS compositor using Pixman; SIS renders its own surfaces.
No X11, Qt, host power action, passwordless root or new device ACL policy.

The first candidate retains the existing kernel's hardware coverage (Intel,
QEMU and simpledrm where supported). `nomodeset` is not guaranteed to provide
DRM/KMS. A failed or unavailable graphical device must fall back to tty2.
The current GRUB menu's console-diagnostics entry skips graphics entirely;
volatile RAM data is the default. Recovery is a distinct authenticated comosop
UID 1001 with an external password hash required at build. It is not root.
The console is not yet a privileged GUI restart/power control interface.

This profile shares the RAM initramfs and boot-applications fragment with the
Live profile. The native graphics RAM entry is the default; compatibility and recovery entries use `nomodeset` and explicitly skip the seat. A graphical boot
is not implied by the diskless console test of the separate Qt Live image.

BusyBox init runs the launcher after Foundation sysinit. The launcher reserves
tty1, starts a root seatd daemon with socket group comosw, and starts Weston
and the SIS client as UID 1000. The same UID is an explicit local authority
boundary, not isolation between its processes. The root launcher drains seat
processes before interpreting exit status 40/41/42/43. Power requests use normal
init shutdown (no force). On session error, it exits to tty2; no restart storm.
The existing S90 stop hook marks shutdown and cleans the dedicated UID.
Logs are volatile under /run/comos-w (graph-status, session.log, seatd.log, user/weston.log) and tty1. Runtime logs are recreated on
session restart. Root-owned seatd mediates input/DRM access, not broad chmod.

Use `scripts/graph-live-build.sh config`, `source`, `build` with the existing
Buildroot 2026.08.1 cache, a new default output directory, and external mode-0600
COMOS_LIVE_OPERATOR_HASH_FILE. The package uses C++23 for the cross toolchain;
C++26 host development is unchanged. CMake receives explicit host scanner and
target protocol paths. No device is written by these scripts.

Acceptance gates: actual expanded Kconfig (no Qt/X11), target binary/manifest,
QEMU UEFI volatile GUI boot, F1 menu repeat, restart GUI, return to console and
login as comosop, reboot and poweroff, console-only boot, graphical failure
recovery, root read-only, no changes to control disk. Only then consider USB.
The rootfs contains a password hash: treat image as local, never publish the
credential-bearing image or hash. USB tests must confirm device identity again.

Known gaps: no privileged console start/stop CLI yet, no operational graphical
terminal or editor, no general monitor scaling or GPU firmware expansion, no
GUI safe mode without KMS. No native build/boot claims until actual evidence.

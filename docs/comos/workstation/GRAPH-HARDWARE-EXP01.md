# COMOS-W GRAPH hardware integration experiment

Status: candidate under construction; physical acceptance pending.
Scope: repair the existing Buildroot Linux -> DRM/KMS -> Weston/Pixman ->
Wayland -> SIS-GRAPH composition. Debian experiment is suspended and removed.
No Qt, framebuffer backend, replacement supervisor or distribution migration.
Foundation remains pinned at a24c5f8. Baseline W commit is 73318af.

## Cause and evidence boundaries

The earlier Qt LinuxFB path with `nomodeset` did not establish native KMS
compatibility. The old effective kernel had no AMDGPU driver, while Weston uses
DRM/KMS. Missing driver/firmware is a supported causal hypothesis, not yet a
physically confirmed diagnosis. On the Fedora workstation inspected on
2026-12-16, PCI 1002:744c (RX 7900 XTX) has the connected HDMI/DP monitors and
boot_vga=1; PCI 1002:164e (Raphael Radeon 610M) has no connected monitor.
Both bind to amdgpu on Fedora. This is a host inventory, not a COMOS boot result.

Patch 73318af was reviewed in full: AMDGPU=m, AMD_DC, firmware selection, rootfs
size, startup delay, recovery-account hint, quieter console and artifact gate.
Gaps: mere presence of any card node or firmware file does not establish KMS,
matching module dependencies, correct firmware set or actual display output.

## Corrected integration

- Linux supplies native AMDGPU/Radeon and Intel i915/Xe drivers as modules.
  Firmware can load from the final RAM root when eudev probes the devices.
- Buildroot supplies linux-firmware, eudev module loading, libkmod and kmod tools.
  S10udev triggers coldplug; 80-drivers.rules invokes builtin kmod on modalias.
  No hand-written vendor module loader or PCI-to-driver table is introduced.
- The existing supervisor waits for udev, rejects `nomodeset` in native mode,
  and logs driver/PCI/boot_vga/connectors before starting the seat.
- Weston 15.0.1 retains its upstream KMS capability checks and boot_vga preference.
  No `card0`/`card1`, PCI ID or monitor port is hardcoded for selection.
  Its actual selected device and output modes appear in graph-supervisor.log.
- `weston-simple-shm` is provided by Buildroot's official simple-client option.
  `comos.graph_client=reference` selects it through the existing UID-1000 session;
  otherwise the same session launches SIS-GRAPH. Neither grants a shell.
- Kernel release/vermagic, module dependency/alias indexes, known PCI aliases and
  AMDGPU firmware inventory must validate before producing the disk image. Eight
  absent conditional/alternative names have an explicit source-bound review;
  unknown or required missing firmware still rejects the image.
  COMOS-W-AMDGPU-MANIFEST.json records their SHA-256 values and remains explicitly
  a static check. The image checksum list binds this manifest to provenance.
- Authenticated comosop recovery, locked root/comosw accounts, read-only RAM root
  and explicit persistent-data opt-in remain in force.

Coverage is expressed by upstream driver plus firmware plus validation result,
not by a claim of universal hardware support. Intel i915/Xe, AMDGPU/Radeon and
virtual Bochs/Virtio KMS are configured candidates. No physical family is accepted
merely because the configuration compiles. Nouveau/proprietary NVIDIA and hardware
outside these upstream driver/version sets are not established by this experiment;
they require a matching supported driver/firmware composition and physical test.
No force_probe options or silent fallback to framebuffer are introduced.

## Reproducible reference build

The old output rejects firmware/rootfs configuration drift. Do not change its
.config, migration receipt, stamps, rootfs or disk image. A new reference output
is used, while downloaded upstream archives are reused through BR2_DL_DIR.

Run from the W checkout in the existing Fedora build Toolbox, as the normal user:

```sh
export BUILDROOT_DIR="$PWD/../SIS-COMOS/.cache/buildroot-2026.08.1"
export OUTPUT_DIR="$PWD/output/live-uefi-x86_64-comos-w-graph-hardware-exp01"
export BR2_DL_DIR="/run/media/jpereiratrindade/labeco10T/dev/SIS-SOURCES/buildroot/dl"
export COMOS_LIVE_OPERATOR_HASH_FILE="$HOME/.config/sis-comos/private/graph-operator.hash"
export JOBS=8
# config refuses an existing output; use a new suffix for a new reference.
./scripts/graph-live-build.sh config
./scripts/graph-live-build.sh build --allow-full-build
./scripts/graph-live-build.sh verify
```

The build command explicitly permits the first reference build; it does not
reuse binary stamps from an incompatible output or relax Foundation gates.
An interrupted first build may be resumed with the same first-build command,
provided its recorded configuration and source contract still match.
Later eligible changes use existing GRAPH/KERNEL/SESSION/ASSEMBLY operations.
No full build is needed just to change this test procedure.

The external mode-0600 operator hash is reused without printing it. Passwords,
shadow files, hashes of credentials and full environment dumps are not evidence.
Firmware is binary upstream material under its recorded redistribution licenses;
Buildroot retains recipe hashes and license metadata. Do not treat firmware as
source code or claim physical support from package presence.

## Physical test procedure

1. Verify COMOS-W-LIVE-SHA256SUMS and static image validation in the output's
   images directory. Record disk.img SHA-256, exact kernel config, manifests and
   output path. Only an image with all gates passing is a test candidate.
2. Identify the disposable USB by model, serial, size and removable status.
   Confirm its whole-device path and that its partitions are unmounted before
   writing. Writing disk.img erases the selected USB. No script here auto-selects
   or writes a block device. Preserve any previous USB content before replacement.
3. Write the verified disk.img with a standard raw-image writer. Read back exactly
   its byte length and compare SHA-256. Check GPT; on a larger stick, relocate
   backup GPT only on the confirmed USB and recheck. Never select an internal disk.
4. Boot the USB through UEFI with Secure Boot disabled for this unsigned experiment.
   Keep the default native graphics RAM entry. Do not add `nomodeset`. Record PC,
   GPU IDs, cable/port, monitor and boot entry, including hybrid/multi-GPU cases.
5. First run the reference client: select the native entry, press `e`, append
   `comos.graph_client=reference` to its linux line, then boot with Ctrl-X/F10.
   Record actual visible animated Weston simple-shm output, keyboard/mouse and
   active monitor. Esc exits the reference client to authenticated console; F11
   toggles fullscreen in the upstream client. VM screenshots do not satisfy this
   physical observation.
6. Reboot using the default native entry without the reference parameter. Confirm
   visible SIS-GRAPH interface; exercise pointer, keyboard, workspace actions,
   restart and exit-to-console. Photograph the actual display and record results.
7. On failure, use Ctrl-Alt-F2 or the recovery menu and authenticate as comosop
   with the existing build password. No default password or unauthenticated shell
   is enabled. Inspect `/run/comos-w/graph-supervisor.log` and `seatd.log`,
   `/proc/cmdline`, `/proc/modules`, `/sys/class/drm/card*/device/driver`, connector
   status and `udevadm info` for the selected card. These two logs are root-owned,
   mode 0640 with recovery group 1001; comosop has read access without root power.
   Kernel messages can still be root-restricted; do not weaken that restriction.
8. Verify RAM root and volatile /data before testing USB removal. Do not remove
   USB in a USB-root or persistent-data entry. Compare control/internal-disk state
   without mounting internal filesystems. Validate guest restart and shutdown from
   the SIS-GRAPH actions; power-button success alone is a different result.
9. Copy evidence only to explicitly chosen removable media after the run. Never
   dump `/etc/shadow`, credentials or personal data. Failure logs may be lost on
   reboot because /run is volatile; collect before restarting.

Record separately: GPU recognized; driver/firmware initialized; DRM/KMS active;
reference Wayland client visible; SIS-GRAPH visible; input works; restart/poweroff
works; authenticated recovery accessible. An untested item stays pending.

## Sources

- Buildroot manual, configuration changes and output directories:
  https://www.buildroot.org/downloads/manual/manual.html
- Linux 6.18 AMDGPU driver documentation:
  https://docs.kernel.org/6.18/gpu/amdgpu/index.html
- Weston upstream operation, DRM and Pixman:
  https://wayland.pages.freedesktop.org/weston/toc/running-weston.html
- Exact selection logic: Weston 15.0.1 libweston/backend-drm/drm.c,
  find_primary_gpu() in the retained build sources.
- Exact autoload mechanism: Buildroot 2026.08.1 package/eudev/S10udevd,
  package/eudev/Config.in and target lib/udev/rules.d/80-drivers.rules.

Measured results are kept in development/evidence/COMOS-GRAPH-HARDWARE-EXP01/.

## MODULE_FIRMWARE review (Linux 6.18.55 / firmware 20260810)

The initial exhaustive metadata check correctly stopped composition, but its
assumption that every MODULE_FIRMWARE string is mandatory was too broad. Actual
module metadata contains 583 names; 575 files are present. The eight gaps are
recorded in firmware-review.json and the image manifest.

- Four *_cap.bin files: psp_init_cap_microcode uses AMDGPU_UCODE_OPTIONAL for
  SR-IOV virtual functions, explicitly skipping absent capability firmware. This
  experiment does not accept AMDGPU SR-IOV/VF operation.
- cyan_skillfish_gpu_info.bin: fallback when the device lacks an IP discovery
  table. Cyan Skillfish without that table is not accepted by this reference.
- gc_11_0_0_toc.bin: requested for RLC_BACKDOOR_AUTO; the default uses PSP.
  Forced amdgpu.fw_load_type=3 is outside the accepted boot configuration.
- gc_11_0_3_mes.bin: older fallback; the primary gc_11_0_3_mes_2.bin is present
  and explicitly required by the check.
- ip_discovery.bin: a file override requested with amdgpu.discovery=2, outside
  the default hardware-discovery path and accepted boot configuration.

These are exact host-side audit exceptions, not fabricated firmware, kernel
patches, forced driver parameters or relaxed incremental cache admission. SHA-256
of the six reviewed kernel source files invalidates the review on source drift.
Actual-artifact negative checks removed mandatory Navi31 DMCUB firmware from a
private target copy and changed reviewed source in a private build copy: both
were rejected. Originals were preserved. Physical firmware initialization and
monitor output remain separate acceptance requirements.

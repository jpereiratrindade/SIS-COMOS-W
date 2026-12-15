# COMOS-BOOT-EXP01-A — Physical Hardware Bootstrap & Resilience

Status: **implemented candidate; diskless QEMU console validated, physical acceptance pending**. This workstation patch
is the first increment; it does not alter the pinned SIS-COMOS Foundation or
SIS-COMOS-S. Shared APIs may be moved upstream after runtime validation.

> Historical Qt diskless evidence below is retained for BOOT only. The active native profile is now GRAPH; no Qt image is built or launched by active targets. Use graph/docs/NATIVE-BOOT.md for current acceptance.

## Evidence and limits

Physical trial on 2026-12-15: the first Qt boot reportedly worked after removal
of the Linux serial console and addition of `nomodeset`. Subsequent trials
showed repeated USB SuperSpeed disconnection (`-71`, `-110`), an invalid backup
GPT, intermittent read-only EXT4 root mounting, then loss of the root device and
PID 1 failure (`exitcode=0x00000007`). `CPU_OUT_OF_SPEC` was also seen. These
observations do not establish a single cause. The actual known-good image and
full physical kernel log were unavailable when this patch was prepared.

The old default menu called the session RAM-based but mounted USB EXT4 as root;
only `/data` was volatile. QEMU used VirtIO rather than USB. The live profile
limited GPU drivers and excluded linux-firmware. This increment keeps the
kernel version and graphics/firmware allowlist unchanged: inventory and upstream
analysis must precede changes to those policies. No broad power-management
workarounds or device quirks are enabled.

## Boot contract

- Default: native graphics RAM (candidate); compatibility/recovery RAM with the seat disabled and `nomodeset`.
- USB root fallback: original read-only root, with local compatibility console.
- USB persistent data: explicitly selects its exact data PARTUUID; no change
  to Foundation data checks. Do not unplug while using either USB-root mode.
- VM serial diagnostic entry: RAM root, console only; no passwordless root.
- GRUB loads the kernel and external gzip/newc initramfs before Linux controls
  USB. The archive contains a minimal target BusyBox runtime and the exact
  finalized EXT4, including its original ownership and credentials. Early PID 1
  uses the kernel loop device, mounts EXT4 `ro,noload`, moves devtmpfs and invokes
  BusyBox `switch_root`. The backing file remains referenced by the read-only
  loop device after unlinking; this design must be verified in QEMU and hardware.
- Existing root login restrictions, authenticated recovery account, UID 1000 seat,
  volatile `/data`, and explicit persistence are unchanged. Early failure powers
  off or halts; never opens an unauthenticated root shell. The recovery menu
  depends on successful early RAM loading and configured operator credentials.
- The image includes both a RAM payload and a direct USB root, so the EFI
  partition grows automatically. Use a machine with at least 2 GiB RAM for the
  first experiment (not a measured minimum). Additional storage space is needed.
- USB errors may still occur before the firmware has finished loading; the RAM
  profile is not a fix for the electrical/controller/firmware fault itself.

## Build and static gates

Preserve the existing outputs. Run in the existing Toolbox with the known
Buildroot 2026.08.1 source tree, initialized pinned Foundation, and shared download
cache. The old `desktop-w.env` sets the QEMU output; override it explicitly.

```sh
export OUTPUT_DIR="$PWD/output/live-uefi-x86_64-comos-w-graph"
python3 -B tests/comos/live-boot-test.py
make graph-config
make graph-source
make graph-build
```

If configuring authenticated recovery, use the existing external mode-0600
`COMOS_LIVE_OPERATOR_HASH_FILE` workflow; do not commit its contents or set a
passwordless account. Do not change the Foundation pin to work around a failure.
If a build fails, preserve logs and inspect; do not use the older disk.img.

`live-build` rejects stale profile configuration fingerprints, checks effective
kernel and BusyBox Kconfig, verifies the GPT primary and secondary copies,
partition bytes, embedded rootfs, actual FAT kernel and CPIO, GRUB profiles,
checksums, and emits `COMOS-W-BOOT-MANIFEST.json`. The manifest records the source
commits, selected boot input hashes and effective configurations; it is not a
signed attestation or proof of runtime validation. Host requires Python >=3.11,
readelf, GNU cpio (unit tests) and Buildroot's mtools.

## Runtime matrix

On 2026-12-15 the existing boot-exp01-a image passed final-image verification,
effective kernel/BusyBox configuration checks and all recorded SHA256 checks.
A fresh diskless QEMU run reached the read-only RAM root, VOLATILE data and
login prompt. The earlier serial capture is preserved in
`development/evidence/COMOS-BOOT-EXP01-A/ram-diskless.log` and contains the same
success markers. These checks cover the existing local artifact, not a rebuild
from the final commits. UEFI, USB transport, graphical and physical tests below
remain pending.

```sh
mkdir -p development/evidence/COMOS-BOOT-EXP01-A
python3 -B tests/comos/live-ram-smoke.py "$OUTPUT_DIR/images" \
  --log development/evidence/COMOS-BOOT-EXP01-A/ram-diskless.log
./scripts/live-w-qemu.sh --control-disk
./scripts/live-w-qemu.sh --usb2 --control-disk
./scripts/live-w-qemu.sh --usb3 --control-disk
```

The first test runs kernel + initramfs without **any disk** and requires the
read-only RAM mount, VOLATILE data and login prompt; it bypasses GRUB and does
not validate GUI or hardware. UEFI tests boot the actual disk.img with OVMF and
emulated transports. On the graphical QEMU console use Ctrl+Alt+F2 for local
recovery (existing credentials required), or the explicit recovery menu. For
headless serial logs select the final serial menu entry before timeout.

With USB2/USB3 and the default RAM menu, wait for the SIS-GRAPH seat and confirm root
mount, `/data` tmpfs and application UID 1000. Then switch `mon:stdio` from serial
to QEMU monitor (Ctrl+a then c) and run `device_del bootusb`. Return to guest and
verify notes, commands, terminal and clean shutdown. Never perform this test
against a physical disk passed to QEMU. Repeat the test with USB-root fallback
only to document failure behaviour; do not assume it is removable. Verify
control-disk hash stays unchanged. Archive logs and mark each result separately.

## Provisioning physical media

The image verifier tests GPT **at the size of disk.img**. Writing a raw image to
a larger USB can leave the backup GPT at the former end. On Fedora, after writing
and verifying the raw image, identify the USB by its model, size and removable
status (`lsblk -o NAME,PATH,SIZE,TRAN,MODEL,RM,MOUNTPOINTS`). Ensure none of its
partitions is mounted. Use `sgdisk -v` on the confirmed whole USB device; if the
only issue is the backup GPT placement, `sudo sgdisk -e /dev/CONFIRMED_USB` moves
it to the real end, then run `sudo sgdisk -v /dev/CONFIRMED_USB` again. The example
is intentionally a placeholder; never substitute an internal system disk or a
partition. GPT relocation changes GPT bytes, so a whole-device raw checksum is
not expected to equal the source after relocation. No automatic disk write or
partition expansion is included in this patch. Keep the read-only root and data
partition contents unchanged.

## Physical analysis / acceptance

Before changing firmware or drivers, collect the Fedora hardware inventory on
the affected machine (`sh scripts/live-hardware-inventory.sh > inventory.txt`;
run from a privileged shell only if kernel logs are otherwise inaccessible).
Review logs for device identifiers before publishing. Recover the original Qt
image and effective kernel config; compare PCI/USB/GPU identifiers, CPU taint
reason, kernel version, UEFI, Kconfig and stable upstream changes. Test same
pendrive and same port with Fedora, new RAM image, direct USB fallback, a USB2
port and another known-good medium. Change only one variable at a time.

M0 evidence: partial; M1 hardware policy and upstream research: pending;
M2 boot profiles: implemented; M3 RAM: diskless QEMU console passed;
M4 image gate and manifest: passed on existing local image;
M5 UEFI/graphical/physical: pending; M6 Foundation integration: pending.

Physical acceptance requires repeated cold/warm boots, successful SIS-GRAPH seat and
UID, normal resolution/input, authenticated terminal, no internal disk writes,
removing the boot USB only after confirmed RAM boot, clean shutdown/restart,
and separate validation of persistent mode. A successful RAM mode does not
close the separate xHCI/USB and native graphics investigations. Do not tag or
merge as physically validated before the evidence is obtained.

## Upstream references

- https://docs.kernel.org/filesystems/ramfs-rootfs-initramfs.html
- https://docs.kernel.org/driver-api/usb/error-codes.html
- https://docs.kernel.org/admin-guide/tainted-kernels.html
- https://buildroot.org/downloads/manual/manual.html
- https://www.qemu.org/docs/master/system/devices/usb.html

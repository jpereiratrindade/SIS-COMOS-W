# COMOS-INTEGRATION-EXP01 — constitution and maintenance by parts

2026-12-15. Status: implemented host infrastructure candidate. SESSION staging
experiment passed. A disposable updated EXT4 rootfs also booted through the
existing kernel to console recovery. No full new UEFI/RAM image or graphical/
physical acceptance is claimed.
No merge into main or acceptance tag.

## Integration and ownership

Remote `integration/graph-only` at `4ba4a3d4c8b01483602638d0d1f16c99ca56db4d`
was fetched, reviewed and merged into the local integration branch. The merge
retires Qt application sources, Buildroot package, defconfigs and legacy
launchers; old implementations/evidence remain in Git history. Local state
planning, profile markers, provenance and improved supervisor diagnostics were
retained and reconciled with the remote GRAPH default and policy tests.

SIS-COMOS Foundation owns BUILD (`build-system/`), BUILD STATE
(`foundation/python/build_state.py`, `parts_build.py`) and PROVENANCE
(`foundation/python/provenance.py`). The supplied BUILD alpha.2 patch is included
and tested there. W consumes an exact Foundation gitlink; its Python/shell
adapters only select the workspace and `contracts/workstation-parts.json`.
There is no copied shared implementation, new daemon or new repository.

The part contract declares sources, dependencies, authority, target mappings,
protected artifacts and expected native GRAPH cache options. Parts are build
and maintenance boundaries; they do not themselves establish security isolation.
Existing storage/identity/PKG/CDK contracts remain Foundation-owned.

## Independent operations

Set BUILDROOT_DIR to the existing Buildroot 2026.08.1 tree and OUTPUT_DIR to the
existing GRAPH cache. Example on this workstation:

```sh
export BUILDROOT_DIR="$PWD/../SIS-COMOS/.cache/buildroot-2026.08.1"
export OUTPUT_DIR="$PWD/output/live-uefi-x86_64-comos-w-graph"
./scripts/graph-live-build.sh migrate-plan
./scripts/graph-live-build.sh migrate
./scripts/graph-live-build.sh session
```

| Operation | Requested work | Activation/limits |
|---|---|---|
| SESSION | Deterministic tar + manifest for supervisor/session/cleanup/stop hook; zero make commands | Staged under output/comos-parts/session; does not install into target, disk or running system |
| GRAPH | sis-graph-dirclean, sis-graph | Resync/rebuild this local package; no implicit image composition |
| KERNEL | linux-reconfigure | Selective kernel work; no implicit SESSION or disk activation |
| BOOT | Existing post-image pipeline from finalized rootfs and kernel | Requires matching successful ASSEMBLY rootfs receipt and effective boot config; produces a candidate disk, no device write |
| ASSEMBLY | Buildroot make + final image verification | Requires reconciled configuration/effective boot capabilities and matching GRAPH cache; dependency builds remain possible and must be measured |

Commands are `session`, `graph` (alias `rebuild-graph`), `kernel`, `boot`,
`assembly`. `build` aliases ASSEMBLY. `inspect`, `plan`, `check`, `verify`,
`migrate-plan`, `migrate`, `reconcile`, `config`, `source` supply lifecycle gates.
Make targets expose the same operations. A first complete build in a newly
configured output requires explicit `build --allow-full-build`; this was not run.

The alpha.2 `comos-build`/`comos-deploy` tools remain available in Foundation.
The active GRAPH composition uses comos-parts through the W adapter; old live/
Qt entry points cannot select Qt. Boot deployment remains an explicit separate
operation and was not executed on any USB.

## Controlled cache migration

The inspected cache is GRAPH, with matching cached C++/header/CMake sources and
native-seat/Wayland ON, typography ON, CXX26 OFF, X11 OFF. Foundation changes from
the old pin to the integration pin are host tools/docs/tests only; runtime
Foundation source is unchanged. The sole defconfig difference is the additive
BusyBox RAM-boot fragment. Existing effective BusyBox already provides the early
boot applets, but the kernel lacks the seven newly requested options listed in
the evidence. No toolchain or unrecognized configuration change was admitted.

Migration wrote only `.comos-cache-migration.json`. Original pin stamp, .config,
rootfs, kernel and image were retained at this step. A later explicit GRAPH
operation rebuilt that one package, and reconcile changed only the declared
configuration/version metadata. Admission remains
**parts-only**. BOOT and ASSEMBLY remain blocked. This is reuse with explicit
limits, not a declaration that the old cache implements the new RAM contract.

`reconcile` backs up .config, applies only the enumerated additive fragment
change, runs olddefconfig and rolls back .config if undeclared options change.
It requests no package compilation. Effective kernel changes require the
explicit KERNEL operation; missing BusyBox applets would require its selective
rebuild. Reconciliation was executed and accepted in 3.031935 s with zero protected
file/stamp changes. Its initial rejected proposals were rolled back; the only
additional differences were the exact COMOS_W/ELO_OS descriptive version keys,
which are now explicitly recorded. The selective KERNEL update was not run. Recipe/composition
changes or changed configuration hashes invalidate the receipt. Foundation
runtime/toolchain/unrecognized defconfig changes refuse automatic migration.

## Measured SESSION experiment

Raw host execution records and summary are in
`development/evidence/COMOS-INTEGRATION-EXP01/`. The first three runs used
Foundation `00ec219`; subsequent code strengthens boot/config gates without
changing the SESSION archive algorithm. Their exact source hashes and dirty
workspace status are recorded; these are source-fingerprinted development runs,
not builds claimed to come from a later clean commit.

1. Stage the existing SESSION sources against the actual GRAPH cache.
2. Add one session diagnostic: monitoring compositor and client lifecycle.
3. Stage the changed SESSION. Compare all declared source groups, all protected
   artifacts/stamps, output artifact hashes and requested commands.
4. Repeat unchanged source to check deterministic archive bytes.

| Run | Elapsed seconds | SESSION tar SHA-256 |
|---|---:|---|
| Baseline | 1.760089 | cd5857cbb1bb4ea4be2a9fd8251f1e856e8e8d7a52282ba5b5c25bd769e4cedd |
| SESSION changed | 1.688419 | b5b95081644a0289832ae81bad81a03f4033b6e549d93800f00e5c6ba13ba395 |
| Same source again | 1.667990 | b5b95081644a0289832ae81bad81a03f4033b6e549d93800f00e5c6ba13ba395 |

Only source group SESSION changed. Every run requested **zero commands/make
invocations**. All **50 protected regular files** retained hashes, nanosecond
mtimes and sizes, within each run and across these three runs. This covers
kernel images, selected kernel/Weston/Wayland/protocols/SIS-GRAPH package stamps,
and installed GRAPH/Weston/Wayland binaries/libraries. No kernel, Weston, Wayland
or SIS-GRAPH compilation was triggered by this SESSION staging path. Repeating
unchanged sources reproduced archive bytes; this is not a claim of reproducible
whole-system builds or of SESSION activation inside an assembled image.

Execution records list source fingerprints, dependency names, before/after
protected hashes, modified artifact hashes, command lists, elapsed time and log
paths. Output archives/manifests stay local; credential-bearing rootfs images
and operator hashes are never included in the committed evidence.

## Authority, recovery and integrity

GRAPH runs as UID 1000, mediated by root-owned seatd. The root supervisor alone
interprets fixed lifecycle statuses after draining the dedicated UID. Normal
init reboot/poweroff is retained; no forced host power command or passwordless
shell is added. Recovery remains authenticated comosop UID 1001 on tty2. Missing
DRM, unavailable storage, compositor failure and invalid lifecycle outcomes
produce explicit diagnostics and console fallback. A second supervisor failing
to acquire the seat lock does not kill the active seat.

The default GRUB entry is native graphics in RAM. Compatibility and recovery
entries explicitly skip graphics. The launcher rejects missing/mismatched GRAPH
profile/provenance, validates checksums and inspects the disk before QEMU. It
cannot silently launch the old Qt output. Root/data rules, offline QEMU,
read-only media snapshots and control-disk hash checks remain in place.

SESSION staging does not perform privileged installation, live activation,
partitioning, formatting, USB writes or a broad process restart. Hashes establish
integrity, not signature authenticity. Atomic host receipt writes do not make
FAT, deployment or hardware shutdown transactional.

## Validation and remaining gates

70 W Python tests and 50 Foundation Python tests passed. Host checks did not
compile the system. A separate explicitly selected GRAPH package rebuild did
compile that package only; it did not compile the base. Shell syntax and Git whitespace
checks passed. The actual cache migration, configuration reconciliation and SESSION staging/
installation were executed;
those host operations are distinct from the simulated Weston/client test harness.

Pending: explicit selective kernel update, GRAPH image
ASSEMBLY, actual Weston/KMS + SIS-GRAPH launch, authenticated recovery, workspace
restart/console exit, reboot/poweroff, diskless RAM/UEFI/USB removal and control
disk checks on that same new image, followed by physical acceptance. The older
Qt RAM-console evidence remains historical and does not validate this GRAPH
composition. Main merge and an acceptance tag remain gated on those results.


## Disposable-image execution and the GRAPH packaging defect

`session --candidate-rootfs` applied the four SESSION files to a private copy
of the existing finalized EXT4. First installation took 6.096243 s; file contents,
regular-file type, root ownership and executable modes were independently read
back. Original rootfs, all 50 then-protected cache files and ten protected image
binaries/libraries were unchanged. passwd, shadow, group, inittab, fstab and
storage profile contents were compared internally and preserved; their contents
are never included in evidence. No make/compiler invocation occurred in this
installation path. A later SESSION diagnostic update was staged the same way.

The direct-kernel QEMU smoke is reproducible with
`tests/comos/session-qemu-smoke.py`. It uses an explicit existing kernel, the
candidate disk with snapshot=on, no network, a short private QMP socket path,
serial capture and framebuffer capture. This intentionally bypasses UEFI and
RAM initialization; it never admits the candidate to the active launcher.

Observed: root mounted read-only; /data VOLATILE with nosuid,nodev,noexec;
login prompt and tty2 fallback. With explicit
`comos.graph_diagnostics=serial`, the supervisor emitted bounded diagnostics
without opening a shell or changing account policy. Weston 15 initialized
seatd, DRM/KMS, Pixman and kiosk-shell; SIS-GRAPH then exited 127 because
libsis_graph_vector.so was missing from the image. The screenshot shows the
console login, not a working graphical desktop. Host QMP quit ended the VM;
guest reboot/shutdown and authenticated login were not tested.

Cause: Buildroot sets BUILD_SHARED_LIBS=ON, but the CMake install rule installed
only the executable. Both internal GRAPH libraries now have an install rule.
The new Foundation ELF-closure gate detects missing target dependencies without
executing target code, including target RUNPATH/$ORIGIN paths. W runs this gate
in post-build; GRAPH operation validation also uses it.

A separate GRAPH operation requested only sis-graph-dirclean and sis-graph,
taking 18.072124 s. Only GRAPH stamps, its client and its two newly installed
libraries changed. Kernel, Weston and Wayland stayed unchanged. The first
post-build checker rejected Weston's valid nonstandard RUNPATH; that checker
was corrected and tested, then `graph-verify` passed against 26 ELF files without
recompiling the package again. Failed and successful records are both retained.

The already finalized old rootfs still lacks the later target installation.
It must be recomposed after the explicit kernel/boot gates are satisfied. A
working GRAPH image is therefore still pending. The optional candidate-rootfs
check refuses missing protected dependencies in an obsolete source image.
SESSION staging after the separate GRAPH repair preserved all 52 current
protected files. This separates the necessary GRAPH repair from the zero-build
SESSION experiment instead of attributing both to the SESSION operation.

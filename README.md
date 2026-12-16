# SIS-COMOS-W — native SIS-GRAPH workstation

SIS-GRAPH is the only active native workstation interface. Weston/Pixman and
Wayland provide the current presentation layer; the local seat runs as UID
1000. The legacy Qt sources, profiles and package are retired to Git history.
The independent Python CLI/Tk host prototype is not the native image.

## Build / inspect / run

Use Buildroot 2026.08.1, initialized pinned Foundation, external operator hash
file (0600) and the dedicated output directory:
```sh
export OUTPUT_DIR="$PWD/output/live-uefi-x86_64-comos-w-graph"
export BUILDROOT_DIR="$PWD/../SIS-COMOS/.cache/buildroot-2026.08.1"
make graph-migrate-plan
make graph-migrate
make graph-session
make graph-inspect
```
Preserve existing outputs. Migration admits compatible cache reuse by part;
missing effective RAM boot capabilities block BOOT/ASSEMBLY. graph-session stages
a deterministic overlay without make or live activation. graph-rebuild builds
SIS-GRAPH only; graph-kernel, graph-boot and graph-assembly are separate.
New empty outputs use graph-config; a first complete build requires explicit
`./scripts/graph-live-build.sh build --allow-full-build`.
See [COMOS-INTEGRATION-EXP01](docs/comos/workstation/COMOS-INTEGRATION-EXP01.md)
for measured results and pending runtime gates. A candidate is not acceptance.

`make native-test` runs host infrastructure and static GRAPH/BOOT checks.
`make host-ui-test` builds and tests the SIS-GRAPH core on the host.
See [native boot](graph/docs/NATIVE-BOOT.md) and
[transition](docs/comos/workstation/GRAPH-ONLY.md).


SESSION `--candidate-rootfs` can also verify installation into a private EXT4
copy without mounting or changing the cache image. The measured QEMU trial
reached console recovery and exposed a missing GRAPH shared library. Packaging
is fixed and the target ELF check passes after a separate GRAPH-only rebuild;
full image and graphical acceptance remain pending.

Hardware integration candidate (AMDGPU, Intel/Radeon firmware, upstream eudev/KMS
selection and reference Wayland client): see
[GRAPH-HARDWARE-EXP01](docs/comos/workstation/GRAPH-HARDWARE-EXP01.md).
It uses a separate output; physical display acceptance remains pending.

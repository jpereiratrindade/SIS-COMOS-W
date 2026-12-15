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
make graph-config
make graph-source
make graph-build
make graph-inspect
make graph-run
```
Existing unattested build caches are intentionally refused for builds until
the effective configurations have been reconciled. Do not delete them.
Once the config inputs are attested, session/assembly edits use graph-build
(Buildroot incremental), SIS-GRAPH local source edits use graph-rebuild.
A new image is a candidate, not proof of runtime acceptance.

`make native-test` runs host infrastructure and static GRAPH/BOOT checks.
`make host-ui-test` builds and tests the SIS-GRAPH core on the host.
See [native boot](graph/docs/NATIVE-BOOT.md) and
[transition](docs/comos/workstation/GRAPH-ONLY.md).

# GRAPH-only integration — candidate

Remote `integration/graph-only@4ba4a3d` is integrated into
`experiment/comos-integration-exp01`. Qt source, package, native defconfigs and
legacy launchers are retained only in Git history. No active command selects Qt.
The independent host Python/Tk prototype remains separate from the native image.

Foundation now owns BUILD, BUILD STATE and PROVENANCE. W declares its parts in
`contracts/workstation-parts.json`. Existing caches are preserved and require
controlled migration. SESSION staging is independent from GRAPH/KERNEL/BOOT/
ASSEMBLY; it is not live activation. The current GRAPH cache is admitted for
parts only, with BOOT/ASSEMBLY blocked by missing effective kernel capabilities.

See [COMOS-INTEGRATION-EXP01](COMOS-INTEGRATION-EXP01.md) for operations, measured
SESSION evidence, migration rules and remaining runtime acceptance gates.
No main merge, physical acceptance or release tag is claimed.

# GRAPH-only integration — candidate

Baseline 38d7956; Foundation pin unchanged. Qt application, package, native
profiles and legacy seat launchers are removed, not moved to another build
profile. The old source and old evidence remain retrievable from Git history.
Do not erase old output directories: they are useful evidence, not active images.

The sole native output is output/live-uefi-x86_64-comos-w-graph.
The active runner verifies configuration, checksums, profile and disk digest
before starting QEMU. The new manifest identifies GRAPH, hashes the effective
configs and boot/session sources and flags untracked source changes. It does
not attest freshness of every compiled package; full PARTS/BUILD provenance
is a separate task.

A configuration-input stamp now blocks unverified reuse, including caches
created before the shared RAM boot fragment. Inspect with graph-inspect.
Reconcile the old expanded configuration and effective kernel/BusyBox configs
before creating a migration stamp; do not fake the stamp or clean the cache.
A future controlled migration must enumerate configuration differences and
reconfigure only impacted packages. No cache migration is authorized by this
commit. For a stamped, consistent cache, graph-build regenerates images
incrementally; graph-rebuild cleans and reconstructs only sis-graph, then
composes the image. No USB writes.

Known limits: graphical boot failed on the earlier local image; the added
status/logging is diagnostic, not a verified fix. Weston/KMS, session restart,
console fallback, reboot, shutdown, USB/RAM and control disk tests remain
required. The old direct-kernel VM verification and Qt host smoke tests were
retired; port their storage, recovery, and security assertions to UEFI GRAPH
rather than claiming their old results apply. Shared store-mount tests remain.
No merge or physical release until review and explicit runtime evidence.

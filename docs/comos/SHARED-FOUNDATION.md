# Shared foundation consumption

The source of truth is `dependencies/SIS-COMOS` (pinned Git submodule). Host compatibility symlinks retain older tool/module/test paths without maintaining duplicate code. The graphical seat and UI remain here. Buildroot receives both external trees. Use a fresh OUTPUT_DIR when adopting a new foundation pin; never overwrite previous data or dev disks.

The old EXP documentation remains historical. The current native image uses shared COMOS-PKG/CDK under `/usr/lib/comos`, not copies under `/usr/lib/comos-w`.

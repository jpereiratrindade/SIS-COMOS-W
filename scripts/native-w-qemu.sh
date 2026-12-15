#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Never start an old Qt VM through an active command.
set -Eeuo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
exec "$ROOT/scripts/live-w-qemu.sh" "$@"

#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Compatibility command; the sole native target is GRAPH.
set -Eeuo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
if [[ "${1:-}" == --profile ]]; then
    [[ "${2:-}" == graph ]] || { echo 'Qt profiles retired; use --profile graph and the GRAPH output' >&2; exit 2; }
    shift 2
fi
exec "$ROOT/scripts/graph-live-build.sh" "$@"

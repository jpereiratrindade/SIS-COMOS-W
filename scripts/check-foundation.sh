#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
DEP="$ROOT/dependencies/SIS-COMOS"
PIN=$(git -C "$ROOT" ls-files --stage -- dependencies/SIS-COMOS | awk '$1==160000 {print $2}')
[[ -n "$PIN" && -e "$DEP/.git" ]] || { echo 'Initialize dependencies/SIS-COMOS with git submodule update --init' >&2; exit 1; }
[[ $(git -C "$DEP" rev-parse HEAD) == "$PIN" ]] || { echo 'Common commit mismatch' >&2; exit 1; }
[[ -z $(git -C "$DEP" status --porcelain --untracked-files=no) ]] || { echo 'Common source has tracked edits' >&2; exit 1; }
printf '%s\n' "$PIN"

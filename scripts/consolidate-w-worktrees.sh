#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -Eeuo pipefail
usage() { echo "Usage: $0 [--audit|--integrate] /path/to/dev/cpp"; }
mode=${1:---audit}
[[ $mode == --audit || $mode == --integrate ]] || { usage; exit 2; }
base=${2:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}
canonical="$base/SIS-COMOS-W-INTEGRATION"
legacy="$base/SIS-COMOS-W"
server="$base/SIS-COMOS"
for d in "$canonical" "$legacy" "$server"; do
    echo "=== $d ==="
    if [[ -d $d ]] && git -C "$d" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        git -C "$d" status --short --branch
        git -C "$d" log -1 --format='%h %s'
        git -C "$d" remote -v
        git -C "$d" worktree list
    else
        echo 'Not an available Git working tree'
    fi
    if [[ -d $d/output ]]; then du -sh "$d/output"; fi
    echo
done
[[ $mode == --integrate ]] || exit 0
for d in "$canonical" "$legacy"; do
    [[ -d $d ]] && git -C "$d" rev-parse --is-inside-work-tree >/dev/null
    [[ -z $(git -C "$d" status --porcelain --untracked-files=normal) ]] || {
        echo "Dirty tree: $d. Preserve and commit/review local changes first." >&2; exit 1;
    }
done
[[ $(git -C "$canonical" symbolic-ref --short HEAD) == integration/operational ]] || {
    echo 'Canonical branch must be integration/operational' >&2; exit 1;
}
for d in "$canonical" "$legacy"; do
    url=$(git -C "$d" remote get-url origin)
    case "$url" in
        git@github.com:jpereiratrindade/SIS-COMOS-W.git|https://github.com/jpereiratrindade/SIS-COMOS-W.git|https://github.com/jpereiratrindade/SIS-COMOS-W) ;;
        *) echo "Unexpected origin: $url" >&2; exit 1 ;;
    esac
done
# Unique ref pins the legacy HEAD; fetch does not transfer ignored disk images.
head=$(git -C "$legacy" rev-parse HEAD)
ref="refs/heads/archive/local-w-$head"
git -C "$canonical" fetch --no-tags "$legacy" "HEAD:$ref"
if git -C "$canonical" merge-base --is-ancestor "$head" HEAD; then
    echo 'Legacy HEAD is already contained in canonical branch.'
elif git -C "$canonical" merge-base --is-ancestor HEAD "$head"; then
    git -C "$canonical" merge --ff-only "$head"
else
    echo "Divergent history preserved at $ref. Review before merging:" >&2
    git -C "$canonical" log --left-right --oneline "HEAD...$head"
    exit 3
fi
# Deliberately no rm, worktree remove, rename, git clean, push, or disk image copy.
echo 'Canonical code: SIS-COMOS-W-INTEGRATION. Keep previous directories and outputs intact.'
echo 'SIS-COMOS is the server line; shared foundation consolidation is a separate cross-repo change.'

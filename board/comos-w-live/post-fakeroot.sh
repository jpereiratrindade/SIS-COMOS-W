#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu
TARGET=$1

# Validar as identidades após o mkusers.
grep -q '^operator:[^:]*:37:37:' "$TARGET/etc/passwd"
grep -q '^comosw:[^:]*:1000:1000:' "$TARGET/etc/passwd"
grep -q '^comosop:[^:]*:1001:1001:' "$TARGET/etc/passwd"
grep -q '^comosop:[^:]*:1001:' "$TARGET/etc/group"

if [ -n "${COMOS_LIVE_OPERATOR_HASH_FILE:-}" ]; then
    HASH_FILE=$COMOS_LIVE_OPERATOR_HASH_FILE
    case "$HASH_FILE" in
        "$BR2_EXTERNAL_COMOS_W_PATH"/*)
            echo "Refusing operator hash file inside git repository" >&2
            exit 1
            ;;
    esac
    [ -f "$HASH_FILE" ] && [ ! -L "$HASH_FILE" ] || { echo "Invalid operator hash file" >&2; exit 1; }
    [ "$(stat -c '%a' "$HASH_FILE")" = "600" ] || { echo "Operator hash file must be mode 0600" >&2; exit 1; }
    OP_HASH=$(head -n 1 "$HASH_FILE")
    case "$OP_HASH" in
        \$6\$*|\$y\$*) ;;
        *) echo "Operator hash must use SHA-512 (\$6\$) or yescrypt (\$y\$)" >&2; exit 1 ;;
    esac
    case "$OP_HASH" in
        *:*|*[[:space:]]*) echo "Invalid characters in operator hash" >&2; exit 1 ;;
    esac
    python3 - "$TARGET/etc/shadow" "$HASH_FILE" <<'PY'
import sys
from pathlib import Path
shadow = Path(sys.argv[1])
op_hash = Path(sys.argv[2]).read_text().splitlines()[0]
lines = shadow.read_text(encoding='utf-8').splitlines()
updated = []
found = False
for line in lines:
    parts = line.split(':')
    if parts and parts[0] == 'comosop':
        parts[1] = op_hash
        found = True
        updated.append(':'.join(parts))
    else:
        updated.append(line)
if not found:
    raise SystemExit('comosop account missing from shadow')
shadow.write_text('\n'.join(updated) + '\n', encoding='utf-8')
PY
fi

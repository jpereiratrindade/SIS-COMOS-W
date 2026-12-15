#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu
: "${COMOS_LIVE_OPERATOR_HASH_FILE:?Set external mode-0600 operator password hash before building}"
exec "$BR2_EXTERNAL_COMOS_W_PATH/board/comos-w-live/post-fakeroot.sh" "$@"

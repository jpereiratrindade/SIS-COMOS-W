#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Read-only local inventory. No serial numbers, credentials, disk writes or network.
# Kernel logs may contain device identifiers: review before publishing.
set -u
section() { printf '\n=== %s ===\n' "$1"; shift; "$@" 2>&1 || printf '(unavailable)\n'; }
section kernel uname -a
section cpu lscpu
section pci lspci -nnk
section usb lsusb
section usb-tree lsusb -t
section block-devices lsblk -o NAME,SIZE,TRAN,MODEL,RO,RM
section kernel-taint cat /proc/sys/kernel/tainted
section bios sh -c 'for f in bios_vendor bios_version bios_date board_vendor board_name product_name; do printf "%s: " "$f"; cat "/sys/class/dmi/id/$f" 2>/dev/null || :; done'
section kernel-log journalctl -k -b --no-pager

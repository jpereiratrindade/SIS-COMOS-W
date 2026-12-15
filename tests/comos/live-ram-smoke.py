#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Runtime gate: boot kernel + initramfs with no disk at all, capture serial.

Does not test UEFI, physical USB, native GPU or authenticated GUI. Fails if QEMU
is absent, boot fails or times out. Only disposable VM state is used.
"""
import argparse
import os
import selectors
import subprocess
import time
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('images', type=Path)
p.add_argument('--log', type=Path, required=True)
p.add_argument('--timeout', type=int, default=180)
a = p.parse_args()
for n in ('bzImage', 'comos-w-ram.cpio.gz'):
    if not (a.images/n).is_file():
        p.error(f'missing {n}')
accel = 'kvm' if os.access('/dev/kvm', os.R_OK | os.W_OK) else 'tcg'
cmd = ['qemu-system-x86_64', '-machine', 'q35', '-accel', accel, '-m', '2048', '-smp', '2',
       '-display', 'none', '-serial', 'stdio', '-monitor', 'none', '-nic', 'none', '-no-reboot',
       '-kernel', str(a.images/'bzImage'), '-initrd', str(a.images/'comos-w-ram.cpio.gz'),
       '-append', 'ro console=ttyS0,115200n8 nomodeset comos.boot=ram comos.seat=console']
need = [b'COMOS-BOOT: RAM root mounted read-only', b'COMOS data VOLATILE', b'login:']
buf = b''
passed = False
with a.log.open('xb') as log:
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as vm:
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(vm.stdout, selectors.EVENT_READ)
                end = time.monotonic() + a.timeout
                while time.monotonic() < end and vm.poll() is None:
                    if not sel.select(0.5):
                        continue
                    chunk = os.read(vm.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    log.write(chunk); log.flush()
                    buf += chunk
                    if b'Kernel panic' in buf or b'COMOS-BOOT: FAIL' in buf:
                        break
                    if all(x in buf for x in need):
                        passed = True
                        break
                    if len(buf) > 16*1024*1024:
                        break
        finally:
            if vm.poll() is None:
                vm.terminate()
                try:
                    vm.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    vm.kill(); vm.wait()
if not passed:
    raise SystemExit(f'FAIL: diskless RAM boot; inspect {a.log}')
print(f'PASS: diskless RAM root + volatile data + login prompt; {a.log}')

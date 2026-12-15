#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Boot an explicit disposable SESSION rootfs with an existing kernel.

Offline direct-kernel VM, all disk writes use QEMU snapshot mode. Login prompt
and a framebuffer capture are evidence only; graphical acceptance needs review.
This bypasses UEFI/RAM boot. Host QMP quit does not test guest power operations.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time


def sha(path):
    with path.open('rb') as stream: return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(kernel, rootfs, evidence, timeout, diagnostics=False):
    for path in (kernel, rootfs):
        if not path.is_file(): raise ValueError('Expected regular kernel/rootfs file')
    evidence.mkdir(mode=0o700)
    serial = evidence/'serial.log'; screenshot = evidence/'screen.ppm'
    result = {'schema':'comos.session.qemu.v1', 'kernel_sha256':sha(kernel), 'rootfs_sha256':sha(rootfs),
              'scope':'direct-kernel candidate; not UEFI/RAM or physical acceptance',
              'shutdown':'host QMP quit; guest lifecycle not tested'}
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='comos-qmp-') as temp:
        monitor = Path(temp)/'qmp'
        accel = 'kvm' if os.access('/dev/kvm', os.R_OK|os.W_OK) else 'tcg'
        cmdline = 'root=/dev/vda rootwait ro console=tty0 console=ttyS0,115200n8 comos.boot=usb'
        if diagnostics: cmdline += ' comos.graph_diagnostics=serial'
        command = ['qemu-system-x86_64','-machine','q35','-accel',accel,'-m','2048','-smp','2',
                   '-vga','std','-display','none','-nic','none','-no-reboot',
                   '-kernel',str(kernel),'-append',cmdline,
                   '-drive',f'file={rootfs},format=raw,if=virtio,snapshot=on',
                   '-serial','file:'+str(serial),'-qmp','unix:'+str(monitor)+',server=on,wait=off']
        result['command'] = command
        with (evidence/'host.log').open('x') as host:
            vm = subprocess.Popen(command, stdout=host, stderr=subprocess.STDOUT)
            try:
                deadline = time.monotonic()+timeout; ready_at = None
                while time.monotonic()<deadline and vm.poll() is None:
                    data = serial.read_bytes() if serial.exists() else b''
                    if b'login:' in data and ready_at is None: ready_at = time.monotonic()
                    if ready_at and time.monotonic()-ready_at>6: break
                    time.sleep(0.2)
                if vm.poll() is None and monitor.exists():
                    with socket.socket(socket.AF_UNIX) as sock:
                        sock.settimeout(5); sock.connect(str(monitor))
                        stream = sock.makefile('rwb', buffering=0); stream.readline()
                        for request in [{'execute':'qmp_capabilities'}, {'execute':'screendump','arguments':{'filename':str(screenshot)}}]:
                            stream.write((json.dumps(request)+'\n').encode())
                            while True:
                                reply = json.loads(stream.readline())
                                if 'return' in reply or 'error' in reply: break
                            if 'error' in reply: raise ValueError(str(reply['error']))
                        stream.write(b'{"execute":"quit"}\n'); vm.wait(timeout=10)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                result['error'] = str(error)
            finally:
                if vm.poll() is None:
                    vm.terminate()
                    try: vm.wait(timeout=10)
                    except subprocess.TimeoutExpired: vm.kill(); vm.wait()
                result['exit_code'] = vm.returncode
                result['elapsed_seconds'] = round(time.monotonic()-start, 3)
                result['serial_login_prompt'] = serial.exists() and b'login:' in serial.read_bytes()
                result['kernel_panic'] = serial.exists() and b'Kernel panic' in serial.read_bytes()
                for path in (serial, screenshot):
                    if path.exists(): result[path.name] = {'sha256':sha(path), 'path':str(path)}
                result['rootfs_unchanged'] = sha(rootfs) == result['rootfs_sha256']
                (evidence/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))
    return 0 if result['serial_login_prompt'] and not result['kernel_panic'] and screenshot.is_file() and result['rootfs_unchanged'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kernel', required=True, type=Path)
    parser.add_argument('--rootfs', required=True, type=Path)
    parser.add_argument('--evidence-dir', required=True, type=Path)
    parser.add_argument('--timeout', type=int, default=40)
    parser.add_argument('--serial-diagnostics', action='store_true')
    args = parser.parse_args()
    raise SystemExit(run(args.kernel.resolve(), args.rootfs.resolve(), args.evidence_dir.resolve(), args.timeout, args.serial_diagnostics))

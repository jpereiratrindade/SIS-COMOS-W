#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Bounded, offline OVMF/USB GRAPH trial. Never attaches a physical disk.

UEFI firmware and GRUB load the verified kernel/initramfs from the actual disk
image. Diagnostic trials use GRUB's serial command line to add logging/client
selection without modifying the image. Default-menu trials leave GRUB untouched.
Screenshots must be inspected; healthy logs alone do not establish presentation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time


def sha(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


class QMP:
    def __init__(self, path):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(10)
        self.sock.connect(str(path))
        self.f = self.sock.makefile('rwb', buffering=0)
        json.loads(self.f.readline())
        self.call('qmp_capabilities')

    def call(self, execute, arguments=None):
        self.f.write((json.dumps({'execute': execute, 'arguments': arguments or {}})+'\n').encode())
        while True:
            reply = json.loads(self.f.readline())
            if 'error' in reply:
                raise RuntimeError(str(reply['error']))
            if 'return' in reply:
                return reply['return']

    def close(self):
        self.f.close()
        self.sock.close()


def trial(a):
    images = a.images.resolve()
    root = Path(__file__).resolve().parents[2]
    subprocess.run(['sha256sum', '-c', 'COMOS-W-LIVE-SHA256SUMS'], cwd=images, check=True, stdout=subprocess.DEVNULL)
    subprocess.run(['python3', '-B', str(root/'tests/comos/live-image-verify.py'), str(images), '--profile', 'graph'],
                   env=dict(os.environ, PATH=str(images.parent/'host/bin')+':'+str(images.parent/'host/sbin')+':'+os.environ['PATH']), check=True)
    evidence = a.evidence_dir.resolve()
    evidence.mkdir(mode=0o700)
    disk = images/'disk.img'
    result = {'scope': 'QEMU virtual KMS only; physical acceptance pending',
              'client': a.client, 'transport': a.transport, 'default_menu': a.default_menu,
              'image_sha256': sha(disk), 'power_validation': 'pending',
              'boot_path': 'UEFI/GRUB default menu' if a.default_menu else 'UEFI/GRUB serial command line; same verified disk files'}
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='graph-vm-') as t:
        temp = Path(t)
        code = Path('/usr/share/OVMF/OVMF_CODE.fd')
        vars_source = Path('/usr/share/OVMF/OVMF_VARS.fd')
        if not code.is_file():
            code = Path('/usr/share/edk2/ovmf/OVMF_CODE.fd')
            vars_source = Path('/usr/share/edk2/ovmf/OVMF_VARS.fd')
        import shutil
        shutil.copyfile(vars_source, temp/'vars.fd')
        control = temp/'control.ext4'
        with control.open('wb') as f:
            f.truncate(32*1024*1024)
        subprocess.run([str(images.parent/'host/sbin/mkfs.ext4'), '-q', '-F', '-L', 'COMOS_W_DATA', str(control)], check=True)
        control_before = sha(control)
        cmd = ['qemu-system-x86_64', '-machine', 'q35', '-accel',
               'kvm' if os.access('/dev/kvm', os.R_OK|os.W_OK) else 'tcg',
               '-m', '4096', '-smp', '2', '-vga', 'std', '-display', 'none', '-nic', 'none',
               '-drive', f'if=pflash,format=raw,readonly=on,file={code}',
               '-drive', f'if=pflash,format=raw,file={temp}/vars.fd',
               '-drive', f'file={control},format=raw,if=virtio',
               '-serial', 'stdio', '-monitor', 'none',
               '-qmp', f'unix:{temp}/qmp,server=on,wait=off']
        if a.transport == 'virtio':
            cmd += ['-drive', f'file={disk},format=raw,if=virtio,snapshot=on']
        else:
            controller = ['-device', 'qemu-xhci,id=usb'] if a.transport == 'usb3' else ['-device', 'ich9-usb-ehci1,id=usb']
            cmd += controller + ['-drive', f'file={disk},format=raw,if=none,id=stick,snapshot=on',
                                 '-device', 'usb-storage,bus=usb.0,drive=stick,id=bootusb']
        if a.pointer_test:
            cmd += ['-device', 'usb-tablet,bus=usb.0']
        result['command'] = cmd
        serial = evidence/'serial.log'
        with (evidence/'host.log').open('w') as host, serial.open('wb') as log:
            vm = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=host)
            def reader():
                while True:
                    data = os.read(vm.stdout.fileno(), 8192)
                    if not data:
                        break
                    log.write(data)
                    log.flush()
            thread = threading.Thread(target=reader, daemon=True)
            thread.start()
            monitor = None
            def wait_for(token, timeout=60):
                deadline = time.monotonic()+timeout
                while time.monotonic() < deadline and vm.poll() is None:
                    if token in serial.read_bytes():
                        return
                    time.sleep(0.1)
                raise RuntimeError('Timed out waiting for '+repr(token))
            try:
                deadline = time.monotonic()+15
                while not (temp/'qmp').exists() and vm.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.1)
                monitor = QMP(temp/'qmp')
                if not a.default_menu:
                    wait_for(b'COMOS-W Live UEFI', 30)
                    vm.stdin.write(b'c'); vm.stdin.flush()
                    wait_for(b'grub>')
                    commands = [
                        'search --file --set=root /bzImage',
                        'linux /bzImage ro console=tty0 console=ttyS0,115200n8 comos.boot=ram comos.graph_diagnostics=serial comos.graph_client='+a.client,
                        'initrd /comos-w-ram.cpio.gz', 'boot']
                    for command in commands:
                        vm.stdin.write((command+'\n').encode()); vm.stdin.flush()
                        time.sleep(0.5)
                    wait_for(b'GRAPH: stage=session starting Weston and ', a.timeout)
                    time.sleep(5)
                else:
                    time.sleep(min(a.timeout, 45))
                monitor.call('screendump', {'filename':str(evidence/'screen.ppm')})
                if a.pointer_test:
                    with (evidence/'screen.ppm').open('rb') as f:
                        if f.readline().strip() != b'P6':
                            raise RuntimeError('Unexpected screenshot format')
                        width, height = map(int, f.readline().split())
                    monitor.call('input-send-event', {'events':[
                        {'type':'abs','data':{'axis':'x','value':40*32767//width}},
                        {'type':'abs','data':{'axis':'y','value':10*32767//height}}]})
                    # Allow the compositor to deliver pointer enter/focus before
                    # pressing; an initial click can be consumed for activation.
                    time.sleep(0.5)
                    monitor.call('input-send-event', {'events':[{'type':'btn','data':{'button':'left','down':True}}]})
                    time.sleep(0.2)
                    monitor.call('input-send-event', {'events':[{'type':'btn','data':{'button':'left','down':False}}]})
                    time.sleep(1)
                    monitor.call('screendump', {'filename':str(evidence/'mouse-menu.ppm')})
                    monitor.call('human-monitor-command', {'command-line':'sendkey esc'})
                    time.sleep(0.5)
                    result['pointer_click_injected'] = True
                if a.action != 'none':
                    indexes = {'exit-console': 2, 'restart-workspace': 3, 'reboot': 4, 'poweroff': 5}
                    def key(name):
                        monitor.call('human-monitor-command', {'command-line': 'sendkey '+name})
                        time.sleep(0.3)
                    key('f1')
                    for _ in range(indexes[a.action]):
                        key('down')
                    key('ret')
                    key('y')
                    code = {'exit-console': 41, 'restart-workspace': 40, 'reboot': 42, 'poweroff': 43}[a.action]
                    wait_for(('session exit='+str(code)).encode(), 30)
                    result['ui_lifecycle_code'] = code
                    if a.action == 'poweroff':
                        vm.wait(timeout=45)
                        result['power_validation'] = 'guest poweroff; QEMU exited'
                    elif a.action == 'reboot':
                        wait_for(b'Restarting system', 45)
                        time.sleep(45)
                        monitor.call('screendump', {'filename':str(evidence/'after-reboot.ppm')})
                        result['power_validation'] = 'guest reboot; next boot screenshot awaiting inspection'
                    else:
                        time.sleep(5)
                        monitor.call('screendump', {'filename':str(evidence/'after-action.ppm')})
                if a.transport != 'virtio' and a.action == 'none':
                    monitor.call('device_del', {'id':'bootusb'})
                    time.sleep(5)
                    monitor.call('screendump', {'filename':str(evidence/'after-usb-removal.ppm')})
                    result['virtual_usb_detached_after_boot'] = True
                if a.client == 'reference':
                    monitor.call('human-monitor-command', {'command-line':'sendkey esc'})
                    wait_for(b'session exit=0', 20)
                    wait_for(b'returning to authenticated tty2', 20)
                    time.sleep(2)
                    monitor.call('screendump', {'filename':str(evidence/'reference-exit-console.ppm')})
                    result['reference_keyboard_exit_to_console'] = True
                data = serial.read_bytes()
                result['session_started'] = b'GRAPH: stage=session starting Weston and ' in data
                result['kernel_panic'] = b'Kernel panic' in data
                result['graph_failure'] = b'GRAPH-SESSION: FAIL' in data or b'GRAPH: stage=drm FAIL' in data
                result['presentation'] = 'screenshots awaiting visual inspection'
            except Exception as e:
                result['error'] = str(e)
            finally:
                if monitor:
                    try:
                        monitor.call('quit')
                    except (OSError, ValueError, RuntimeError):
                        pass
                    monitor.close()
                try:
                    vm.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    vm.kill(); vm.wait()
                thread.join(timeout=5)
                result['vm_exit_code'] = vm.returncode
        result['control_disk_unchanged'] = sha(control) == control_before
        result['image_unchanged'] = sha(disk) == result['image_sha256']
    result['elapsed_seconds'] = round(time.monotonic()-started, 3)
    (evidence/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))
    return int(bool(result.get('error')) or not result['control_disk_unchanged'] or not result['image_unchanged']
               or result.get('kernel_panic', False) or result.get('graph_failure', False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--images', type=Path, required=True)
    p.add_argument('--evidence-dir', type=Path, required=True)
    p.add_argument('--client', choices=['sis-graph','reference'], default='sis-graph')
    p.add_argument('--transport', choices=['virtio','usb2','usb3'], default='usb3')
    p.add_argument('--default-menu', action='store_true')
    p.add_argument('--pointer-test', action='store_true')
    p.add_argument('--action', choices=['none','exit-console','restart-workspace','reboot','poweroff'], default='none')
    p.add_argument('--timeout', type=int, default=120)
    a = p.parse_args()
    if a.default_menu and a.client != 'sis-graph':
        p.error('Default menu launches SIS-GRAPH')
    if a.action != 'none' and (a.client != 'sis-graph' or a.default_menu):
        p.error('UI actions require SIS-GRAPH diagnostic trial')
    if a.pointer_test and (a.client != 'sis-graph' or a.default_menu or a.transport == 'virtio'):
        p.error('Pointer test requires SIS-GRAPH USB diagnostic trial')
    raise SystemExit(trial(a))

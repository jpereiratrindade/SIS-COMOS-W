#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Real QEMU/KVM runtime verification for COMOS-W operational foundation.

Uses disposable temporary data disks in TemporaryDirectory(); NEVER touches or
overwrites output/qemu-x86_64-comos-w/images/comos-w-data.ext4.
"""
import json
import os
import pty
import select
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IMAGES = ROOT / 'output/qemu-x86_64-comos-w/images'
BZIMAGE = IMAGES / 'bzImage'
ROOTFS = IMAGES / 'rootfs.ext4'
CONTRACT_CHECK = ROOT / 'build/comos-contract-check'


def make_data_disk(path: Path, label: str = 'COMOS_W_DATA', marker: str | None = 'COMOS_W_DATA_V1\n',
                   ws_mode: int | None = None):
    with tempfile.TemporaryDirectory() as stage_dir:
        stage = Path(stage_dir)
        os.chmod(stage, 0o755)
        if marker is not None:
            (stage / '.comos-w-layout').write_text(marker, encoding='ascii')
            os.chmod(stage / '.comos-w-layout', 0o644)
        if ws_mode is not None:
            ws = stage / 'workstation'
            ws.mkdir(mode=ws_mode)
            os.chmod(ws, ws_mode)
        with open(path, 'wb') as f:
            f.truncate(64 * 1024 * 1024)
        subprocess.run(
            ['mkfs.ext4', '-q', '-F', '-m', '0', '-L', label, '-E', 'root_owner=0:0', '-d', str(stage), str(path)],
            check=True,
        )


class QemuSession:
    def __init__(self, data_disk: Path | None):
        self.data_disk = data_disk
        self.master_fd = None
        self.proc = None
        self.buf = bytearray()

    def __enter__(self):
        master, slave = pty.openpty()
        self.master_fd = master
        accel = 'kvm' if os.access('/dev/kvm', os.R_OK | os.W_OK) else 'tcg'
        cmd = [
            'qemu-system-x86_64',
            '-accel', accel,
            '-m', '1024',
            '-smp', '2',
            '-vga', 'std',
            '-display', 'none',
            '-no-reboot',
            '-nic', 'none',
            '-serial', 'stdio',
            '-kernel', str(BZIMAGE),
            '-append', 'rootwait root=/dev/vda console=ttyS0 ro',
            '-drive', f'file={ROOTFS},format=raw,if=virtio,snapshot=on',
        ]
        if self.data_disk is not None:
            cmd += ['-drive', f'file={self.data_disk},format=raw,if=virtio,snapshot=off']
        self.proc = subprocess.Popen(
            cmd,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        if self.master_fd is not None:
            os.close(self.master_fd)

    def read_until(self, needle: bytes, timeout: float = 40.0) -> str:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            idx = self.buf.find(needle)
            if idx != -1:
                end = idx + len(needle)
                out = bytes(self.buf[:end])
                del self.buf[:end]
                return out.decode('utf-8', errors='replace')
            r, _, _ = select.select([self.master_fd], [], [], 0.25)
            if r:
                try:
                    chunk = os.read(self.master_fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                self.buf.extend(chunk)
                continue
            if self.proc.poll() is not None:
                break
        raise AssertionError(f'Timed out waiting for {needle!r}; tail={self.buf[-800:].decode("utf-8", "replace")}')

    def login_root(self):
        self.read_until(b'login:', timeout=45.0)
        os.write(self.master_fd, b'root\n')
        self.read_until(b'# ', timeout=15.0)

    def run_cmd(self, cmd: str, timeout: float = 15.0) -> str:
        tag = str(int(time.monotonic() * 1000000))
        marker = f'__DONE_{tag}__'
        payload = f'{cmd}; echo "__DONE_"{tag}"__:$?"\n'.encode('utf-8')
        os.write(self.master_fd, payload)
        out = self.read_until(marker.encode('utf-8') + b':', timeout=timeout)
        self.read_until(b'# ', timeout=10.0)
        return out.replace('\r\n', '\n')

    def poweroff(self):
        os.write(self.master_fd, b'sync; poweroff\n')
        rc = self.proc.wait(timeout=20)
        if rc != 0:
            raise AssertionError(f'QEMU exited with {rc}')


@unittest.skipUnless(
    BZIMAGE.is_file() and ROOTFS.is_file() and shutil.which('qemu-system-x86_64') and shutil.which('mkfs.ext4'),
    'QEMU images or host tools unavailable',
)
class VMFoundationTests(unittest.TestCase):
    def test_01_happy_path_persistence_and_uid1000_seat(self):
        with tempfile.TemporaryDirectory() as tmp:
            disk = Path(tmp) / 'data.ext4'
            make_data_disk(disk)

            # Boot #1: verify mounts, READY storage/identity, UID 1000 GUI, save notes.
            with QemuSession(disk) as vm:
                vm.login_root()
                mounts = vm.run_cmd('cat /proc/mounts')
                self.assertIn('/dev/root / ext4 ro', mounts)
                self.assertIn('/dev/vdb /data ext4 rw,nosuid,nodev,noexec', mounts)

                st = vm.run_cmd('cat /run/comos/storage.state')
                self.assertIn('SCHEMA=comos.storage.state.v1', st)
                self.assertIn('STATE=READY', st)
                self.assertIn('CAUSE=verified-persistent-ext4', st)

                id1_out = vm.run_cmd('cat /run/comos/identity.state')
                self.assertIn('SCHEMA=comos.identity.state.v1', id1_out)
                self.assertIn('STATE=READY', id1_out)
                self.assertIn('SCOPE=persistent', id1_out)
                node_id_1 = next(
                    line.split('=', 1)[1].strip()
                    for line in id1_out.splitlines()
                    if line.startswith('NODE_ID=')
                )
                self.assertEqual(len(node_id_1), 32)

                # Verify Rust contract validator agrees if compiled on host
                if CONTRACT_CHECK.is_file():
                    st_keys = ('SCHEMA=', 'STATE=', 'CAUSE=', 'PROFILE=', 'DEVICE=', 'PARTUUID=', 'FS_UUID=', 'MOUNT_OPTS=')
                    id_keys = ('SCHEMA=', 'STATE=', 'SCOPE=', 'NODE_ID=', 'CAUSE=')
                    st_clean = '\n'.join(l.strip() for l in st.splitlines() if l.strip().startswith(st_keys)) + '\n'
                    id_clean = '\n'.join(l.strip() for l in id1_out.splitlines() if l.strip().startswith(id_keys)) + '\n'
                    st_file = Path(tmp) / 'storage.state'
                    id_file = Path(tmp) / 'identity.state'
                    st_file.write_text(st_clean)
                    id_file.write_text(id_clean)
                    subprocess.run([str(CONTRACT_CHECK), 'storage-state', str(st_file)], check=True)
                    subprocess.run([str(CONTRACT_CHECK), 'identity-state', str(id_file)], check=True)

                # Wait briefly for tty1 comos-w-ui to appear and verify UID 1000
                gui_ok = False
                for _ in range(15):
                    ps_out = vm.run_cmd('ps | grep comos-w-ui | grep -v grep')
                    if 'comosw' in ps_out and 'comos-w-ui' in ps_out:
                        gui_ok = True
                        break
                    time.sleep(0.5)
                self.assertTrue(gui_ok, 'comos-w-ui did not start as comosw (UID 1000)')

                inspect_out = vm.run_cmd('comos-w --inspect /local/memory')
                self.assertIn('"physical_bytes"', inspect_out)

                # Save notes and test exec refusal via native_bridge.py as UID 1000
                bridge_hex = (
                    '{"op":"load"}\n'
                    '{"op":"save","notes":{"research":"vm-persist-ok","hypotheses":"no-exec"}}\n'
                    '{"op":"exec","command":"id"}\n'
                ).encode('utf-8').hex()
                bridge_out = vm.run_cmd(
                    f'python3 -c "import sys;sys.stdout.write(bytes.fromhex(\'{bridge_hex}\').decode())" | '
                    'su -s /bin/sh -c \'HOME=/data/workstation XDG_STATE_HOME=/data/workstation/.local/state '
                    'python3 -B /usr/lib/comos-w/native_bridge.py\' comosw'
                )
                self.assertIn('"result":"saved"', bridge_out)
                self.assertIn('"ok":false', bridge_out)

                vm.poweroff()

            # Boot #2: verify exact same NODE_ID and persisted notes.
            with QemuSession(disk) as vm:
                vm.login_root()
                id2_out = vm.run_cmd('cat /run/comos/identity.state')
                node_id_2 = next(
                    line.split('=', 1)[1].strip()
                    for line in id2_out.splitlines()
                    if line.startswith('NODE_ID=')
                )
                self.assertEqual(node_id_1, node_id_2)

                load_hex = '{"op":"load"}\n'.encode('utf-8').hex()
                load_out = vm.run_cmd(
                    f'python3 -c "import sys;sys.stdout.write(bytes.fromhex(\'{load_hex}\').decode())" | '
                    'su -s /bin/sh -c \'HOME=/data/workstation XDG_STATE_HOME=/data/workstation/.local/state '
                    'python3 -B /usr/lib/comos-w/native_bridge.py\' comosw'
                )
                self.assertIn('vm-persist-ok', load_out)
                vm.poweroff()

    def test_02_absent_disk_fails_closed(self):
        with QemuSession(None) as vm:
            vm.login_root()
            st = vm.run_cmd('cat /run/comos/storage.state')
            self.assertIn('STATE=UNAVAILABLE', st)
            self.assertIn('CAUSE=absent-device', st)
            id_out = vm.run_cmd('cat /run/comos/identity.state')
            self.assertIn('STATE=UNAVAILABLE', id_out)
            mp = vm.run_cmd('mountpoint -q /data; echo RC=$?')
            self.assertIn('RC=1', mp)
            ps_out = vm.run_cmd('ps | grep comos-w-ui | grep -v grep; echo RC=$?')
            self.assertIn('RC=1', ps_out)
            vm.poweroff()

    def test_03_invalid_marker_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            disk = Path(tmp) / 'bad_marker.ext4'
            make_data_disk(disk, marker='WRONG_MARKER\n')
            with QemuSession(disk) as vm:
                vm.login_root()
                st = vm.run_cmd('cat /run/comos/storage.state')
                self.assertIn('STATE=UNAVAILABLE', st)
                self.assertIn('CAUSE=marker-invalid', st)
                mp = vm.run_cmd('mountpoint -q /data; echo RC=$?')
                self.assertIn('RC=1', mp)
                vm.poweroff()

    def test_04_wrong_label_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            disk = Path(tmp) / 'bad_label.ext4'
            make_data_disk(disk, label='OTHER_LABEL')
            with QemuSession(disk) as vm:
                vm.login_root()
                st = vm.run_cmd('cat /run/comos/storage.state')
                self.assertIn('STATE=UNAVAILABLE', st)
                self.assertIn('CAUSE=fs-or-label-mismatch', st)
                mp = vm.run_cmd('mountpoint -q /data; echo RC=$?')
                self.assertIn('RC=1', mp)
                vm.poweroff()

    def test_05_bad_workstation_perms_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            disk = Path(tmp) / 'bad_perms.ext4'
            make_data_disk(disk, ws_mode=0o755)
            with QemuSession(disk) as vm:
                vm.login_root()
                st = vm.run_cmd('cat /run/comos/storage.state')
                self.assertIn('STATE=UNAVAILABLE', st)
                self.assertIn('CAUSE=workstation-dir-invalid', st)
                mp = vm.run_cmd('mountpoint -q /data; echo RC=$?')
                self.assertIn('RC=1', mp)
                vm.poweroff()


if __name__ == '__main__':
    unittest.main(verbosity=2)

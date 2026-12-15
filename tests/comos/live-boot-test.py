#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Host unit tests. No devices, root, QEMU or Buildroot needed."""
import gzip
import importlib.util
import os
import stat
import struct
import subprocess
import tempfile
import unittest
import uuid
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT/path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pack = load('pack', 'board/comos-w-live/build-ram-initramfs.py')
verify = load('verify', 'tests/comos/live-image-verify.py')
config = load('config', 'tests/comos/live-boot-config-test.py')
ROOT_UUID = 'a6245a64-2dac-4071-9602-03e017eee806'
DATA_UUID = '46b4c1e1-3dac-41c1-9602-03e017eee807'


def make_gpt(path):
    last = 255
    table = bytearray(128*128)
    parts = [(34, 70), (71, 150), (151, 220)]
    types = ['c12a7328-f81f-11d2-ba4b-00a0c93ec93b',
             '4f68bce3-e8cd-4db1-96e7-fbcaf984b709', '0fc63daf-8483-4772-8e79-3d69d8477de4']
    for i, ((start, end), typ, uid) in enumerate(zip(parts, types, [str(uuid.uuid4()), ROOT_UUID, DATA_UUID])):
        struct.pack_into('<16s16sQQ', table, i*128, uuid.UUID(typ).bytes_le, uuid.UUID(uid).bytes_le, start, end)
    diskid = uuid.uuid4().bytes_le
    def header(lba, alt, tbl):
        b = bytearray(512)
        struct.pack_into('<8sIIIIQQQQ16sQIII', b, 0, b'EFI PART', 0x10000, 92, 0, 0,
                         lba, alt, 34, 222, diskid, tbl, 128, 128, zlib.crc32(table))
        struct.pack_into('<I', b, 16, zlib.crc32(b[:92]))
        return b
    disk = bytearray(256*512)
    disk[450] = 0xee
    disk[510:512] = b'\x55\xaa'
    disk[512:1024] = header(1, last, 2)
    disk[1024:34*512] = table
    disk[223*512:255*512] = table
    disk[255*512:] = header(last, 1, 223)
    path.write_bytes(disk)


class BootTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)

    def grub(self):
        return (ROOT/'board/comos-w-live/grub-efi.cfg.in').read_text().replace('@ROOT_PARTUUID@', ROOT_UUID).replace('@DATA_PARTUUID@', DATA_UUID)

    def test_grub_policy(self):
        verify.grub_policy(self.grub(), ROOT_UUID, DATA_UUID)

    def test_serial_rejected_on_physical_default(self):
        with self.assertRaises(ValueError):
            verify.grub_policy(self.grub().replace('console=tty0 nomodeset', 'console=tty0 console=ttyS0,115200n8 nomodeset', 1), ROOT_UUID, DATA_UUID)

    def test_persistence_rejected_on_ram(self):
        with self.assertRaises(ValueError):
            verify.grub_policy(self.grub().replace('comos.boot=ram', f'comos.boot=ram comos.data_partuuid={DATA_UUID}', 1), ROOT_UUID, DATA_UUID)

    def test_missing_initrd_rejected(self):
        with self.assertRaises(ValueError):
            verify.grub_policy(self.grub().replace('initrd /comos-w-ram.cpio.gz', '', 1), ROOT_UUID, DATA_UUID)

    def test_gpt_both_copies(self):
        p = self.d/'disk.img'; make_gpt(p)
        self.assertEqual(verify.partitions(p)[1][1], ROOT_UUID)

    def test_bad_secondary_gpt(self):
        p = self.d/'disk.img'; make_gpt(p)
        with p.open('r+b') as f:
            f.seek(-512, os.SEEK_END); f.write(b'broken!!')
        with self.assertRaises(ValueError):
            verify.partitions(p)

    def test_gpt_larger_media_requires_relocation(self):
        p = self.d/'disk.img'; make_gpt(p)
        with p.open('r+b') as f:
            f.truncate(p.stat().st_size + 512*100)
        with self.assertRaises(ValueError):
            verify.partitions(p)

    def test_partition_bytes(self):
        p = self.d/'disk.img'; make_gpt(p)
        src = self.d/'payload'; src.write_bytes(b'abc')
        part = verify.partitions(p)[1]
        with p.open('r+b') as f:
            f.seek(part[2]*512); f.write(b'abc')
        verify.compare_partition(p, part, src)
        src.write_bytes(b'abd')
        with self.assertRaises(ValueError):
            verify.compare_partition(p, part, src)

    def test_effective_config_requires_builtin(self):
        p = self.d/'config'; p.write_text('CONFIG_USB=y\nCONFIG_EXT4_FS=m\n')
        with self.assertRaises(SystemExit):
            config.require(p, ('USB', 'EXT4_FS'))
        p.write_text('CONFIG_USB=y\nCONFIG_EXT4_FS=y\n')
        config.require(p, ('USB', 'EXT4_FS'))

    def test_target_absolute_symlink_not_host(self):
        (self.d/'usr/bin').mkdir(parents=True)
        (self.d/'usr/bin/busybox').write_bytes(b'target')
        (self.d/'bin').symlink_to('/usr/bin')
        self.assertEqual(pack.target_path(self.d, '/bin/busybox').read_bytes(), b'target')
        (self.d/'usr/bin/bad').symlink_to('../../../etc/passwd')
        with self.assertRaises(ValueError):
            pack.target_path(self.d, '/bin/bad')

    def test_newc_roundtrip(self):
        src = self.d/'input'; src.write_bytes(b'abcde')
        p = self.d/'initramfs.gz'
        with gzip.open(p, 'wb') as f:
            writer = pack.Newc(f)
            writer.entry('/dev', stat.S_IFDIR | 0o755)
            writer.entry('/newroot', stat.S_IFDIR | 0o755)
            writer.entry('/bin', stat.S_IFDIR | 0o755)
            writer.entry('/init', stat.S_IFREG | 0o755, src)
            writer.entry('/bin/busybox', stat.S_IFREG | 0o755, src)
            writer.entry('/dev/console', stat.S_IFCHR | 0o600, rmajor=5, rminor=1)
            writer.entry('/rootfs.ext4', stat.S_IFREG | 0o400, src)
            writer.entry('TRAILER!!!')
        archive = gzip.decompress(p.read_bytes())
        # Independent reader: GNU cpio verifies archive format and payload.
        out = subprocess.check_output(['cpio', '-i', '--quiet', '--to-stdout', 'rootfs.ext4'], input=archive, stderr=subprocess.PIPE)
        self.assertEqual(out, b'abcde')
        listing = subprocess.check_output(['cpio', '-it', '--quiet'], input=archive, stderr=subprocess.PIPE)
        self.assertIn(b'dev/console', listing)
        verify.verify_ram_payload(p, src)
        src.write_bytes(b'abcdf')
        with self.assertRaises(ValueError):
            verify.verify_ram_payload(p, src)


if __name__ == '__main__':
    unittest.main(verbosity=2)

#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Read-only final-image gate: GPT copies, partitions, FAT files and GRUB policy."""
import argparse
import gzip
import hashlib
import re
import struct
import subprocess
import tempfile
import uuid
import zlib
from pathlib import Path

SECTOR = 512


def need(ok, message):
    if not ok:
        raise ValueError(message)


def gpt_header(f, lba, last):
    f.seek(lba * SECTOR)
    raw = f.read(SECTOR)
    need(raw[:8] == b'EFI PART', 'missing GPT signature')
    size, crc = struct.unpack_from('<II', raw, 12)
    need(92 <= size <= SECTOR, 'invalid GPT header size')
    checked = bytearray(raw[:size]); checked[16:20] = b'\0' * 4
    need(zlib.crc32(checked) == crc, 'GPT header CRC mismatch')
    current, alternate, first, end = struct.unpack_from('<QQQQ', raw, 24)
    need(current == lba and alternate == (last if lba == 1 else 1), 'GPT header placement mismatch')
    need(2 <= first <= end < last, 'GPT usable LBA range invalid')
    table, count, entry_size, table_crc = struct.unpack_from('<QIII', raw, 72)
    need(1 <= count <= 4096 and 128 <= entry_size <= 1024 and entry_size % 8 == 0, 'invalid GPT entry format')
    table_sectors = (count * entry_size + SECTOR - 1) // SECTOR
    if lba == 1:
        need(2 <= table and table + table_sectors <= first, 'primary table overlaps usable space')
    else:
        need(end < table and table + table_sectors <= last, 'secondary table overlaps usable space')
    f.seek(table * SECTOR); entries = f.read(count * entry_size)
    need(len(entries) == count * entry_size and zlib.crc32(entries) == table_crc, 'GPT entry CRC mismatch')
    return raw[56:72], first, end, entries, entry_size


def partitions(disk):
    size = disk.stat().st_size
    need(size % SECTOR == 0 and size >= 68 * SECTOR, 'invalid disk image size')
    last = size // SECTOR - 1
    with disk.open('rb') as f:
        mbr = f.read(SECTOR)
        need(mbr[510:512] == b'\x55\xaa' and any(mbr[450 + n * 16] == 0xee for n in range(4)), 'missing protective MBR')
        primary = gpt_header(f, 1, last)
        backup = gpt_header(f, last, last)
    need(primary == backup, 'primary and secondary GPT disagree')
    _, first, end, entries, width = primary
    parts = []
    for i in range(0, len(entries), width):
        e = entries[i:i+width]
        if e[:16] == b'\0' * 16:
            continue
        start, stop = struct.unpack_from('<QQ', e, 32)
        need(first <= start <= stop <= end, 'invalid partition range')
        parts.append((str(uuid.UUID(bytes_le=e[:16])), str(uuid.UUID(bytes_le=e[16:32])), start, stop))
    parts.sort(key=lambda p: p[2])
    need(len(parts) == 3 and len({p[1] for p in parts}) == 3, 'expected three distinct partitions')
    need(all(a[3] < b[2] for a, b in zip(parts, parts[1:])), 'overlapping GPT partitions')
    return parts


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def compare_partition(disk, part, source):
    remaining = source.stat().st_size
    need(remaining <= (part[3]-part[2]+1)*SECTOR, 'partition too small')
    with disk.open('rb') as f, source.open('rb') as expected:
        f.seek(part[2]*SECTOR)
        while remaining:
            n = min(1024*1024, remaining)
            need(f.read(n) == expected.read(n), f'partition does not match {source.name}')
            remaining -= n


def grub_policy(text, root, data, profile='qt-live'):
    need(profile in ('graph', 'qt-live'), 'unknown image profile')
    need('@ROOT_PARTUUID@' not in text and '@DATA_PARTUUID@' not in text, 'unresolved GRUB token')
    blocks = re.findall(r'menuentry "([^"]+)"\s*\{([^}]+)\}', text)
    default = '1' if profile == 'graph' else '0'
    need(len(blocks) == 6 and f'set default="{default}"' in text, 'unexpected GRUB menu/default for profile')
    for i, (name, body) in enumerate(blocks):
        linux = next((l.split() for l in body.splitlines() if l.strip().startswith('linux ')), [])
        need(linux[:2] == ['linux', '/bzImage'] and 'ro' in linux, f'{name}: unsafe linux line')
        need(('nomodeset' in linux) == (i != 1), f'{name}: wrong graphics profile')
        need(('comos.seat=console' in linux) == (i in (2, 5)), f'{name}: wrong seat mode')
        need(any(x.startswith('console=ttyS0') for x in linux) == (i == 5), f'{name}: serial policy')
        need(('console=tty0' in linux) == (i != 5), f'{name}: local console policy')
        if i in (0, 1, 2, 5):
            need('comos.boot=ram' in linux and 'initrd /comos-w-ram.cpio.gz' in body and not any(x.startswith('root=') for x in linux), f'{name}: RAM boot invalid')
        else:
            need('comos.boot=usb' in linux and f'root=PARTUUID={root}' in linux and 'rootwait' in linux and 'rootflags=noload' in linux and 'initrd ' not in body, f'{name}: USB boot invalid')
        explicit = [x for x in linux if x.startswith('comos.data_partuuid=')]
        need(explicit == ([f'comos.data_partuuid={data}'] if i == 4 else []), f'{name}: persistence policy')


def verify_ram_payload(archive, rootfs):
    # Independently decode the newc stream; hash the embedded filesystem without
    # extracting files, executing the archive, or allocating 512 MiB in Python.
    names = set()
    root_hash = None
    with gzip.open(archive, 'rb') as f:
        while True:
            h = f.read(110)
            need(len(h) == 110 and h[:6] == b'070701', 'invalid initramfs newc header')
            fields = [int(h[i:i+8], 16) for i in range(6, 110, 8)]
            size, nlen = fields[6], fields[11]
            need(1 <= nlen <= 4096, 'invalid initramfs name length')
            raw = f.read(nlen)
            need(len(raw) == nlen and raw.endswith(b'\0'), 'truncated initramfs name')
            name = raw[:-1].decode()
            need(name not in names and not name.startswith('/') and '..' not in name.split('/'), 'invalid/duplicate initramfs path')
            names.add(name)
            need(len(f.read(-(110+nlen)%4)) == -(110+nlen)%4, 'truncated newc padding')
            if name == 'TRAILER!!!':
                need(size == 0, 'invalid newc trailer')
                need(not f.read(1), 'unexpected trailing initramfs data')
                break
            digest = hashlib.sha256() if name == 'rootfs.ext4' else None
            if digest:
                need(size == rootfs.stat().st_size, 'embedded rootfs size differs')
            while size:
                chunk = f.read(min(size, 1024*1024))
                need(bool(chunk), 'truncated initramfs payload')
                if digest:
                    digest.update(chunk)
                size -= len(chunk)
            if digest:
                root_hash = digest.hexdigest()
            need(len(f.read(-fields[6]%4)) == -fields[6]%4, 'truncated payload padding')
    need({'init', 'bin/busybox', 'dev/console', 'newroot', 'rootfs.ext4'} <= names, 'missing early userspace payload')
    need(root_hash == sha(rootfs), 'embedded rootfs bytes differ')


def verify(images, profile=None):
    marker = images / 'COMOS-W-LIVE-PROFILE.txt'
    detected = marker.read_text().strip() if marker.is_file() else 'qt-live'
    if profile is not None:
        need(marker.is_file() and detected == profile, 'missing or mismatched image profile marker')
    need(detected in ('graph', 'qt-live'), 'unknown image profile')
    disk = images / 'disk.img'
    esp, root, data = partitions(disk)
    need([p[0] for p in (esp, root, data)] == ['c12a7328-f81f-11d2-ba4b-00a0c93ec93b', '4f68bce3-e8cd-4db1-96e7-fbcaf984b709', '0fc63daf-8483-4772-8e79-3d69d8477de4'], 'wrong GPT partition types')
    ids = dict(l.split('=', 1) for l in (images/'LIVE-PARTUUIDS.txt').read_text().splitlines())
    need(ids == {'ROOT_PARTUUID': root[1], 'DATA_PARTUUID': data[1]}, 'PARTUUID manifest mismatch')
    compare_partition(disk, root, images/'rootfs.ext4')
    compare_partition(disk, data, images/'comos-w-live-data.ext4')
    verify_ram_payload(images/'comos-w-ram.cpio.gz', images/'rootfs.ext4')
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        for path in ('EFI/BOOT/grub.cfg', 'EFI/BOOT/BOOTX64.EFI', 'bzImage', 'comos-w-ram.cpio.gz'):
            local = temp / Path(path).name
            subprocess.run(['mcopy', '-i', f'{disk}@@{esp[2]*SECTOR}', f'::/{path}', str(local)], check=True)
            need(local.stat().st_size > 0, f'empty ESP file: {path}')
            if path in ('bzImage', 'comos-w-ram.cpio.gz'):
                need(sha(local) == sha(images/path), f'ESP payload mismatch: {path}')
        grub_policy((temp/'grub.cfg').read_text(), root[1], data[1], detected)
    print('PASS: final disk GPT, root/data bytes, EFI payloads and GRUB policy')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('images', type=Path)
    p.add_argument('--profile', choices=['graph', 'qt-live'])
    a = p.parse_args()
    verify(a.images.resolve(), a.profile)

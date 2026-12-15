#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack an external Linux newc initramfs, using the target's BusyBox + ELF runtime.

The final, fakeroot-produced EXT4 is embedded byte-for-byte; no rootfs metadata
is reconstructed from TARGET_DIR. No host binaries are placed in the archive.
"""
import argparse
import filecmp
import gzip
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path, PurePosixPath


def target_path(root, logical):
    """Resolve target symlinks, including absolute links, without escaping root."""
    todo = list(PurePosixPath(logical).parts[1:])
    parts = []
    hops = 0
    while todo:
        item = todo.pop(0)
        if item == '..':
            if not parts:
                raise ValueError(f'path escapes target: {logical}')
            parts.pop()
            continue
        if item == '.':
            continue
        p = root.joinpath(*parts, item)
        if p.is_symlink():
            hops += 1
            if hops > 40:
                raise ValueError(f'symlink loop: {logical}')
            link = PurePosixPath(os.readlink(p))
            if link.is_absolute():
                parts = []
                todo = list(link.parts[1:]) + todo
            else:
                todo = list(link.parts) + todo
        else:
            parts.append(item)
    p = root.joinpath(*parts)
    if not p.is_file():
        raise FileNotFoundError(logical)
    return p


def elf_files(root):
    busybox = target_path(root, '/bin/busybox')
    files = {'/bin/busybox': busybox}
    pending = [busybox]
    seen = set()

    def register(key, src):
        if key in files:
            if files[key] != src and not filecmp.cmp(files[key], src, shallow=False):
                raise ValueError(f'conflicting ELF dependency: {key}')
        else:
            files[key] = src

    dirs = ('/lib', '/lib64', '/usr/lib', '/usr/lib64')
    while pending:
        p = pending.pop()
        if p in seen:
            continue
        seen.add(p)
        info = subprocess.check_output(['readelf', '-W', '-l', '-d', str(p)],
                                       text=True, env={**os.environ, 'LC_ALL': 'C'})
        for interp in re.findall(r'Requesting program interpreter: ([^\]]+)\]', info):
            if not interp.startswith('/'):
                raise ValueError('ELF interpreter must be absolute')
            src = target_path(root, interp)
            register(interp, src)
            pending.append(src)
        for lib in re.findall(r'\(NEEDED\).*?\[([^\]]+)\]', info):
            if '/' in lib:
                raise ValueError(f'unsupported library path: {lib}')
            for d in dirs:
                try:
                    src = target_path(root, f'{d}/{lib}')
                except FileNotFoundError:
                    continue
                break
            else:
                raise ValueError(f'target library not found: {lib}')
            # Initial /init interpreter has no LD_LIBRARY_PATH yet; include
            # both common x86_64 loader locations (few small runtime files).
            for d in ('/lib', '/lib64'):
                key = f'{d}/{lib}'
                register(key, src)
            pending.append(src)
    return files


class Newc:
    def __init__(self, out):
        self.out = out
        self.ino = 0

    def entry(self, name, mode=0, src=None, rmajor=0, rminor=0):
        self.ino += 1
        n = name.lstrip('/').encode() + b'\0'
        size = src.stat().st_size if src else 0
        if size >= 2**32:
            raise ValueError('newc entry too large')
        fields = (self.ino, mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1,
                  0, size, 0, 0, rmajor, rminor, len(n), 0)
        header = b'070701' + b''.join(f'{x:08x}'.encode() for x in fields)
        self.out.write(header + n + b'\0' * (-(len(header) + len(n)) % 4))
        if src:
            with src.open('rb') as f:
                shutil.copyfileobj(f, self.out, 1024 * 1024)
        self.out.write(b'\0' * (-size % 4))


def build(target, rootfs, init, output):
    files = elf_files(target.resolve())
    files.update({'/init': init, '/rootfs.ext4': rootfs})
    dirs = {'/dev', '/newroot'}
    for name in files:
        dirs.update(str(p) for p in PurePosixPath(name).parents if str(p) != '/')
    fd, tmp = tempfile.mkstemp(prefix='.ram-cpio-', dir=output.parent)
    try:
        with os.fdopen(fd, 'wb') as raw, gzip.GzipFile(filename='', mode='wb',
                                                    fileobj=raw, mtime=0, compresslevel=6) as gz:
            cpio = Newc(gz)
            for d in sorted(dirs, key=lambda x: (x.count('/'), x)):
                cpio.entry(d, stat.S_IFDIR | 0o755)
            cpio.entry('/dev/console', stat.S_IFCHR | 0o600, rmajor=5, rminor=1)
            cpio.entry('/dev/null', stat.S_IFCHR | 0o666, rmajor=1, rminor=3)
            for name, src in sorted(files.items()):
                cpio.entry(name, stat.S_IFREG | (0o400 if name == '/rootfs.ext4' else 0o755), src)
            cpio.entry('TRAILER!!!')
        os.replace(tmp, output)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('target', 'rootfs', 'init', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    build(a.target, a.rootfs, a.init, a.output)

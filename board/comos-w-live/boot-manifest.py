#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Record configuration and image provenance without including credentials."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()


p = argparse.ArgumentParser(description=__doc__)
for name in ('root', 'build', 'config', 'images'):
    p.add_argument('--' + name, type=Path, required=True)
a = p.parse_args()
inputs = [a.config, *a.build.glob('linux-*/.config'), *a.build.glob('busybox-*/.config')]
source = [a.root / 'configs/comos_w_live_x86_64_defconfig',
          *sorted((a.root / 'board/comos-w-live').glob('*.fragment')),
          *sorted((a.root / 'board/comos-w-live').glob('*.in')),
          *sorted((a.root / 'board/comos-w-live').glob('*.py')),
          a.root / 'board/comos-w-live/ram-init.sh',
          a.root / 'board/comos-w-live/post-image-efi.sh']
manifest = {'schema': 'comos.boot.manifest.v1', 'workstation_commit': git(a.root, 'rev-parse', 'HEAD'),
            'workstation_dirty': bool(git(a.root, 'status', '--porcelain', '--untracked-files=no')),
            'foundation_commit': git(a.root / 'dependencies/SIS-COMOS', 'rev-parse', 'HEAD'),
            'buildroot_version': '2026.08.1',
            'effective_configs': {str(x.relative_to(a.build.parent)) if x.is_relative_to(a.build.parent) else x.name: sha(x) for x in inputs},
            'boot_sources': {str(x.relative_to(a.root)): sha(x) for x in source},
            'artifacts': {line.split()[1]: line.split()[0] for line in (a.images / 'COMOS-W-LIVE-SHA256SUMS').read_text().splitlines()},
            'validation': 'static-artifact-only; physical and QEMU runtime not implied'}
(a.images / 'COMOS-W-BOOT-MANIFEST.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')

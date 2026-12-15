#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Workstation composition metadata for Foundation-owned provenance."""
import argparse
import json
import sys
from pathlib import Path


def active_profile(config):
    lines = set(config.read_text().splitlines())
    if 'BR2_PACKAGE_SIS_GRAPH=y' not in lines or 'BR2_PACKAGE_COMOS_W_UI=y' in lines:
        raise ValueError('Only GRAPH without the retired Qt UI is active')
    return 'graph'


def source_patterns(profile):
    if profile != 'graph': raise ValueError('Only GRAPH is active')
    spec = json.loads((Path(__file__).resolve().parents[2]/'contracts/workstation-parts.json').read_text())
    return sorted({p for part in spec['parts'].values() for p in part['sources']})


def generate(root, build, config, images):
    sys.path.insert(0, str(root/'dependencies/SIS-COMOS/foundation/python'))
    import build_state as state
    import provenance
    profile = active_profile(config)
    artifacts = {}
    for line in (images/'COMOS-W-LIVE-SHA256SUMS').read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        if name != 'COMOS-W-BOOT-MANIFEST.json': artifacts[name] = digest
    effective = [config, *build.glob('linux-*/.config'), *build.glob('busybox-*/.config')]
    result = provenance.describe(root, root/'dependencies/SIS-COMOS', profile,
                                 source_patterns(profile), effective, artifacts)
    result.update(schema='comos.boot.manifest.v1', buildroot_version='2026.08.1',
                  defconfig='configs/comos_w_graph_live_x86_64_defconfig',
                  boot_sources={k: v['sha256'] for k,v in result['source_inputs'].items() if 'sha256' in v})
    state.write_json(images/'COMOS-W-BOOT-MANIFEST.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'build', 'config', 'images'): parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    generate(args.root.resolve(), args.build.resolve(), args.config.resolve(), args.images.resolve())

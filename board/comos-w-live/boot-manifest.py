#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Record the active composition and source fingerprints without credentials."""
import argparse
import sys
from pathlib import Path


def active_profile(config):
    lines = set(config.read_text().splitlines())
    graph = 'BR2_PACKAGE_SIS_GRAPH=y' in lines
    qt = 'BR2_PACKAGE_COMOS_W_UI=y' in lines
    if graph == qt:
        raise ValueError('Expected exactly one GRAPH or legacy Qt workstation composition')
    return 'graph' if graph else 'qt-live'


def source_patterns(profile):
    patterns = ['Config.in', 'external.*', 'board/comos-w-live/*',
                'board/comos-w/busybox.fragment', 'board/comos-w-seat/*',
                'scripts/check-foundation.sh', 'tests/comos/live-image-verify.py',
                'tests/comos/live-boot-config-test.py', 'workstation/*.py']
    if profile == 'graph':
        patterns += ['configs/comos_w_graph_live_x86_64_defconfig', 'board/comos-w-graph/*',
                     'package/sis-graph/*', 'graph/src/*', 'graph/include/*', 'graph/CMakeLists.txt',
                     'graph/COPYING', 'scripts/graph*', 'tests/comos/graph-live-policy.py']
    else:
        patterns += ['configs/comos_w_live_x86_64_defconfig', 'package/comos-w-ui/*',
                     'native/*', 'scripts/native-w-build.sh']
    return patterns


def generate(root, build, config, images):
    sys.path.insert(0, str(root/'dependencies/SIS-COMOS/foundation/python'))
    import build_state as state
    profile = active_profile(config)
    effective = [config, *build.glob('linux-*/.config'), *build.glob('busybox-*/.config')]
    inputs = state.inventory(root, source_patterns(profile))
    revision = state.revision(root)
    foundation = state.revision(root/'dependencies/SIS-COMOS')
    artifacts = {}
    for line in (images/'COMOS-W-LIVE-SHA256SUMS').read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        if name != 'COMOS-W-BOOT-MANIFEST.json':
            artifacts[name] = digest
    manifest = {
        'schema': 'comos.boot.manifest.v1', 'profile': profile,
        'defconfig': 'configs/comos_w_graph_live_x86_64_defconfig' if profile == 'graph' else 'configs/comos_w_live_x86_64_defconfig',
        'workstation_commit': revision['commit'], 'workstation_dirty': revision['dirty'],
        'foundation_commit': foundation['commit'], 'foundation_dirty': foundation['dirty'],
        'buildroot_version': '2026.08.1',
        'effective_configs': {str(p.relative_to(build.parent)) if p.is_relative_to(build.parent) else p.name: state.sha(p) for p in effective},
        'source_inputs': inputs,
        'boot_sources': {name: value['sha256'] for name, value in inputs.items() if 'sha256' in value},
        'artifacts': artifacts,
        'validation': 'static-artifact-only; physical and QEMU runtime not implied',
    }
    state.write_json(images/'COMOS-W-BOOT-MANIFEST.json', manifest)
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'build', 'config', 'images'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    generate(args.root.resolve(), args.build.resolve(), args.config.resolve(), args.images.resolve())

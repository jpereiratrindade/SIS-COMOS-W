#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Check effective kernel config and installed AMDGPU runtime artifacts."""
import sys
from pathlib import Path


def need(condition, message):
    if not condition:
        raise SystemExit(message)


build, target = map(Path, sys.argv[1:])
configs = list(build.glob('linux-*/.config'))
need(len(configs) == 1, 'Expected exactly one effective kernel config')
lines = set(configs[0].read_text().splitlines())
for symbol in ('CONFIG_MODULES=y', 'CONFIG_FW_LOADER=y',
               'CONFIG_DRM_AMDGPU=m', 'CONFIG_DRM_AMD_DC=y'):
    need(symbol in lines, 'Missing effective kernel setting: ' + symbol)
modules = list((target / 'lib/modules').rglob('amdgpu.ko*'))
need(any(p.is_file() and p.stat().st_size for p in modules),
     'Missing installed amdgpu module')
firmware = target / 'lib/firmware/amdgpu'
need(firmware.is_dir() and any(p.is_file() and p.stat().st_size
                               for p in firmware.iterdir()),
     'Missing installed AMDGPU firmware')
print('PASS: AMDGPU config, module and firmware (not physical GPU validation)')

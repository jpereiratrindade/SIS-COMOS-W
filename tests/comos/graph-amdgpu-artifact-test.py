#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Verify kernel-matched AMDGPU modules, modalias loading and firmware closure.

Static delivery gate, never evidence that a physical GPU has initialized.
"""
import argparse
import fnmatch
import hashlib
import json
from pathlib import Path
import subprocess

# MODULE_FIRMWARE lists alternatives and debug/VF paths, not just mandatory
# physical-display inputs. These exact gaps were reviewed against Linux 6.18.55.
# Changed upstream source invalidates that review; unknown gaps always fail.
REVIEWED_SOURCES = {
    'amdgpu_psp.c': '726000bae4596fd898dfc8c32170018cc43b65accdead87efbc37e55fbacc872',
    'amdgpu_device.c': '9b842b28dfeadbecc203265e5a02c78ec83b411ea0dca2a62792b303472bcfdf',
    'amdgpu_discovery.c': '051ab12354e7ea4ec53dd25ba8d58239718c45d302c812314362c72c4a8f220e',
    'amdgpu_mes.c': '4d5b14dc2a2bd10287005c519f10cec1ceb9e3175c7278f65c687416d56604a9',
    'gfx_v11_0.c': '8078f8efbba120785c793bfd45c4d1a71c3a50380c98b9f054f182b722a33dae',
    'amdgpu_ucode.c': 'c28085638023bc9bf40eb21ddd94b06e62e935f87d948810e80cc8c4b2858b46',
}
CONDITIONAL_GAPS = {
    'amdgpu/aldebaran_cap.bin': 'psp_init_cap_microcode: optional SR-IOV VF capability firmware; VF acceptance excluded',
    'amdgpu/navi12_cap.bin': 'psp_init_cap_microcode: optional SR-IOV VF capability firmware; VF acceptance excluded',
    'amdgpu/sienna_cichlid_cap.bin': 'psp_init_cap_microcode: optional SR-IOV VF capability firmware; VF acceptance excluded',
    'amdgpu/vega10_cap.bin': 'psp_init_cap_microcode: optional SR-IOV VF capability firmware; VF acceptance excluded',
    'amdgpu/cyan_skillfish_gpu_info.bin': 'parse_gpu_info fallback when hardware discovery table is absent; Cyan Skillfish without that table is not accepted',
    'amdgpu/gc_11_0_0_toc.bin': 'gfx_v11_0_init_microcode: required only in RLC_BACKDOOR_AUTO load mode; forced fw_load_type=3 excluded',
    'amdgpu/gc_11_0_3_mes.bin': 'amdgpu_mes_init_microcode: fallback to older MES; primary gc_11_0_3_mes_2.bin required instead',
    'amdgpu/ip_discovery.bin': 'amdgpu_discovery_get_fw_name: file override requires discovery=2; forced discovery=2 excluded',
}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(build, target):
    configs = list(build.glob('linux-*/.config'))
    need(len(configs) == 1, 'Expected exactly one effective kernel config')
    kernel = configs[0].parent
    lines = set(configs[0].read_text().splitlines())
    for symbol in ('CONFIG_MODULES=y', 'CONFIG_FW_LOADER=y',
                   'CONFIG_DRM_AMDGPU=m', 'CONFIG_DRM_AMD_DC=y', 'CONFIG_DRM_AMD_DC_FP=y'):
        need(symbol in lines, 'Missing effective kernel setting: ' + symbol)
    release = (kernel/'include/config/kernel.release').read_text().strip()
    modules = target/'lib/modules'/release
    amdgpu = modules/'kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko'
    need(amdgpu.is_file() and amdgpu.stat().st_size, 'Missing kernel-matched amdgpu module')
    dependencies = modules/'modules.dep'
    aliases = modules/'modules.alias'
    for p in (dependencies, aliases, modules/'modules.alias.bin', modules/'modules.dep.bin'):
        need(p.is_file() and p.stat().st_size, 'Missing module index: '+p.name)
    found = False
    for line in dependencies.read_text().splitlines():
        name, deps = line.split(':', 1)
        if name == str(amdgpu.relative_to(modules)):
            found = True
            for dependency in deps.split():
                p = modules/dependency
                need(p.is_file() and p.stat().st_size, 'Missing AMDGPU dependency: '+dependency)
    need(found, 'AMDGPU not indexed by depmod')
    alias_patterns = [l.split()[1] for l in aliases.read_text().splitlines()
                      if l.startswith('alias ') and l.split()[-1] == 'amdgpu']
    # Known GPUs in the inspected workstation, without assumptions about cardN.
    for device in ('744C', '164E'):
        modalias = f'pci:v00001002d0000{device}sv00000000sd00000000bc03sc00i00'
        need(any(fnmatch.fnmatchcase(modalias, pattern) for pattern in alias_patterns),
             'AMDGPU alias missing for PCI 1002:'+device)
    rules = target/'lib/udev/rules.d/80-drivers.rules'
    need(rules.is_file() and 'kmod load' in rules.read_text(), 'Missing eudev module autoload rule')
    firmware_root = target/'lib/firmware'
    host_modinfo = build.parent/'host/sbin/modinfo'
    vermagic = subprocess.check_output([str(host_modinfo), '-F', 'vermagic', str(amdgpu)], text=True).strip()
    need(vermagic.split()[0] == release, 'AMDGPU vermagic differs from kernel release')
    firmware = subprocess.check_output([str(host_modinfo), '-F', 'firmware', str(amdgpu)], text=True).splitlines()
    need(bool(firmware), 'Module has no declared firmware metadata')
    hashes = {}
    gaps = {}
    for name in sorted(set(firmware)):
        path = firmware_root/name
        need(path.resolve().is_relative_to(firmware_root.resolve()), 'Firmware symlink leaves target firmware tree')
        if not path.is_file():
            need(name in CONDITIONAL_GAPS, 'Missing module-declared firmware: '+name)
            gaps[name] = CONDITIONAL_GAPS[name]
            continue
        need(path.stat().st_size, 'Empty module-declared firmware: '+name)
        hashes[name] = sha(path)
    if gaps:
        need(release == '6.18.55', 'Conditional firmware review requires kernel 6.18.55')
        source = kernel/'drivers/gpu/drm/amd/amdgpu'
        for name, expected in REVIEWED_SOURCES.items():
            need(sha(source/name) == expected, 'Conditional firmware review is stale: '+name)
        if 'amdgpu/gc_11_0_3_mes.bin' in gaps:
            need('amdgpu/gc_11_0_3_mes_2.bin' in hashes, 'Missing primary MES firmware')
    return {'schema': 'comos.amdgpu.artifacts.v1', 'kernel_release': release,
            'amdgpu_vermagic': vermagic,
            'kernel_config_sha256': sha(configs[0]), 'amdgpu_sha256': sha(amdgpu),
            'firmware_sha256': hashes, 'pci_aliases_verified': ['1002:744c', '1002:164e'],
            'reviewed_conditional_gaps': gaps, 'reviewed_source_sha256': REVIEWED_SOURCES if gaps else {},
            'autoload': 'Buildroot S10udev coldplug + eudev builtin kmod + depmod indexes',
            'physical_validation': 'pending'}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('build', type=Path)
    p.add_argument('target', type=Path)
    p.add_argument('--manifest', type=Path)
    a = p.parse_args()
    try:
        result = verify(a.build, a.target)
        if a.manifest:
            a.manifest.write_text(json.dumps(result, indent=2)+'\n')
        print(f'PASS: AMDGPU kernel/module, PCI aliases, dependency indexes, {len(result["firmware_sha256"])} firmware files and {len(result["reviewed_conditional_gaps"])} source-reviewed conditional gaps (physical validation pending)')
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        raise SystemExit(str(e))

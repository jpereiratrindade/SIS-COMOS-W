#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""GRAPH composition planner. plan/check never build or alter an output."""
import argparse
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
COMMON = ROOT/'dependencies/SIS-COMOS'
sys.path.insert(0, str(COMMON/'foundation/python'))
import build_state as state

GROUPS = {
    'boundary': ['Config.in', 'external.*', 'configs/comos_w_graph_live_x86_64_defconfig',
                 'board/comos-w-live/*.fragment', 'board/comos-w/busybox.fragment',
                 'board/comos-w-live/patches/*', 'package/sis-graph/*', 'graph/CMakeLists.txt'],
    'graph': ['graph/src/*', 'graph/include/*', 'workstation/*.py'],
    'image': ['board/comos-w-graph/*', 'board/comos-w-seat/*',
              'board/comos-w-live/*.sh', 'board/comos-w-live/*.py', 'board/comos-w-live/*.in',
              'board/comos-w-live/rootfs-overlay/*', 'board/comos-w-live/users.txt',
              'scripts/graph*', 'scripts/check-foundation.sh',
              'tests/comos/graph-live-policy.py', 'tests/comos/live-image-verify.py',
              'tests/comos/live-boot-config-test.py'],
}


def load(path):
    return json.loads(path.read_text()) if path.is_file() else None


def current(br, out):
    pin = subprocess.check_output([str(ROOT/'scripts/check-foundation.sh')], text=True).strip()
    if 'export BR2_VERSION := 2026.08.1' not in (br/'Makefile').read_text().splitlines():
        raise ValueError('Buildroot 2026.08.1 required')
    # An untracked Foundation source must not silently alter the pinned build.
    if state.revision(COMMON)['dirty']:
        raise ValueError('Foundation source is dirty, including untracked files')
    identity = {'foundation_commit': pin, 'buildroot_dir': str(br),
                'buildroot_makefile': state.sha(br/'Makefile'),
                'effective_config': state.sha(out/'.config') if (out/'.config').is_file() else None}
    return state.snapshot(ROOT, 'graph', GROUPS, identity)


def policy(out):
    subprocess.run([sys.executable, '-B', str(ROOT/'tests/comos/graph-live-policy.py'),
                    str(out/'.config')], check=True)


def stamps(out):
    return {str(p.relative_to(out)): p.stat().st_mtime_ns
            for p in (out/'build').glob('*/.stamp_*') if p.is_file()}


def decision(br, out):
    now = current(br, out)
    configured = load(out/'.comos-graph-config.json')
    applied = load(out/'.comos-graph-applied.json')
    result = state.plan(configured, applied, now)
    if configured is None and out.exists():
        result = {'action': 'fresh-output', 'reason': 'Existing output has no current configuration receipt; preserve it.'}
    return now, result


def commands_for(action, make):
    if action == 'graph':
        # local SITE source is recopied after this package-only invalidation.
        return [make + ['sis-graph-dirclean'], make + ['sis-graph'], make]
    if action in ('image', 'build'):
        return [make]
    return []


def run_logged(out, commands, env, before_inputs):
    evidence = out/'comos-build-evidence'
    evidence.mkdir(mode=0o700, exist_ok=True)
    run_id = str(time.time_ns())
    log_path = evidence/(run_id+'.log')
    record_path = evidence/(run_id+'.json')
    before = stamps(out)
    started = time.monotonic()
    rc = 1
    try:
        with log_path.open('x') as log:
            os.chmod(log_path, 0o600)
            for command in commands:
                print('+', *command, flush=True)
                with subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True, errors='replace',
                                      start_new_session=True) as process:
                    try:
                        for line in process.stdout:
                            print(line, end='', flush=True); log.write(line); log.flush()
                        rc = process.wait()
                    except BaseException:
                        import signal
                        os.killpg(process.pid, signal.SIGTERM)
                        try: process.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            os.killpg(process.pid, signal.SIGKILL); process.wait()
                        raise
                if rc:
                    raise subprocess.CalledProcessError(rc, command)
    finally:
        after = stamps(out)
        state.write_json(record_path, {
            'schema': 'comos.build.execution.v1', 'commands': commands,
            'exit_code': rc, 'elapsed_seconds': round(time.monotonic()-started, 3),
            'changed_stamp_files': sorted(k for k, v in after.items() if before.get(k) != v),
            'removed_stamp_files': sorted(before.keys()-after.keys()),
            'inputs': before_inputs, 'log': str(log_path),
            'note': 'Observed stamps are not proof of every compiler invocation.',
        })
        print('Build evidence:', record_path, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'check', 'config', 'source', 'build', 'session', 'verify'])
    args = parser.parse_args()
    br = Path(os.environ.get('BUILDROOT_DIR', str(ROOT/'.cache/buildroot-2026.08.1'))).resolve()
    out = Path(os.environ.get('OUTPUT_DIR', str(ROOT/'output/live-uefi-x86_64-comos-w-graph'))).resolve()
    if out.parent != ROOT/'output' or not out.name.startswith('live-uefi-x86_64-comos-w-graph'):
        raise ValueError('Choose a dedicated output/live-uefi-x86_64-comos-w-graph* directory')
    if any(re.search(r'[\s:$#\\]', str(p)) for p in (ROOT, br, out)):
        raise ValueError('Unsupported make path characters')
    jobs = int(os.environ.get('JOBS', '4'))
    if not 1 <= jobs <= 256:
        raise ValueError('JOBS outside 1..256')
    now, result = decision(br, out)
    if args.action == 'plan':
        print(json.dumps(result, indent=2)); return
    if args.action in ('check', 'verify'):
        if result['action'] in ('configure', 'fresh-output'):
            raise ValueError(result['reason'])
        policy(out)
        if args.action == 'verify':
            if not load(out/'.comos-graph-applied.json') or result['action'] != 'none':
                raise ValueError('No successful image receipt for these exact inputs')
            verify(out)
        return
    if os.geteuid() == 0:
        raise ValueError('Build as a normal user')
    if args.action == 'config':
        if out.exists():
            if result['action'] in ('configure', 'fresh-output'):
                raise ValueError(result['reason'])
            policy(out); return
        out.mkdir(parents=True)
    elif result['action'] in ('configure', 'fresh-output'):
        raise ValueError(result['reason'])
    evidence = out/'comos-build-evidence'
    evidence.mkdir(mode=0o700, exist_ok=True)
    with (evidence/'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action != 'config':
            now, result = decision(br, out)
            if result['action'] in ('configure', 'fresh-output'):
                raise ValueError(result['reason'])
            policy(out)
        make = ['make', '-C', str(br), f'O={out}', f'BR2_EXTERNAL={COMMON}:{ROOT}', f'-j{jobs}']
        env = dict(os.environ, BUILDROOT_DIR=str(br), OUTPUT_DIR=str(out), JOBS=str(jobs))
        if args.action == 'config':
            run_logged(out, [make + ['comos_w_graph_live_x86_64_defconfig']], env, now)
            policy(out)
            (out/'.comos-graph-profile').write_text(now['identity']['foundation_commit']+'\n')
            state.write_json(out/'.comos-graph-config.json', current(br, out)); return
        if args.action == 'source':
            run_logged(out, [make + ['source']], env, now); return
        if args.action == 'session' and result['action'] not in ('image', 'none'):
            raise ValueError('Session-only update requires an accepted build receipt and unchanged package/base inputs')
        if result['action'] == 'none':
            verify(out); print('Inputs unchanged; no build requested.'); return
        hash_file = os.environ.get('COMOS_LIVE_OPERATOR_HASH_FILE')
        if not hash_file:
            raise ValueError('Set external COMOS_LIVE_OPERATOR_HASH_FILE')
        subprocess.run([sys.executable, '-B', str(ROOT/'tests/comos/graph-live-policy.py'),
                        str(out/'.config'), '--hash-file', hash_file, '--repo', str(ROOT)], check=True)
        sums = out/'images/COMOS-W-LIVE-SHA256SUMS'
        sums.unlink(missing_ok=True)
        try:
            run_logged(out, commands_for(result['action'], make), env, now)
            verify(out)
            if current(br, out) != now:
                raise ValueError('Build inputs changed during execution; receipt not advanced')
            state.write_json(out/'.comos-graph-applied.json', now)
        except BaseException:
            sums.unlink(missing_ok=True)
            raise


def verify(out):
    subprocess.run(['sha256sum', '-c', 'COMOS-W-LIVE-SHA256SUMS'], cwd=out/'images', check=True)
    env = dict(os.environ, PATH=f'{out}/host/bin:{out}/host/sbin:'+os.environ['PATH'])
    subprocess.run([sys.executable, '-B', str(ROOT/'tests/comos/live-image-verify.py'),
                    str(out/'images'), '--profile', 'graph'], check=True, env=env)
    if not os.access(out/'target/usr/bin/sis-graph-wayland', os.X_OK) or (out/'target/usr/bin/comos-w-ui').exists():
        raise ValueError('Expected SIS-GRAPH target without Qt UI')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f'REFUSED: {error}')

#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Bounded local pipe protocol for the native graphical seat (not RPC or authority)."""
import json
import sys
from pathlib import Path as _CommonPath
if _CommonPath(__file__).parent == _CommonPath("/usr/lib/comos-w"):
    sys.path.insert(0, "/usr/lib/comos")
from comos_w import Workspace, unique
from dev_workspace import (
    DevFileStore,
    ProcessRunner,
    SessionStore,
    build_job_plan,
    default_dev_root,
    dev_namespace_paths,
    inspect_dev_namespace,
    is_dev_root_executable,
    probe_toolchains,
)
from pkg_manager import PkgStore, default_pkg_root
from text_workspace import NoteStore, default_state_dir, inspect, paths

LIMIT = 1024 * 1024


class Bridge:
    def __init__(self, directory=None, dev_root=None, pkg_root=None):
        self.workspace = Workspace()
        state_dir = directory or default_state_dir()
        self.store = NoteStore(state_dir)
        self.session_store = SessionStore(state_dir)
        self.dev_store = DevFileStore(dev_root or default_dev_root())
        self.runner = ProcessRunner(self.dev_store)
        self.pkg_store = PkgStore(pkg_root or default_pkg_root())

    def _all_paths(self):
        return paths(self.workspace) + dev_namespace_paths(self.dev_store) + ['/pkg', '/pkg/installed', '/pkg/generations']

    def call(self, request):
        if not isinstance(request, dict):
            raise ValueError('object required')
        op = request.get('op')
        if op == 'list' and set(request) == {'op'}:
            rows = []
            for path in self._all_paths():
                label = path
                if path.startswith('/nodes/'):
                    key = path.rsplit('/', 1)[1]
                    label = self.workspace.describe(key)['observation']['hostname'] + ' [' + key[-8:] + ']'
                rows.append({'path': path, 'label': label})
            return rows
        if op == 'inspect' and set(request) == {'op', 'path'}:
            path = request['path']
            if not isinstance(path, str) or len(path) > 128:
                raise ValueError('invalid path')
            if path == '/dev' or path.startswith('/dev/'):
                if path not in dev_namespace_paths(self.dev_store):
                    raise ValueError('unknown /dev resource path')
                return inspect_dev_namespace(self.dev_store, self.runner, path)
            if path == '/pkg':
                return self.pkg_store.status()
            if path == '/pkg/installed':
                return {'source': 'local pkg store', 'packages': self.pkg_store.list_installed()}
            if path == '/pkg/generations':
                return {'source': 'local pkg store', 'generations': self.pkg_store.list_generations()}
            return inspect(self.workspace, path)
        if op == 'import' and set(request) == {'op', 'file'}:
            file = request['file']
            if not isinstance(file, str) or not 1 <= len(file) <= 4096:
                raise ValueError('invalid filename')
            if len(self.workspace.nodes) >= 64:
                raise ValueError('snapshot limit reached')
            return '/nodes/' + self.workspace.add(file)
        if op == 'load' and set(request) == {'op'}:
            return self.store.load()
        if op == 'save' and set(request) == {'op', 'notes'}:
            self.store.save(request['notes'])
            return 'saved'

        # Native development environment operations (explicitly bounded to dev_root)
        if op == 'dev_info' and set(request) == {'op'}:
            return {
                'dev_root': str(self.dev_store.canon_root),
                'executable': is_dev_root_executable(self.dev_store.canon_root),
                'tools': probe_toolchains(self.dev_store.canon_root),
            }
        if op == 'fs_list' and set(request).issubset({'op', 'rel_path'}) and 'op' in request:
            return self.dev_store.list_dir(request.get('rel_path', ''))
        if op == 'fs_read' and set(request) == {'op', 'rel_path'}:
            return self.dev_store.read_file(request['rel_path'])
        if op == 'fs_write' and set(request).issubset({'op', 'rel_path', 'content', 'expected_sha256', 'create_only'}) and {'op', 'rel_path', 'content'}.issubset(request):
            return self.dev_store.write_file(
                request['rel_path'],
                request['content'],
                expected_sha256=request.get('expected_sha256'),
                create_only=bool(request.get('create_only', False)),
            )
        if op == 'fs_mkdir' and set(request) == {'op', 'rel_path'}:
            return self.dev_store.mkdir(request['rel_path'])
        if op == 'project_create' and set(request).issubset({'op', 'name', 'template'}) and {'op', 'name'}.issubset(request):
            return self.dev_store.create_project(request['name'], request.get('template', 'empty'))
        if op == 'run_start' and set(request).issubset({'op', 'command', 'cwd_rel', 'mode', 'timeout_secs', 'source'}) and {'op', 'command', 'source'}.issubset(request):
            return self.runner.start(
                request['command'],
                cwd_rel=request.get('cwd_rel', 'projects'),
                mode=request.get('mode', 'argv'),
                timeout_secs=request.get('timeout_secs', 60),
                source=request['source'],
            )
        if op == 'run_poll' and set(request) == {'op', 'run_id'}:
            return self.runner.poll(request['run_id'])
        if op == 'run_stop' and set(request) == {'op', 'run_id'}:
            return self.runner.stop(request['run_id'])
        if op == 'run_list' and set(request) == {'op'}:
            return self.runner.list_runs()
        if op == 'run_stop_all' and set(request) == {'op'}:
            return self.runner.stop_all()
        if op == 'session_load' and set(request) == {'op'}:
            return self.session_store.load()
        if op == 'session_save' and set(request) == {'op', 'session'}:
            return self.session_store.save(request['session'])
        if op == 'job_plan' and set(request).issubset({'op', 'project_rel', 'argv', 'toolchain'}) and {'op', 'project_rel', 'argv'}.issubset(request):
            return build_job_plan(
                self.dev_store,
                request['project_rel'],
                request['argv'],
                toolchain=request.get('toolchain', 'auto'),
            )
        raise ValueError('unsupported operation')


def serve(bridge, source, sink):
    while True:
        line = source.readline(LIMIT + 1)
        if not line:
            return 0
        if len(line) > LIMIT or not line.endswith(b'\n'):
            # Framing failure: do not process any suffix as a second request.
            return 2
        try:
            request = json.loads(line.decode('utf-8'), object_pairs_hook=unique)
            response = {'ok': True, 'result': bridge.call(request)}
        except (ValueError, OSError, RecursionError, TypeError) as exc:
            response = {'ok': False, 'error': str(exc)[:512]}
        encoded = (json.dumps(response, ensure_ascii=True, separators=(',', ':')) + '\n').encode('ascii')
        if len(encoded) > LIMIT:
            encoded = b'{"ok":false,"error":"response too large"}\n'
        sink.write(encoded)
        sink.flush()


if __name__ == '__main__':
    raise SystemExit(serve(Bridge(), sys.stdin.buffer, sys.stdout.buffer))

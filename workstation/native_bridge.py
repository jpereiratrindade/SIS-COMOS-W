#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Bounded local pipe protocol for the native graphical seat (not RPC or authority)."""
import json
import sys
from comos_w import Workspace, unique
from text_workspace import NoteStore, default_state_dir, inspect, paths

LIMIT = 1024 * 1024


class Bridge:
    def __init__(self, directory=None):
        self.workspace = Workspace()
        self.store = NoteStore(directory or default_state_dir())

    def call(self, request):
        if not isinstance(request, dict):
            raise ValueError('object required')
        op = request.get('op')
        if op == 'list' and set(request) == {'op'}:
            rows = []
            for path in paths(self.workspace):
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
        encoded = (json.dumps(response, ensure_ascii=True, separators=(',', ':'))+'\n').encode('ascii')
        if len(encoded) > LIMIT:
            encoded = b'{"ok":false,"error":"response too large"}\n'
        sink.write(encoded)
        sink.flush()


if __name__ == '__main__':
    raise SystemExit(serve(Bridge(), sys.stdin.buffer, sys.stdout.buffer))

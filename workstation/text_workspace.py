# SPDX-License-Identifier: GPL-3.0-only
"""Small, local-only resource namespace and explicitly saved notes."""
import fcntl
import json
import os
import secrets
import stat
from pathlib import Path

NOTE_KEYS = ('research', 'hypotheses')
NOTE_LIMIT = 65536
FILE_LIMIT = 1024 * 1024
SCHEMA = 'comos.workspace.notes.v1'


def paths(workspace):
    return ['/local', '/local/cpu', '/local/memory', '/local/storage',
            '/local/processes', '/nodes'] + ['/nodes/' + k for k in workspace.names() if k != 'local']


def inspect(workspace, path):
    if path not in paths(workspace):
        raise ValueError('Select exactly one known resource path; no command execution.')
    if path == '/local':
        return workspace.describe('local')
    if path == '/nodes':
        return {'source': 'offline snapshots', 'availability': 'unknown',
                'nodes': [{'path': '/nodes/' + k, 'hostname': workspace.describe(k)['observation']['hostname'],
                           'trust': 'unverified'} for k in workspace.names() if k != 'local']}
    if path.startswith('/nodes/'):
        return workspace.describe(path.split('/')[-1])
    local = workspace.describe('local')
    result = {'source': 'local observation', 'observed_unix': local['observed_unix'], 'path': path}
    if path == '/local/cpu':
        result.update(cpu_online=local['cpu_online'], arch=local['arch'])
    elif path == '/local/memory':
        result.update(physical_bytes=local['ram_pages'] * local['page_bytes'])
        try:
            with open('/proc/meminfo', encoding='ascii') as f:
                for line in f:
                    if line.startswith('MemAvailable:'):
                        fields = line.split()
                        if len(fields) == 3 and fields[2] == 'kB':
                            result['available_bytes'] = int(fields[1]) * 1024
                        break
        except (OSError, ValueError):
            pass
    elif path == '/local/storage':
        fs = os.statvfs(Path.home())
        result.update(scope='home filesystem', total_bytes=fs.f_blocks * fs.f_frsize,
                      available_bytes=fs.f_bavail * fs.f_frsize)
    elif path == '/local/processes':
        result['visible_pids'] = sum(x.name.isascii() and x.name.isdigit() for x in Path('/proc').iterdir())
        result['scope'] = 'visible procfs entries, not a host-wide guarantee'
    return result


def default_state_dir():
    base = os.environ.get('XDG_STATE_HOME')
    return (Path(base) if base and Path(base).is_absolute() else Path.home()/'.local/state')/'sis-comos-w'


def _unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError('duplicate field in notes')
        obj[k] = v
    return obj


def encode(notes):
    if not isinstance(notes, dict) or set(notes) != set(NOTE_KEYS):
        raise ValueError('invalid note keys')
    for v in notes.values():
        if not isinstance(v, str) or len(v.encode('utf-8')) > NOTE_LIMIT:
            raise ValueError('each note must be UTF-8 text, at most 64 KiB')
    return (json.dumps({'schema': SCHEMA, 'notes': notes}, ensure_ascii=False, indent=2)+'\n').encode('utf-8')


def decode(raw):
    if len(raw) > FILE_LIMIT:
        raise ValueError('notes file too large')
    obj = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    if not isinstance(obj, dict) or set(obj) != {'schema', 'notes'} or obj['schema'] != SCHEMA:
        raise ValueError('invalid notes schema')
    encode(obj['notes'])
    return obj['notes']


class NoteStore:
    """User-owned local state; compare-before-replace prevents lost saves."""
    def __init__(self, directory):
        self.directory = Path(directory)
        self.baseline = None
        self.loaded = False

    def _dir(self, create=False):
        if create:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        st = os.fstat(fd)
        if st.st_uid != os.getuid() or st.st_mode & 0o077:
            os.close(fd)
            raise ValueError('state directory must belong to you and be private (0700)')
        return fd

    @staticmethod
    def _read(fd):
        try:
            f = os.open('notes.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd)
        except FileNotFoundError:
            return None
        try:
            st = os.fstat(f)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                raise ValueError('notes must be a private regular file')
            with os.fdopen(f, 'rb', closefd=False) as stream:
                raw = stream.read(FILE_LIMIT+1)
            if len(raw) > FILE_LIMIT:
                raise ValueError('notes file too large')
            return raw
        finally:
            os.close(f)

    def load(self):
        try:
            fd = self._dir()
        except FileNotFoundError:
            raw = None
        else:
            try:
                raw = self._read(fd)
            finally:
                os.close(fd)
        notes = decode(raw) if raw is not None else {k: '' for k in NOTE_KEYS}
        self.baseline = raw
        self.loaded = True
        return notes

    def save(self, notes):
        if not self.loaded:
            raise ValueError('load state before saving; invalid state is never overwritten')
        raw = encode(notes)
        fd = self._dir(create=True)
        lock = None
        tmp = None
        try:
            lock = os.open('.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, 0o600, dir_fd=fd)
            st = os.fstat(lock)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                raise ValueError('invalid state lock')
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self._read(fd) != self.baseline:
                raise ValueError('notes changed on disk; reopen before saving')
            name = '.notes-' + secrets.token_hex(16)
            target = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=fd)
            tmp = name
            with os.fdopen(target, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, 'notes.json', src_dir_fd=fd, dst_dir_fd=fd)
            tmp = None
            self.baseline = raw
            os.fsync(fd)
        finally:
            if tmp is not None:
                try:
                    os.unlink(tmp, dir_fd=fd)
                except FileNotFoundError:
                    pass
            if lock is not None:
                os.close(lock)
            os.close(fd)

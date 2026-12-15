# SPDX-License-Identifier: GPL-3.0-only
"""COMOS-PKG: transactional, signed, generation-based local package manager."""
import fcntl
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import tarfile
import time
from pathlib import Path

MANIFEST_SCHEMA = 'comos.pkg.manifest.v1'
GENERATION_SCHEMA = 'comos.pkg.generation.v1'
INDEX_SCHEMA = 'comos.pkg.index.v1'
DEFAULT_ABI = 'comos-abi-1'
DEFAULT_ARCH = 'x86_64'
DEFAULT_ROLE = 'workstation'

MANIFEST_LIMIT = 64 * 1024
PAYLOAD_LIMIT = 512 * 1024 * 1024

RE_NAME = re.compile(r'^[a-z0-9][a-z0-9._-]{0,63}$')
RE_SIGNER = re.compile(r'^[a-z0-9._-]{1,64}$')
RE_VERSION = re.compile(r'^[0-9]+\.[0-9]+\.[0-9]+(?:[+-][A-Za-z0-9._-]+)?$')
RE_TOKEN = re.compile(r'^[A-Za-z0-9._-]{1,64}$')
RE_SHA256 = re.compile(r'^[0-9a-f]{64}$')
RE_STORE_ID = re.compile(r'^[a-z0-9][a-z0-9._-]{0,127}$')
EXPORT_PREFIXES = ('bin/', 'lib/', 'share/', 'include/')
MANIFEST_FIELDS = {
    'schema', 'name', 'version', 'arch', 'abi', 'role', 'category',
    'license', 'payload_sha256', 'payload_bytes', 'signer', 'exports',
}


def default_pkg_root() -> Path:
    env_root = os.environ.get('COMOS_PKG_ROOT')
    if env_root:
        p = Path(env_root)
        if not p.is_absolute():
            raise ValueError('COMOS_PKG_ROOT must be an absolute path')
        return p
    opt_root = Path('/opt/comos-pkg')
    if opt_root.is_dir() and os.access(opt_root, os.W_OK | os.X_OK):
        return opt_root
    return Path.home() / 'comos-pkg'


def default_trust_dir(pkg_root: Path) -> Path:
    env_trust = os.environ.get('COMOS_PKG_TRUST_DIR')
    if env_trust:
        p = Path(env_trust)
        if not p.is_absolute():
            raise ValueError('COMOS_PKG_TRUST_DIR must be an absolute path')
        return p
    return pkg_root / 'trust'


def _rust_verify_bin() -> Path | None:
    repo_bin = Path(__file__).resolve().parents[1] / 'build/comos-pkg-verify'
    if repo_bin.is_file() and os.access(repo_bin, os.X_OK):
        return repo_bin
    sys_bin = Path('/usr/bin/comos-pkg-verify')
    if sys_bin.is_file() and os.access(sys_bin, os.X_OK):
        return sys_bin
    return None


def _unique_pairs(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f'duplicate JSON field: {k}')
        obj[k] = v
    return obj


def _is_safe_rel(path: str) -> bool:
    if not isinstance(path, str) or not path or len(path) > 256 or path.startswith('/') or '\x00' in path:
        return False
    parts = path.split('/')
    return all(part not in ('', '.', '..') for part in parts)


def validate_manifest_dict(obj: dict, expect_abi=None, expect_arch=None, expect_role=None) -> dict:
    if not isinstance(obj, dict):
        raise ValueError('manifest must be a JSON object')
    extra = set(obj) - MANIFEST_FIELDS
    if extra:
        raise ValueError(f'forbidden or unknown manifest field: {sorted(extra)[0]}')
    missing = MANIFEST_FIELDS - set(obj)
    if missing:
        raise ValueError(f'missing manifest fields: {sorted(missing)}')
    if obj['schema'] != MANIFEST_SCHEMA:
        raise ValueError('unsupported manifest schema')
    if not isinstance(obj['name'], str) or not RE_NAME.fullmatch(obj['name']):
        raise ValueError('invalid package name')
    if not isinstance(obj['version'], str) or not RE_VERSION.fullmatch(obj['version']):
        raise ValueError('invalid package version')

    arch = obj['arch']
    if arch not in ('x86_64', 'noarch'):
        raise ValueError(f'unsupported arch: {arch}')
    if expect_arch and arch != 'noarch' and arch != expect_arch:
        raise ValueError(f'arch mismatch: got {arch}, expected {expect_arch} or noarch')

    abi = obj['abi']
    if not isinstance(abi, str) or not RE_TOKEN.fullmatch(abi):
        raise ValueError('invalid abi')
    if expect_abi and abi != expect_abi:
        raise ValueError(f'abi mismatch: got {abi}, expected {expect_abi}')

    role = obj['role']
    if role not in ('shared', 'workstation', 'server'):
        raise ValueError(f'invalid role: {role}')
    if expect_role and role != 'shared' and role != expect_role:
        raise ValueError(f'role mismatch: got {role}, expected {expect_role} or shared')

    if obj['category'] not in ('cdk', 'tool', 'kernel-sis', 'app', 'runtime'):
        raise ValueError('invalid category')
    if not isinstance(obj['license'], str) or not RE_TOKEN.fullmatch(obj['license']):
        raise ValueError('invalid license')
    if not isinstance(obj['payload_sha256'], str) or not RE_SHA256.fullmatch(obj['payload_sha256']):
        raise ValueError('invalid payload_sha256')
    pbytes = obj['payload_bytes']
    if type(pbytes) is not int or not 1 <= pbytes <= PAYLOAD_LIMIT:
        raise ValueError('invalid payload_bytes')
    if not isinstance(obj['signer'], str) or not RE_SIGNER.fullmatch(obj['signer']):
        raise ValueError('invalid signer')

    exports = obj['exports']
    if not isinstance(exports, list) or len(exports) > 256:
        raise ValueError('invalid exports list')
    seen = set()
    for item in exports:
        if not _is_safe_rel(item) or not item.startswith(EXPORT_PREFIXES) or '/' not in item:
            raise ValueError(f'invalid export path: {item}')
        if item in seen:
            raise ValueError(f'duplicate export path: {item}')
        seen.add(item)
    return obj


def _rust_verify_file(kind: str, path: Path, expect_abi=None, expect_arch=None, expect_role=None):
    verifier = _rust_verify_bin()
    if verifier is None:
        return
    cmd = [str(verifier), kind, str(path)]
    if kind == 'manifest':
        if expect_abi:
            cmd += ['--expect-abi', expect_abi]
        if expect_arch:
            cmd += ['--expect-arch', expect_arch]
        if expect_role:
            cmd += ['--expect-role', expect_role]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise ValueError((proc.stderr or proc.stdout).strip() or 'rust verifier rejected file')


def keygen(signer_id: str, out_dir: Path) -> dict:
    if not RE_SIGNER.fullmatch(signer_id):
        raise ValueError('invalid signer_id')
    out_dir = Path(out_dir)
    out_dir.mkdir(mode=0o755, parents=True, exist_ok=True)
    priv = out_dir / f'{signer_id}.key.pem'
    pub = out_dir / f'{signer_id}.pub.pem'
    if os.path.lexists(priv) or os.path.lexists(pub):
        raise ValueError('key files already exist; refusing overwrite')
    subprocess.run(['openssl', 'genpkey', '-algorithm', 'ED25519', '-out', str(priv)],
                   check=True, capture_output=True)
    os.chmod(priv, 0o600)
    subprocess.run(['openssl', 'pkey', '-in', str(priv), '-pubout', '-out', str(pub)],
                   check=True, capture_output=True)
    os.chmod(pub, 0o644)
    return {'signer': signer_id, 'private_key': str(priv), 'public_key': str(pub)}


def _atomic_write_bytes(path: Path, data: bytes, mode: int = 0o644):
    parent = path.parent
    parent_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    tmp_name = '.pkg-tmp-' + secrets.token_hex(10)
    created = False
    try:
        fd = os.open(
            tmp_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            mode,
            dir_fd=parent_fd,
        )
        created = True
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path.name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
        created = False
        os.fsync(parent_fd)
    finally:
        if created:
            try:
                os.unlink(tmp_name, dir_fd=parent_fd)
            except FileNotFoundError:
                pass
        os.close(parent_fd)


def pack_package(manifest_meta: dict, src_dir: Path, priv_key: Path, out_tar: Path) -> dict:
    src_dir = Path(src_dir)
    priv_key = Path(priv_key)
    out_tar = Path(out_tar)
    if not src_dir.is_dir() or os.path.islink(src_dir):
        raise ValueError('src_dir must be a regular directory')
    if not priv_key.is_file() or os.path.islink(priv_key):
        raise ValueError('private key must be a regular file')

    canon_src = Path(os.path.realpath(src_dir))
    payload_buf = io.BytesIO()
    regular_files = set()

    entries = []
    for root, dirs, files in os.walk(canon_src, followlinks=False):
        dirs.sort()
        files.sort()
        root_p = Path(root)
        for d in dirs:
            p = root_p / d
            if os.path.islink(p):
                raise ValueError(f'symlinks forbidden in source payload: {p}')
            rel = p.relative_to(canon_src).as_posix()
            if not _is_safe_rel(rel):
                raise ValueError(f'unsafe relative dir path: {rel}')
            entries.append(('dir', rel, p))
        for fn in files:
            p = root_p / fn
            if os.path.islink(p):
                raise ValueError(f'symlinks forbidden in source payload: {p}')
            st = p.lstat()
            if not stat.S_ISREG(st.st_mode):
                raise ValueError(f'only regular files allowed in payload: {p}')
            if st.st_mode & (stat.S_ISUID | stat.S_ISGID):
                raise ValueError(f'setuid/setgid forbidden in payload: {p}')
            rel = p.relative_to(canon_src).as_posix()
            if not _is_safe_rel(rel):
                raise ValueError(f'unsafe relative file path: {rel}')
            entries.append(('file', rel, p))
            regular_files.add(rel)

    with tarfile.open(fileobj=payload_buf, mode='w:gz', format=tarfile.USTAR_FORMAT) as tf:
        for kind, rel, p in entries:
            ti = tarfile.TarInfo(rel)
            ti.uid = 0
            ti.gid = 0
            ti.uname = 'root'
            ti.gname = 'root'
            ti.mtime = 0
            if kind == 'dir':
                ti.type = tarfile.DIRTYPE
                ti.mode = 0o755
                tf.addfile(ti)
            else:
                raw = p.read_bytes()
                ti.size = len(raw)
                is_exec = bool(p.stat().st_mode & stat.S_IXUSR) or rel.startswith('bin/')
                ti.mode = 0o755 if is_exec else 0o644
                tf.addfile(ti, io.BytesIO(raw))

    payload_bytes = payload_buf.getvalue()
    manifest = dict(manifest_meta)
    manifest['schema'] = MANIFEST_SCHEMA
    manifest['payload_sha256'] = hashlib.sha256(payload_bytes).hexdigest()
    manifest['payload_bytes'] = len(payload_bytes)
    validate_manifest_dict(manifest)

    for exp in manifest['exports']:
        if exp not in regular_files:
            raise ValueError(f'exported file missing from payload: {exp}')

    manifest_raw = (json.dumps(manifest, ensure_ascii=True, indent=2) + '\n').encode('utf-8')

    tmp_dir = out_tar.parent
    tmp_dir.mkdir(parents=True, exist_ok=True)
    stage_prefix = secrets.token_hex(8)
    m_path = tmp_dir / f'.{stage_prefix}-manifest.json'
    s_path = tmp_dir / f'.{stage_prefix}-manifest.sig'
    try:
        m_path.write_bytes(manifest_raw)
        _rust_verify_file('manifest', m_path)
        subprocess.run(
            ['openssl', 'pkeyutl', '-sign', '-inkey', str(priv_key), '-rawin',
             '-in', str(m_path), '-out', str(s_path)],
            check=True,
            capture_output=True,
        )
        sig_bytes = s_path.read_bytes()
    finally:
        m_path.unlink(missing_ok=True)
        s_path.unlink(missing_ok=True)

    outer_buf = io.BytesIO()
    with tarfile.open(fileobj=outer_buf, mode='w', format=tarfile.USTAR_FORMAT) as tf:
        for name, data in (('manifest.json', manifest_raw), ('manifest.sig', sig_bytes), ('payload.tar.gz', payload_bytes)):
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            ti.mode = 0o644
            ti.uid = 0
            ti.gid = 0
            ti.mtime = 0
            tf.addfile(ti, io.BytesIO(data))

    _atomic_write_bytes(out_tar, outer_buf.getvalue(), mode=0o644)
    return {
        'package': str(out_tar),
        'name': manifest['name'],
        'version': manifest['version'],
        'store_id': f"{manifest['name']}-{manifest['version']}-{manifest['payload_sha256'][:12]}",
        'payload_sha256': manifest['payload_sha256'],
        'payload_bytes': manifest['payload_bytes'],
    }


def verify_package(pkg_tar: Path, trust_dir: Path, expect_abi=DEFAULT_ABI,
                   expect_arch=DEFAULT_ARCH, expect_role=DEFAULT_ROLE) -> tuple[dict, bytes]:
    pkg_tar = Path(pkg_tar)
    trust_dir = Path(trust_dir)
    if not pkg_tar.is_file() or os.path.islink(pkg_tar):
        raise ValueError('package archive must be a regular non-symlink file')

    with tarfile.open(pkg_tar, mode='r:*') as tf:
        members = tf.getmembers()
        names = [m.name for m in members]
        if sorted(names) != ['manifest.json', 'manifest.sig', 'payload.tar.gz'] or len(names) != 3:
            raise ValueError('package archive must contain strictly manifest.json, manifest.sig, payload.tar.gz')
        blobs = {}
        for m in members:
            if not m.isreg():
                raise ValueError(f'non-regular outer package member: {m.name}')
            limit = MANIFEST_LIMIT if m.name != 'payload.tar.gz' else PAYLOAD_LIMIT
            if m.size <= 0 or m.size > limit:
                raise ValueError(f'outer member size out of bounds: {m.name}')
            with tf.extractfile(m) as f:
                blobs[m.name] = f.read(limit + 1)
            if len(blobs[m.name]) > limit:
                raise ValueError(f'outer member exceeded size limit: {m.name}')

    manifest = json.loads(blobs['manifest.json'].decode('utf-8'), object_pairs_hook=_unique_pairs)
    validate_manifest_dict(manifest, expect_abi=expect_abi, expect_arch=expect_arch, expect_role=expect_role)

    pub_key = trust_dir / f"{manifest['signer']}.pub.pem"
    if not pub_key.is_file() or os.path.islink(pub_key):
        raise ValueError(f"untrusted or missing signer public key: {manifest['signer']}")

    # Verify manifest with Rust verifier (if built) and Ed25519 signature with OpenSSL
    tag = secrets.token_hex(8)
    tmp_base = trust_dir.parent if trust_dir.parent.is_dir() and os.access(trust_dir.parent, os.W_OK) else Path('/tmp')
    m_tmp = tmp_base / f'.verify-{tag}.json'
    s_tmp = tmp_base / f'.verify-{tag}.sig'
    try:
        m_tmp.write_bytes(blobs['manifest.json'])
        s_tmp.write_bytes(blobs['manifest.sig'])
        _rust_verify_file('manifest', m_tmp, expect_abi=expect_abi, expect_arch=expect_arch, expect_role=expect_role)
        proc = subprocess.run(
            ['openssl', 'pkeyutl', '-verify', '-pubin', '-inkey', str(pub_key),
             '-rawin', '-in', str(m_tmp), '-sigfile', str(s_tmp)],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise ValueError('Ed25519 signature verification failed')
    finally:
        m_tmp.unlink(missing_ok=True)
        s_tmp.unlink(missing_ok=True)

    payload_raw = blobs['payload.tar.gz']
    if len(payload_raw) != manifest['payload_bytes']:
        raise ValueError('payload byte count mismatch')
    if hashlib.sha256(payload_raw).hexdigest() != manifest['payload_sha256']:
        raise ValueError('payload SHA-256 mismatch')

    payload_files = set()
    with tarfile.open(fileobj=io.BytesIO(payload_raw), mode='r:gz') as ptf:
        for m in ptf.getmembers():
            if m.issym() or m.islnk() or m.ischr() or m.isblk() or m.isfifo():
                raise ValueError(f'forbidden special/link entry in payload: {m.name}')
            if m.mode & (stat.S_ISUID | stat.S_ISGID):
                raise ValueError(f'setuid/setgid mode forbidden in payload: {m.name}')
            if not _is_safe_rel(m.name):
                raise ValueError(f'unsafe payload path: {m.name}')
            if m.isreg():
                payload_files.add(m.name)
            elif not m.isdir():
                raise ValueError(f'unsupported payload member type: {m.name}')

    for exp in manifest['exports']:
        if exp not in payload_files:
            raise ValueError(f'exported path missing in payload: {exp}')

    return manifest, payload_raw


class PkgStore:
    """Transactional package store and atomic generation switcher."""

    def __init__(self, pkg_root=None, trust_dir=None, abi=DEFAULT_ABI, arch=DEFAULT_ARCH, role=DEFAULT_ROLE):
        self.root = Path(pkg_root or default_pkg_root())
        self.trust_dir = Path(trust_dir or default_trust_dir(self.root))
        self.abi = abi
        self.arch = arch
        self.role = role
        self.store_dir = self.root / 'store'
        self.gen_dir = self.root / 'generations'
        self.current_link = self.root / 'current'

    def _ensure_dirs(self):
        self.root.mkdir(mode=0o755, parents=True, exist_ok=True)
        self.store_dir.mkdir(mode=0o755, exist_ok=True)
        self.gen_dir.mkdir(mode=0o755, exist_ok=True)
        self.trust_dir.mkdir(mode=0o755, exist_ok=True)

    def _lock(self):
        self._ensure_dirs()
        fd = os.open(self.root / '.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        return fd

    def _read_manifest(self, store_id: str) -> dict:
        if not RE_STORE_ID.fullmatch(store_id):
            raise ValueError(f'invalid store_id: {store_id}')
        mfile = self.store_dir / store_id / 'manifest.json'
        if not mfile.is_file() or os.path.islink(mfile):
            raise ValueError(f'missing store manifest for {store_id}')
        obj = json.loads(mfile.read_text(encoding='utf-8'), object_pairs_hook=_unique_pairs)
        return validate_manifest_dict(obj)

    def _current_generation_num(self) -> int | None:
        if not os.path.lexists(self.current_link):
            return None
        if not os.path.islink(self.current_link):
            raise ValueError('current pointer is not a symlink')
        target = os.readlink(self.current_link)
        parts = Path(target).parts
        if len(parts) != 2 or parts[0] != 'generations' or not parts[1].isdigit():
            raise ValueError(f'invalid current symlink target: {target}')
        return int(parts[1])

    def _read_generation(self, gen_num: int) -> dict:
        gfile = self.gen_dir / str(gen_num) / 'generation.json'
        if not gfile.is_file() or os.path.islink(gfile):
            raise ValueError(f'generation {gen_num} missing')
        _rust_verify_file('generation', gfile)
        obj = json.loads(gfile.read_text(encoding='utf-8'), object_pairs_hook=_unique_pairs)
        if obj.get('schema') != GENERATION_SCHEMA or type(obj.get('generation')) is not int:
            raise ValueError('invalid generation metadata')
        return obj

    def _next_generation_num(self) -> int:
        nums = [int(p.name) for p in self.gen_dir.iterdir() if p.is_dir() and p.name.isdigit()] if self.gen_dir.is_dir() else []
        return (max(nums) + 1) if nums else 1

    def _atomic_switch_current(self, gen_num: int):
        tmp_name = '.current.tmp.' + secrets.token_hex(8)
        tmp_path = self.root / tmp_name
        os.symlink(f'generations/{gen_num}', tmp_path)
        os.replace(tmp_path, self.current_link)
        dir_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)

    def _commit_generation(self, store_ids: list[str]) -> dict:
        sorted_ids = sorted(set(store_ids))
        manifests = {sid: self._read_manifest(sid) for sid in sorted_ids}

        # Verify no duplicate package names and no export collisions
        seen_names = {}
        export_owners = {}
        for sid, man in manifests.items():
            name = man['name']
            if name in seen_names:
                raise ValueError(f'multiple versions active for package {name}')
            seen_names[name] = sid
            for exp in man['exports']:
                if exp in export_owners:
                    raise ValueError(f'export conflict on {exp}: {export_owners[exp]} vs {sid}')
                export_owners[exp] = sid

        next_gen = self._next_generation_num()
        stage_dir = self.gen_dir / f'.stage-{next_gen}-{secrets.token_hex(6)}'
        final_dir = self.gen_dir / str(next_gen)
        stage_dir.mkdir(mode=0o755, parents=True)
        try:
            for exp, sid in export_owners.items():
                link_path = stage_dir / exp
                link_path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
                target_file = self.store_dir / sid / 'root' / exp
                rel_target = os.path.relpath(target_file, final_dir / Path(exp).parent)
                os.symlink(rel_target, link_path)

            gen_meta = {
                'schema': GENERATION_SCHEMA,
                'generation': next_gen,
                'created_unix': int(time.time()),
                'packages': sorted_ids,
            }
            gfile = stage_dir / 'generation.json'
            _atomic_write_bytes(gfile, (json.dumps(gen_meta, indent=2) + '\n').encode('utf-8'), mode=0o444)
            _rust_verify_file('generation', gfile)
            os.replace(stage_dir, final_dir)
            self._atomic_switch_current(next_gen)
            return gen_meta
        except Exception:
            shutil.rmtree(stage_dir, ignore_errors=True)
            raise

    def install(self, pkg_tar: Path, activate: bool = True) -> dict:
        lock_fd = self._lock()
        try:
            manifest, payload_raw = verify_package(
                Path(pkg_tar),
                self.trust_dir,
                expect_abi=self.abi,
                expect_arch=self.arch,
                expect_role=self.role,
            )
            store_id = f"{manifest['name']}-{manifest['version']}-{manifest['payload_sha256'][:12]}"
            dest_dir = self.store_dir / store_id
            if not dest_dir.exists():
                stage = self.store_dir / f'.tmp-{secrets.token_hex(8)}'
                root_sub = stage / 'root'
                root_sub.mkdir(mode=0o755, parents=True)
                try:
                    with tarfile.open(fileobj=io.BytesIO(payload_raw), mode='r:gz') as ptf:
                        for m in ptf.getmembers():
                            target = root_sub / m.name
                            if m.isdir():
                                target.mkdir(mode=0o755, parents=True, exist_ok=True)
                            else:
                                target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
                                with ptf.extractfile(m) as src_f:
                                    data = src_f.read()
                                mode = 0o555 if (m.name.startswith('bin/') or (m.mode & stat.S_IXUSR)) else 0o444
                                _atomic_write_bytes(target, data, mode=mode)
                    _atomic_write_bytes(
                        stage / 'manifest.json',
                        (json.dumps(manifest, indent=2) + '\n').encode('utf-8'),
                        mode=0o444,
                    )
                    os.replace(stage, dest_dir)
                except Exception:
                    shutil.rmtree(stage, ignore_errors=True)
                    raise

            gen_meta = None
            if activate:
                cur = self._current_generation_num()
                active_ids = self._read_generation(cur)['packages'] if cur is not None else []
                filtered = [sid for sid in active_ids if self._read_manifest(sid)['name'] != manifest['name']]
                filtered.append(store_id)
                gen_meta = self._commit_generation(filtered)

            return {
                'store_id': store_id,
                'name': manifest['name'],
                'version': manifest['version'],
                'activated': activate,
                'generation': gen_meta['generation'] if gen_meta else self._current_generation_num(),
            }
        finally:
            os.close(lock_fd)

    def activate(self, store_id: str) -> dict:
        lock_fd = self._lock()
        try:
            man = self._read_manifest(store_id)
            cur = self._current_generation_num()
            active_ids = self._read_generation(cur)['packages'] if cur is not None else []
            filtered = [sid for sid in active_ids if self._read_manifest(sid)['name'] != man['name']]
            filtered.append(store_id)
            return self._commit_generation(filtered)
        finally:
            os.close(lock_fd)

    def deactivate(self, pkg_name: str) -> dict:
        if not RE_NAME.fullmatch(pkg_name):
            raise ValueError('invalid package name')
        lock_fd = self._lock()
        try:
            cur = self._current_generation_num()
            if cur is None:
                raise ValueError('no active generation')
            active_ids = self._read_generation(cur)['packages']
            filtered = [sid for sid in active_ids if self._read_manifest(sid)['name'] != pkg_name]
            if len(filtered) == len(active_ids):
                raise ValueError(f'package not active: {pkg_name}')
            return self._commit_generation(filtered)
        finally:
            os.close(lock_fd)

    def rollback(self, target_gen: int | None = None) -> dict:
        lock_fd = self._lock()
        try:
            cur = self._current_generation_num()
            if cur is None:
                raise ValueError('no active generation to roll back from')
            if target_gen is None:
                if cur <= 1:
                    raise ValueError('no previous generation available for rollback')
                target_gen = cur - 1
            meta = self._read_generation(target_gen)
            for sid in meta['packages']:
                self._read_manifest(sid)
            self._atomic_switch_current(target_gen)
            return {'rolled_back_from': cur, 'generation': target_gen, 'packages': meta['packages']}
        finally:
            os.close(lock_fd)

    def list_installed(self) -> list[dict]:
        if not self.store_dir.is_dir():
            return []
        cur = self._current_generation_num()
        active_set = set(self._read_generation(cur)['packages']) if cur is not None else set()
        rows = []
        for entry in sorted(self.store_dir.iterdir(), key=lambda p: p.name):
            if not entry.is_dir() or entry.name.startswith('.tmp-'):
                continue
            man = self._read_manifest(entry.name)
            rows.append({
                'store_id': entry.name,
                'name': man['name'],
                'version': man['version'],
                'abi': man['abi'],
                'role': man['role'],
                'category': man['category'],
                'active': entry.name in active_set,
                'exports': man['exports'],
            })
        return rows

    def list_generations(self) -> list[dict]:
        if not self.gen_dir.is_dir():
            return []
        cur = self._current_generation_num()
        rows = []
        nums = sorted(int(p.name) for p in self.gen_dir.iterdir() if p.is_dir() and p.name.isdigit())
        for n in nums:
            meta = self._read_generation(n)
            rows.append({
                'generation': n,
                'active': n == cur,
                'created_unix': meta['created_unix'],
                'packages': meta['packages'],
            })
        return rows

    def status(self) -> dict:
        cur = self._current_generation_num()
        active_pkgs = self._read_generation(cur)['packages'] if cur is not None else []
        return {
            'schema': 'comos.pkg.status.v1',
            'pkg_root': str(self.root),
            'abi': self.abi,
            'arch': self.arch,
            'role': self.role,
            'current_generation': cur,
            'active_packages': active_pkgs,
            'installed_count': len(self.list_installed()),
        }


def build_repo_index(repo_dir: Path, trust_dir: Path, expect_abi=DEFAULT_ABI,
                     expect_arch=DEFAULT_ARCH, expect_role=DEFAULT_ROLE) -> dict:
    repo_dir = Path(repo_dir)
    trust_dir = Path(trust_dir)
    if not repo_dir.is_dir():
        raise ValueError('repo_dir must exist')
    packages = []
    for item in sorted(repo_dir.iterdir(), key=lambda p: p.name):
        if not item.name.endswith('.comos-pkg.tar') or not item.is_file():
            continue
        manifest, _ = verify_package(
            item,
            trust_dir,
            expect_abi=expect_abi,
            expect_arch=expect_arch,
            expect_role=expect_role,
        )
        packages.append({
            'file': item.name,
            'archive_sha256': hashlib.sha256(item.read_bytes()).hexdigest(),
            'manifest': manifest,
        })
    index = {
        'schema': INDEX_SCHEMA,
        'created_unix': int(time.time()),
        'packages': packages,
    }
    _atomic_write_bytes(repo_dir / 'index.json', (json.dumps(index, indent=2) + '\n').encode('utf-8'), mode=0o644)
    return index


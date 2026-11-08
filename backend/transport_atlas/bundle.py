"""Phase 8B: portable verification and restore of an evidence bundle (see build_evidence_bundle.py).

``verify_bundle`` is read-only. It checks every file against ``manifest.json`` (presence, size,
SHA-256), that ``SHA256SUMS``/``SHA1SUMS`` agree, that no partial ``*.part`` file is present,
and that every snapshot recorded in the manifest has its archive (with the snapshot's content
SHA-256) and its provenance sidecar. It never repairs anything.

``restore_bundle`` copies one database (``post`` = after the historical import, ``pre`` =
before it) plus every bundled archive into a NEW, empty destination laid out like a
repository (``data/transport_atlas.duckdb``, ``data/raw/<source>/...``). Each file is written to
a temporary name, fsynced, hash-checked and published without overwriting. On any error the
files this call created are removed. It then opens the restored database read-only and
checks that every ``feed_snapshots.raw_zip_path`` resolves under the destination with the
right SHA-256. Stored paths are repository-relative (``data\\raw\\...``), so the restored tree
works wherever it is placed on Windows; the app must run with the destination as its working
directory (``scripts/start_local.ps1`` does this).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path, PureWindowsPath
from uuid import uuid4

KNOWN = {'manifest.json', 'SHA256SUMS', 'SHA1SUMS', 'README-RESTORE.md'}
# Windows' classic MAX_PATH (260 incl. terminator) applies unless long paths are enabled system-wide;
# archive names are 64 hex characters, so a deep destination folder can exceed it.
MAX_PATH = 259
PART_SUFFIX = len('.12345678.part')


class BundleError(RuntimeError):
    pass


def _digest(path: Path, algo='sha256') -> str:
    h = hashlib.new(algo)
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _sums(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.strip():
            digest, rel = line.rstrip('\r').split('  ', 1)
            out[rel] = digest
    return out


def verify_bundle(bundle) -> dict:
    """Read-only check of a bundle. Returns {'ok', 'errors', 'warnings', 'files', 'bytes'}."""
    bundle = Path(bundle)
    errors, warnings = [], []
    try:
        manifest = json.loads((bundle / 'manifest.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        return {'ok': False, 'errors': [f'manifest.json unreadable: {exc}'], 'warnings': [], 'files': 0, 'bytes': 0}
    files = manifest.get('files') or []
    listed = set()
    for e in files:
        rel = e['path']
        listed.add(rel)
        f = bundle / rel
        if not f.is_file():
            errors.append(f'missing file: {rel}')
            continue
        if f.stat().st_size != e['bytes']:
            errors.append(f'size mismatch: {rel} ({f.stat().st_size} != {e["bytes"]})')
            continue
        if _digest(f) != e['sha256']:
            errors.append(f'SHA-256 mismatch: {rel}')
    try:
        sums = _sums(bundle / 'SHA256SUMS')
        if sums != {e['path']: e['sha256'] for e in files}:
            errors.append('SHA256SUMS does not agree with manifest.json')
    except (OSError, ValueError) as exc:
        errors.append(f'SHA256SUMS unreadable: {exc}')
    try:
        for rel, sha1 in _sums(bundle / 'SHA1SUMS').items():
            if not (bundle / rel).is_file() or _digest(bundle / rel, 'sha1') != sha1:
                errors.append(f'SHA-1 mismatch or missing: {rel}')
    except (OSError, ValueError) as exc:
        errors.append(f'SHA1SUMS unreadable: {exc}')
    for f in bundle.rglob('*'):
        if f.is_file():
            rel = f.relative_to(bundle).as_posix()
            if f.name.endswith('.part') or '.part' in f.suffixes:
                errors.append(f'partial file from an interrupted copy: {rel}')
            elif rel not in listed and rel not in KNOWN:
                warnings.append(f'file not in manifest: {rel}')
    roles = {}
    for e in files:
        roles.setdefault(e['role'], []).append(e)
    for role in ('post_import_database', 'pre_import_backup'):
        if role not in roles:
            errors.append(f'no {role} in the bundle')
    for snap in (manifest.get('real_database') or {}).get('snapshots', []):
        archives = [e for e in roles.get('snapshot_archive', []) if e.get('snapshot_id') == snap['snapshot_id']]
        if not archives:
            errors.append(f"missing archive for snapshot {snap['snapshot_id']} ({snap['source_id']})")
        elif archives[0]['sha256'] != snap['content_sha256']:
            errors.append(f"archive SHA-256 differs from snapshot {snap['snapshot_id']}")
        if not [e for e in roles.get('snapshot_provenance', []) if e.get('snapshot_id') == snap['snapshot_id']]:
            errors.append(f"missing provenance sidecar for snapshot {snap['snapshot_id']} ({snap['source_id']})")
    return {'ok': not errors, 'errors': errors, 'warnings': warnings, 'files': len(files),
            'bytes': sum(e['bytes'] for e in files), 'manifest': {k: manifest.get(k) for k in ('phase', 'created_at_utc')}}


def _copy_verified(src: Path, dst: Path, sha256: str, created: list[Path], copy=shutil.copyfile) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_name(f'{dst.name}.{uuid4().hex[:8]}.part')
    try:
        copy(src, part)
        with open(part, 'rb+') as f:
            os.fsync(f.fileno())
        if _digest(part) != sha256:
            raise BundleError(f'copied bytes differ from the manifest for {src.name}')
        try:
            os.link(part, dst)  # atomic, never replaces an existing file
        except FileExistsError as exc:
            raise BundleError(f'destination file already exists: {dst}') from exc
        created.append(dst)
    finally:
        part.unlink(missing_ok=True)


def _check_destination(dest: Path, bundle: Path, live_root: Path | None) -> None:
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise BundleError(f'destination must be a new or empty folder: {dest}')
    if dest == bundle or bundle in dest.parents:
        raise BundleError('destination must not be inside the bundle')
    if live_root is not None:
        scratch = live_root / 'data' / 'local-verification'
        if dest == live_root or dest in live_root.parents:
            raise BundleError('destination must not be the live repository or one of its parent folders')
        if live_root in dest.parents and scratch not in dest.parents:
            raise BundleError('destination inside the live repository is allowed only under data/local-verification/')


def restore_bundle(bundle, dest, *, which: str = 'post', live_root=None, copy=shutil.copyfile) -> dict:
    """Restore into a NEW folder; never touches any other path. See module docstring."""
    bundle, dest = Path(bundle).resolve(), Path(dest).resolve()
    live_root = Path(live_root).resolve() if live_root else None
    if which not in ('post', 'pre'):
        raise BundleError("which must be 'post' or 'pre'")
    report = verify_bundle(bundle)
    if not report['ok']:
        raise BundleError('bundle verification failed: ' + '; '.join(report['errors'][:5]))
    _check_destination(dest, bundle, live_root)
    files = json.loads((bundle / 'manifest.json').read_text(encoding='utf-8'))['files']
    role = 'post_import_database' if which == 'post' else 'pre_import_backup'
    db_entry = next(e for e in files if e['role'] == role and e['path'].endswith('.duckdb'))
    targets = [Path('data') / 'transport_atlas.duckdb'] + [
        _repo_path(e['original_path']) for e in files if e['role'] in ('snapshot_archive', 'snapshot_provenance')]
    longest = max(len(str(dest / t)) for t in targets) + PART_SUFFIX
    if os.name == 'nt' and longest > MAX_PATH:
        raise BundleError(f'destination path too long for Windows: the deepest restored file would need {longest} '
                          f'characters (limit {MAX_PATH}); choose a shorter folder such as C:\\TA-restore')
    dest.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    try:
        _copy_verified(bundle / db_entry['path'], dest / 'data' / 'transport_atlas.duckdb', db_entry['sha256'],
                       created, copy)
        for e in files:
            if e['role'] in ('snapshot_archive', 'snapshot_provenance'):
                rel = _repo_path(e['original_path'])
                _copy_verified(bundle / e['path'], dest / rel, e['sha256'], created, copy)
        check = check_restored(dest)
        if not check['ok']:
            raise BundleError('restored tree failed its check: ' + '; '.join(check['errors'][:5]))
    except BaseException:
        for f in reversed(created):
            f.unlink(missing_ok=True)
        raise
    return {'destination': str(dest), 'database': which, 'files_written': len(created), 'check': check}


def _repo_path(stored: str) -> Path:
    """A stored repository-relative path ('data\\raw\\...' or 'data/raw/...') as a local Path."""
    return Path(*PureWindowsPath(stored.replace('/', '\\')).parts)


def check_restored(root) -> dict:
    """Open root/data/transport_atlas.duckdb read-only and resolve every archive path under root."""
    import duckdb
    root = Path(root)
    db = root / 'data' / 'transport_atlas.duckdb'
    before = _digest(db)
    con = duckdb.connect(str(db), read_only=True)
    try:
        snaps = con.execute('SELECT snapshot_id, source_id, content_sha256, raw_zip_path FROM feed_snapshots '
                            'ORDER BY source_id, snapshot_id').fetchall()
        selection = con.execute('SELECT source_id, snapshot_id FROM selection_members ORDER BY source_id').fetchall()
    finally:
        con.close()
    errors, resolved = [], []
    for sid, source, sha, raw in snaps:
        p = _repo_path(raw)
        path = p if p.is_absolute() else root / p
        if not path.is_file():
            errors.append(f'archive for {sid} not found at {path}')
            continue
        if _digest(path) != sha:
            errors.append(f'archive for {sid} has the wrong SHA-256')
        if not Path(str(path) + '.provenance.json').is_file():
            errors.append(f'provenance sidecar for {sid} missing')
        resolved.append({'snapshot_id': sid, 'source_id': source, 'stored_path': raw, 'resolved': str(path)})
    if _digest(db) != before:
        errors.append('restored database changed while being checked')
    return {'ok': not errors, 'errors': errors, 'snapshots': resolved,
            'selection': [list(r) for r in selection]}

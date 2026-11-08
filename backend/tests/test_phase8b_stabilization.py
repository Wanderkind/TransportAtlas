"""Phase 8B: stabilization regressions (synthetic data only)."""
from __future__ import annotations

import pytest

from transport_atlas import timetable_diff as ttd


def _t(trip_id, start, stops, *, route='R', direction=0, headsign='x', shape=None, gap=300):
    return {'trip_id': trip_id, 'route_id': route, 'direction_id': direction, 'headsign': headsign,
            'service_id': 's', 'shape_id': shape, 'frequencies': [],
            'stops': [(i + 1, s, start + gap * i, start + gap * i) for i, s in enumerate(stops)]}


STOPS = ['S1', 'S2', 'S3', 'S4']


# -- A: direction_id = 0 is a real value, never "missing" -------------------------------------

@pytest.mark.parametrize('old,new,changed', [
    (0, None, True),    # known direction 0 vs unspecified: a metadata difference
    (None, 0, True),
    (0, 1, True),
    (1, 0, True),
    (0, 0, False),
    (None, None, False),
])
def test_direction_zero_is_not_conflated_with_missing(old, new, changed):
    r = ttd.diff_trips({'T': _t('T', 36000, STOPS, direction=old)}, {'T': _t('T', 36000, STOPS, direction=new)})
    [rec] = r['records']
    assert rec['status'] == ('changed' if changed else 'unchanged'), rec
    assert ('direction' in rec['change_kinds']) is changed
    if changed:
        assert 'direction changed' in rec['summary']
    assert rec['baseline']['direction_id'] == old and rec['comparison']['direction_id'] == new


def test_blank_headsign_and_shape_still_mean_missing():
    """Text fields: '' and None both mean 'not given' (intended normalization)."""
    r = ttd.diff_trips({'T': _t('T', 36000, STOPS, headsign='', shape='')},
                       {'T': _t('T', 36000, STOPS, headsign=None, shape=None)})
    [rec] = r['records']
    assert rec['status'] == 'unchanged' and rec['change_kinds'] == [] and rec['shape_id_changed'] is False


@pytest.mark.parametrize('old,new', [(0, None), (0, 1), (None, 0)])
def test_cross_id_matching_never_crosses_directions(old, new):
    """A different trip ID is matched only within the same (route, direction), 0 != None."""
    r = ttd.diff_trips({'A': _t('A', 36000, STOPS, direction=old)}, {'B': _t('B', 36000, STOPS, direction=new)})
    assert r['counts']['removed'] == 1 and r['counts']['added'] == 1 and r['matched_by'] == {}


def test_cross_id_matching_within_direction_zero():
    r = ttd.diff_trips({'A': _t('A', 36000, STOPS, direction=0)}, {'B': _t('B', 36000, STOPS, direction=0)})
    assert r['matched_by'] == {'identical_timetable_new_id': 1} and r['counts']['unchanged'] == 1


# -- B: trip detail never presents an unverified pair as a match ------------------------------

from fastapi.testclient import TestClient  # noqa: E402

from transport_atlas.api import create_app  # noqa: E402
from transport_atlas.storage import connect  # noqa: E402
from . import timetable_fixtures as tf  # noqa: E402
from .test_phase8a_timetable_diff import db  # noqa: E402,F401  (fixture: invented feeds A/B)


def detail(client, db, **params):
    return client.get(f'/api/v1/history/{tf.SOURCE}/timetable-trip',
                      params={'baseline': db['A'], 'comparison': db['B'], **params})


def test_trip_pairing_is_stated_truthfully(db):
    with TestClient(create_app(db['path'], db['backend'])) as client:
        ok = detail(client, db, baseline_trip='SHIFT_A', comparison_trip='SHIFT_B', date=tf.DAY).json()
        assert ok['pairing']['status'] == 'verified_match' and ok['pairing']['match_verified'] is True
        assert ok['pairing']['match']['stage'] == 'unique_similar_trip' and ok['pairing']['diff_status'] == 'changed'
        same = detail(client, db, baseline_trip='T_SAME', comparison_trip='T_SAME', date=tf.DAY).json()
        assert same['pairing']['status'] == 'verified_match' and same['pairing']['match']['stage'] == 'same_trip_id'
        # Two legitimate but unmatched trips: shown only as an explicitly unverified pair.
        bad = detail(client, db, baseline_trip='T_SAME', comparison_trip='NEWTRIP', date=tf.DAY).json()
        assert bad['pairing']['status'] == 'unverified_pair' and bad['pairing']['match_verified'] is False
        assert 'did NOT pair' in bad['pairing']['explanation'] and bad['pairing']['match'] is None
        assert bad['pairing']['baseline_trip_record']['paired_with'] == 'T_SAME'
        assert bad['pairing']['comparison_trip_record']['status'] == 'added'
        # No date: never verified.
        nodate = detail(client, db, baseline_trip='SHIFT_A', comparison_trip='SHIFT_B').json()
        assert nodate['pairing']['status'] == 'unverified_pair' and 'not checked' in nodate['pairing']['explanation']
        # Stale request: a pair verified for Friday, asked for Saturday (no service).
        stale = detail(client, db, baseline_trip='SHIFT_A', comparison_trip='SHIFT_B', date=tf.SATURDAY).json()
        assert stale['pairing']['status'] == 'unverified_pair' and stale['pairing']['match_verified'] is False
        # Outside coverage: incomparable, never verified.
        out = detail(client, db, baseline_trip='SHIFT_A', comparison_trip='SHIFT_B', date=tf.OUTSIDE).json()
        assert out['pairing']['status'] == 'unverified_pair' and 'incomparable' in out['pairing']['explanation']


def test_single_sided_detail_still_works(db):
    with TestClient(create_app(db['path'], db['backend'])) as client:
        gone = detail(client, db, baseline_trip='GONE', date=tf.DAY).json()
        assert gone['pairing']['status'] == 'single_trip' and gone['pairing']['diff_status'] == 'removed'
        assert gone['comparison_stops'] is None and len(gone['baseline_stops']) == 3
        new = detail(client, db, comparison_trip='NEWTRIP', date=tf.DAY).json()
        assert new['pairing']['diff_status'] == 'added'
        # EXC exists in B but its service is cancelled on DAY by calendar_dates.
        exc = detail(client, db, comparison_trip='EXC', date=tf.DAY).json()
        assert exc['pairing']['diff_status'] is None and 'does not operate' in exc['pairing']['explanation']
        assert detail(client, db, baseline_trip='GONE').json()['pairing']['status'] == 'single_trip'


def test_trip_detail_refusals(db):
    with TestClient(create_app(db['path'], db['backend'])) as client:
        assert detail(client, db, baseline_trip='NOPE', date=tf.DAY).status_code == 404
        assert detail(client, db).status_code == 422
        assert client.get(f'/api/v1/history/{tf.SOURCE}/timetable-trip', params={
            'baseline': db['A'], 'comparison': db['other'], 'baseline_trip': 'GONE'}).status_code == 422
        # Same snapshot on both sides: same trip ID is a verified identity match.
        same = client.get(f'/api/v1/history/{tf.SOURCE}/timetable-trip', params={
            'baseline': db['A'], 'comparison': db['A'], 'baseline_trip': 'GONE', 'comparison_trip': 'GONE',
            'date': tf.DAY}).json()
        assert same['pairing']['status'] == 'verified_match' and same['differences'] == []
    con = connect(db['path'], db['backend'])
    try:
        con.execute("UPDATE feed_snapshots SET import_status='failed' WHERE snapshot_id=?", (db['A'],))
        con.commit()
    finally:
        con.close()
    with TestClient(create_app(db['path'], db['backend'])) as client:
        r = detail(client, db, baseline_trip='GONE', date=tf.DAY)
        assert r.status_code == 422 and 'not ready' in r.json()['detail']


# -- C: optimized matching is output-identical to the frozen Phase 8A reference ----------------

import random  # noqa: E402

from . import reference_timetable_diff as reference  # noqa: E402


def _random_side(rnd, prefix, n, base=None):
    trips = {}
    pool = [f'S{k}' for k in range(12)]
    for i in range(n):
        if base and rnd.random() < 0.6:  # derive from a baseline trip: same or new ID, edits
            src = rnd.choice(list(base.values()))
            tid = src['trip_id'] if rnd.random() < 0.5 else f'{prefix}{i}'
            stops = [s[1] for s in src['stops']]
            if rnd.random() < 0.3 and len(stops) > 3:
                stops.pop(rnd.randrange(len(stops)))
            if rnd.random() < 0.2:
                stops.insert(rnd.randrange(len(stops)), rnd.choice(pool))
            start = src['stops'][0][3] + rnd.choice([0, 0, 60, 300, -300, 1800, 1801, 2400])
            route, direction = src['route_id'], src['direction_id'] if rnd.random() < 0.9 else rnd.choice([None, 0, 1])
        else:
            tid = f'{prefix}{i}'
            stops = rnd.sample(pool, rnd.randint(3, 8))
            start = rnd.randrange(5 * 3600, 26 * 3600, 60)
            route, direction = rnd.choice(['R1', 'R2', 'R3']), rnd.choice([None, 0, 1])
        if tid in trips:
            tid = f'{prefix}{i}'
        gap = rnd.choice([60, 120, 120, 180])
        trips[tid] = {'trip_id': tid, 'route_id': route, 'direction_id': direction,
                      'headsign': rnd.choice([None, '', 'x', 'y']), 'service_id': 's',
                      'shape_id': rnd.choice([None, 'a', 'b']),
                      'frequencies': [{'start_sec': 0}] if rnd.random() < 0.03 else [],
                      'stops': [(k + 1, st, start + gap * k, start + gap * k) for k, st in enumerate(stops)]}
    return trips


@pytest.mark.parametrize('seed', range(60))
def test_optimized_matching_equals_reference(seed):
    rnd = random.Random(seed)
    old = _random_side(rnd, 'O', rnd.randint(0, 60))
    new = _random_side(rnd, 'N', rnd.randint(0, 60), base=old)
    expected, actual = reference.diff_trips(old, new), ttd.diff_trips(old, new)
    strip = lambda o: {**o, 'records': [{k: v for k, v in r.items() if k != '_order'} for r in o['records']]}  # noqa: E731
    assert strip(actual) == strip(expected)
    assert actual['reconciliation']['complete']


def test_over_limit_is_counted_before_loading(db, monkeypatch):
    """The cap is enforced by COUNT(*) before any trip or stop_times row is materialized."""
    from transport_atlas.history import SnapshotHistory
    from datetime import date
    import transport_atlas.timetable_diff as mod
    monkeypatch.setattr(mod, 'MAX_TRIPS_PER_SIDE', 2)
    seen = []
    real_rows = mod.rows
    monkeypatch.setattr(mod, 'rows', lambda con, sql, params=(): (seen.append(sql.split()[1]), real_rows(con, sql, params))[1])
    con = connect(db['path'], db['backend'])
    try:
        r = SnapshotHistory(con).timetable_diff(tf.SOURCE, db['A'], db['B'], service_date=date.fromisoformat(tf.DAY))
    finally:
        con.close()
    assert r['status'] == 'unsupported' and 'cap' in r['reason']
    assert seen == ['COUNT(*)']  # nothing else was read


# -- D: portable bundle verification, restore and relocation (synthetic) ------------------------

import hashlib  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

from transport_atlas import bundle as bun  # noqa: E402
from transport_atlas.ingest import import_file  # noqa: E402
from . import history_fixtures as hf  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def _sha(p, algo='sha256'):
    return hashlib.new(algo, Path(p).read_bytes()).hexdigest()


@pytest.fixture
def synthetic_bundle(tmp_path, monkeypatch):
    pytest.importorskip('duckdb')
    repo = tmp_path / 'origin repo'
    (repo / 'data').mkdir(parents=True)
    zips = hf.build(tmp_path / 'zips')
    for key, source in (('v1', hf.SOURCE), ('other', hf.OTHER_SOURCE)):
        Path(str(zips[key]) + '.provenance.json').write_text(json.dumps(
            {'source_id': source, 'sha256': _sha(zips[key]), 'retrieved_at': '2026-11-07T00:00:00+00:00'}),
            encoding='utf-8')
    monkeypatch.chdir(repo)  # archive paths are stored relative to the repository root, like the real DB
    con = connect('data/transport_atlas.duckdb', 'duckdb')
    try:
        import_file(con, zips['v1'], source_id=hf.SOURCE, archive_dir=Path('data') / 'raw', publisher='SYNTHETIC')
    finally:
        con.close()  # Windows: an open DuckDB file cannot be copied
    pre = tmp_path / 'pre.duckdb'
    shutil.copyfile(repo / 'data' / 'transport_atlas.duckdb', pre)
    con = connect('data/transport_atlas.duckdb', 'duckdb')
    try:
        import_file(con, zips['other'], source_id=hf.OTHER_SOURCE, archive_dir=Path('data') / 'raw', publisher='SYNTHETIC')
        snaps = con.execute('SELECT snapshot_id, source_id, content_sha256, raw_zip_path FROM feed_snapshots').fetchall()
    finally:
        con.close()
    monkeypatch.chdir(tmp_path)
    b = tmp_path / 'bundle'
    entries = []

    def add(src, rel, role, **extra):
        (b / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, b / rel)
        entries.append({'path': rel, 'role': role, 'bytes': Path(src).stat().st_size, 'sha256': _sha(src), **extra})

    add(repo / 'data' / 'transport_atlas.duckdb', 'database/x/transport_atlas.duckdb', 'post_import_database')
    add(pre, 'pre-import-database/transport_atlas.duckdb', 'pre_import_backup')
    for sid, source, sha, raw in snaps:
        z = repo / bun._repo_path(raw)
        add(z, f'archives/{source}/{z.name}', 'snapshot_archive', source_id=source, snapshot_id=sid, original_path=raw)
        add(Path(str(z) + '.provenance.json'), f'archives/{source}/{z.name}.provenance.json', 'snapshot_provenance',
            source_id=source, snapshot_id=sid, original_path=raw + '.provenance.json')
    manifest = {'phase': 'test', 'created_at_utc': 'x', 'files': entries,
                'real_database': {'snapshots': [{'snapshot_id': s, 'source_id': src, 'content_sha256': h}
                                                for s, src, h, _ in snaps]}}
    (b / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    (b / 'SHA256SUMS').write_text(''.join(f"{e['sha256']}  {e['path']}\n" for e in entries), encoding='utf-8')
    arch = next(e for e in entries if e['role'] == 'snapshot_archive')
    (b / 'SHA1SUMS').write_text(f"{_sha(b / arch['path'], 'sha1')}  {arch['path']}\n", encoding='utf-8')
    return b, snaps


def test_bundle_verifies_restores_and_survives_relocation(synthetic_bundle, tmp_path):
    b, snaps = synthetic_bundle
    assert bun.verify_bundle(b)['ok']
    dest = tmp_path / 'Other D' / 'restored'  # spaces kept; short enough for Windows MAX_PATH
    out = bun.restore_bundle(b, dest)
    assert out['files_written'] == 5 and out['check']['ok']
    assert {s['stored_path'] for s in out['check']['snapshots']} == {raw for *_, raw in snaps}
    assert all(Path(s['resolved']).is_relative_to(dest) for s in out['check']['snapshots'])
    # Move the whole restored tree somewhere else (another "machine/drive"): it still resolves.
    moved = tmp_path / 'moved again' / 'atlas'
    moved.parent.mkdir()
    shutil.move(str(dest), str(moved))
    again = bun.check_restored(moved)
    assert again['ok'] and all(Path(s['resolved']).is_relative_to(moved) for s in again['snapshots'])
    assert not list(moved.rglob('*.part'))
    pre = bun.restore_bundle(b, tmp_path / 'pre restore', which='pre')
    assert pre['check']['ok'] and len(pre['check']['snapshots']) == 1


def _flip(path):
    data = bytearray(path.read_bytes())
    data[-1] ^= 0xFF
    path.write_bytes(bytes(data))


def _drop_role(b, role):
    m = json.loads((b / 'manifest.json').read_text(encoding='utf-8'))
    m['files'] = [e for e in m['files'] if e['role'] != role]
    (b / 'manifest.json').write_text(json.dumps(m), encoding='utf-8')
    (b / 'SHA256SUMS').write_text(''.join(f"{e['sha256']}  {e['path']}\n" for e in m['files']), encoding='utf-8')


DAMAGE = {
    'missing_sidecar': (lambda b: next(b.glob('archives/*/*.provenance.json')).unlink(), 'missing file'),
    'missing_archive': (lambda b: next(b.glob('archives/*/*.zip')).unlink(), 'missing file'),
    'truncated_archive': (lambda b: next(b.glob('archives/*/*.zip')).write_bytes(b'corrupt'), 'size mismatch'),
    'flipped_byte': (lambda b: _flip(b / 'pre-import-database' / 'transport_atlas.duckdb'), 'SHA-256 mismatch'),
    'partial_copy': (lambda b: (b / 'archives' / 'leftover.zip.1234.part').write_bytes(b'x'), 'interrupted copy'),
    'broken_manifest': (lambda b: (b / 'manifest.json').write_text('{"files": [', encoding='utf-8'),
                        'manifest.json unreadable'),
    'empty_sums': (lambda b: (b / 'SHA256SUMS').write_text('', encoding='utf-8'), 'SHA256SUMS does not agree'),
    'sidecar_not_listed': (lambda b: _drop_role(b, 'snapshot_provenance'), 'missing provenance sidecar'),
    'archive_not_listed': (lambda b: _drop_role(b, 'snapshot_archive'), 'missing archive for snapshot'),
}


@pytest.mark.parametrize('case', sorted(DAMAGE))
def test_damaged_bundles_are_reported_never_repaired(synthetic_bundle, tmp_path, case):
    b, _ = synthetic_bundle
    damage, message = DAMAGE[case]
    damage(b)
    report = bun.verify_bundle(b)
    assert not report['ok'] and any(message in e for e in report['errors']), report['errors']
    with pytest.raises(bun.BundleError, match='verification failed'):
        bun.restore_bundle(b, tmp_path / 'never')
    assert not (tmp_path / 'never').exists()


def test_interrupted_restore_removes_what_it_wrote(synthetic_bundle, tmp_path):
    b, _ = synthetic_bundle
    calls = []

    def failing_copy(src, dst):
        calls.append(src)
        if len(calls) == 3:
            Path(dst).write_bytes(b'half')
            raise OSError('device disconnected (injected)')
        shutil.copyfile(src, dst)

    dest = tmp_path / 'interrupted'
    with pytest.raises(OSError, match='injected'):
        bun.restore_bundle(b, dest, copy=failing_copy)
    assert [p for p in dest.rglob('*') if p.is_file()] == []


def test_invalid_destinations_are_refused(synthetic_bundle, tmp_path):
    b, _ = synthetic_bundle
    busy = tmp_path / 'busy'
    busy.mkdir()
    (busy / 'something.txt').write_text('keep me', encoding='utf-8')
    cases = ((busy, None, 'new or empty folder'), (b / 'inside', None, 'inside the bundle'),
             (ROOT, ROOT, 'new or empty folder'), (ROOT / 'data' / 'restore', ROOT, 'only under data/local-verification'),
             (ROOT / 'frontend' / 'x', ROOT, 'only under data/local-verification'),
             (ROOT.parent, ROOT, 'new or empty folder'))
    for dest, live, msg in cases:
        with pytest.raises(bun.BundleError, match=msg):
            bun.restore_bundle(b, dest, live_root=live)
    assert (busy / 'something.txt').read_text(encoding='utf-8') == 'keep me'
    assert not (ROOT / 'data' / 'restore').exists() and not (ROOT / 'frontend' / 'x').exists()


def test_cli_verify_exit_codes(synthetic_bundle):
    b, _ = synthetic_bundle
    ok = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'evidence_bundle.py'), 'verify', str(b)],
                        capture_output=True, text=True)
    assert ok.returncode == 0 and json.loads(ok.stdout)['ok'] is True
    next(b.glob('archives/*/*.zip')).unlink()
    bad = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'evidence_bundle.py'), 'verify', str(b)],
                         capture_output=True, text=True)
    assert bad.returncode == 2


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows MAX_PATH')
def test_overlong_windows_destination_is_refused_up_front(synthetic_bundle, tmp_path):
    b, _ = synthetic_bundle
    deep = tmp_path / ('x' * 60) / ('y' * 60)
    with pytest.raises(bun.BundleError, match='too long for Windows'):
        bun.restore_bundle(b, deep)
    assert not deep.exists()

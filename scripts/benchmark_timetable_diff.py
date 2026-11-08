"""Phase 8B: deterministic synthetic benchmark of per-trip timetable matching (no DB, no network).

Scenarios (seeded, invented trips):
  sparse  realistic-ish: ~20 trips per route/direction, 95 % same trip IDs, ~4 % renumbered and
          shifted 0-10 min, ~1 % removed/added. Few cross-ID candidates.
  dense   pathological: ONE route/direction, every trip ID renumbered, a departure every minute,
          new versions shifted 0-5 min. Every trip has ~60 candidates within the 30-min window.

Usage:
  python scripts/benchmark_timetable_diff.py [--impl current|reference|both] [--max-reference-dense 3000]
Prints a table and writes JSON to data/local-verification/phase8b/benchmark-<impl>.json (git-ignored).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT / 'backend' / 'tests')]
from transport_atlas import timetable_diff as current  # noqa: E402
import reference_timetable_diff as reference  # noqa: E402


def _trip(trip_id, route, direction, start, stops, gap=120):
    return {'trip_id': trip_id, 'route_id': route, 'direction_id': direction, 'headsign': None, 'service_id': 's',
            'shape_id': None, 'frequencies': [],
            'stops': [(i + 1, s, start + gap * i, start + gap * i) for i, s in enumerate(stops)]}


def sparse(n, seed=7):
    rnd = random.Random(seed)
    routes = max(1, n // 20)
    old, new = {}, {}
    for i in range(n):
        route = f'R{i % routes}'
        stops = [f'{route}-S{k}' for k in range(20)]
        start = 5 * 3600 + (i // routes) * 2400 + rnd.randrange(0, 600)
        old[f'T{i}'] = _trip(f'T{i}', route, 0, start, stops)
        roll = rnd.random()
        if roll < 0.95:
            new[f'T{i}'] = _trip(f'T{i}', route, 0, start + (60 if roll < 0.02 else 0), stops)
        elif roll < 0.99:
            new[f'N{i}'] = _trip(f'N{i}', route, 0, start + rnd.randrange(0, 601), stops[:19] if roll < 0.97 else stops)
        else:
            new[f'X{i}'] = _trip(f'X{i}', f'Z{i}', 0, start, [f'Z{i}-{k}' for k in range(5)])
    return old, new


def dense(n, seed=11):
    rnd = random.Random(seed)
    stops = [f'S{k}' for k in range(15)]
    old = {f'O{i}': _trip(f'O{i}', 'R', 0, 5 * 3600 + 60 * i, stops) for i in range(n)}
    new = {f'N{i}': _trip(f'N{i}', 'R', 0, 5 * 3600 + 60 * i + rnd.randrange(0, 301), stops) for i in range(n)}
    return old, new


def run(module, old, new, memory=True):
    """Untraced timing run (counting similarity computations), then optionally a separate
    tracemalloc run for peak Python heap (tracemalloc slows code several-fold)."""
    calls = {'similarity': 0}
    real = module._similarity

    def counted(a, b):
        calls['similarity'] += 1
        return real(a, b)

    module._similarity = counted
    try:
        t0 = time.perf_counter()
        out = module.diff_trips(old, new)
        seconds = time.perf_counter() - t0
    finally:
        module._similarity = real
    peak = None
    if memory:
        tracemalloc.start()
        module.diff_trips(old, new)
        peak = round(tracemalloc.get_traced_memory()[1] / 2 ** 20, 1)
        tracemalloc.stop()
    return out, {'seconds': round(seconds, 3), 'peak_mib': peak, 'similarity_calls': calls['similarity'],
                 'counts': out['counts'], 'matched_by': out['matched_by']}


def strip(out):
    return {**out, 'records': [{k: v for k, v in r.items() if k != '_order'} for r in out['records']]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--impl', choices=['current', 'reference', 'both'], default='both')
    ap.add_argument('--max-reference-dense', type=int, default=3000)
    args = ap.parse_args(argv)
    cases = [('sparse', n) for n in (300, 1000, 3000, 10000, 30000)] + [('dense', n) for n in (300, 1000, 3000, 10000)]
    results = []
    for kind, n in cases:
        old, new = (sparse if kind == 'sparse' else dense)(n)
        row = {'scenario': kind, 'trips_per_side': n}
        outs = {}
        for name, module in (('reference', reference), ('current', current)):
            if args.impl not in (name, 'both'):
                continue
            if name == 'reference' and kind == 'dense' and n > args.max_reference_dense:
                row[name] = 'skipped (quadratic reference too slow)'
                continue
            outs[name], row[name] = run(module, old, new,
                                        memory=not (name == 'reference' and kind == 'dense' and n > 1000))
        if len(outs) == 2:
            row['identical_output'] = strip(outs['reference']) == strip(outs['current'])
        results.append(row)
        print(json.dumps(row), flush=True)
    out = ROOT / 'data' / 'local-verification' / 'phase8b' / f'benchmark-{args.impl}.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({'python': sys.version, 'results': results}, indent=2), encoding='utf-8')
    print(f'written {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

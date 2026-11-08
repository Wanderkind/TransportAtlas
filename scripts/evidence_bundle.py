"""Verify an evidence bundle, or restore it into a NEW folder (Phase 8B). General: works on any
bundle made by scripts/build_evidence_bundle.py, wherever it was copied.

  python scripts/evidence_bundle.py verify  <bundle folder>
  python scripts/evidence_bundle.py restore <bundle folder> <new empty folder> [--pre-import]

verify is read-only. restore writes only into the new folder: data/transport_atlas.duckdb plus
data/raw/<source>/<archive and provenance sidecar>, each hash-checked and never overwriting,
then checks every archive path stored in the restored database. To use the restored data,
point the app at it, e.g. copy a clone of the code next to it, or run
  scripts/start_local.ps1 -Database <new folder>\\data\\transport_atlas.duckdb
from a checkout whose root is <new folder> (archive paths are relative to the repository root).
Exit codes: 0 ok, 2 verification/restore refused or failed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from transport_atlas.bundle import BundleError, restore_bundle, verify_bundle  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='command', required=True)
    v = sub.add_parser('verify', help='Read-only check of every file against manifest.json')
    v.add_argument('bundle', type=Path)
    r = sub.add_parser('restore', help='Copy a database and all archives into a NEW empty folder')
    r.add_argument('bundle', type=Path)
    r.add_argument('destination', type=Path)
    r.add_argument('--pre-import', action='store_true', help='Restore the pre-import database instead')
    args = ap.parse_args(argv)
    try:
        if args.command == 'verify':
            report = verify_bundle(args.bundle)
            print(json.dumps(report, indent=2))
            return 0 if report['ok'] else 2
        out = restore_bundle(args.bundle, args.destination, which='pre' if args.pre_import else 'post', live_root=ROOT)
        print(json.dumps(out, indent=2))
        return 0
    except BundleError as exc:
        print(f'REFUSED: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())

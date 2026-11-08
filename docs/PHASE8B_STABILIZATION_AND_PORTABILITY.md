# Phase 8B — Stabilization, portability and integration readiness

**Date:** 2026-11-09. Local commit only. No push, PR, merge, workflow run or real-database write.
**Starting point:** `codex/local-real-feed-atlas` at `1b1d4449caaaa17deedb85a9cd093713943c55c2`,
equal to origin and 25 commits ahead of `main` (`8c065b3`). There was a single worktree, a clean
working tree, and Python 3.12.10 and Node v24.19.0.

## 0. Pre-existing observations, reported but not acted on

- **The two untracked root files are gone.** `PHASE4_APPLY.md` and `codex-phase3f-review.patch`
  were present at the end of Phase 7D2 but do not exist at the start of 8B. This phase did not
  create, move or delete them.
- **The live database file was replaced by a byte-identical copy.**
  `data/transport_atlas.duckdb` has the recorded SHA-256 `1deb031a…e543ab`, 66,334,720 bytes, and
  unchanged logical content: 5 snapshots, the same selection, the same official URLs. But its
  modification time is now **2026-11-07T13:04:35.0033079Z**, identical to the 100-ns tick with the
  bundle's post-import copy (`data/backups/phase7d2-post-import-evidence-20261107T130434Z/database/…`).
  At the end of Phase 7D2 it read 12:20:53Z. After that session, the live file was most likely
  overwritten by a timestamp-preserving copy of the bundle file, for example a restore test. The
  content is identical, so this is not a data mismatch. It is recorded here because the brief asks
  for "before and after" facts.

## 1. Real-data invariants (read-only; services stopped)

| | before (2026-11-09) | after |
|---|---|---|
| Real DB SHA-256 | `1deb031a169675a05cc9124498b291c6252dc4f0213f96593a7d80b052e543ab` | identical |
| Size / modification time | 66,334,720 bytes / 2026-11-07T13:04:35.0033079Z | identical |
| Selection | arst `52a339e0…`, aspo **`2fdf3861…`**, atp_sassari `2f029bb3…`, trenitalia_sardegna `9208278…` | identical |
| ASPO historical | `396fbbac…`, ready, not selected, `third_party_archived`, archive `372e851c…` hash-verified, archived record `27fcfd60…` | identical |
| Downloaded ZIP / its record | `372e851c…` (SHA-1 `b48388a2…`, 835,773 bytes) / `08fb5a07…` | identical |
| Official URLs | unchanged, e.g. aspo `https://www.aspo.it/wp-content/uploads/open_data.zip` | identical |

The read-only `status --verify-archives` output is in
`data/local-verification/phase8b/status-before.json`; all 5 archives verify.

## A. `direction_id = 0` regression (fixed)

**Defect.** `_change_kinds` compared `(a[field] or None) != (b[field] or None)` for `route_id`,
`direction_id` and `headsign`. For `direction_id`, `0` is a real direction, but `0 or None`
evaluates to `None`. So a same-ID trip changing direction 0 → missing was reported as `unchanged`.

**Proof.** The new tests failed before the fix: 2 of 11 cases, 0→None and None→0. They pass after.

**Fix.** A per-field normalization (`_norm`):
- `direction_id` compares as `None` (absent or blank) or as an integer, so 0 ≠ None and 0 ≠ 1;
- the text fields (`route_id`, `headsign`, `shape_id`) keep their intentional blank-means-missing
  normalization, now tested explicitly.

**Cross-ID matching was already correct.** Its key uses raw `(route_id, direction_id)`, and tests
now confirm that 0/None/1 never match across IDs while 0/0 does. A review of the other
comparisons found no other numeric-truthiness defects: History's record comparison uses strict
equality.

**Real ASPO is unaffected.** Re-run read-only: 317 unchanged, 2 changed, 295 shape-only.

## B. Trip-detail pairing is stated, never implied

**What changed in `GET /api/v1/history/{source}/timetable-trip`:**
- It accepts an optional `date`.
- It always returns `pairing`:
  - `status`: `verified_match`, `unverified_pair` or `single_trip`;
  - `match_verified`, `service_date`;
  - `match`: the stage and basis from the comparison;
  - `diff_status`;
  - what each trip was actually paired with (`baseline_trip_record` / `comparison_trip_record`);
  - an `explanation`.
- `verified_match` only when `timetable-diff` for **the same snapshot pair and date** paired
  exactly these two trip IDs.
- Anything else with two trips is `unverified_pair`: no date given, a date out of coverage or with
  no service, or a stale date.
- Both snapshots must belong to the source and be `ready`. Reads stay scoped to the two snapshots.

**UI.** The History client now sends the comparison date. An unverified pair is shown with a
conspicuous `role="alert"` warning ("Not a verified match: …"), and a verified pair states its basis.

**Real check.** The route 06 pair `217185`/`217496` on 2026-11-06 is `verified_match`
(`unique_similar_trip`). The arbitrary pair `217185`/`217497` is `unverified_pair`.

**Tests** cover:
- a verified cross-ID pair and a same-ID pair;
- an arbitrary pair, with what each trip was really paired with;
- no date, a stale date, a date out of coverage;
- one-sided added/removed trips, and a trip that does not operate on the date;
- a nonexistent trip (404), a different source (422), the same snapshot on both sides, and a
  not-ready snapshot (422).

## C. Matching scalability (evidence-based optimization)

**Method.** `scripts/benchmark_timetable_diff.py` runs deterministic, seeded, invented trips in
memory, with no database or network.
- **`sparse`:** about 20 trips per route/direction, 95 % same IDs, about 4 % renumbered and shifted.
- **`dense` (pathological):** one route/direction, all IDs renumbered, a departure every minute,
  so about 60 candidates per trip.

Timing comes from untraced runs. Peak Python heap comes from a separate tracemalloc run.
Reference = the frozen Phase 8A algorithm (`backend/tests/reference_timetable_diff.py`, including
the A fix). This was one desktop machine, Python 3.12.10; these are not production p95 figures.
Raw output is in `data/local-verification/phase8b/benchmark-both.json`.

| scenario | trips/side | reference s | reference similarity computations | optimized s | optimized similarity computations | peak heap (opt.) | identical output |
|---|---|---|---|---|---|---|---|
| sparse | 300 | 0.021 | 14 | 0.027 | 12 | 0.6 MiB | yes |
| sparse | 1,000 | 0.070 | 46 | 0.071 | 39 | 1.8 MiB | yes |
| sparse | 3,000 | 0.200 | 115 | 0.382 | 92 | 5.6 MiB | yes |
| sparse | 10,000 | 1.294 | 415 | 1.003 | 344 | 19.4 MiB | yes |
| sparse | 30,000 (cap) | 8.228 | 1,192 | 3.878 | 993 | 59.3 MiB | yes |
| dense | 300 | 1.023 | 16,309 | 0.472 | 1 | 8.8 MiB | yes |
| dense | 1,000 | 7.717 | 57,189 | 1.475 | 1 | 31.0 MiB | yes |
| dense | 3,000 | 41.022 | 171,842 | 2.904 | 1 | 93.8 MiB | yes |
| dense | 10,000 | not run (quadratic) | | 12.672 | 1 | 314.6 MiB | n/a |

Small sparse timings are noisy; the 3,000 row varied between runs. Dense at 30,000 was not
measured. By extrapolation it would need on the order of 1 GiB and tens of seconds, so treat
**about 10,000 densely renumbered trips per side as the practical ceiling** on a desktop. The real
operators are far below it: ASPO has 319 trips per day, ARST about 4,700.

**What changed, with exactly the same match set and output:**
- unmatched comparison trips are bucketed by `(route_id, direction_id)` and sorted by first
  departure;
- binary search visits only the ±30-minute window, which is the existing filter;
- the stop-sequence similarity is memoized per pair of stop-ID sequences;
- difflib's `real_quick_ratio`/`quick_ratio` upper bounds skip pairs that cannot reach 0.6. These
  bounds are never below the real ratio, so the skip is exact;
- ties, ambiguity rules, ordering and reconciliation are untouched;
- the per-side cap is now checked with `COUNT(*)` **before** any trip or `stop_times` row is
  loaded. A test asserts that only the count query runs.

**Proof of equivalence:**
- 60 seeded random fixtures (mixed routes, `None`/0/1 directions, renumbering, shifts of 0 to
  ±40 min including exactly 30 min and 30 min + 1 s, stop insertion and removal, frequency trips,
  ties) are identical to the reference, field for field;
- every benchmark scenario that ran on both is identical;
- all 14 Phase 8A tests pass.

## D. Evidence bundle and portability

**Bundle state.** `scripts/evidence_bundle.py verify data/backups/phase7d2-post-import-evidence-20261107T130434Z`
reports OK: 28 files, 156,351,896 bytes. Every file matches the manifest's size and SHA-256;
`SHA256SUMS` and `SHA1SUMS` agree; no partial files; all 5 snapshots have an archive with the
right content SHA-256 and a provenance sidecar; the post- and pre-import databases are both
present and distinguished by role (`post_import_database` / `pre_import_backup`).

**How archive paths resolve (audited):**
- `feed_snapshots.raw_zip_path` is stored **repository-relative with Windows separators**
  (`data\raw\<source>\<sha256>.zip`).
- `manage_snapshots.py` resolves it against the code's repository root.
- The web app, History and the inspector resolve it against the **working directory**, which
  `start_local.ps1` and `start_backend.ps1` set to the root.
- The `backup.json` files record absolute paths, so `restore-backup --metadata` is tied to the
  original location. The bundle README already gives a manual, hash-checked route.

**New: `scripts/evidence_bundle.py` (general, works on any copied bundle):**
- `verify <bundle>`: read-only. Reports missing or extra files, size and hash mismatches,
  interrupted copies (`*.part`), an unreadable manifest, sums that disagree, a missing snapshot
  archive or sidecar, and a missing database role. It never repairs anything. Exit code 2 on
  any error.
- `restore <bundle> <new folder> [--pre-import]`:
  1. verifies the bundle first;
  2. requires a new or empty destination that is not inside the bundle. In this repository it
     must be under `data/local-verification/`;
  3. **refuses up front if Windows' 260-character path limit would be exceeded**. This was found
     in testing: archive names are 64 hex characters plus `.zip.provenance.json`;
  4. writes `data/transport_atlas.duckdb` and `data/raw/…` by temporary file, fsync,
     hash check and no-clobber hard link;
  5. removes everything it wrote if interrupted;
  6. opens the restored database read-only and resolves every archive path under the destination.

**`build_evidence_bundle.py` is a one-off.** It is now marked "purpose-built, not general". It
refuses to run when its hard-coded Phase 7D2 inputs are missing, as on a clean clone, and points
to `evidence_bundle.py`.

**Relocation test on a disposable copy of the real bundle:**
1. `restore` into `data/local-verification/phase8b/rl`: 11 files written, check OK, all 5 archives
   resolved, selection identical.
2. The committed code was added with `git archive HEAD` (read-only).
3. The whole tree was **moved** to `data/local-verification/phase8b/moved copy/TA laptop`, a
   different path with spaces.
4. From there:
   - `manage_snapshots.py status --verify-archives` shows all 5 archives verified, with the correct
     provenance kinds and 0 unreferenced archives;
   - History from that root shows both ASPO snapshots present and hash-verified;
   - the per-trip diff gives 317 unchanged, 2 changed and 295 shape-only.
5. Run with the **wrong working directory**, History shows the archives missing and provenance as
   `unknown_legacy`, the documented caveat below.

The live database was `1deb031a…` before and after. The scratch tree (about 160 MB) can be
deleted.

**Synthetic tests** cover:
- restore, then moving the tree, then check;
- pre-import restore;
- 9 damage cases: missing sidecar or archive, truncated archive, flipped byte, a leftover
  `.part`, a broken manifest, empty sums, an unlisted sidecar or archive;
- an interrupted restore removes what it wrote;
- invalid destinations: non-empty, inside the bundle, the live repository root or `data/`, its
  parent, or elsewhere in the repository;
- an over-long Windows path;
- CLI exit codes.

**Caveats:**
- **macOS/Linux:** the stored paths use backslashes, so they will not resolve there. Windows
  laptops are fine. A POSIX restore would need a reviewed path normalization.
- **Working directory:** the app must start from the folder that holds `data\`.
- **Using restored data in an existing clone:** restore to a short folder such as `C:\TA-restore`.
  Then, with services stopped, move its `data\transport_atlas.duckdb` and `data\raw\` into the
  clone's `data\`, only if the clone has no database yet. Run
  `manage_snapshots.py status --verify-archives` before starting the app.

**Off-disk copy (your action; not performed).** Replace `E:\TA-backup` with your device:

```powershell
cd "$HOME\Desktop\TransportAtlas"
$src = 'data\backups\phase7d2-post-import-evidence-20261107T130434Z'
$dst = 'E:\TA-backup\phase7d2-post-import-evidence-20261107T130434Z'
robocopy $src $dst /E /COPY:DAT /DCOPY:T /R:1 /W:1
.\.venv\Scripts\python.exe scripts\evidence_bundle.py verify $dst   # exit code 0 and "ok": true
```

## E. Documentation and integration

- **README:** a new "Current state" section; the stale claim "No second real feed version has been
  obtained or imported" was replaced; the backup and moving instructions were added; the
  `-ApiPort` note was added; the History smoke now supports more than one snapshot per operator.
- **`IMPLEMENTATION_STATUS.md`:** a new current section. The stale Phase 7A sentence is kept as a
  historical record but marked "at that time … superseded".
- **[PHASE8C_INTEGRATION_PLAN.md](PHASE8C_INTEGRATION_PLAN.md):** covers:
  - the workflow trigger audit: **any PR, even a draft, runs `live-gtfs-compatibility`, which
    downloads official feeds**, plus `ui-smoke`, `backend-tests` and `frontend-build`;
  - why `[skip ci]` is not a safeguard;
  - options A–D, recommending a local fast-forward of `main` after review, with no PR;
  - exact commands, not run;
  - the Issue #3 criteria assessment and a suggested comment, not posted: keep it open, narrowed;
  - a laptop checklist, not run, because this agent has no laptop access.

## F. Verification

| check | result |
|---|---|
| New tests before the A fix | 2 failed of 11 (0 vs None), as expected |
| Full Python suite, services stopped | **406 passed, 0 skipped** (313 before plus 93 new) |
| Real DB around the suite | `1deb031a…` and modification time identical before and after |
| TypeScript type-check / production build | passed (`tsc --noEmit`; `npm run build`, built in 26 s) |
| Synthetic History browser smoke | passed for the `legacy` and `browser-archived` demos, including the new assertion that an expanded changed trip is `verified_match` with no warning |
| `verify_local.ps1 -Browser` (real DB, read-only, port 8765) | **passed**. pytest gave 400 passed and **6 skipped**: the known real-database tests, which skip while the running backend holds DuckDB's lock; they pass in the services-stopped run above. Startup 8.4 s. Four-source smoke, filter races, data-quality checks and **real History** all passed. ASPO same-date timetable: changed 2 (`217185→217496`, `217216→217497`), unchanged 317, nothing added, removed or ambiguous. Log: `data/local-verification/phase8b/verify-phase8b-20261109-030215.log` |

After every run, with services stopped and no Python process left, the real database is
SHA-256 `1deb031a…e543ab`, modified 2026-11-07T13:04:35.0033079Z. The selection and ASPO's
official URL are unchanged.

## Files changed in this phase

- **Backend:**
  - `timetable_diff.py`: A fix, indexed matching, count-first cap;
  - `history.py`: pairing and ready checks;
  - `api.py`: the `date` parameter on the trip endpoint;
  - new `bundle.py`.
- **Frontend:** `api.ts` (pairing type, date in the trip request), `History.tsx` (pairing warning).
- **Scripts:**
  - new `evidence_bundle.py`, new `benchmark_timetable_diff.py`;
  - `build_evidence_bundle.py`: marked one-off, with a preflight check;
  - `smoke_history_ui.py`: pairing assertion.
- **Tests:** new `test_phase8b_stabilization.py` (93 cases); new `reference_timetable_diff.py`
  (frozen reference).
- **Docs:** this file, `PHASE8C_INTEGRATION_PLAN.md`, `README.md`, `IMPLEMENTATION_STATUS.md`.

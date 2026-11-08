# Implementation status — Windows local development, 2026-11-07

## Current: Phase 8B stabilization and portability (local commit, not pushed)

- **Fixed:** in the per-trip diff, `direction_id = 0` collapsed to `None`, so a 0 → missing
  direction change was reported as unchanged. Regression tests were added; the real ASPO
  result is unaffected.
- **Stop-by-stop detail is honest:** it states whether the requested pair was matched by
  the comparison for that date (`verified_match`), was not (`unverified_pair`, with a
  warning), or is one-sided.
- **Matching is faster with identical results:** route/direction buckets, a departure
  window and memoized similarity. The output equals the frozen Phase 8A algorithm on 60
  seeded random cases and every benchmark scenario. The trip cap is checked with
  `COUNT(*)` before loading.
- **Portable bundle tools:** `scripts/evidence_bundle.py verify|restore`. Restore and
  relocation were tested with a disposable copy of the real bundle.
- **Integration plan for `main`:** [PHASE8C_INTEGRATION_PLAN.md](PHASE8C_INTEGRATION_PLAN.md).
  It is a plan only; no PR was opened.

Details: [PHASE8B_STABILIZATION_AND_PORTABILITY.md](PHASE8B_STABILIZATION_AND_PORTABILITY.md).

## Historical: Phase 8A per-trip timetable differences and Phase 7D2 hardening

**Phase 8A** (local commit) adds per-trip timetable differences to History, with a new API
(`timetable-diff`, `timetable-trip`) and a "Timetable changes on selected service date" section.
It compares operating trips on one service date, matches them conservatively (same trip ID, then
identical timetable under a new ID, then a unique close match) and never forces a match.
`shape_id`-only changes are not timetable changes. For the real ASPO pair on 2026-11-06 it shows
317 unchanged trips (295 with only a renumbered shape ID) and **2 changed**: route 06 at 06:25
(72 → 76 stops) and route 11 (13:00 → 13:05). This reproduces Phase 7D0. See
[PHASE8A_TIMETABLE_DIFF.md](PHASE8A_TIMETABLE_DIFF.md).

**Phase 7D2:**
- **Recovery bundle:** a hash-verified local bundle of the post-import state at
  `data/backups/phase7d2-post-import-evidence-20261107T130434Z/` (28 files, all OK), with a
  restore test. An **off-disk copy still needs your action**.
- **`archive-record` hardening:** it now requires an independently supplied `--expected-sha1`, and
  it writes records atomically without ever overwriting (temporary file, fsync, no-clobber hard
  link, failing closed where hard links are unsupported).

No real-database mutation in either phase: the database is still SHA-256 `1deb031a…`, with the
selection unchanged. See
[PHASE7D2_EVIDENCE_AND_PROVENANCE_FIXES.md](PHASE7D2_EVIDENCE_AND_PROVENANCE_FIXES.md).

## Historical: Phase 7D1 browser-acquired archive provenance

Phase 7D1 (local commit) adds a browser-download variant of the archive record and
`manage_snapshots.py archive-record` to write it. The record is anchored on Transitland's
public version page and the SHA-1 of the bytes, records the delivery address as unknown,
allows a date-only archive observation, and rejects any account details. Transitland is
enabled for this mode only; its API download mode stays disabled.

Tests ran on synthetic data only: 279 passed. After separate approvals, the verified
historical ASPO version (Transitland `b48388a2…`) was **imported into the real database
without activation** as snapshot `396fbbac…`. ASPO stays selected at `2fdf3861…`. The first
genuine same-date History comparison (2026-11-06) ran in the browser; see
[PHASE7D1_PLAN.md](PHASE7D1_PLAN.md) §9. Phase 7D0's offline qualification is in
[PHASE7D0_ASPO_OFFLINE_QUALIFICATION.md](PHASE7D0_ASPO_OFFLINE_QUALIFICATION.md).

## Historical: Phase 7C archived-feed provenance

Phase 7C (local commit, not pushed) lets a GTFS copy obtained from a third-party
archive be imported later with **honest attribution**: `manage_snapshots.py import
--archive-provenance` requires a separate archive provenance record (publisher as
context, archive provider, record URL, archive SHA-1 checked against the bytes,
HTTPS download origin on the provider's hosts, archive observation time, local
retrieval time, licence and attribution). The record stays in the immutable
per-snapshot sidecar, so **no table or column was added** and the real database
cannot be migrated by app startup. Archived copies never change
`feed_sources.download_url` and are never activated. History labels each snapshot as
a publisher download, archived copy, synthetic fixture or unknown legacy record, and
can order snapshots by observation or by retrieval time.

Everything was exercised only on synthetic data from an invented archive provider.
Transitland is registered but **disabled**. **No historical feed has been obtained or
imported**, and the real database is unchanged (SHA-256 `3c308708…` before and after).
See [PHASE7C_ARCHIVE_PROVENANCE.md](PHASE7C_ARCHIVE_PROVENANCE.md).

## Historical: Phase 7B source assessment (research only)

[PHASE7B_SOURCE_ASSESSMENT.md](PHASE7B_SOURCE_ASSESSMENT.md): ASPO Olbia `b48388a2…` →
`a710bc7c…` on 2026-11-06 is the recommended first pair. The local ASPO archive's SHA-1
matches Transitland's `a710bc7c…`; the older ZIP needs an eligible account and the user's
authorization.

## Historical: Phase 7A safe snapshot administration

Phase 7A (pushed) adds `scripts/manage_snapshots.py`, a CLI-only,
preview-by-default path for listing snapshots, importing an existing local ZIP
**without** changing the atlas selection, and selecting or restoring a snapshot
under an expected-current precondition. Every mutation needs stopped services and
a verified backup first. The web app stays read-only. After review, imports verify
and import a private copy of the ZIP and its provenance, so the files cannot be
swapped between validation and commit. A failure while writing the provenance
sidecar now cleans up the archive created by that import. It was exercised only on
temporary SQLite/DuckDB databases and the synthetic demo database.

At that time (Phase 7A), **no second real feed had been obtained or imported**,
the real database's selection was not changed, and Phase 6's real historical
comparison was unverified. Superseded by Phases 7D0-8A.
 See [PHASE7A_SNAPSHOT_ADMINISTRATION.md](PHASE7A_SNAPSHOT_ADMINISTRATION.md),
including the Phase 7B authorization checklist.

## Historical: Phase 6 historical snapshot inventory and comparison

Phase 6 (pushed with authorization at `2dbc80a`; review fixes `e4db51a`) adds a read-only **History** view and
`/api/v1/history/...` endpoints:
- an inventory of all archived snapshots per operator, with retrieval time,
  version label, declared validity, calendar coverage, counts, archive state and
  hash-matched validation;
- a comparison of two snapshots of one operator under an explicit service-date
  policy (`same_date` or `different_dates`), with ID-level record differences.

Browsing history never changes `selection_members`. **Real longitudinal comparison
is not yet possible**: each of the four operators has exactly one imported
version. The feature was verified with synthetic two-version feeds. See
[PHASE6_HISTORICAL_SNAPSHOTS.md](PHASE6_HISTORICAL_SNAPSHOTS.md).

## Historical: Phase 5 data-quality indicators

Phase 5 (accepted; commits `1d231ed`, `589b0a7`) adds
source-backed data-quality indicators without changing provider data, schemas
or the map: nearby-stop service status, implausible stop-to-stop interval
warnings, and a source inspector that separates retrieval, version label,
declared validity, calendar coverage and selected-date service. External
validation results are shown with the caveat that zero ERROR notices is not
schedule accuracy. Details, rules, evidence and false-positive risks:
[PHASE5_DATA_QUALITY.md](PHASE5_DATA_QUALITY.md). Phase 4 (external MobilityData
validation, 0 ERROR notices in all four feeds) is recorded in
[PHASE4_EXTERNAL_GTFS_VALIDATION.md](PHASE4_EXTERNAL_GTFS_VALIDATION.md).

## Historical: Phase 3 corrective stabilization

**State at end of November 7 overnight session** (HEAD `baa3b77`, pushed, not
merged): the full local workflow passes (91 tests, both browser suites). Added
overnight: rendering fix, latency fixes, timetable pagination, cache bounds,
nearby stop records and routes serving a stop. See the
[handoff](PHASE3_HANDOFF.md) for the commit table and remaining decisions.

**November 7, resumed:** the MapLibre rendering blocker is fixed. Visibility is
now gated on data identity (`frontend/src/sourceGate.ts`) instead of
`isSourceLoaded`, which crashed or livelocked. Both browser suites and the
complete `verify_local.ps1 -Browser` workflow pass locally, and after-change
HTTP and browser timings are recorded. (Superseded the same night: active
stops fell to about 0.42 s and a first uncached date after restart to about 3 s;
see the handoff.) Not merged; no PR, deployment or remote CI. Details:
[corrective review](CORRECTIVE_REVIEW_20261106.md). Text below up to the
Phase 2 record describes the earlier paused checkpoint.

Overnight latency work: active stops 4.3 s to 0.42 s; uncached dates after a
restart 48 s to about 3 s; warm all-four browser readiness 5.35 s. Geometry is
output-identical (17 cached views regenerated byte-for-byte). The only remaining
long build is the very first one on an empty shape store.

Checkpoint update, November 7: the user authorized committing and pushing the
unfinished work to the development branch. See [handoff](PHASE3_HANDOFF.md).
The local-only/uncommitted statements below record the earlier pause. Rendering
verification remains incomplete; no main merge or GitHub Actions is authorized.

The [corrective review](CORRECTIVE_REVIEW_20261106.md) supersedes the historical
Phase 2 results below. Work remains on `codex/local-real-feed-atlas`, based on
`32abd1509182e8b998f94494a6f9d5cc458a0372`; **local commits only, no push, PR,
main merge, deployment or GitHub Actions**.

**Paused by user request; browser verification and the local commit remain.**
The stale-map race was reproduced with held responses and addressed using exact
request identities, cancellation/completion guards and immediate map-layer hiding.
Stops, search, route/stop inspectors and selected-trip geometry follow the same
filter context. Coverage now exposes reconciled source/mode denominators and
separate no-trip, inactive, insufficient-geometry and limit categories.

An independent streaming raw-ZIP/read-only DuckDB audit passed 317 checks. It
confirmed all four sources, hashes, source isolation, calendars and Nov 6–9 counts,
without downloading or reimporting. Recorded ATP HTTPS provenance and archive
integrity are consistent; the original network retrieval cannot be re-observed.
Timetable regressions cover DST instant ordering and long downstream frequency
offsets. The complete backend suite has 74 passing tests.

Performance fixes allow cached geometry to bypass an unrelated uncached build,
reuse successful frontend requests, and avoid repeated stop GeoJSON conversions.
The first new-format uncached regional build still took 80.69 seconds. This is a
remaining limitation, not a claim that the five-second browser target is met.
See the corrective report for final browser results and measured comparisons.
The strengthened browser run exposed a MapLibre undefined paint-buffer exception.
A deferred source-readiness update builds but awaits browser confirmation. This
checkpoint is not ready for integration.

`verify_local.ps1 -Feeds` now performs the independent read-only audit instead of
running an importer. Stop the backend before that audit. `-Browser` runs both the
all-source smoke and delayed/error/filter-race checks. Service launch logs are
unique per run under `data/local-verification/phase3/services/`.

## Historical Phase 2 record

Development branch: `codex/local-real-feed-atlas`, based on main
`8c065b390f97667d63d3300d1eab171ad0aadd6e`. All imports, builds, API checks and
browser tests run locally. No GitHub Actions or public deployment are needed.
Phase 2 was published with user authorization. That authorization does not apply
to Phase 3, which must remain local.

## Real feeds verified locally

All four sources coexist in `data/transport_atlas.duckdb`. ZIP CRC, SHA-256 and
raw/imported row counts were checked for every normalized GTFS table. Archives,
retrieval timestamps and source URLs are retained locally. Counts are source
records, not deduplicated geographic totals.

| Source | Route records | Stop records | Trip templates | Nov 6 scheduled trips | Nov 6 active routes | Import seconds |
|---|---:|---:|---:|---:|---:|---:|
| ASPO Olbia | 15 | 422 | 394 | 319 | 15 | 119.231 |
| Trenitalia Sardegna | 2 | 42 | 796 | 200 | 2 | 91.046 |
| ARST | 322 | 3,450 | 5,565 | 4,731 | 286 | 193.401 |
| ATP Sassari | 50 | 1,032 | 3,404 | 1,023 | 46 | 13.942 |

Totals: **389 imported routes, 4,946 stop records, 349 operating routes and 6,273
scheduled trips on November 6**. None of these four snapshots has frequency rows;
exact/non-exact frequency semantics are covered by synthetic regression fixtures.

**39 imported route records have no trip references at all**: 35 ARST and 4 ATP.
The route list retains them, but their geometry cannot be inferred from these
feeds. With the operating-only filter disabled, all **350 trip-referenced routes**
map without truncation: 3,388 alignments, 81,709 overview points and a 0.0033-degree
bound. On November 6, 349 of them are active. This source-data gap is not proof of
absent real-world service. `route-coverage.json` records raw ZIP reconciliation
and unused route IDs; `network-all-imported.json` preserves the checked response.

| Source | Nov 7 Saturday | Nov 8 Sunday | Nov 9 Monday | Observed calendar coverage | Declared GTFS feed_info validity |
|---|---:|---:|---:|---|---|
| ASPO | 317 | 189 | 319 | 2026-10-27–2026-12-31 | Same range |
| Trenitalia | 174 | 119 | 200 | 2026-06-06–2026-12-12 | Same range |
| ARST | 4,496 | 1,001 | 4,706 | 2026-01-01–2026-12-31 | From 2026-11-01; end unspecified |
| ATP Sassari | 889 | 489 | 1,023 | 2026-10-20–2026-12-31 | Not supplied |

Publisher-declared validity is separate from observed calendar bounds. Summary
coverage checks respect supplied declared bounds, while actual service counts
still follow calendars and exceptions. Trenitalia is calendar-dates-only; ATP's
exceptions are essential to its active services. Missing/out-of-coverage records
are not evidence that transport does not exist.

ATP now has a directly discovered approved HTTPS operator resource:
`https://atpsassari.it/media/files/atpss-gtfs.zip`. Its raw calendars cover the
research date, consistent with the current official Sardegna Mobilità catalog.
The historical unapproved HTTP Google redirect was not followed or weakened.

SHA-256 of archived bytes:

```text
aspo                003278f32ac43d90a69bc4e603f124d261b80345c300fefa658ad8f0195cb382
trenitalia_sardegna  b27657fb8ff6921481e3d903dbe0217fe106e149a732ccff6c0857b78c1aa0cc
arst                2a10d17cca9cbace8205e00740b3c55300ea0fdf7245ab55a4a61bb34ae1bde8
atp_sassari         5398fc76c8ce5ae0cea85e8d2e3f2f72ea88c050bcb5720469e5280c18dbe3e5
```

Evidence: `data/local-verification/feeds.json` contains per-table raw/database
counts, URLs, UTC retrieval times, date summaries, warnings and timings.
`field-audit.json` lists archived optional fields not normalized into SQL and
declared `feed_info`. These include accessibility/bicycle flags, distances along
shapes, descriptive fields, stop headsigns, continuous pickup/dropoff and transfer
metadata. They remain recoverable in the original ZIPs, not silently invented.
ARST has **156 missing-shape trip-template warnings**; the other imports report
none from the current custom importer. The external MobilityData validator v8.0.1
ran locally on November 7 (date 2026-11-06): 0 ERROR notices in all four feeds;
WARNING/INFO findings and their impact are in `PHASE4_EXTERNAL_GTFS_VALIDATION.md`.

## Geographic and timetable behavior

- Four-source simultaneous map, independent operator toggles and single-source
  selection; date and bus/rail/tram/ferry filters; source-scoped route/stop search.
- Route selection dims unrelated lines. Direction highlights and variant selection
  preserve distinct stop sequences and shape IDs. Clickable departures load full
  ordered stop lists and original trip geometry; stops expose departure boards.
- Clustered stop layers, fit controls, online street context and a plain mode that
  makes no external tile requests. The MapLibre worker is bundled locally.
- Calendar rules/exceptions, full-route first/last departures, daily counts,
  per-variant median origin intervals, and source/hash/validity evidence.
- GTFS times above 24:00 and previous-service-day overnight boards are retained.
  Frequency-only windows never produce fabricated exact departures; template
  times are labeled until an exact operating instance is selected.
- Every distinct schematic stop sequence remains dashed and identified as
  schematic. It is not a claimed road or railway alignment.

The November 6 active network contains **2,596 alignments and 119,406 displayed
points across all 349 active routes**, with **no truncation and zero missing
route geometries**. Raw active source shapes contained 1,342,922 points. Adaptive
overview simplification uses a conservative 0.0017-degree bound for this view;
selected trips retain their original alignment. Limits are applied across the
whole selected network, with explicit warnings when they cannot be satisfied.

## Local environment and performance

Python 3.12 virtual environment, DuckDB 1.5.6, FastAPI 0.162.0, Node 24.19.0,
npm 11.17.0, TypeScript 5.9.3, Vite 7.3.7, React 19.3.1 and MapLibre 6.16.0.
The system default Python is 3.10.8 and must not be used for this project.
`tzdata` supplies Windows timezone data. Native Windows certificate validation
solved ASPO's missing-intermediate chain without weakening HTTPS or host checks.

Imports use transactional DuckDB COPY for larger batches, preserving null/empty
values, quoted text, Unicode and rollback. The first uncommitted row-at-a-time
ASPO attempt was stopped; completed imports were not repeated just to benchmark
later tuning. Recorded import durations above are the original successful runs.

Initial geographic profiling took 40–90 seconds and exhausted the point budget
before later operators appeared. Adaptive allocation fixed missing routes;
serialized snapshot/filter caches removed recursive response encoding overhead.
Five sequential loopback samples after caching recorded these medians:

| Endpoint | Median milliseconds |
|---|---:|
| Summary | 694 |
| All active stop markers, 1.0 MB | 2,651 |
| Complete active network, 3.4 MB | 170 |
| ASPO route timetable | 279 |
| ASPO stop departures | 145 |

These are small local samples, not statistically robust p95 guarantees. The first
uncached adaptive regional build still took about 76 seconds. Disk caches survive
restarts; unseen dates/filters can require slower first builds. A production-browser
check subsequently exposed a slow global stop query and duplicate initial stop
requests; those were replaced with direct joins and a single scoped initial load.
Final verification and updated timing evidence are in `verification-final.log`,
`browser.json` and `performance.json` under `data/local-verification/`.

The final production-preview browser reached its initial data/canvas state in
**8.04 seconds**. This improves the earlier 26.68-second preview and 66.88-second
development-server checks, but still misses the specification's 5-second target.
Global stop loading and uncached geometry/date transitions remain performance
work; these measurements are not a GPU frame-time benchmark.

## Verification and commands

```powershell
cd C:\Users\User\Desktop\TransportAtlas
.\scripts\verify_local.ps1 -Browser
.\.venv\Scripts\python.exe scripts/profile_local.py
npm audit --omit=dev --prefix frontend
```

The workflow runs the full Python/DuckDB/API suite, actual loopback Uvicorn startup
with a temporary database, TypeScript/Vite production build and Chrome smoke against
the real sources. The browser checks route/stop inspectors, ordered stops, provenance,
operator controls, mode filters, Sunday service, fit and basemap switching. Screenshots
are `dashboard.png` and `dashboard-interactions.png` in the local evidence folder.

Final workflow result: **42 Python tests passed**, backend startup passed in
**3.016 seconds**, TypeScript/Vite built in **11.82 seconds**, and the real-data
Chrome smoke passed. The final simplification regression proves that an unchanged
point count at one tolerance step does not prematurely drop routes.

## Files changed

- Backend: `api.py`, `ingest.py`, `network.py`, `official.py`, `schedule.py`,
  `storage.py`, `timetable.py`; new `network_cache.py`, `provenance.py` and
  `route_details.py`; tests in `test_network.py` and new `test_local_atlas.py`.
- Frontend: `package.json`, new `package-lock.json`, `vite.config.ts`, `src/api.ts`,
  `src/main.tsx`, `src/styles.css`; new `src/Inspector.tsx`, `src/icons.tsx` and
  `src/vite-env.d.ts`.
- Local tools: `start_backend.ps1`; new `start_local.ps1`, `stop_local.ps1`,
  `verify_local.ps1`, `check_startup.py`, `import_local_feeds.py`,
  `profile_local.py` and `smoke_real_ui.py`.
- Setup/documentation: `.gitignore`, `pyproject.toml`, `README.md`,
  `docs/IMPLEMENTATION_STATUS.md`, `docs/REAL_FEED_VALIDATION.md`,
  `docs/V02_NETWORK_ATLAS.md` and new `docs/LOCAL_DEVELOPMENT_PLAN.md`.

The unrelated empty local `codex-phase3f-review.patch` is preserved and excluded
from the development commit. No provider ZIP, database, screenshot, log, generated
cache, environment or secret is included.

The dependency tree is valid and the production npm audit reports zero vulnerabilities.
An interrupted npm install initially left an incomplete caniuse-lite directory and
an invalid generated lock entry; both were repaired with local backups retained.
MapLibre was upgraded to the patched major and its Vite worker configured explicitly.
Vite still reports the large map bundle, and Starlette emits an httpx deprecation
warning in tests. Neither warning is suppressed.

Start the built dashboard, or stop/restart if services are already recorded:

```powershell
.\scripts\stop_local.ps1
npm run build --prefix frontend
.\scripts\start_local.ps1 -Production
# http://127.0.0.1:5173/?date=2026-11-06
# Offline: add &basemap=plain
.\scripts\stop_local.ps1
```

Use `start_local.ps1` without `-Production` for Vite live development. Both services
remain bound to loopback. The stop script checks owned process identities and stops
their child processes. ZIPs, databases, logs, screenshots, caches and environments
remain ignored. The README documents fresh installation and imports.

## Remaining work and next milestones

1. Done November 7: per-snapshot simplified shape levels are persisted
   (`data/cache/shapes/`). Network responses are LRU-bounded (500 files / 1 GiB
   by default). Viewport/vector-tile loading remains future work.
2. Done November 7: route timetables page with `offset`/`limit`, with server-side
   direction/variant filters applied before paging and a **Load more** control.
3. Done November 7: external GTFS validator (v8.0.1, local, 0 ERROR notices).
   Done Phase 5: data-quality indicators (stop service status, interval checks,
   feed freshness/coverage, validation summary). Still open: normalize more
   optional fields (a separate migration phase), shape-distance-aware checks, and
   complete licensing/attribution metadata.
   Done Phase 6: historical snapshot inventory and comparison (synthetic-verified;
   real comparison awaits a second authorized import per operator).
   Done Phase 7A: guarded snapshot administration CLI (import without activation,
   expected-current activation/restore, verified backups). Phase 7B (a real second
   feed version) needs fresh authorization.
4. Add exports, physical-stop matching and
   connectivity/accessibility analysis, then validate a second country/region.

Suitable for local research exploration. Provider schedule accuracy, route coverage
completeness, live operations and feasible passenger transfers are not guaranteed.

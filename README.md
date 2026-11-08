# TransportAtlas

Local-first GTFS Schedule research dashboard: Python, FastAPI, DuckDB, React,
TypeScript, Vite and MapLibre. Explore imported transport networks, route variants,
ordered trip stops and calendars. This is a research atlas, not a journey planner
or a claim of complete real-world transport coverage.

**Development and verification run locally. GitHub Actions are not required.**
No accounts, paid infrastructure, public deployment or API keys are needed.

## Current state (Phase 8B, 2026-11-09)

- **Four official Sardinian operators** (ARST, ASPO Olbia, ATP Sassari, Trenitalia Sardegna)
  are imported in the local `data/transport_atlas.duckdb`; one snapshot per operator is
  selected for the atlas.
- **ASPO has a second, historical snapshot**: Transitland version
  `b48388a26eeffbadde634b526dc3cb1acd8606ab` (observed 2026-08-28). You downloaded it in a
  browser with your own account; it was imported with honest archive provenance and **not
  selected** (Phases 7D0-7D1). History compares it with the current ASPO version. On
  Friday 2026-11-06, 319 → 319 trips: 317 unchanged and 2 changed (route 06 at 06:25,
  72 → 76 stops; route 11 at 13:00 → 13:05), shown per trip in History (Phase 8A).
- **Data is not in Git.** Databases, ZIPs, provenance records, backups and evidence live
  under `data/` (git-ignored). A clean clone has no feeds. Import them yourself, or restore
  a verified evidence bundle with `scripts/evidence_bundle.py` (see
  [PHASE8B](docs/PHASE8B_STABILIZATION_AND_PORTABILITY.md)).

## Install on Windows

Use Python 3.12 (minimum 3.11) and Node.js 20.19+ or 22.12+. The local audit used
Python 3.12, Node 24.19.0 and npm 11.17.0. System `python` may select an older
version; use the virtual environment explicitly.

```powershell
cd C:\Users\User\Desktop\TransportAtlas
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,browser]"
cd frontend
npm ci
cd ..
```

Skip installation when the existing environment works. The browser extra requires
Chrome; Selenium Manager obtains its driver on first use. `tzdata` supplies IANA
timezone rules on Windows. Official downloads use native Windows certificate
validation through `truststore`; HTTPS verification and source allowlists remain
enforced. Frontend versions are locked in `frontend/package-lock.json`.

## Import actual Sardinian feeds

**Stop the backend before importing.** The official workflow discovers publisher
links from Sardegna Mobilità and enforces approved HTTPS hosts and redirects.

```powershell
.\scripts\stop_local.ps1
.\.venv\Scripts\python.exe scripts/import_local_feeds.py --sources aspo,trenitalia_sardegna,arst,atp_sassari
.\.venv\Scripts\python.exe -m transport_atlas summary --date 2026-11-06
```

All feeds coexist in `data/transport_atlas.duckdb`, with source-scoped identities.
The checker reuses cached ZIPs, verifies SHA-256 and ZIP CRC, reconciles raw/database
table counts and evaluates Friday through Monday service calendars. Evidence is
saved to `data/local-verification/feeds.json`.

Recheck cached data without network access or replacing the original timing report:

```powershell
.\.venv\Scripts\python.exe scripts/audit_local_evidence.py --output data/local-verification/phase3/manual-audit.json
```

The audit reads raw CSV tables and opens DuckDB read-only; stop the backend first.
Unchanged imports do not reinsert data. To intentionally retrieve a newer feed,
use the official CLI; earlier content-addressed archives remain available:

```powershell
.\.venv\Scripts\python.exe -m transport_atlas fetch-official --source aspo --discover-only
.\.venv\Scripts\python.exe -m transport_atlas fetch-official --source aspo
.\.venv\Scripts\python.exe -m transport_atlas import --file data\downloads\aspo.zip --source aspo --publisher "ASPO Olbia" --landing-url https://www.sardegnamobilita.it/open-data/quadri-orari-aspo
```

Manual ZIP import is supported. Without a download sidecar, its timestamp means
local import time, not verified upstream retrieval. Reimporting an already archived
older snapshot does not automatically reactivate it. Raw ZIPs retain optional GTFS
fields that the normalized model does not use; the checker lists those fields and
declared `feed_info`. Review provider licensing before redistributing feed bytes.

ATP Sassari is now locally verified from a directly discovered approved HTTPS
operator URL, `https://atpsassari.it/media/files/atpss-gtfs.zip`, with calendars
covering October–December 2026. The earlier unapproved HTTP Google redirect was
not used. No insecure redirect or expired substitute is accepted. Unavailable
data does not establish absence of services.
See [feed verification](docs/REAL_FEED_VALIDATION.md) and
[implementation status](docs/IMPLEMENTATION_STATUS.md) for measured results.

### Add a later version of a feed without changing the atlas (Phase 7A)

`import_local_feeds.py` above is the **bootstrap** importer: it selects each feed
it imports, by design. To archive an *additional* version, use the guarded
administration CLI instead ([details](docs/PHASE7A_SNAPSHOT_ADMINISTRATION.md)).
Every command previews by default. `--apply` requires stopped services, takes and
verifies a backup first, and an import never changes the current selection:

```powershell
.\.venv\Scripts\python.exe scripts/manage_snapshots.py status --db data/transport_atlas.duckdb --verify-archives
.\.venv\Scripts\python.exe scripts/manage_snapshots.py import   --db <db> --source <id> --zip <local.zip>
.\.venv\Scripts\python.exe scripts/manage_snapshots.py activate --db <db> --source <id> --snapshot <new> --expected-current <old>
.\.venv\Scripts\python.exe scripts/manage_snapshots.py restore  --db <db> --source <id>
```

Mutating `data/transport_atlas.duckdb` additionally needs `--real-database`.
Since Phase 7D1 one real historical version (ASPO, from the Transitland archive) has been
imported, non-activated, after separate approvals; see "Current state" above.

A copy obtained from a third-party archive (for example a historical version from
Transitland) needs `--archive-provenance` and a separate archive provenance
record. It is attributed to the archive, never updates the source's official
download URL, and is never activated by the import. History shows how each copy
was obtained and can order snapshots by archive observation time or by local
retrieval time. Archive providers are listed in `configs/archive_providers.json`
([details](docs/PHASE7C_ARCHIVE_PROVENANCE.md)). For Transitland, only copies
you downloaded yourself in a browser are accepted (Phase 7D1). Write their
record with `manage_snapshots.py archive-record --expected-sha1 <version id from the
public version page>`, which previews by default and needs `--write` to create the file
(written atomically, never overwriting). That record is anchored on the public
version page and the archive SHA-1, and leaves the delivery address as unknown
([details](docs/PHASE7D1_PLAN.md)). Transitland's API download mode stays disabled.

History's comparison also lists **per-trip timetable differences** on the chosen
service date: changed, added, removed and ambiguous trips, with the reason for each match
and stop-by-stop detail ([details](docs/PHASE8A_TIMETABLE_DIFF.md)). Stop-by-stop
detail says whether the two trips were actually paired by that comparison
(`verified_match`) or not (`unverified_pair`, shown with a warning).

**Backups and moving to another machine.**
- `scripts/build_evidence_bundle.py` made the Phase 7D2 bundle. It is a one-off for this
  desktop's data and refuses to run elsewhere.
- `scripts/evidence_bundle.py verify <bundle>` checks any copied bundle read-only.
- `scripts/evidence_bundle.py restore <bundle> <new empty folder>` rebuilds
  `data/transport_atlas.duckdb` and `data/raw/` there, hash-checked and never overwriting.
- Archive paths in the database are repository-relative. Start the app from the
  repository root (the launch scripts do), and keep restore folders short on Windows
  (260-character path limit).
- Copying to an external drive is up to you; see
  [PHASE8B](docs/PHASE8B_STABILIZATION_AND_PORTABILITY.md).

## Start and stop

Launch both services in hidden local processes:

```powershell
cd C:\Users\User\Desktop\TransportAtlas
npm run build --prefix frontend
.\scripts\start_local.ps1 -Production
# http://127.0.0.1:5173/?date=2026-11-06
# Offline map: http://127.0.0.1:5173/?date=2026-11-06&basemap=plain
.\scripts\stop_local.ps1
```

The launcher checks ports, waits for HTTP readiness and saves owned process IDs in
`data/local-services.json`. The stop script verifies ownership before stopping
them. Logs are `data/backend.*.log` and `data/frontend.*.log`. Both services bind
only to `127.0.0.1`. Omit `-Production` for the Vite development server with live
source updates. Restart the backend after imports and rebuild production assets
after frontend changes.

Alternatively, use two terminals and stop each with **Ctrl+C**:

```powershell
# Terminal 1, repository root
.\.venv\Scripts\python.exe -m transport_atlas serve
# Terminal 2
cd C:\Users\User\Desktop\TransportAtlas\frontend
npm run dev
```

API health: `http://127.0.0.1:8000/api/v1/health`; API docs:
`http://127.0.0.1:8000/docs`. If Windows reserves port 8000 (WinError 10013), start with
`.\scripts\start_local.ps1 -Production -ApiPort 8765` and set
`$env:TRANSPORT_ATLAS_API_PORT='8765'` before running the browser checks.

## Explore

The [Phase 3 handoff](docs/PHASE3_HANDOFF.md) and corrective review record the
resolved MapLibre rendering blocker, green local browser verification and the
remaining latency limits. Merging is not authorized by these documents.
The [Phase 3 corrective review](docs/CORRECTIVE_REVIEW_20261106.md) records the
current independent audit, browser regressions and performance limits. This phase
was initially local-only. The later checkpoint push authorization does not
authorize GitHub Actions or a main merge.

- Display imported sources together, toggle operators or select one source.
- Filter routes and stops by date and bus, rail, tram or ferry mode. Disable
  “Operating on selected date only” to include inactive imported routes.
- Search routes and stops, click lines/markers, zoom into stop clusters and use
  **Fit** for the displayed network or focused variant.
- Select directions and stop-sequence/shape variants. Click an exact departure
  for ordered arrival/departure times and the trip's original geometry.
- Inspect first/last departures, daily precise-trip counts, per-variant median
  departure intervals at the first stop, calendars, exceptions and provenance.
- **Street map** uses OpenFreeMap for geographic context; **Plain map** makes no
  external tile requests. Online failures fall back to plain mode.

**Dashed schematic links are not actual road/rail alignments.** Regional source
shapes use adaptive display simplification within an explicit point budget; the
current four-source regional overview uses a conservative 0.0017-degree bound.
Selected-trip geometry retains the original points. The UI discloses limits and
unavailable/expired data. Source
coverage totals describe whole selected feeds; mode filters apply to the map and
route list. Stops from different feeds are not automatically deduplicated.

There are 389 imported route records, but 35 ARST and 4 ATP records have no trip
references. Their geometry cannot be inferred from these feeds. All 350 routes
with trips can be mapped without truncation; 349 operate on November 6. Missing
trip data is not proof of absent real-world service.

The coverage panel reconciles the selected source/mode scope: records = no trips
+ inactive excluded + eligible; eligible = drawn + insufficient geometry + omitted
by limits. Partial routes are a subset of drawn routes. Date/mode/operator changes
hide previous geometry, stops and inspectors immediately; loading and errors refer
to the current filters. Successful results are cached by their exact filter identity.

GTFS hours beyond 24:00 are preserved. Stop-local boards include preceding-day
overnight services where applicable. `exact_times=0` frequencies remain windows,
never invented precise departures; `exact_times=1` instances use template stop
offsets. Variant template times are explicitly labeled until an exact instance is
selected. Route timetables are paged (200 departures per page, **Load more
departures**). Direction and variant filters are applied by the server to the
complete instant-ordered list before paging, so every filtered page is exact.
Summary statistics always cover the full route.

The stop inspector lists **nearby stop records within 200 m** from every selected
source (`/api/v1/stop/{snapshot}/{stop}/nearby?radius=`, 10–1000 m), sorted by
great-circle distance. This is proximity between source records, not a verified
physical-stop match, walking route or guaranteed transfer. It also lists the
**routes serving the stop** (`/api/v1/stop/{snapshot}/{stop}/routes?date=`), with
trip templates calling there on the selected service day; clicking one opens it
when the current filters can display it.

**History / compare snapshots** (Phase 6,
[details](docs/PHASE6_HISTORICAL_SNAPSHOTS.md)): the **History** button in the
header (or `?view=history`) opens a read-only view.
- It lists every archived snapshot of an operator: retrieval time, publisher
  version label, declared validity, calendar coverage, counts and archive.
- It compares two snapshots of the same operator on one service date, or on two
  explicitly different dates, which is labelled as a version *and* date change.
- It shows record-level additions, removals and changes by GTFS ID.

Browsing history never changes the atlas's current snapshots. **Real longitudinal
comparison is not yet possible**: each imported operator currently has exactly one
version. To try the feature, run it on synthetic feeds:

```powershell
.\.venv\Scripts\python.exe scripts/build_history_demo.py
.\scripts\start_local.ps1 -Production -Database data/history-demo/history_demo.duckdb
# http://127.0.0.1:5173/?view=history&date=2026-11-06
.\.venv\Scripts\python.exe scripts/smoke_history_ui.py
.\scripts\stop_local.ps1
```

**Data-quality indicators** (Phase 5, [details](docs/PHASE5_DATA_QUALITY.md))
appear in the route, stop and source inspectors, never on the map. Click a source
under *Service coverage by source* to open the source inspector.
- Nearby records show whether each is scheduled on the selected service day, has
  trips on other days only, has no trip references at all, or has an unknown
  status. Records without trips are listed, not hidden.
- Route and trip views flag implausibly short or contradictory stop-to-stop times
  as suspicious, using a conservative straight-line lower bound. Times are shown
  exactly as published.
- The source inspector shows these separately: the local retrieval time, the
  publisher's version label, the declared validity, the calendar coverage and the
  selected-date volume. It also shows the local validator result.
- Endpoints: `/api/v1/quality/{source|route|stop}/...`; the trip response includes
  `timing`, and nearby stops take an optional `date` parameter.

## Verify locally

```powershell
.\scripts\verify_local.ps1
# Independent raw ZIP/read-only SQL audit: backend must be stopped.
.\scripts\verify_local.ps1 -Feeds
# Real-data browser smoke: both services must be running.
.\scripts\verify_local.ps1 -Browser
.\.venv\Scripts\python.exe scripts/profile_local.py
```

Individual checks:

```powershell
.\.venv\Scripts\python.exe -m pytest -q backend/tests
.\.venv\Scripts\python.exe scripts/check_startup.py
npm run build --prefix frontend
.\.venv\Scripts\python.exe scripts/smoke_real_ui.py
.\.venv\Scripts\python.exe scripts/smoke_filter_races.py
.\.venv\Scripts\python.exe scripts/smoke_quality_ui.py
.\.venv\Scripts\python.exe scripts/smoke_history_ui.py
```

Tests cover DuckDB, calendar exceptions, overnight/DST semantics, source isolation,
unsafe ZIPs, atomic failure preservation, exact/non-exact frequencies, bulk-load
fidelity/rollback and historical provenance. Startup testing uses an isolated
temporary DuckDB and the actual Uvicorn launcher. Browser smoke uses real imported
feeds and saves screenshots and timing evidence to `data/local-verification/`.
Phase 3 evidence lives in its `phase3/` subdirectory. Browser tests inspect actual
MapLibre sources and rendered features, block HTTPS in plain-map mode, and inject
delayed, out-of-order and failed responses. Add `&diagnostics=1` to a dashboard URL
to enable read-only map diagnostics used by these tests. Selenium and a working
local Chrome installation are required; no remote browser service is used.
The older `scripts/smoke_ui.py` expects the fictional fixture and an isolated demo DB.
`smoke_history_ui.py` handles operators with one or more snapshots. Against the real
database it runs the ASPO same-date comparison and per-trip view read-only. Real-database
tests skip while the backend holds DuckDB's lock, so run the full suite with services stopped.

## Storage and remaining scope

| Path | Purpose |
|---|---|
| `data/transport_atlas.duckdb` | Shared local database |
| `data/downloads/` | Latest ZIPs and verified download sidecars |
| `data/raw/<source>/<sha256>.zip` | Immutable feed archives and sidecars |
| `data/local-verification/` | Count/calendar evidence, timings and screenshots |
| `data/local-verification/phase3/services/<run>/` | Unique backend/frontend launch logs |
| `data/cache/network/` | Disposable, snapshot/filter-keyed serialized GeoJSON |
| `data/cache/shapes/` | Disposable per-snapshot simplified shape levels (`<id>.json` + small `--` deltas) |
| `data/history-demo/` | Disposable synthetic two-version demo database (`build_history_demo.py`) |
| `data/cache/quality/` | Disposable per-snapshot feed-wide interval summaries (rule-versioned) |
| `data/local-verification/phase4-validator/` | MobilityData validator reports (read by the source inspector) |
| `.venv/`, `frontend/node_modules/`, `frontend/dist/` | Local environment/builds |

| `data/backups/` | Verified database backups and the selection journal (`manage_snapshots.py`) |

These paths are ignored by Git. Only synthetic test ZIPs belong in the repository.
Map responses are cached in memory and on disk; selection and filter changes use
different keys. Invalid cache files are rebuilt. Simplified shape levels are also
stored per immutable snapshot, so after the very first regional build (about a
minute) a new date usually builds in a few seconds, even after a restart. Network
responses are pruned least-recently-used beyond 500 files or 1 GiB (override with
`TRANSPORT_ATLAS_NETWORK_CACHE_FILES` / `TRANSPORT_ATLAS_NETWORK_CACHE_BYTES`);
abandoned `.part` files older than an hour are removed. Cache files can be removed
while services are stopped to force rebuilding.
The application uses bounded GeoJSON, not national vector tiles. External
MobilityData validation (Phase 4), data-quality indicators (Phase 5) and a
historical snapshot explorer (Phase 6; synthetic-verified) and guarded snapshot
administration (Phase 7A; synthetic-verified, not used on the real database) are done.
Stop-board pagination, exports,
physical-stop matching, connectivity/accessibility analysis and multi-country
validation remain future milestones. See the [MVP specification](docs/MVP_SPEC.md).

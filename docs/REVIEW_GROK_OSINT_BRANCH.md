# Review — `feature/grok-osint-monitor` (Grok OSINT disruption monitor)

**Status:** review only, written 2026-12-08. Nothing here has been executed: no code was changed,
no pull request was opened, nothing was merged. Each recommendation needs the owner's decision.

**Reviewed commit:** `80d93bca95c20169d9c280dad95c3c11afab5eb1`
("feat: integrate Grok real-time OSINT disruption monitor").

**If you are an agent and found this branch, read [§8](#8-guidance-for-agents-that-find-this-branch) first.**

## 1. Summary

The branch is a self-contained prototype that does not run as committed and is not connected to
TransportAtlas. Rebuild it as an optional disruption-notes layer inside `backend/transport_atlas`,
with full provenance, rather than merging it as it is. That layer can serve Sardinia now and
Finland and Estonia later, through the country-package expansion already planned in
[MVP_SPEC §13](MVP_SPEC.md#13-expansion-strategy).

| Item | State on 2026-12-08 |
|---|---|
| Branch | `feature/grok-osint-monitor`, pushed to `Wanderkind/TransportAtlas` |
| Pull request | None open. Only #1 and #2 exist, both merged on 2026-11-06 |
| Base | `codex/local-real-feed-atlas` (Phase 8B), not `main` |
| Distance from `main` | 27 commits: Phases 7A to 8B plus the OSINT commit |
| OSINT commit | 8 new files, 357 lines, all under `src/`, `tests/` and Docker files |
| Test result | Collection error: 0 of 5 tests run |

The Phase 7A to 8B work on the same branch is consistent and documented. The concerns here are
about the OSINT commit, and about the fact that a pull request from this branch would carry all
27 commits.

## 2. What it appears to be

A real-time disruption monitor. Every 10 minutes it asks xAI's Grok model to read posts on X and
report delays and cancellations, then raises the travel cost of the affected routes.

1. **Fetch** ([`src/ingestion/grok_client.py`](../src/ingestion/grok_client.py)): one
   chat-completion call to `grok-4.7` through the OpenAI SDK at `api.x.ai`, asking for JSON about
   the last 4 hours.
2. **Validate** ([`src/ingestion/schemas.py`](../src/ingestion/schemas.py)): Pydantic models that
   normalise free-text status into `cancelled` or `delayed` and pull a number out of the delay text.
3. **Resolve** ([`src/graph/dynamic_weights.py`](../src/graph/dynamic_weights.py)): fuzzy-match
   each reported route name to a graph edge ID with RapidFuzz, threshold 75.
4. **Overlay:** an in-memory map from edge to disruption with a 2-hour expiry. A cancelled edge
   costs infinity; a delayed edge costs its base weight plus the delay.
5. **Schedule and ship** ([`src/daemon.py`](../src/daemon.py), `Dockerfile.daemon`,
   `docker-compose.osint.yml`): an APScheduler loop in a container, next to a Redis container.

### 2.1 How it relates to the rest of the repository

It shares no code, data or concepts with TransportAtlas as it stands.

| Aspect | TransportAtlas (Phases 1 to 8B) | OSINT commit |
|---|---|---|
| Region | Sardinia: ARST, ASPO Olbia, ATP Sassari, Trenitalia Sardegna | Finland and Estonia: VR, Elron, Tallink Silja |
| Purpose | Research atlas of published GTFS schedules; the README says it is not a journey planner | Edge weights for a routing graph |
| Routing graph | None in `backend/transport_atlas` | Assumes one; uses `MockStaticGraph` returning 60 for every edge |
| Data source | Official GTFS with recorded provenance and checksums | Model-written summaries of social-media posts, no provenance |
| Accounts and keys | README: no accounts, paid services or API keys needed | Requires a paid `XAI_API_KEY` |
| Code location | `backend/transport_atlas`, tested from `backend/tests` | New top-level `src/` and `tests/`, outside the pytest configuration |
| Storage | DuckDB under `data/` | Process memory; Redis started but never used |
| Network exposure | MVP_SPEC §12: bind to `127.0.0.1` | Redis published on all interfaces, port 6379, no password |
| Commit style | Phase document, tests, `[skip ci]` | No phase document, no `[skip ci]` |

### 2.2 Where the pieces could belong

The mismatch is smaller than it looks, because the project's own plan already has a place for
each idea:

- **The Nordic operators** fit [MVP_SPEC §13.3](MVP_SPEC.md#13-expansion-strategy), "country
  packages": a region manifest with discovery URLs and known agencies, not a code fork. A
  Finland/Estonia package is a legitimate expansion (§4.2 below).
- **The routing graph and edge weights** fit MVP_SPEC §13.4, "boarding/transfer graph", which is
  planned but not built. Until that graph exists, weights have nothing to apply to.
- **Journey-time penalties** may belong in TravelCompiler, which MVP_SPEC §13.7 describes as a
  separate codebase that consumes validated services from TransportAtlas. If this commit was
  written for TravelCompiler, it should move there.

## 3. What it actually does today

As committed, the daemon cannot start without a key, the tests cannot be collected, and even with
both fixed no route weight would ever change.

"Ran" = reproduced on 2026-12-08 by installing `requirements-osint.txt` in a fresh virtual
environment (Python 3.12) and running the tests and small probe scripts. "Read" = from reading
the code.

| # | Defect | Where | Evidence | Effect |
|---|---|---|---|---|
| 1 | API client is built at import time; with no key the OpenAI SDK raises `OpenAIError` | `grok_client.py` lines 5–8 | Ran | Test collection fails; the daemon's own "XAI_API_KEY is not set" message is never reached |
| 2 | `openai==1.14.3` is pinned, `httpx` is not; current `httpx` rejects arguments that SDK version passes | `requirements-osint.txt` | Ran | With a key set, import fails: `Client.__init__() got an unexpected keyword argument` |
| 3 | A delay with no minutes is stored as `None`; the defaults of 30 and 0 never apply because the key exists | `dynamic_weights.py` | Ran | `TypeError: float + NoneType` on the first lookup of a delayed edge |
| 4 | The prompt's JSON schema has no `delay_minutes` field | `grok_client.py` | Read | Defect 3 becomes the normal case |
| 5 | `DynamicWeightManager` is created without `database_edges` | `daemon.py` | Ran | Every route resolves to an empty list; nothing is ever written |
| 6 | Delay text keeps every digit | `schemas.py` | Ran | `"1h 30m"` becomes 130 minutes |
| 7 | X search is never enabled; the call is a plain chat completion | `grok_client.py` | Read | The model answers from memory, so reports can be invented |
| 8 | Operator names must match exactly; the daemon expects `TallinkSilja`, the schema example says `Tallink` | `daemon.py`, `schemas.py` | Read | Valid reports are dropped silently |
| 9 | One malformed item fails validation for the whole reply | `daemon.py` | Read | A whole cycle is lost for every operator |
| 10 | Post time is ignored; expiry counts from fetch time | `dynamic_weights.py` | Read | A 4-hour-old post counts as current for 2 more hours |
| 11 | Errors are swallowed and printed; the function returns an empty list | `grok_client.py` | Read | An outage looks like "no disruptions" and clears every overlay for that operator |
| 12 | Status keywords are English only (`cancelled`, `delayed`, `late`) | `schemas.py` | Read | Italian, Finnish and Estonian wording (see §4.3) passes through unnormalised |
| 13 | Redis is published on host port 6379 with no password | `docker-compose.osint.yml` | Read | Unused, but open to the local network, against MVP_SPEC §12 |

## 4. Connecting the gaps

### 4.1 Sardinian operators the feature should cover first

These are the operators already imported (`configs/sardinia_sources.json`) or listed as next
candidates in [MVP_SPEC §2](MVP_SPEC.md). Their service-notice channels have **not** been
surveyed; finding them is the first task (§7, phase 1). Do not guess social-media handles.

| Operator | Mode | In TransportAtlas | Notice channel |
|---|---|---|---|
| ARST | Regional buses and rail | Imported (`R_SARDEG:TRASP_00001`) | To survey |
| Trenitalia Sardegna | Mainline rail | Imported (`R_SARDEG:TRASP_00008`) | To survey (Trenitalia publishes national service notices) |
| ATP Sassari | Urban and suburban buses | Imported (`R_SARDEG:TRASP_00004`) | To survey |
| ASPO Olbia | Urban buses | Imported (`R_SARDEG:TRASP_00003`) | To survey |
| CTM Cagliari | Urban buses | Candidate (MVP_SPEC §2) | To survey |
| ATP Nuoro | Buses | Candidate (MVP_SPEC §2) | To survey |
| Minor-island ferries | Ferry | Candidate (MVP_SPEC §2, §13.1) | To survey |

Two Sardinia-specific points:

- **Scheduled strikes (`sciopero`) are a major, predictable cause of Italian transport
  disruption** and are announced days in advance. An official strike calendar is a better
  first source than social media; check whether the national transport ministry's strike listing
  can be read reliably.
- **Notices are in Italian.** Normalisation needs at least `soppresso` / `cancellato` (cancelled),
  `ritardo` (delay), `sciopero` (strike), `deviazione` (diversion), `sospeso` (suspended).

### 4.2 Expanding the project to Finland and Estonia

The commit's choice of VR, Elron and Tallink Silja can be kept as a **second country package**
instead of thrown away. It would also test two things the MVP spec wants tested with Corsica:
cross-border ferries (Helsinki–Tallinn) and more than one country in one database.

| Country | Operator | Mode | Likely schedule source | Likely disruption source |
|---|---|---|---|---|
| Finland | VR | Rail | National GTFS via Fintraffic's open data catalogue | Fintraffic Digitraffic rail API (open, real-time train data) |
| Finland | HSL and regional buses | Bus, tram, metro | Digitransit GTFS | Digitransit GTFS-Realtime service alerts (free key required) |
| Estonia | Elron | Rail | Estonian national GTFS (published through peatus.ee) | To survey |
| Finland–Estonia | Tallink Silja (and other Helsinki–Tallinn lines) | Ferry | Probably not in GTFS; to survey | To survey |

**None of these sources were verified in this review.** They are leads for a Phase 7B-style
source assessment: check each URL, licence, update frequency and coverage before writing code.
If official real-time feeds exist, they make the X/Grok source unnecessary for those operators.

Work needed for a Nordic package, in the spirit of MVP_SPEC §13.3:

1. A `configs/finland_estonia_sources.json` manifest, same shape as `sardinia_sources.json`.
2. Timezones `Europe/Helsinki` and `Europe/Tallinn` alongside `Europe/Rome` (the schedule engine
   already handles agency timezones; add fixtures for the new zones and their DST dates).
3. Normalisation for Finnish (`peruttu` cancelled, `myöhässä` late) and Estonian
   (`tühistatud` cancelled, `hilineb` late) wording.
4. A frontend region switch, so the atlas does not try to show two distant regions at one zoom.

### 4.3 Language and naming

Defects 8 and 12 have one root cause: the code compares free text. In the target design
(§5), agencies come from GTFS `agency_id` plus a per-source alias list in the manifest, and
status words come from a per-language table, both covered by tests.

## 5. What it should be

An optional **disruption-notes layer**: reports stored with full provenance and shown beside
the published schedule, never changing it. This keeps the project's two rules: every fact has a
recorded source, and the app works with no accounts or keys.

```mermaid
flowchart TD
  A[Operator alert feeds<br/>official; no key] --> C[Collector<br/>on-demand command; logs every run]
  B[Grok with X search<br/>opt-in; only with XAI_API_KEY] -.-> C
  C --> D[Validate each item<br/>needs post URL and time; stale dropped]
  D --> E[Resolve to GTFS IDs<br/>agency_id, route_id from DuckDB]
  G[(GTFS snapshots<br/>read only)] --> E
  E --> U[Unmatched list<br/>kept for review]
  E --> F[(disruption_reports in DuckDB<br/>raw response, hash, model, prompt version)]
  F --> H[API and atlas markers<br/>source and time shown]
```

Design principles:

- **Annotate, don't reroute.** There is no routing graph yet. Show a report as a marker on the
  affected route and stops, labelled with its source and time. Edge weights wait for MVP_SPEC §13.4.
- **Official sources first.** Operator feeds, GTFS-Realtime alerts, strike calendars. Grok and X
  are a second, opt-in source.
- **Off by default.** No key → feature hidden, everything else works. Keys live in ignored local
  configuration (MVP_SPEC §12).
- **Every report is evidence.** Store the raw response and its SHA-256, post URLs and post times,
  fetch time, model name, prompt version and run ID, following `provenance.py` and
  `archive_provenance.py`.
- **Unverified until linked.** A report without a post URL, or older than a set window, is marked
  unverified or discarded, never shown as fact.
- **Resolve to GTFS IDs, not fuzzy strings.** Anything below the threshold goes to an unmatched
  list for review.
- **Run on demand.** A command under `scripts/manage_snapshots.py` or the admin CLI. No always-on
  container, no Redis.
- **One codebase.** `backend/transport_atlas/disruptions.py`, tests in `backend/tests` with an
  injected fake client and no network calls.
- **Failure is not "all clear".** An API error keeps the last good reports and records the failed
  run. Only a successful empty answer clears them.

## 6. What is missing

| Area | Missing |
|---|---|
| Integration | Any link to `backend/transport_atlas`; a real route table; an API endpoint; a frontend view |
| Region and config | Sardinian operators and their notice channels; a manifest in `configs/` instead of a hard-coded list |
| Storage | Persistent reports (the overlay is lost on restart); a DuckDB table; a run log |
| Provenance | Post URLs, post times, raw response and hash, model, prompt version, run ID |
| Search | The xAI search tool that lets Grok read X; a check that every report cites a post |
| Schema | `delay_minutes` in the prompt; a verification field; per-item validation; multilingual status words |
| Tests | `pytest-mock` in requirements; `tests/` in `testpaths`, `src` on the path; any tests for `dynamic_weights.py` and `daemon.py`; tests for API failure, empty reply, stale posts |
| Dependencies | An `httpx` pin or a current `openai`; a `pyproject.toml` extra instead of a separate requirements file |
| Operations | Call and cost limits; structured logging instead of `print`; Redis removed or bound to localhost with a password |
| Documentation | A phase document; README and `IMPLEMENTATION_STATUS.md` updates; the key requirement stated |
| Governance | X and xAI terms for storing posts; a rule that model output is never shown as official fact |

## 7. What could be done

### 7.1 Untangle the branches (before any pull request)

- Land Phases 7A to 8B on `main` first, using an option from
  [PHASE8C_INTEGRATION_PLAN.md](PHASE8C_INTEGRATION_PLAN.md). Option A there (local fast-forward,
  no pull request) avoids the expensive workflows.
- Then rebase the OSINT work onto the new `main`, so its pull request shows 1 commit, not 27.
- Opening a pull request runs all four workflows, including `live-gtfs-compatibility`, which
  downloads official operator feeds and comments on the pull request. `80d93bc` has no `[skip ci]`.

### 7.2 Decide the scope

| Option | What it means | Fit |
|---|---|---|
| **A. Disruption notes for Sardinia (recommended)** | Rebuild as the layer in §5 | Strong: extends the atlas, keeps the no-key default |
| A+. Then a Finland/Estonia package | §4.2, after A works for Sardinia | Good: uses the commit's original operators through the planned expansion path |
| B. Move to TravelCompiler or its own repository | Keep the routing-weight idea where a graph exists | Clean, if that is where it was meant to go |
| C. Fix in place | Fix the 13 defects, keep `src/` | Weak: still a separate app with a mock graph |
| D. Drop it | Delete the branch | Fine if live disruptions are not a goal |

### 7.3 If Option A: build it in phases

1. **Source survey.** What each Sardinian operator publishes for service changes; GTFS-Realtime
   alerts; the strike calendar. A phase document, as Phase 7B was for archives.
2. **Storage and schema.** `disruption_reports` and a run log in DuckDB, with the §5 provenance
   fields. Fixture tests only.
3. **Official collector.** Read whatever phase 1 found. No key.
4. **Optional Grok collector.** Off unless a key is set; client built lazily; X search on; each
   report cites a post URL; per-item validation; call and cost limits.
5. **Resolver.** Match to GTFS `agency_id` and `route_id`; unmatched list.
6. **API and UI.** An endpoint for active reports; markers in atlas and timetable views, labelled
   "unverified" where it applies.

### 7.4 If the code is kept as it is

Fix defects 1, 2, 3 and 11 first: they are crashes or silent wrong answers.

## 8. Guidance for agents that find this branch

You may land here because a task mentions "Grok", "OSINT", "disruptions", "real-time", "delays",
VR, Elron or Tallink, or because you were asked to review, finish, merge or open a pull request for
`feature/grok-osint-monitor`.

**Do not, without an explicit instruction from the owner:**

- open a pull request from this branch: it carries 27 commits and triggers all four workflows,
  including the live GTFS download (§7.1);
- merge or rebase it onto `main`, or push to it;
- run `src/daemon.py` or `docker compose -f docker-compose.osint.yml up`: it calls a paid API every
  10 minutes and publishes Redis on the network;
- ask for, create or store an `XAI_API_KEY`;
- delete `src/` or the branch.

**Safe to do:**

- read the code and this review; reproduce the defects in §3 with fake clients and no key;
- run the existing suite (`pytest`, which only collects `backend/tests`) to confirm the rest of the
  branch still passes;
- draft a phase document for Option A, phase 1 (source survey), as a proposal.

**What to ask the owner** (one decision unlocks the rest):

1. Which option in §7.2: A, A+, B, C or D?
2. Has Phases 7A–8B been landed on `main` yet (§7.1)?
3. Is an optional paid API key acceptable, given the README's no-keys promise?

**If the owner chooses A,** start with phase 1 in §7.3, put code in
`backend/transport_atlas/disruptions.py` and tests in `backend/tests`, follow the existing
provenance pattern, and keep the feature off when no key is present. Do not build on
`src/graph/dynamic_weights.py`; there is no graph for it to weight.

**If the owner chooses C,** fix §3 defects 1, 2, 3 and 11 first, add `pytest-mock`, and make
the new tests collectable without a key.

**When you finish,** update this document's status line and §1 table, or add a note pointing to
the phase document that supersedes it.

## 9. Open questions

- Is live disruption data a goal for TransportAtlas, or was this commit meant for TravelCompiler
  or another project?
- Do ARST, ASPO Olbia, ATP Sassari or Trenitalia Sardegna publish machine-readable service alerts?
- Is a Finland/Estonia country package wanted, and before or after Corsica (MVP_SPEC §13.2)?
- Is a paid API key acceptable as an optional extra?

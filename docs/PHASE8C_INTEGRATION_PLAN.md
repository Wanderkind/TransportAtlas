# Phase 8C — Plan for integrating the development branch into `main` (PLAN ONLY)

**Status:** a plan written on 2026-11-09 during Phase 8B. **Nothing here has been executed.** No
PR was opened, no workflow was edited or run, and nothing was pushed or merged. Each step below
needs your explicit decision.

## 1. Branch state (verified 2026-11-09)

| | |
|---|---|
| `main` (origin) | `8c065b390f97667d63d3300d1eab171ad0aadd6e` |
| `codex/local-real-feed-atlas` (origin) | `1b1d4449caaaa17deedb85a9cd093713943c55c2`, 25 commits ahead of `main` |
| Local branch after Phase 8B | `1b1d444` plus the Phase 8B commit (local only, not pushed) |
| Relationship | `main` is an ancestor of the development branch, so a **fast-forward** is possible (no merge commit, no conflicts) |
| Files changed vs `main` | 94: 40 under `backend/`, 15 under `frontend/`, `pyproject.toml`, `configs/sardinia_sources.json`, scripts, docs |
| Open PRs | none (#1 and #2 were merged earlier) |

## 2. Workflows and what would trigger them

| workflow | triggers | path filter hit by this integration? | cost / risk |
|---|---|---|---|
| `backend-tests.yml` | `push` to `main`; `pull_request` | **yes** (`backend/**`, `pyproject.toml`) | Ubuntu, pip install and pytest: a few minutes |
| `frontend-build.yml` | `push` to `main`; `pull_request` | **yes** (`frontend/**`) | npm ci and build: a few minutes |
| `ui-smoke.yml` | `pull_request` only | **yes** (`frontend/**`, `backend/**`, `pyproject.toml`) | Chrome and Selenium on a synthetic fixture: several minutes |
| `live-gtfs-compatibility.yml` | `pull_request`; `workflow_dispatch` | **yes** (`backend/**`, `configs/sardinia_sources.json`) | **Downloads official GTFS feeds** from operator servers, up to 18 min per run, and posts a PR comment. This is the expensive and externally visible one |

**Consequences**
- **Opening a PR, even a draft, triggers all four workflows**: `backend-tests`,
  `frontend-build`, `ui-smoke` and `live-gtfs-compatibility`. Each further push to the PR
  branch triggers them again.
- **A push or fast-forward to `main` triggers** `backend-tests` and `frontend-build`. It does
  not trigger `ui-smoke` or the live probe, which are PR-only.
- **`[skip ci]` is not a reliable safeguard.** GitHub skips `push` and `pull_request` runs only
  when the *head* commit's message contains it.
  - Every development commit so far happens to carry `[skip ci]`.
  - A new commit without it, a merge commit written by GitHub, a re-opened PR, or the "Update
    branch" button would all run the workflows.
  - `workflow_dispatch` ignores `[skip ci]`.

## 3. Options (your decision)

**A. Fast-forward `main` locally and push it, without a PR (recommended)**
- No PR, so neither `ui-smoke` nor the live-GTFS probe runs.
- The push runs `backend-tests` and `frontend-build` once, unless the head commit message
  carries `[skip ci]` (the Phase 8B commit does).
- Do this only after an independent final review of the 26 commits, because there is no PR UI
  for review comments. The review can be done locally with the commands below, or from the
  branch comparison page on GitHub, which runs nothing.

**B. PR with the expensive workflows disabled first**
- Disable `live-gtfs-compatibility`, and optionally `ui-smoke`, in the repository's Actions
  settings or with `gh workflow disable`. Open the PR, review, merge, then re-enable.
- This needs a temporary change to GitHub settings. `backend-tests` and `frontend-build` still
  run on the PR and again on merge.

**C. PR after narrowing the live probe's trigger**
- A reviewed workflow edit that removes `pull_request` from `live-gtfs-compatibility.yml`, keeping
  only `workflow_dispatch`.
- This changes the repository's CI policy. It must be its own small, reviewed commit, made
  before any PR.

**D. Keep developing on the branch; do not integrate yet**
- Nothing runs. `main` stays at `8c065b3`.

**Recommendation: A**, after review. The branch has been verified locally at every phase:
- Python suite with services stopped: 313 tests before 8B; see the Phase 8B report for the
  current count;
- production build;
- synthetic and real-data browser smoke.

Option A avoids the live-feed download entirely.

## 4. Exact commands for option A (do NOT run without approval)

```powershell
cd "$HOME\Desktop\TransportAtlas"
.\scripts\stop_local.ps1
git fetch origin
git status --short                                   # expect clean (ignore the data/ folder)
git log --oneline origin/main..codex/local-real-feed-atlas   # review the commit list
git diff --stat origin/main...codex/local-real-feed-atlas    # review the change set
# 1) Publish the Phase 8B commit on the development branch (separate approval):
git push origin codex/local-real-feed-atlas
# 2) Fast-forward main locally and verify nothing else is included:
git switch main
git merge --ff-only origin/codex/local-real-feed-atlas
git log --oneline -1                                 # must equal the dev branch head
# 3) Publish main (separate approval). Runs backend-tests and frontend-build
#    unless the head commit message contains [skip ci]:
git push origin main
git switch codex/local-real-feed-atlas
```

If `git merge --ff-only` refuses because `main` moved, stop and review. Do not force anything.

## 5. Issue #3: evidence assessment and suggested comment (not posted)

The issue says that ATP Sassari's official URL redirected to plain-HTTP Google in the
GitHub-hosted probe, so ATP was not verified for 2026-11-06. Here is the evidence against each
acceptance criterion:

| # | criterion | evidence available locally | assessment |
|---|---|---|---|
| 1 | Valid current ATP ZIP from the official publisher or a documented redistribution source | On 2026-11-06 the local desktop downloaded `https://atpsassari.it/media/files/atpss-gtfs.zip` over HTTPS (approved operator host, linked from the official Sardegna Mobilità page `quadri-orari-atp-sassari`). Its calendars cover 2026-10-20 to 2026-12-31 | **Met locally.** Not re-checked from a GitHub-hosted runner |
| 2 | Final HTTPS URL, retrieval date, SHA-256, provider/licence, calendar extent | Sidecar: the URL above, retrieved 2026-11-06T08:26:27Z, SHA-256 `5398fc76…e5e5`, 1,592,843 bytes; calendar extent 2026-10-20 to 2026-12-31. Licence: the region's open-data page states CC BY 4.0 for its datasets (Phase 7B), but the ATP sidecar records "licence not asserted" | **Mostly met.** Licence evidence is catalogue-level, not ATP-specific |
| 3 | Imported in DuckDB, with counts and service-date exceptions validated for 2026-11-06 | Imported (snapshot `2f029bb3…`, selected): 50 routes, 1,032 stops; on 2026-11-06, 46 routes and 1,023 trips; calendar exceptions are essential to ATP's services; validated with MobilityData 8.0.1 (0 errors) | **Met locally** |
| 4 | Repeatable verification artifact, and timetable examples compared with the operator's published schedule | Local artifacts: feed counts, validator report, and real-data browser smoke on every phase. **No comparison with ATP's published timetable (website or PDF) has been recorded** | **Not met** |
| 5 | Keep explicit unavailable/unverified status until verified | Documentation records ATP as verified locally; nothing was inferred | **Met** |

**Recommendation: keep it open, narrowed.** The data-availability part is resolved for the local
atlas. The issue's open parts are:
- (a) criterion 4, comparing a few timetable examples with ATP's own published schedule;
- (b) whether the GitHub-hosted live probe now reaches the HTTPS resource. Checking (b) needs a
  run of the live workflow, which costs Actions minutes and downloads feeds, so it is your call.

**Suggested comment** (paste only if you agree):

> Update 2026-11-09 (local desktop evidence, not a GitHub runner): ATP Sassari was downloaded over
> HTTPS on 2026-11-06 from the operator URL `https://atpsassari.it/media/files/atpss-gtfs.zip`
> (linked from the official Sardegna Mobilità page). SHA-256 `5398fc76c8ce5ae0cea85e8d2e3f2f72ea88c050bcb5720469e5280c18dbe3e5`,
> calendars 2026-10-20 to 2026-12-31. It imported cleanly: 50 routes, 1,032 stops, and 1,023 trips
> on 46 routes on 2026-11-06. MobilityData validator 8.0.1 reported 0 errors. The HTTP redirect was
> never followed and the allowlist is unchanged. Still open: (1) comparing timetable examples
> with ATP's published schedule, (2) re-running the GitHub-hosted live probe to see whether
> the runner still gets the HTTP redirect. Proposing to narrow this issue to those two items.

## 6. Laptop clone

This agent has access only to the desktop checkout, so nothing was verified on a laptop. A
checklist to run there:

```powershell
cd <laptop clone>
git fetch origin
git status --short; git branch -vv                   # local changes? which commit?
git switch codex/local-real-feed-atlas
git pull --ff-only                                   # refuses if diverged: stop and review
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,browser]"
npm ci --prefix frontend
.\.venv\Scripts\python.exe -m pytest -q backend/tests   # real-DB tests skip without data/
npm run build --prefix frontend
# Real data (optional): copy the evidence bundle to the laptop, then
.\.venv\Scripts\python.exe scripts\evidence_bundle.py verify  <bundle>
.\.venv\Scripts\python.exe scripts\evidence_bundle.py restore <bundle> C:\TA-restore
```

To use restored data on the laptop, see `docs/PHASE8B_STABILIZATION_AND_PORTABILITY.md` §D.
Paths must stay under 260 characters, and the app must be started from the folder that holds
`data\`.

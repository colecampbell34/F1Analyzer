# F1 Analyzer — Race Intelligence

[![Python](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![Dash](https://img.shields.io/badge/Dash-3.x-008bb4.svg)](https://dash.plotly.com/)
[![OpenF1](https://img.shields.io/badge/data-OpenF1-red.svg)](https://openf1.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

F1 Analyzer is a technical comparison desk for Formula 1 sessions.
Choose a session and two drivers, then compare lap timing, car telemetry, track
position, race pace, and strategy. Optional Gemini analysis explains the selected
session using the data currently loaded in the dashboard.

The interface is designed as a motorsport engineering workspace: compact,
responsive, and focused on explaining performance differences.

## What it does

- Select a completed session from the 2023 onward archive, choose drivers, and
  create a bookmarkable comparison. “Latest race”, “Top 2”, and “Closest” help
  start a comparison quickly.
- Compare speed, throttle, brake, gear, RPM, DRS, and lap delta. Replay and
  hover interactions run in the browser so playback does not generate a Python
  request on every frame.
- Inspect track-map dominance, braking, and speed views, with estimated corner
  markers and driver summaries when location coverage is adequate.
- Review tyre stints, pit-stop context, estimated degradation, weather, race
  gaps, grid-to-finish results, and field pace where the source feed provides
  the needed records.
- Ask Gemini questions grounded in the loaded session, selected laps, strategy,
  weather, and race-control context. Telemetry context is included only when
  usable traces are available. AI output is explanatory and should not be
  treated as an official classification or measurement.
- Download the active Plotly chart and use the responsive desktop or mobile
  layout.

## Data coverage and limits

OpenF1 is the primary source for session schedules, drivers, laps, selected-lap
car and location traces, results, starting grid, stints, pits, weather,
race-control, position, and interval data. Jolpica-F1 may supplement missing
classification data. Provider and supplement provenance is retained in the
normalized records and surfaced where relevant.

Only completed sessions from 2023 onward are offered. A session must be at
least 30 minutes past its published end and must not be canceled. Live timing
is outside the app’s scope. OpenF1 publishes free API limits of 3 requests per
second and 30 per minute. This app spaces requests and caps them at 25 per
minute per process; the cap is not shared between Vercel instances. Review the
[OpenF1 documentation and terms](https://openf1.org/docs/) before changing
endpoint behavior or using the service commercially.

OpenF1 car and location samples are about 3.7 Hz. Location coordinates have an
arbitrary origin and are approximate. The map shows relative shape, and the
integrated-speed distance axis is estimated progress; neither is calibrated
circuit distance. Car-only telemetry can still support speed, throttle, brake,
gear, RPM, and DRS when location coverage is missing. Track maps, replay, and
estimated-G views need enough usable location samples. Car and location data
are joined only within 750 ms, and long gaps are not interpolated.

OpenF1 does not provide FastF1-equivalent deleted-lap accuracy or an exact
per-lap track-status field. Pit and race-control records support exclusions
and derived status overlays, but cannot guarantee exact clean-lap filtering.
Pit-lane duration and stationary tyre-service duration are distinct fields.
Qualifying phase arrays and lapped gap strings retain their source meaning.
Optional missing feeds should limit only the affected view, not unrelated
analysis.

## Repository map

| Path | Responsibility |
| --- | --- |
| `app.py` | Flask/Dash app, HTTP routes, cache headers, liveness, preload API, and startup |
| `layout.py` | Dash component tree and stable component IDs |
| `callbacks.py`, `callbacks_shared.py` | Selection, URL state, common callback helpers, timing logs |
| `callbacks_telemetry.py`, `callbacks_tabs.py`, `callbacks_ai.py` | Telemetry, analysis tabs, and AI callback registration |
| `session_data.py` | OpenF1/Jolpica HTTP, provider validation, normalization, provenance, and request pacing |
| `data.py` | Callback-facing session access, caches, color resolution, and preload policy |
| `telemetry_prep.py`, `shared_cache.py` | Selected-lap trace preparation and optional bounded Redis sharing |
| `graphs.py`, `graphs_*.py`, `graph_shared.py`, `graphs_common.py` | Deterministic Plotly graph builders and shared graph math |
| `strategy_insights.py`, `telemetry_dynamics.py`, `ai_utils.py` | Strategy summaries, derived telemetry, and grounded AI context |
| `runtime.py`, `ai_cache.py`, `ai_config.py` | Runtime storage policy, local AI cache, and AI configuration |
| `assets/custom.css`, `assets/race-intelligence.css` | Responsive mechanics and the visual system, respectively |
| `assets/scripts.js` | Browser-side replay, chart hover, resizing, loading, and downloads |
| `assets/service-worker.js`, `assets/manifest.json` | Small PWA shell; only versioned icon assets use cache-first storage |
| `scripts/probe_openf1.py` | Opt-in, paced, read-only endpoint coverage probe |
| `tests/` | Unit/data tests and the opt-in Playwright browser smoke test |
| `docs/` | Architecture and hosting details plus the OpenF1 migration record |

Graph builders consume normalized frames and remain deterministic: they do not
read Flask or Dash request state. Do not recreate FastF1 `Session` or `Laps`
compatibility APIs. Component IDs in `layout.py` are a public contract for
callbacks and browser checks; search all references before renaming an ID.

More detail: [architecture](docs/ARCHITECTURE.md), [Vercel
deployment](docs/DEPLOYMENT.md), [Render deployment](docs/RENDER.md), and the
[OpenF1 migration record](docs/OPENF1_MIGRATION_PLAN.md).

## Local setup

Use Python 3.12 for deployment parity. The app listens on port 8000 when run
directly.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python app.py
```

Open `http://127.0.0.1:8000`. `requirements.txt` contains runtime dependencies;
`requirements-dev.txt` adds pytest, Ruff, and Playwright for development. A
Gemini key is optional. Do not commit `.env` files, provider payload dumps, or
runtime cache files.

### Environment variables

| Variable | Default / purpose |
| --- | --- |
| `GEMINI_API_KEY` | Unset. Enables Gemini analysis when configured. |
| `PUBLIC_BASE_URL` | Unset. Sets the canonical Open Graph URL and image base. |
| `AI_CACHE_DIR` | `ai_cache` locally, `/tmp/ai_cache` on Vercel. Overrides local AI response cache directory. |
| `ENABLE_BACKGROUND_PRELOAD` | Enabled on persistent processes and disabled on Vercel unless explicitly set. Background preloading requires a persistent process. |
| `KV_REST_API_URL` / `KV_REST_API_TOKEN` | Optional Upstash REST credentials for shared selected-lap comparisons. |
| `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` | Alternative Upstash credential names. |
| `F1_ANALYZER_REDIS_REST_URL` / `F1_ANALYZER_REDIS_REST_TOKEN` | Preferred explicit Upstash credential names. |
| `F1_ANALYZER_SHARED_CACHE_ENABLED` | Defaults on when credentials exist; set to `0` to disable shared caching. |
| `F1_ANALYZER_REDIS_TIMEOUT_SECONDS` | Upstash request timeout; default 4 seconds, clamped to 0.2–5 seconds. |
| `OPENF1_TELEMETRY_CURRENT_TTL_SECONDS` | Current-season prepared trace TTL; default 21,600 seconds (6 hours). |
| `OPENF1_TELEMETRY_HISTORICAL_TTL_SECONDS` | Historical prepared trace TTL; default 2,592,000 seconds (30 days). |
| `OPENF1_TELEMETRY_MAX_POINTS` | Maximum serialized points per selected-lap trace; default 3,600. |
| `TELEMETRY_PREP_CACHE_MAXSIZE` | Process-local selected-lap comparison cache; default 8 entries. |
| `OPENF1_TELEMETRY_LOCK_WAIT_SECONDS` | Maximum wait for another instance to populate a shared-cache miss; default 18 seconds. |
| `CALLBACK_TIMING_THRESHOLD_MS` | Log callbacks slower than this threshold; default 400 ms. |
| `LOG_ALL_CALLBACKS` | Set to `1` to log every measured callback. |
| `ENABLE_VERCEL_ANALYTICS` | Set to `1` to add Vercel Analytics scripts to the page. |

Set secrets in the hosting provider’s environment settings. Do not expose
`GEMINI_API_KEY` or Redis credentials in client-side assets.

### Cache and runtime behavior

Provider JSON responses use bounded process memory (up to 512 entries and 64
MB). Historical session-key data may be retained for up to 30 days; empty result
or grid responses are retried after 5 minutes. Normalized session bundles use a
separate process-local LRU. Prepared selected-lap comparisons have a bounded
local cache and can optionally be shared through Upstash as compressed,
bounded JSON. Upstash does not store full session bundles or session-wide raw
telemetry.

OpenF1 pacing, API counters, Python caches, preload jobs, and local AI response
files are process-local performance aids. They are neither durable storage nor
global rate limiting. Vercel files are ephemeral and instance-local. Render
Free local files are not durable through service restarts. Use a managed store
before promising durable data, globally coordinated limits, analytics, or
shared authentication.

AI responses are cached locally for up to 10 days, with at most 100 entries.
The per-IP AI request limit is 10 per UTC day per process; it is not shared
across instances and is not a durable abuse-prevention boundary.

## HTTP endpoints

- `GET /health` and `GET /healthz` return a cheap liveness response with status,
  version, runtime, and filesystem scope. `GET /healthz?cache=1` additionally
  checks optional Upstash reachability without returning credentials.
- `GET /warmup` reports whether the runtime loads historical data on demand.
- `GET /api/session-summary?year=2023&race=Monaco%20Grand%20Prix&session=Race`
  returns normalized drivers and classified results with source labels.
- `POST /api/preload-session` accepts JSON fields `year`, `race`, `session`,
  and optional booleans `laps`, `telemetry`, `weather`, and `messages`; it
  requests a preload and returns its current state.
- `GET /api/preload-status` accepts `year`, `race`, `session` and the same
  optional profile flags to read preload state.
- `GET /service-worker.js` serves the PWA service worker at the root scope.

These preload routes are mainly useful to the dashboard and operational
checks. On Vercel, requests load data on demand; a background task is not
expected to finish after the serverless response.

## Tests and engineering checks

```bash
python -m unittest discover -s tests -q
python -m ruff check .
```

The OpenF1 probe is an opt-in read-only engineering tool. It reports endpoint
coverage, row/byte counts, sample rate, and timestamp alignment, without saving
raw telemetry or provider response bodies:

```bash
python scripts/probe_openf1.py --year 2023 --event Monaco --session-type Race --skip-trace
```

The Playwright browser smoke test is opt-in because it needs a running app,
Playwright browser binaries, and live OpenF1 availability:

```bash
RUN_BROWSER_SMOKE=1 F1_ANALYZER_BASE_URL=http://127.0.0.1:8000 \
  python -m pytest tests/test_browser_smoke.py
```

For Dash or CSS changes, inspect both desktop and narrow/mobile layouts.

## Hosting

Both Vercel and Render are supported. Render is the recommended profile for
regular public traffic: `render.yaml` runs one threaded Gunicorn worker so the
process-local response cache and limiter are shared across request threads. It
also enables background preloads and uses `/healthz` as its health check. The
free plan sleeps after inactivity; use an always-on service for regular use.

Vercel is suitable for serverless-first traffic. Root `app.py` remains the
Flask WSGI function, native Dash asset paths are preserved, Fluid Compute is
enabled, and the function budget is 300 seconds. Do not add a catch-all rewrite:
Dash requests assets from their native paths. Per-instance caches and rate
limits are ephemeral and do not coordinate between functions.

See the [Vercel guide](docs/DEPLOYMENT.md) and [Render guide](docs/RENDER.md)
for deployment steps and release checks.

---

*Unofficial project, not associated with Formula 1 or its teams. Historical
timing data is provided by OpenF1; optional classification supplements may be
provided by Jolpica-F1.*

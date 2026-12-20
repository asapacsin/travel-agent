# Visual Trip Planner

An AI workflow that turns a destination, travel dates and interests into an illustrated Word travel guide with a daily itinerary, dated events, dining suggestions and clickable sources.

**[Download the Dify workflow](trip-planner-v6.yml)** · **[View the latest sample Word guide](reports/trip-2026-12-20-v6-showcase/Zhuhai-Macau-Trip-Guide-20-26-Dec-2026.docx)**

## Latest output showcase

**A Week of Wonders in Zhuhai and Macau** — December 20–26, 2026

The seven-day sample covers sightseeing and local food in both cities, with a border-transfer day, a daily overview table and two scheduled festive events (Light Up Macao and the Christmas Market).

<p align="center">
  <img src="reports/trip-2026-12-20-v6-showcase/preview-cover.png" width="46%" alt="Actual Word guide cover with destination photograph and travel dates" />
  <img src="reports/trip-2026-12-20-v6-showcase/preview-daily.png" width="46%" alt="Actual itinerary page with an embedded photograph, timed stops and traveler descriptions" />
</p>

| Output metric | Observed result |
| --- | ---: |
| Destinations | 2 |
| Days planned | 7 |
| Timed stops | 24 |
| Scheduled events | 2 |
| Lunch and dinner suggestions | 14 |
| Embedded photos | 8 |
| Clickable source links | 17 |
| Word document pages | 17 |

These figures come from the supplied Word output and its Microsoft Word rendering. Runtime and API credit consumption were not included with the sample.

**[Download the complete 17-page Word guide](reports/trip-2026-12-20-v6-showcase/Zhuhai-Macau-Trip-Guide-20-26-Dec-2026.docx)**

## Run the workflow in Dify

Import [`trip-planner-v6.yml`](trip-planner-v6.yml) into Dify, enter your `TAVILY_API_KEY` (and optionally a `PHOTO_CHECK_USER_AGENT` with your contact URL), and run. The workflow supports up to fourteen days and uses GPT-4o-mini, Tavily, checked daily photos and the Word exporter.

## Previous validation results

The Dec 10–16 Zhuhai/Macau demo produced a complete [native Dify Word guide](reports/trip-2026-12-10-v6-native/Zhuhai-Macau-Trip-Guide-10-16-Dec-2026.docx) with 7 days, 23 stops, 2 scheduled events, 8 embedded photos, a daily overview table and 17 clickable sources. Its [quality report](reports/trip-2026-12-10-v6-native/report.json) passes all nine programmed checks. The first live end-to-end run returned a partial result; the guide was completed by retesting the changed nodes individually with the captured live search responses and four additional photo searches. The final draft is installed and passes Dify DSL validation. A fresh full run of that exact final draft has not been repeated.

A second [Macau-only Word guide for Dec 19–21](reports/trip-2026-12-19-v6-macau-native/Macau-Trip-Guide-19-21-Dec-2026.docx) passed all nine checks with three days, nine stops, two scheduled events and four embedded photos. Native node tests reused the captured text search data and required one new image search.

- [`SPEC.md`](SPEC.md): showcase spec (v2.0): what the finished trip guide must look like and the simple workflow that makes it. The earlier detailed spec is in [`docs/SPEC-1.2-archive.md`](docs/SPEC-1.2-archive.md).
- [`PROGRESS.md`](PROGRESS.md): observed results, limitations, unfinished work, and resume instructions.
- Root source and [`dist/`](dist/): historical V5.1 baseline and secret-free exports.
- [`experiments/v6/`](experiments/v6/): showcase workflow: `nodes/` (code steps), `build.py` (writes `dist/*.yml`), `run_local.py` (local preview on saved searches), `preview_docx.py` (Word preview), `test_v6.py`.
- [`experiments/v5.2/`](experiments/v5.2/): current V5.2 implementation and exports, validated to L1 plus a simulated benchmark; not yet natively or live accepted.
- [`reports/case-2026-12-05/`](reports/case-2026-12-05/): exact user inputs, sanitized run metadata, requests, trace/results, and interrupted-run status.
- [`docs/v5.1-validation.md`](docs/v5.1-validation.md): historical setup details and original validation boundaries.

The primary benchmark is 2026-12-05 to 2026-12-11 across Zhuhai and Macau, including both required events. The default target is three supported stops per day, with accurate event timing, feasible travel, informative descriptions, relevant accessible imagery, and honest partial-result reporting. Completion must be demonstrated by the workflow itself.

## Reproduce the baseline component checks

On Windows with Python 3.12 or 3.13:

```powershell
.\setup.ps1
```

This installs the pinned Graphon source and runs the root V5.1 suite. It does not validate the experimental V5.2 paths or prove a complete travel plan. For native deployment, privately configure Tavily and an OpenAI model provider in Dify; no credentials are included here.

Native GPT-4o-mini execution, Tavily searches, photo checks, the iteration graph and the Word plugin have been exercised on Dify. See [`PROGRESS.md`](PROGRESS.md) for the validation boundaries and results.

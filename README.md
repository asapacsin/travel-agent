# Visual Trip Planner — development checkpoint

**Current: v6 showcase workflow (SPEC v2.0).** Import [`trip-planner-v6.yml`](trip-planner-v6.yml) into Dify, enter `TAVILY_API_KEY` (and optionally a `PHOTO_CHECK_USER_AGENT` with your contact URL), and run. Every node ran locally in the pinned Dify graph engine on the Dec 10–16 Zhuhai/Macau request: 7 days, 22 stops, 2 real events, 8/8 checked photos ([guide](reports/trip-2026-12-10-v6/guide.md), [Word file](reports/trip-2026-12-10-v6/Zhuhai-Macau-Trip-Guide-10-16-Dec-2026.docx)). Not yet run on Dify itself or with gpt-4o-mini.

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

No live OpenAI call or full native Dify run has been verified. See the status tables in the spec before making any readiness claim.

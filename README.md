# Visual Trip Planner — development checkpoint

**Not release-ready.** V5.1 failed the actual seven-day Zhuhai/Macau request with AIE and 光影節. V5.2 (`experiments/v5.2/`) now implements the spec's required behaviour and passes 56/56 checks on the pinned engine and completed a live replay of that benchmark (20/20 stops, both events; model answered via a labelled bridge, not gpt-4o-mini). Native Dify import (L3) and unattended real-model runs (L4) have not been run.

- [`SPEC.md`](SPEC.md): required behavior, measurable performance targets, regression cases, and native Dify release gate.
- [`PROGRESS.md`](PROGRESS.md): observed results, limitations, unfinished work, and resume instructions.
- Root source and [`dist/`](dist/): historical V5.1 baseline and secret-free exports.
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

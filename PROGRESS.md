# Workflow checkpoint — 2026-12-04

Status: **NOT_READY — primary trip acceptance failed; V5.2 work in progress.**

The user requested saving the current progress and specification, then pushing the checkpoint to remote `main`. Development and the pending model-bridge run were stopped at that boundary. This checkpoint is not a completed travel plan or a production-ready release.

## Saved baseline: V5.1

The repository root contains the repaired V5.1 source, secret-free `.ifpkg`/YAML exports, reproducible Graphon environment setup, controlled regression suite, and prior validation reports. The original source package was in Downloads and contained a Tavily key. It is not committed; `workflow/base.yaml` has a blank secret value.

Observed evidence:

- 36 controlled checks passed in a project-local Python environment using Graphon commit `4fa22141774dff80e90e4dfa98ea3e6fbf0421bb`, pinned by Dify 1.19.0.
- Prior live Tavily probes returned 18 usable sources and described image results.
- These checks did not establish that the user's seven-day, two-city, required-event request worked.
- No live OpenAI provider call, native Linux Dify sandbox, full Dify import, or published app run has been verified.

## Real user case: V5.1 failed

Input: 2026-12-05 through 2026-12-11, Zhuhai and Macau, with AIE and 澳門國際光影節 required.

The exact V5.1 graph ran with live Tavily HTTP requests. Model nodes used the current assistant through a file bridge because no local OpenAI key was configured. That adapter is recorded explicitly; it is not `gpt-4o-mini` and cannot count as native/live-provider acceptance.

Result: **16 retrieved sources; 3 candidates and 3 scheduled stops against a target of 21; three days covered; one dated event; two matched reference-image URLs; `complete=false`; `visual_target_met=false`.** 光影節 was not scheduled. The combined city/interest query did not recover enough required-event details or activities for a full week.

The model bridge supplied only three candidates. The 3/21 outcome therefore describes this diagnostic run, not a measured failure rate for the configured OpenAI model. It still demonstrates that the existing passing tests did not protect the requested behavior. One short activity excerpt is also weakly related to the actual visit; substring validation does not establish description relevance.

Preserved case evidence is under `reports/case-2026-12-05/v5.1/`. Large scraped pages, model request dumps containing them, and private cache files remain outside tracked files. There is no manually written seven-day plan presented as workflow success.

## Experimental V5.2: interrupted after retrieval

`experiments/v5.2/` preserves the implementation as it stood when work was stopped. Changes include:

- separate `must_visits` input and parsing of one or two destinations;
- seven targeted text searches, separating required events from city attractions;
- city and required-event fields on candidates;
- expanded Chinese date/time parsing;
- required-event-first scheduling and draft contiguous city blocks;
- required-event and city coverage fields in the quality report;
- a 19-node exported graph and a model-bridge diagnostic runner.

The V5.2 live retrieval completed **seven HTTP 200 searches** and normalized **40 sources**, including an official AIE page and an official light-festival release. It reached the extraction model-node boundary. **No extraction response, scheduling result, image result, final itinerary, or end-to-end acceptance verdict exists for this V5.2 run.** The waiting process was interrupted when the user requested the checkpoint.

Known unfinished work:

1. Copied test/setup/simulator files still contain V5.1 artifact paths and a 15-node expectation. The V5.1 result must not be attributed to V5.2.
2. Forty sources share a roughly 1,350-character prefix budget, which risks losing the very facts needed for required-event validation.
3. Destination alias handling and required-event identity checks remain fragile across scripts and languages.
4. The city-block split is a heuristic; border transit, luggage, arrival/check-in, meal breaks, and actual local routes are not implemented.
5. Opening-day closures are not checked. Unverified evening times can still be mishandled when no accepted opening window is available.
6. `visual_target_met` can disagree with missing required events; some warnings are appended after the rendered notices have already been built.
7. Images are description-matched reference URLs, without accessibility or pixel/subject verification.
8. Native Dify import/provider/plugin/sandbox acceptance and unattended real-model runs remain NOT_RUN.

## Resume from here

Read `SPEC.md` first. Use its acceptance criteria as the completion boundary, then continue from the experimental code. Preserve baseline evidence and distinguish component-test success, diagnostic bridge runs, and actual Dify acceptance. Do not finish the pending case by manually filling an itinerary and calling it workflow success.

`run_case.py` and the experimental copy are diagnostic tools. They pause at actual LLM node boundaries and wait for response files. The saved V5.2 input is in its case evidence directory; a fresh run must use a fresh private case directory. Request dumps and response caches can contain large scraped pages and must stay untracked. The real provider/native Dify path still needs implementation and credentials configured privately.

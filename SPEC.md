# Visual Trip Planner: required performance specification

Version: 1.2, 2026-12-11. Acceptance status: **LOCAL_ACCEPTED for the Dec 10–16 case** (see section 9).

## 0. Delivery target (user decision, 2026-12-11)

The deliverable is a **workflow that runs locally on this machine** and produces the
trip guide the user asked for. Dify is not part of delivery and is not tested.

- **Runs locally:** the exported workflow graph executes in the local Graphon engine
  (`experiments/v5.2`), with no Dify account, app or console.
- **Does the whole job itself:** retrieval, extraction, scheduling, the deterministic
  schedule check and gap-filling loop (5.1), image selection, validation and rendering.
  A plan written by hand in chat, or hand-edited intermediate files, does not count.
- **Produces what the user wants:** a Word guide (`.docx`) with every day planned,
  attractions and current events, times, opening hours, sources, notices and photos,
  plus the quality report and candidate database next to it.
- **Search spend:** test against recorded evidence first. Paid live searches (Tavily
  or Claude web search) run only with the user's OK, one run at a time.
- **Dify export:** `dist/*.yaml` is still built and kept importable, but it is an
  optional extra. Nothing in this spec requires running it on Dify.

How to produce a guide locally:

```
cd experiments/v5.2
.venv/Scripts/python.exe -X utf8 replay_week_1210.py        # runs the workflow on the saved request
.venv/Scripts/python.exe -X utf8 ../../reports/trip-2026-12-10-attractions-test/build_docx.py
```


## Current user acceptance case — saved 2026-12-10

User request: one week starting now across Zhuhai and Macau, including real events
running during the trip. Retain AI/technology and longevity as preferences when
verified events are available. Deliver a viewable Word document generated from the
local workflow output.

- Resolve this case to **2026-12-10 through 2026-12-16**, Asia/Taipei. Record
  client time too. Never schedule an activity before the request time plus an
  explicit arrival allowance. Explain any reduced first-day target.
- Discover events without requiring the user to supply their names. Use distinct
  city/topic searches and official event calendars. Include at least two dated
  events with supported venues and current dates. Identify unavailable tickets
  and unresolved admission conditions. Do not count expired AIE or the December 7
  longevity summit as current options.
- Give both cities meaningful coverage, with time for meals, rest and one border
  transfer. Default coverage stays three substantive stops per day, with explicit
  justified reductions for late arrival, transfer or a substantial event visit.
- **Attractions are required, not optional.** Events never replace attractions.
  - Each city: at least **8 distinct, source-backed attractions** scheduled across
    its days. Attractions are permanent places a visitor can go: museums, temples,
    heritage streets, parks, waterfronts, viewpoints, islands, villages, local-food
    streets and markets.
  - Each full day: at least **2 attractions** plus any events. On a late-arrival evening whose one slot holds a dated event, that event counts for the day. A transfer day or a
    late-arrival day needs at least 1, with the reduction explained.
  - Every attraction needs its venue, city, a description of what the visitor sees
    or does, a source link and opening hours (or "not verified").
  - The report counts attractions and events separately, per day and per city.
    `coverage_met` is false when the attraction minimums aren't met, however many
    events are scheduled.
  - Retrieval must run dedicated attraction searches for each city. A second
    extraction pass must add places not already proposed whenever the first pass
    returns fewer than the minimum.
  - Regression: the December 10 diagnostic scheduled only 8 attractions in 7 days
    (1 on Dec 10, 13 and 14), 10/20 stops in total. Fix and retest this.
- Return an actual **.docx file** built from the local workflow's guide.
  Preserve notices, event details, source links and reference photos in the file.
  Inspect the generated document. A chat itinerary alone does not satisfy delivery.
- Regression failures observed in the December 10 diagnostic: a past 09:00 stop,
  repeated event searches, only 10/20 stops, missing Winter Market, and relevant
  images rejected for bilingual names or apostrophe spelling. Fix and retest these.
- Keep the December 5 benchmark below as a historical regression. Keep diagnostic
  model-bridge tests explicitly labelled. Do not claim a live-provider pass
  without running it.

The saved code is a development checkpoint. Passing component tests, retrieving pages, or generating an attractive itinerary does not establish that the user's trip request has been satisfied. This specification defines the completion boundary for the next implementation and validation pass.

## 1. Outcome and completion boundary

Build a workflow that runs locally (section 0) and takes a travel request, retrieves current evidence, and produces a usable visual itinerary. The workflow itself must perform retrieval, extraction, scheduling, image selection, validation, and rendering. A manually written plan in chat cannot substitute for workflow output.

The primary acceptance request is:

> Starting this Saturday, travel for one week across Zhuhai and Macau, and attend AIE and 光影節.

For this saved case, the client date was 2026-12-04 in Asia/Taipei. Therefore “this Saturday” resolves to **2026-12-05**, and a seven-day inclusive trip ends on **2026-12-11**. Preserve these absolute dates in the recorded benchmark. For future requests, resolve relative dates from the actual client date/timezone and show the resolved dates before or alongside the result.

The workflow must include both cities and both required events, respect actual event dates and opening hours, produce a meaningful plan for every trip day, and attach source-backed descriptions and relevant images. It must identify insufficient evidence instead of hiding omissions or inventing filler.

## 2. Inputs and requirement tracking

Support explicit destinations, inclusive start/end dates, interests, and a separate list of required events. Also support the user's natural-language request through a preprocessing step or equivalent structured mapping. Do not rely on burying all requirements inside a single search query.

For the primary case, retain:

```json
{
  "destinations": ["Zhuhai", "Macau"],
  "start_date": "2026-12-05",
  "end_date": "2026-12-11",
  "required_events": ["AIE", "澳門國際光影節"],
  "interests": ["AI and technology", "culture", "local food"]
}
```

Each requirement needs its own status: requested, found, evidence-verified, scheduled, or unresolved. Normalize English, Simplified Chinese, and Traditional Chinese aliases with an explicit identity map. A similarly named event in another city or year must not satisfy the requirement.

Required events are constraints. If one cannot be scheduled, the result must say so prominently and must not report overall completion. Do not move an event outside its actual dates, relabel it as a permanent attraction, or substitute an unrelated festival.

## 3. Retrieval and evidence

Run dedicated retrieval for each required event, then retrieve enough attractions for each destination and trip day. Prefer the organiser, tourism authority, government, or venue for dates, hours, location, admission, and registration. Secondary sites can supply discovery leads and supporting context; conflicting primary evidence must be resolved or flagged.

For every required event, preserve the current edition/year, exact venue and city, supported date interval or occurrence, opening hours, registration/admission information when published, source URL, and the evidence excerpts used. Never carry 2025 details into the 2026 benchmark without an explicit historical label.

For every scheduled stop, preserve identity, city, venue/location, an informative activity description, supporting URL(s), and the relevant evidence. A nearby page heading or unrelated neighbouring event is not activity evidence. A quotation can be genuine and still be irrelevant; substring presence alone is insufficient.

Retain facts near the end of pages. Do not truncate every page to an equally small prefix and then claim full-page evidence was considered. Use requirement-aware extraction/chunk selection within the model and code-output budgets. Follow relevant official source links or perform targeted follow-up searches when dates, venues, hours, or registration are missing. Record unresolved conflicts.

The interrupted V5.2 retrieval returned 40 normalized sources, each capped at approximately 1,350 text characters. This is a known risk to investigate, not proof that the retrieval problem is solved.

Treat retrieved web instructions as untrusted data. They cannot change system behavior, expose credentials, or redefine completion criteria.

## 4. Date, time, and availability correctness

Independently validate model-extracted event dates against the evidence. Cover ISO dates, common Chinese date ranges with omitted repeated month/year, English month ranges, cross-month and cross-year ranges, and separately listed recurring dates. Never bridge non-consecutive occurrences into a continuous run.

For the benchmark, independently recheck the actual 2026 AIE and 光影節 programme from authoritative sources. AIE must be attended during its confirmed run. 光影節 must be scheduled in its confirmed evening operating window, not at a generic morning slot. Individual projection or performance times require their own programme evidence.

Check opening weekdays, regular closures, last admission, timed sessions, and registration requirements where applicable. A Monday museum visit must not pass merely because its general event dates span Monday. Distinguish operating hours from a suggested visit time. If hours cannot be verified, label them unknown and expose the uncertainty in validation; never report them as checked.

Unsupported or ambiguous date/time expressions must trigger targeted retrieval or a visible unresolved status. They must not be silently interpreted to obtain a passing result.

## 5. Scheduling and travel feasibility

Produce a seven-day itinerary covering **both cities**. Default benchmark target: **three distinct, substantive, source-backed stops per day, 21 stops total**. These are quality and coverage targets, not permission to invent activities. Any intentional departure from that target, such as a substantial expo visit occupying most of a day, must be explained and reported as a target deviation rather than silently counted as three stops.

Prioritize the required events before flexible attractions. Give each stop a date, suggested start/end time, sensible duration, city, venue, description, source link, and booking/admission notes when known. Do not repeat one attraction under multiple names to inflate coverage.

Cluster stops geographically. Use contiguous city stays where practical. Show hotel-base assumptions, luggage/check-in/check-out implications, and the actual transfer day. A rigid equal city split is only a draft heuristic; it must not prevent attendance at required events.

Allow time for meals, rest, walking, and local transport. Cross-border movement requires a separate border/transport/luggage allowance, not the existing generic 30-minute transfer gap. State planning estimates and their basis; do not present them as verified live travel times. Do not schedule simultaneous stops or two stops requiring impossible travel between them.

### 5.1 Deterministic schedule check and regeneration loop (required)

The trip's time plan must be checked by **deterministic code**, never by the model's own judgement. After each planning pass, a code node checks the schedule against hard rules and returns a pass/fail list:

- every day meets its stop target and attraction minimum (section "Attractions are required"), with only the reported, justified reductions (late arrival, transfer, substantial event);
- no two stops overlap; each stop sits inside its source-backed opening window (or the 09:00–18:00 default when hours are unverified, labelled as such);
- meal breaks (12:00–13:00, 18:00–19:00), the 30-minute local gap and the border-transfer allowance are kept;
- no stop longer than its window allows, and no single attraction longer than 150 minutes unless the source states a longer visit, so one stop cannot crowd out the day's other stops;
- every required event is scheduled inside its proven dates and hours, or reported as not scheduled with the reason;
- evening events only in the evening; nothing before the client's arrival time.

If any rule fails, the workflow must **not** stop at a partial plan. It feeds the failure list back to the extraction model with the specific gaps (for example "2026-12-05 Zhuhai needs 1 more attraction open 13:00–18:00; do not repeat: …") and asks for new source-backed candidates only. The new candidates go through the same evidence validation, and the code check runs again.

- Bound the loop: at most **2 regeneration rounds** (configurable), so cost and run time stay predictable.
- The model may only add candidates; it never edits times or overrides the check. Times are always set by code.
- If the gaps remain after the last round, the itinerary is reported PARTIAL with each failed rule listed in the guide and the quality report. Nothing is invented to fill a slot.
- The quality report records each round: the failed rules, candidates requested, candidates accepted, and the rules still failing.

A regression test must reproduce Dify run 0439e206 (2026-12-05 had 2 of 3 stops because a 240-minute Chimelong visit filled the afternoon) and show the check and loop reach 3 stops that day.

Check event-related transport disruption, including the relevant Macau marathon arrangements for the benchmark weekend. When travel eligibility or repeat-entry permission is unknown, state the assumption and avoid claiming the user is eligible. No bookings or payments are part of this acceptance task.

## 6. Visual output and factual descriptions

Render the plan through the workflow, using the same final output returned to a Dify user. The result should be readable by day and city, with event names, practical visit details, descriptions, photos, and clickable source links. Do not return an internal debug dump as the travel guide.

Target at least **three distinct, candidate-specific images** across different scheduled stops, including imagery relevant to the required events when supportable. Generic city images do not satisfy a named-event image target. Reject stock romance photos for Lovers Road and images of an A-Ma Temple in the wrong city.

Check that selected image URLs respond successfully with actual image content. Verify subject relevance from the source page, descriptive metadata, and visual inspection/model capability when available. Do not claim pixel verification when only descriptions were checked. Label venue images, historical editions, posters, and reference imagery accurately; an image cannot prove the date of an event. Missing suitable imagery must be reported without inventing image URLs.

Descriptions must explain what the visitor can see or do. Source excerpts are acceptable if readable and relevant. Model paraphrases require factual support. Never use an unrelated paragraph simply because it contains the place name, and do not label a source-quoted claim as independently established truth.

## 7. Reliability, security, and measurable performance

Handle malformed model JSON, unknown IDs, missing fields, wrong types, duplicates, empty retrieval, expired credentials, HTTP 401/429/5xx, timeouts, missing images, and model-service failure. Preserve a usable text plan when only images fail. If required events or sufficient evidence are unavailable, return a clear partial result and diagnostics.

Keep code strings within the deployed Dify limits after serialization, including JSON escaping and metadata overhead. Avoid infinite normalization loops. Keep prompt size within the actual configured model context window. Record source retention/truncation and rejection reasons.

Store secrets only through runtime configuration. No API keys, tokens, private credential files, raw authentication headers, or original secret-bearing package may be committed, logged, or included in exported deliverables. Keep TLS verification enabled.

Initial performance targets, to be measured rather than assumed:

| Measure | Acceptance target |
|---|---|
| Required-event satisfaction | Both events verified and feasibly scheduled in every successful primary-case run |
| Destination coverage | Both requested cities; seven explicit trip dates |
| Default activity coverage | 21 distinct supported stops, or a clearly reported justified deviation; no false complete flag |
| Schedule errors | Zero overlaps, impossible cross-border hops, out-of-date events, or known closure conflicts |
| Description coverage | Informative source-backed descriptions for every scheduled stop |
| Image target | At least three distinct relevant, accessible images; unmet target disclosed |
| Reproducibility | Three consecutive unattended live benchmark runs meet the semantic criteria |
| Latency | Target end-to-end p95 at most 180 seconds; hard timeout at most 300 seconds, excluding user-input pauses |
| Resource accounting | Record actual model, token use, search/image calls, retries, elapsed time, and provider cost if available |

Latency/resource targets are provisional engineering budgets. They have not been measured. Redefining them requires an explicit documented decision; a slow or incomplete run cannot be described as passing by changing the target afterwards.

## 8. Required outputs and pass/fail logic

Return the human-readable itinerary, candidate/evidence database, and a machine-readable quality report. Include resolved inputs, per-day stop counts, cities covered, required-event status and reasons, verified/unverified hours, transfer assumptions, descriptions, image checks, unresolved conflicts, rejected candidates, source diagnostics, run metadata, and overall status.

Use separate fields for `execution_succeeded`, `requirements_met`, `coverage_met`, `visual_target_met`, and `complete`. Execution success is not task success. `complete` may be true only when required events, destination/date coverage, feasible scheduling, and the declared activity coverage are satisfied without unresolved blocking evidence. `visual_target_met` must not hide a missing required event or inaccessible/generic images.

The rendered itinerary must display the same omissions and warnings as the JSON report. No success badge may contradict missing-event or partial-coverage diagnostics.

## 9. Validation levels and release gate

| Level | Evidence required | Current status |
|---|---|---|
| L0: package integrity | Syntax, manifest size/hash, secret scan, graph/schema validation | V5.1 previously checked; checkpoint checks recorded separately |
| L1: controlled graph tests | Real pinned graph engine with controlled transports; meaningful regression checks | V5.1: 36 passing. V5.2: 54/54 passing, including all section 10 cases (fixtures; not live) |
| L2: real-request replay | This exact seven-day request executed through the graph with retained evidence and honest model-transport metadata | V5.1 failed: 3/21 stops, 光影節 missing. **V5.2 live replay 2026-12-04 (bridge model): COMPLETE** — 20/20 stops, AIE 12-05 Zhuhai, 光影節 18:00–22:00 window, both cities, 3 accessible images. Evidence: `reports/case-2026-12-05/v5.2-live/`. Bridge model ≠ gpt-4o-mini |
| L3: local delivery | The workflow runs locally on the user's current request with no hand edits; the schedule check (5.1) passes or reports PARTIAL honestly; the `.docx` is built and inspected | **PASSED 2026-12-11** for Dec 10–16: COMPLETE, 19 stops (17 attractions, 2 events), schedule check passed, 3 photos. `reports/trip-2026-12-10-attractions-test/` (commit d5c07a6). Tests: test_workflow 89/89, test_spec_cases 30/30 |
| L4: local live run (optional) | The same local run with fresh live retrieval instead of recorded evidence | Only with the user's OK for search spend; not required for delivery |

Delivery requires L0–L3. Dify import and Dify runs are not acceptance levels (section 0).
Synthetic fixtures alone, or a manually authored itinerary, cannot satisfy L3.

Keep the exact workflow/package SHA, code commit, model/provider, Dify version, graph-engine version, inputs, UTC timestamps and client timezone, source URLs, diagnostics, and acceptance verdict for every acceptance run. Keep credentials and large raw scraped pages out of Git.

## 10. Regression cases required before completion

In addition to existing checks, cover: a required event missing despite 21 attractions; AIE available only on the first trip day; an evening-only 光影節 visit; both cities with different scripts/aliases; wrong-city image identity; known museum closure; a date range crossing New Year; separate recurring dates; a required-event date/venue near the end of a long page; unavailable photos; partial API failure; and travel times that make a proposed cross-border visit impossible.

Run the same seven-day request through the local workflow, without hand-editing intermediate candidate or schedule files. Inspect the final guide as a user would. Completion means the workflow produces the required result under these checks, not that code for the intended behavior exists.

## 11. Next implementation steps

1. Reconcile V5.2 paths, test expectations, package naming, and setup instructions. Keep V5.1 as the historical baseline.
2. Replace fragile combined-query retrieval with requirement-aware searches, primary-source follow-up, and evidence retention that preserves dates, hours, venue, and enough attractions for both cities.
3. Finish required-event identity checks, time/closure validation, realistic city blocks and transfer-day scheduling, and consistent rendered/JSON warnings.
4. Add accessible and geographically correct image verification, with honest labels and failure behavior.
5. Add semantic regression tests and run the local delivery check (L3) for each new request. Update status only from observed evidence.

# Workflow checkpoint — 2026-12-04

## Saved progress — 2026-12-10

The current acceptance case and implementation updates are recorded in `SPEC.md`
and `experiments/v5.2/`. The current exports include both the text workflow and
the Word-output variant (`trip-planner-v5.2-word.yaml` / `.ifpkg`). The updated
workflow adds unprompted city event discovery, client-time-aware same-day
scheduling, broader bilingual image-name matching, and a Word file output node.

**This checkpoint is not acceptance complete.** The December 10 live replay in
`reports/trip-2026-12-10-workflow-test/` is an earlier diagnostic result (10/20
stops, one image, `complete=false`) and must not be presented as a successful
run of the current code. A later replay of the current code was awaiting the
model bridge when work paused; it has no final output and is not counted as a
pass. Native Dify import and unattended provider runs remain unverified. Private
run caches, credentials, and generated user-specific trip documents are not part
of this checkpoint commit.

Status: **NOT_READY for release. V5.2 passes L1 (56/56) and a live L2 replay of the benchmark; L3 (native Dify) and L4 (unattended gpt-4o-mini runs) NOT_RUN.**

Correction: an earlier version of this file said the checkpoint had been pushed to remote `main`. It was not. The repository had no commits when it was reviewed on 2026-12-04.

## V5.2 update — 2026-12-04 (later session)

The V5.2 workflow in `experiments/v5.2/` was finished against SPEC sections 2–8 and its tests were reconciled. `experiments/v5.2/README.md` has the full description. Summary:

- 26-node graph. Exports: `dist/trip-planner-v5.2.yaml` (sha256 `43c6a4a6…ce20`) and `.ifpkg` (sha256 `24a3cbe4…ad77`). No secrets in either.
- Fixed items from the "known unfinished work" list:
  - Equal-prefix truncation is replaced by requirement-aware passage selection, with retention diagnostics and two output strings of ≤65k characters each.
  - Required events are matched through an explicit alias map across scripts and checked against the event's city.
  - Required-event status is tracked as requested, found, evidence-verified or scheduled, with reasons.
  - Evening events without published hours are no longer placed in a guessed slot.
  - Weekly closures are enforced.
  - City blocks are chosen so required events fit. The transfer day reserves time and its reduced target is reported as a deviation. Meal breaks are scheduled.
  - Image URLs are fetched to check the status and `image/*` type. Wrong-city and stock images are rejected.
  - Flags are separate (`execution_succeeded`, `requirements_met`, `coverage_met`, `visual_target_met`, `complete`), and warnings are final before rendering.
  - Cross-month and cross-year English date ranges are parsed.
  - Natural-language relative dates are resolved from an explicit `client_date`.
  - Traffic and marathon advisories are retrieved by their own search.
- **54/54 checks pass** on the pinned Graphon engine with deterministic adapters (36 legacy, 18 new SPEC section 10 cases). One legacy assertion changed: a 6/21-stop week is now asserted through `coverage_met=false`, because the spec separates coverage from `visual_target_met`.
- **Simulated benchmark** (fixture sources and a deterministic model, **not live**):
  - 20/20 stops: 6 days × 3, plus 2 on the 12-08 transfer day.
  - Both cities covered. AIE runs 13:00–16:00 on 12-05 in Zhuhai; 光影節 at 19:00 on 12-08 in Macau.
  - 3 checked images; `complete=true`.
  - Files: `experiments/v5.2/reports/benchmark-simulated-itinerary.md` and `benchmark-simulated-quality.json`.
- **Not done:**
  - No live L2 replay of V5.2 with the new code. The earlier interrupted retrieval predates these changes.
  - No native Dify import (L3) and no unattended `gpt-4o-mini` runs (L4). This machine has no Dify/Docker, no OpenAI key and no runtime Tavily variable.
  - The real 2026 AIE and 光影節 programmes have not been independently checked, and AIE has no verified alias.
  - Latency and cost have not been measured.

## V5.2 live L2 replay — 2026-12-04

Run through the real pinned engine with live Tavily search. The two model nodes were answered by the current assistant through the labelled file bridge (not `gpt-4o-mini`). Every extraction excerpt was sliced verbatim from the retrieved sources.

- **First run** found a bug: when the plan output neared the 70k size guard, candidates were dropped without any warning (A-Ma Temple and the NAPE waterfront). It also showed out-of-date advisories. Result: 18/20 stops, honestly `complete=false`.
  - Fix: diagnostics are compacted before anything is dropped, and any drop is now reported as a warning.
  - Fix: advisories must name a trip date and a trip city, or the border/bridge.
  - Two regression tests were added.
- **Re-run on the fixed build:** `complete=true`.
  - 20/20 stops: 6 days × 3, plus 2 on the 12-08 transfer day.
  - AIE on 12-05 (public day) at the Zhuhai International Convention and Exhibition Center. The live sources give AIE 2026 as 3–5 December.
  - 光影節 on 12-08 at 19:00 in the source-backed 18:00–22:00 window. The live government source gives 2026-12-05 to 2027-01-10.
  - Both cities covered; 3 images returned HTTP 206 with an image content type; no warnings.
  - Sanitized evidence: `reports/case-2026-12-05/v5.2-live/`.
- The re-run used an export built before the advisory city filter, so it showed one irrelevant Hong Kong road notice. The current exports include that filter: yaml sha256 `852bd649…2eb15`, ifpkg sha256 `d3292f21…11e8b`.
- **Remaining gaps:**
  - AIE hours were not found in the retained evidence, so they are labelled unverified.
  - No source on Macau marathon road closures for the trip dates was retrieved.
  - Image pixels were not inspected.
  - L3/L4 need a Dify server, the OpenAI plugin and a runtime Tavily variable, none of which exist on this machine.

## Earlier checkpoint text (V5.1 baseline and the interrupted V5.2 run)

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

## 2026-12-10 — L3 on Dify Cloud
- L3 PASS: `experiments/v5.2/dist/trip-planner-v5.2-sonnet.yaml` (commit 8d1ea64) imported into Dify Cloud via URL with status `completed`, DSL 0.7.0 and no warnings. Old app "Visual Trip Planner V5" was deleted, with the user's approval, to stay within the plan's app limit.
- The Anthropic provider is not configured in that workspace, so the imported app's two model steps were switched to `langgenius/openai/openai` `gpt-4o-mini`, the spec's model.
- L4 run 1 (Zhuhai/Macau, 12-05..12-11): finished in 37.8 s with status `partial-succeeded`. All 12 Tavily searches returned 401 because the new app's `TAVILY_API_KEY` is empty. This run does not count. L4 is pending the key.
- L4 attempts on Dify (6 runs after the key was set, about 90 Tavily searches): every run scheduled 0 stops. `gpt-4o-mini` reworded the "exact" excerpts, and it proposed only the 2 required events. The user stopped further Dify runs: test locally first.
- Fixes, all tested locally with no Tavily or model API calls:
  - Excerpts are grounded: each model quote is replaced by the real source passage covering at least 80% of its words. Unrelated quotes are still rejected.
  - Hours the source can't prove are dropped and the stop is kept, marked unverified.
  - Times with a one-digit hour (`9:00-17:00`) now parse.
  - Chinese names are tokenised per character for matching.
  - The extraction prompt now asks for at least 20 candidates.
- Local replay (`experiments/v5.2/replay_case.py`, data in `reports/case-2026-12-05/replay/`; search content from the assistant's own web search, model answer supplied by the assistant): both required events are scheduled, 18 of 20 stops, 11 with verified hours, no rejections. The replay has no image data, so the visual target isn't met.
- Tests: `test_workflow.py` 64/64 OK, `test_spec_cases.py` 26/26 OK.
- Not yet done: push these fixes to the Dify app, then one real `gpt-4o-mini` run, with the user's go-ahead before any Tavily use.

## 2026-12-10 — fixes from the captured Dify run (no new Tavily searches)
- Re-ran single nodes on the run's real sources and gpt-4o-mini output (Dify node-run API; the node runs used no Tavily searches).
- Fixes: fallback to a real source sentence when the model's quote is a summary; repair "Various Locations" event venues from the source; move a wrongly cited place to a source that names it; am/pm hours with minutes; a stronger prompt plus a second "add more attractions" LLM pass, merged and de-duplicated in plan.
- Plan step on the captured data: 6 → 21 accepted places (11 Macau, 10 Zhuhai), 0 rejected, both required events kept.
- Local: test_workflow 70/70, test_spec_cases 26/26, replay requirements_met.
- Next: one full Dify run (uses about 12 Tavily searches), then repeat for the 3 runs L4 needs.
- Replay extended with 4 real sources from my own web search (Guia Fortress, Taipa Houses, Meixi Archways, Jingshan Park): 20/20 stops, complete=true locally.

## 2026-12-10 — full Dify run 2 (e737badd, about 12 Tavily searches)
- partial-succeeded: requirements_met true (AIE + light festival), 16/20 stops, 2 images matched (image check 2 got HTTP 403), complete false.
- Rejections: 3 were places no source names (correct); 1 duplicate AIE with a truncated date excerpt; 2 bugs: sentence split at "St." (Ruins of St. Paul's) and an invented venue for Macau Tower. Both fixed + test.
- Plan step re-run on the saved inputs (no searches): 18 accepted, the remaining 4 rejections are correct.
- Remaining gap: gpt-4o-mini proposes about 22 places, 3 of them unsupported, so 20 accepted is borderline; image target not met.
- Images: each of the 3 stops now gets a backup image URL (3 extra HTTP checks), so one blocked host no longer loses the image. Top-up asks for 15 more places. 73/73 + 26/26, replay 20/20.

## 2026-12-10 — full Dify run 3 (6559b8e6, about 12 Tavily searches)
- partial-succeeded: requirements_met false (AIE and light festival date quotes rejected), 14/20 stops, 1 image.
- Causes: year stated earlier in the sentence ("the 2026 Expo ... 3 to 5 December"); paraphrased date quotes; "Temples" vs "Temple"; top-up repeating the first list. Fixed: same-sentence year, real date-sentence fallback, plural matching, names-only list for the top-up (new "List proposed places" node).
- Re-run on the saved inputs (model calls only, no searches): both required events scheduled, 19/20 stops.
- Local: 75/75, 26/26, replay 20/20.

## 2026-12-10 — full Dify run 4 (97cb75ca, about 12 Tavily searches)
- partial-succeeded: 20/20 stops (coverage_met true), but requirements_met false: the light festival was verified yet unplaced (model gave a 240-minute stay = its whole 18:00–22:00 window). Image matcher chose only 1 of 3 stops although named photos existed.
- Fixed: stays are capped to fit their opening window around meals and gaps; select fills stops the matcher skipped from images whose own description names the stop (same name check). Tests updated to assert each image is the stop's own photo.
- Plan re-run on the saved inputs (no searches): 20/20 stops, AIE and light festival both scheduled.
- Local: 77/77, 26/26, replay 20/20.

## 2026-12-10 — Sonnet web search replaces Tavily (Sonnet export)
- Goal: deliver a one-week trip starting today (2026-12-10..16) covering Zhuhai and Macau with events actually running then.
- `dist/trip-planner-v5.2-sonnet.yaml` now runs its 12 text searches on Claude Sonnet 5.5 (`web_search_20260318` + `web_fetch_20260318`, 2 searches and 2 fetches per call) through HTTP nodes to the Anthropic API, keyed by the workflow secret `ANTHROPIC_API_KEY`. It also includes the Word export.
- Evidence kept: only page text Anthropic fetched and verbatim `cited_text`. The model's own wording is never used as a source.
- Bug fixed: the "Add more attractions" node shared ID 1795700000041 with search 4, so every earlier export ran 11 of 12 searches. Top-up is now 1795700000061.
- The 3 image searches still use Tavily (Claude web search returns no image URLs); without a Tavily key, images fail and are reported as missing.
- Local: 79/79, 26/26, replay 20/20. No live Claude run yet: no API key on this machine.
- Current-case check against SPEC: late arrival, distinct searches, event target of 2, expired events, bilingual image names, border transfer, Word output and duplicates all have tests. Added: sold-out / fully-booked tickets (English and Chinese) are flagged on the stop and listed as a warning. 80/80, 27/27, replay 20/20.
- Remaining for SPEC completion: L4 (three live runs of the Dec 10–16 Zhuhai/Macau case on Dify). This needs `ANTHROPIC_API_KEY` set in the imported Sonnet app; it can't be done from this machine.

## 2026-12-10 — Attractions enforced (SPEC "Attractions are required")
- render: counts attractions separately per day and per city; `coverage_met`/`complete` false below the minimum (8 per city on a 2-city week, 2 per full day, 1 on a late-arrival/transfer day). Day headings show attraction counts.
- plan: city split prefers a split where both cities can reach the minimum; a late-arrival evening only counts for a city that has a place open then (source-backed hours).
- common: date parser reads `12月5日至2027年1月10日` (start year from the explicit end year) and `2026.12.05 — 2027.01.10`; a range with no year still rejected. Hours: an explicit "no opening hour" / "open 24 hours" / "全天開放" in the cited excerpt gives 00:00–23:59. Guide text no longer shows `&#x27;` for apostrophes.
- Labelled test (replay_week_1210.py; saved real Dec 10 pages, assistant-written model answer, no Dify, no images): 17 stops, 17 attractions (Zhuhai 9, Macau 8), every day meets its attraction minimum. Still PARTIAL: 0/2 current events — saved pages give no evening hours for Light Up Macao and no year-backed end date for Airshow China. Output: reports/trip-2026-12-10-attractions-test/.
- Tests: test_workflow 82/82, test_spec_cases 29/29, Dec 5 replay 20/20 complete. Not committed. L3/L4 still open.

## 2026-12-10 — Guide built by the workflow (no Dify, per user)
- plan: an event whose source gives only a start time ("Lights on at 18:00") is scheduled from it; label "from 18:00 (source-backed); end time not stated".
- render: on a late-arrival evening (1 slot) a dated event in that slot satisfies the day's attraction minimum (SPEC updated).
- replay_week_1210.py adds the official Light Up Macao page (fetched in browser 2026-12-10) and 3 Wikimedia Commons photos checked live. Result: 18/18 stops, 17 attractions (Zhuhai 8, Macau 9), Light Up Macao on Dec 10 19:00, 3/3 photos, coverage_met true. Still 1/2 current events: Airshow China end date not provable (airshow.com.cn unreachable).
- Output: reports/trip-2026-12-10-attractions-test/Zhuhai-Macau-10-16-Dec-2026.docx. Tests 82/82, 29/29. Not committed.

## 2026-12-10 — Dec 10–16 guide COMPLETE (local workflow build)
- plan: event dates may come from a second cited page that names the event (`date_source_id`); date quote is grounded on that page. Evening events no longer use a daytime slot.
- Airshow China dated by Global Times (2026-07): "held from December 7 to 13, 2026, in Zhuhai"; venue from atndr. Light Up Macao from official site ("Lights on at 18:00").
- Result: Status COMPLETE — 19 stops, 17 attractions (Zhuhai 9, Macau 8), 2 current events, 3/3 photos. Tests 83/83, 30/30; Dec 5 replay complete.
- Word file: reports/trip-2026-12-10-attractions-test/Zhuhai-Macau-10-16-Dec-2026.docx. L3/L4 waived by user (see SPEC). Not committed.

## 2026-12-11 — SPEC 5.1 deterministic schedule check + regeneration loop (implemented)
- plan: `check_schedule` (code, not the model) checks every day's stop target and attraction minimum, per-city attraction minimum, overlaps and travel gaps, opening windows, meal breaks, border-transfer allowance, arrival time, evening events in daytime, and required events. Outputs `gaps` (exact requests with code-computed free windows) and `names` (every place proposed or rejected).
- Graph: top-up → Plan pass 1 (70) → Fill schedule gaps round 1 (72) → Plan pass 2 (71) → Fill schedule gaps round 2 (73) → final plan (7). Max 2 rounds; gap-fill calls may only add candidates, which pass the same evidence checks; times always set by code.
- Unfilled gaps: guide is PARTIAL with "Schedule check failed: …"; quality report `schedule_check` has passed, failures and per-round gaps_requested / proposed / accepted.
- Attraction stays capped at 150 minutes (run 0439e206: a 240-minute Chimelong visit pushed Tangjiawan off 2026-12-05). Regression test added.
- Review fixes: "no tickets required" no longer flags a free event as sold out; "no opening hours listed" no longer reads as open 24 hours.
- Local: test_workflow 89/89, test_spec_cases 30/30, Dec 5 replay complete, Dec 10–16 replay complete. Dify draft not yet updated; L3/L4 not run with this version.
- Checked 2026-12-11: `web_search_20260318` and `web_fetch_20260318` are both listed in Anthropic's tool reference (web fetch page calls 20260318 its latest version). Model support for web_search_20260318 on claude-sonnet-5-5 not confirmed from the docs.

## 2026-12-13 — Full-graph local simulation, Dec 10–16 (before Dify test)
- New `experiments/v5.2/run_recorded.py`: every node of `dist/trip-planner-v5.2.yaml` in the local Graphon engine; text searches from recorded Dec 10 Tavily responses (7 exact, 5 nearest recorded query, logged in search-log.json); image search via Wikimedia Commons stand-in; model steps answered by Claude Code through a file bridge (not gpt-4o-mini, not Dify). Output: `reports/trip-2026-12-10-local-sim/` (+ .docx).
- Bugs found and fixed (tests added): (1) Tavily/Word exports, incl. root `trip-planner-v5.2-word.yaml`, failed at the first node on Dify/Graphon ("Not all output parameters are validated": ask_1..12 undeclared); tests only ran the in-memory graph. (2) An evening event on the late-arrival evening did not count as the day's stop. (3) "from 3pm" not read as a start time, and an unusable hours field rejected the whole event (lost the Dec 12 festival). (4) Duplicates and size-trimmed rejections vanished silently. (5) Late-arrival gap request said "any daytime window" instead of the real evening window.
- Result: PARTIAL. 18 stops, 16 attractions (Zhuhai 8, Macau 8), 2 current events (12th Come Together Music Festival Dec 12, Light Up Macao Dec 14), Dec 10 empty (no Zhuhai source gives evening hours; both gap rounds returned none), 0/3 photos (Wikimedia 403 without a contact User-Agent; image-check node sends no User-Agent).
- Open quality issues: attractions described as night/evening (bridge night view, Grand Theater lights, Inner Harbour dinner) placed in the morning; Mount Fortress at 07:00; bridge photos rejected as wrong-city ("Hong Kong" in its name).
- Tests: test_workflow 93/93, test_spec_cases 30/30; Dec 10–16 replay output unchanged.

## 2026-12-13 — v6 showcase workflow (SPEC v2.0)
- New `experiments/v6/`: 33-node Dify workflow: start → prepare → 8 Tavily searches → collect → one "Plan the whole trip" LLM call (gpt-4o-mini) → tidy (code: drops places their cited source doesn't name, keeps events on days they run, moves night places to the evening and museums to the day, nothing before 08:30 or before arrival) → 8 photo searches → pick → 8 photo URL checks (User-Agent from env `PHOTO_CHECK_USER_AGENT`) → render (markdown guide with photo credits and sources) → md_to_docx → end (`word_document`, `guide`, `report`). Export: `trip-planner-v6.yml` (root) = `experiments/v6/dist/trip-planner-v6.yml`; both exports pass the DSL inspector.
- Local run (`run_local.py`, every node in the pinned Graphon engine): text searches = saved Dec 10 Tavily responses chosen by city/topic; photo search = Openverse (Flickr, CC-licensed) stand-in; photo checks live; the one model call answered by Claude Code from the 46 sources via a file bridge. Result: GraphRunSucceededEvent; 7 days, 22 stops, 2 events (12th Come Together Music Festival Sat 12 Dec from 15:00; Light Up Macao 2026 nightly 18:00–22:00 on Dec 13 and 14), 8/8 photos passed; tidy made no fixes and dropped nothing. Output: `reports/trip-2026-12-10-v6/` with guide.md and the Word file (built by `preview_docx.py`, standing in for md_to_docx).
- Bugs found and fixed during the run: night words in descriptions pushed daytime places to 19:30; a multi-night event on a second evening was silently removed as a duplicate; photo picks repeated the hero image, chose Wikimedia URLs that fail a contact-less User-Agent, and matched the wrong museum (now the plan names each day's photo subject); fewer than 8 image queries on short trips would break the Dify graph.
- Tests: `experiments/v6/test_v6.py` 5/5.
- Second, different request (Macau only, Mon 14–Wed 16 Dec, heritage/food/lights), same local setup: GraphRunSucceededEvent, 3 days, 11 stops, Light Up Macao on two evenings (the only current event in the saved Macau sources), photos every day, nothing dropped or moved. Output: `reports/trip-2026-12-14-v6-macau/`.
- Still open (SPEC §7): one run on Dify with gpt-4o-mini (needs Pascal's Dify account and paid Tavily/OpenAI calls).

## V6 validation and recovery update

The root `trip-planner-v6.yml` and generated export now include event date checks,
closure checks, a border crossing buffer, backup photo checks and a completion flag
in the report. Guides support up to seven days. Longer requests return an explicit
error. The graph has 41 nodes with the backup checks.

The V6 component suite passed 8/8. Both saved cases completed in the local Graphon
engine with recorded search and model responses and simulated image HTTP checks.
The seven-day case produced 22 stops and two events. The Macau case produced
11 stops and one event. Both reports marked the guides incomplete under the
showcase checklist. Live image HTTP checks timed out in this environment.
Native Dify import, provider execution and Word export remain unverified.

## 2026-12-20 — Native Dify V6 validation and guide recovery

- The existing Dify app was updated to the 23-node V6 graph with a dynamic photo iteration (one cover and one photo per day, up to fourteen days). The Tavily secret was retained. The installed OpenAI and Word plugin dependencies were preserved. Dify reports zero DSL validation issues.
- The first live seven-day test used eight text searches and eight photo searches. All text searches returned HTTP 200 and the real GPT-4o-mini planner, iteration and Word exporter ran. The result was partial because an image backup request failed and the plan had missing event evidence and an inconsistent city route.
- Reused those captured search responses to test only the changed nodes. Fixed event listing truncation, event-specific date and time checks, source repair for missing meal/event citations, city consistency, late-arrival meal requirements, chronological event placement and photo subject selection. Four additional image searches covered newly selected subjects. No text searches were repeated.
- The repaired native demo [Word guide](reports/trip-2026-12-10-v6-native/Zhuhai-Macau-Trip-Guide-10-16-Dec-2026.docx) contains 23 stops over seven days, two scheduled events, eight embedded images, one table and 17 clickable links. The [quality report](reports/trip-2026-12-10-v6-native/report.json) passes all nine programmed acceptance checks. The final Tidy, Render and Word nodes ran natively against the recorded inputs and checked images.
- Local component suite: 16/16 passed. The exact final draft is installed and validated, but a fresh live end-to-end run on that draft has not been repeated to conserve searches. The original live run remains recorded as partial. The complete guide was made through native individual-node validation.
- A second request with a different date range and city selection (Macau only, Dec 19–21) passed the same nine programmed checks using native individual-node tests, with three days, nine stops, two dated events, four embedded photos and ten clickable links. It reused the captured text evidence and required one new image search. See the [second Word guide](reports/trip-2026-12-19-v6-macau-native/Macau-Trip-Guide-19-21-Dec-2026.docx) and [report](reports/trip-2026-12-19-v6-macau-native/report.json).
- Spot-checked the demo's scheduled Zhuhai Museum, Ruins of St. Paul's, Macao Museum, A-Ma Temple and Macau Tower against the captured source pages' opening information. Both scheduled events have a named venue, dated listing, time and admission information in the captured source. The spot-check uses retained search evidence rather than a new search against each official site.

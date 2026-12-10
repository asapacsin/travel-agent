# V5.2 — required events and two cities

**For the Word workflow, import `dist/trip-planner-v5.2-word.yaml` in Dify Studio.**
Install the declared OpenAI provider and Markdown Exporter dependencies, configure
`gpt-4o-mini`, and set the workflow secret `TAVILY_API_KEY`. Run with explicit dates
and one or two cities. The last tool converts the rendered itinerary using
`md_to_docx`. Open the .docx in the End node's `word_document` file list.
Use `reports/trip-2026-12-07-ai-longevity/input.json` at the repository root to replay
the saved example. Partial itineraries include their notices in the document.
The local Graphon runtime lacks Dify's tool-file store. The download link itself
needs a native Dify run. The standard export without the `-word` suffix returns text.

**Status: implementation passes SPEC L1 and a live L2 benchmark replay. NOT release-ready:** native Dify import (L3) and three unattended live runs with the configured model (L4) have not been run. Read the repository-root `SPEC.md` and `PROGRESS.md`.

## What the workflow does (28 nodes; 29 in the Word export)

1. **Prepare.** Takes destinations, dates, interests and required events. It can also resolve a natural-language `request` (for example "this Saturday … one week") against an explicit `client_date`. It sends 12 searches, all built from the trip's own cities, dates and interests: two for each required event (identity/dates/venue, then programme/hours/registration), attraction searches per city, dated event searches, and one traffic/border/marathon advisory search. No two searches are identical.
2. **Normalize.** Keeps the most relevant passages instead of a fixed page prefix. It scores passages by required-event alias, city, date, time and closure hints, so facts near the end of a page survive. Output goes into two strings, each ≤65,000 characters (Dify's code-output limit). Original and retained characters are recorded for every source.
3. **Extract (LLM).** Returns candidates with exact excerpts, including closure, admission and evening-hours fields.
4. **Plan.** This step independently checks the extracted candidates:
   - **Identity:** required events are matched through an explicit alias map across English, Traditional and Simplified Chinese. The source must also name the event's city, so a similarly named event elsewhere is rejected.
   - **Dates:** ISO; Chinese ranges, including cross-year ones; English same-month, cross-month and cross-year ranges. Separately listed dates are never bridged into a range.
   - **Hours and closures:** opening hours must parse from the evidence. Weekly closures in English and Chinese remove those days.
   - **Evening events:** shown only in their source-backed evening window. Without published hours they are reported unresolved, never guessed.
   - **Status:** each required event is tracked as `requested`, `found`, `evidence-verified` or `scheduled`, with reasons.
   - **City blocks:** contiguous blocks chosen so that required events fit.
   - **Transfer day:** 09:00–12:30 is reserved for check-out, the border crossing, luggage and check-in. That day's target is 2 stops, reported as a deviation.
   - **Daily layout:** lunch and dinner breaks, a 30-minute local gap, and no overlaps.
5. **Images.** Image searches run per stop. Images whose description names a wrong city, or that look like stock photos, are dropped. The model's matches are then checked in code, and an HTTP node fetches the first 2 KB of each selected URL to confirm status 200/206 and an `image/*` content type.
6. **Render.**
   - The guide shows a status line, the required-event list, transfer and advisory notes, and per-day stop counts.
   - The quality report has separate flags: `execution_succeeded`, `requirements_met`, `coverage_met`, `visual_target_met` and `complete`.
   - All warnings are final before rendering, so the guide and the JSON report always agree.

## Checks

```powershell
.\setup.ps1
```

This runs 62 checks on the pinned Graphon engine. A live L2 replay of the benchmark (live search, bridge model) completed 20/20 with both required events; see `reports/case-2026-12-05/v5.2-live/`. The seven-day Zhuhai/Macau benchmark runs end to end on fixture sources with a deterministic model. The resulting guide is in `reports/benchmark-simulated-itinerary.md`. It shows the workflow's rules work; it is **not** live evidence.

## Still not verified

- L3: importing `dist/trip-planner-v5.2.ifpkg` into Dify with the OpenAI plugin, Tavily key and Linux sandbox.
- L4: three unattended live runs of the real benchmark, plus latency and cost measurement.
- The actual 2026 AIE and 光影節 programmes. AIE has no verified expansion, so only the literal acronym is accepted.
- Image pixels and subjects. Images are checked by description, wrong-city and stock filters, and URL/content type only.
- Live travel times, entry eligibility, and opening hours not published in the retrieved sources.

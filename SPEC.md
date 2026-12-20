# Trip Planner Workflow — Showcase Spec

Version 2.0, 2026-12-13. Replaces the detailed validation spec (archived at
[docs/SPEC-1.2-archive.md](docs/SPEC-1.2-archive.md)).

## 1. Goal

Build a workflow whose output makes a viewer say: **"Pascal is great at building
workflows — this is a really nice trip plan."**

The viewer opens one Word guide and, within a minute, should see a trip that looks
professionally planned, beautiful, and believable. Everything in this spec serves
that first impression. Keep the workflow simple. Polish matters more than internal
machinery.

## 2. Demo case

> I want a one-week trip from now, including real events happening this week, for Zhuhai and Macau.

- Dates: 2026-12-10 to 2026-12-16 (from the client date). Interests: AI and technology,
  festivals and markets, culture, local food, waterfront walks.
- The workflow must also handle a different city or week without code changes.

## 3. What the viewer must see (acceptance)

The `.docx` guide must have all of the following:

1. **Cover page:** trip title, dates, both cities and one large hero photo. It must also
   have a short, warm trip summary (3–4 sentences).
2. **Trip at a glance:** a one-page table with one row per day showing date, city,
   morning, afternoon and evening highlights.
3. **One section per day**, every day filled. Each day has:
   - a one-line theme (e.g. "Old Macau and Portuguese flavours");
   - 3–4 stops with a time, name, place and a 2–3 sentence description written for
     travellers (not raw web text);
   - a lunch and a dinner suggestion;
   - at least one photo.
4. **This week's events** box: at least 2 real events running during the trip, with
   date, time, place and a ticket/admission note.
5. **Practical tips:** border crossing Zhuhai ↔ Macau, transport, money, weather.
6. **Clean look:** consistent headings, colours and fonts; no raw URLs or markdown
   symbols in the body. Remove any "PARTIAL", "not verified" or other debug wording from
   the guide.
7. **Sources:** one small "Sources" list at the end, with clickable titles.

The guide is accepted when a person who has never seen the project reads it and would
be happy to use it for the trip.

## 4. Content rules

The plan only impresses if it holds up when someone checks it:

- Places and events must be real and come from the search results. The workflow must
  never invent an event, date or venue. A viewer who finds a fake festival stops
  trusting everything else.
- Event dates must fall inside the trip, and each event must be scheduled on a day it runs.
- Times must make sense:
  - night things (light festivals, night views, night markets, seafood dinners) go in
    the evening;
  - museums go in the daytime, and never on their closing day when the source names one;
  - nothing starts before 08:30.
- The first day starts after arrival (client time plus 1 hour). A short arrival evening
  can be a single relaxed stop or a dinner.
- One city switch, with a half-day for the border crossing.
- Descriptions may be written by the model in its own words, based on the source page.

## 5. Workflow (keep it small)

Aim for about 10 nodes, roughly in this order:

1. **Prepare:** read the request and resolve dates, cities and interests.
2. **Search** (Tavily or Claude web search, run in parallel): events per city,
   attractions per city, food per city. About 6–8 searches.
3. **Collect:** merge results, remove duplicates and keep the useful page text.
4. **Plan (LLM):** one call returns the whole itinerary as JSON, covering days, stops,
   times, descriptions, meals, events, tips and the trip summary.
5. **Tidy (code):** fix obvious problems without another model call:
   - move night stops to the evening and morning stops out of the night;
   - drop events outside the trip dates;
   - fill an empty slot from unused places in the search results;
   - sort each day by time.
6. **Photos:** one image search per day's headline stop, plus a hero image.
   Check that each image URL loads. If a photo fails, use the next one. Send a
   descriptive User-Agent with the image check.
7. **Render:** build the Markdown/HTML for the guide.
8. **Export to Word** (`md_to_docx` on Dify, `build_docx.py` locally).
9. **Side report** (JSON, not in the guide): searches run, places used, anything
   dropped and why.

Drop from v1.2 unless they turn out to be needed for the result above:

- exact-quote evidence matching;
- per-city attraction quotas;
- two-round gap-filling loops;
- size-limit trimming.

## 6. Where it runs

- **Dify:** import the exported `.yml`, set the search key and run it. This is the demo
  environment.
- **Local preview:** the same graph runs in the local engine (`experiments/v5.2`) on
  saved search results, so the output can be checked before spending searches.
  Live searches run only with Pascal's OK.

## 7. Done means

- [ ] One uninterrupted Dify run of the final demo draft produces the Word guide with everything in section 3. The native demo guide currently passes the programmed checks after individual-node repair using captured search responses.
- [x] Spot-check: five stops and both events agree with the captured source pages' opening or event information and the planned dates and times.
- [x] Every day has a photo; the cover has a hero photo. The native demo Word file contains eight embedded images.
- [x] A second request (Macau only, December 19–21) produces a full guide through native individual-node testing using retained search results.
- [x] The guides contain the itinerary, practical information and clickable sources without the workflow's debug report.

def image_ok(status, headers):
    try:
        status = int(status or 0)
    except (TypeError, ValueError):
        status = 0
    h = {str(k).lower(): str(v) for k, v in (headers or {}).items()} if isinstance(headers, dict) else {}
    ctype = h.get('content-type', '')
    return status in (200, 206) and ctype.lower().startswith('image/'), status, ctype


def main(plan: str, selection: str = '{}', image_diagnostics: str = '{}', status_1=0, status_2=0, status_3=0,
         headers_1=None, headers_2=None, headers_3=None, status_4=0, status_5=0, status_6=0,
         headers_4=None, headers_5=None, headers_6=None) -> dict:
    p = json.loads(plan)
    sel = parse_json(selection, {}) or {}
    diag = parse_json(image_diagnostics, {}) or {}
    if isinstance(diag, list):
        diag = dict(errors=diag)
    ctx = p['context']
    warnings = list(p.get('warnings', [])) + list(diag.get('errors', [])) + list(sel.get('notes', []))
    # Image accessibility: each selected URL was fetched (first bytes only) by its own HTTP node.
    checks, accepted = [], {}
    statuses = (status_1, status_2, status_3, status_4, status_5, status_6)
    headers = (headers_1, headers_2, headers_3, headers_4, headers_5, headers_6)
    primary = (sel.get('accepted') or [])[:3]
    backup = (sel.get('backups') or [])[:3]
    slots = [(i, a) for i, a in enumerate(primary)] + [(i + 3, a) for i, a in enumerate(backup)]
    for i, a in slots:
        if a.get('backup') and a['candidate_id'] in accepted:
            continue   # first image worked; backup not needed
        ok, status, ctype = image_ok(statuses[i], headers[i])
        checks.append(dict(candidate_id=a['candidate_id'], url=a['url'], http_status=status, content_type=ctype, accessible=ok))
        if ok:
            accepted[a['candidate_id']] = {k: v for k, v in a.items() if k != 'backup'}
        else:
            warnings.append(f"Image for {a['candidate_id']} rejected: URL did not return image content (HTTP {status}, {ctype or 'no content type'}).")
    sched = p['scheduled']
    days = p['days']
    target_by_day = p.get('target_by_day') or {d: 3 for d in days}
    by_day = {d: sum(c['visit_date'] == d for c in sched) for d in days}
    req = p.get('required_status', {})
    requirements_met = all(v['status'] == 'scheduled' for v in req.values())
    event_target = ctx.get('event_target', 0)
    event_count = sum(c['kind'] == 'event' for c in sched)
    events_met = event_count >= event_target
    if not events_met:
        warnings.append(f'Current event target not met: {event_count}/{event_target} dated events scheduled.')
    cities = ctx.get('cities') or [ctx['city']]
    cities_covered = sorted({c['city'] for c in sched})
    coverage_met = all(by_day[d] >= target_by_day[d] for d in days) and set(cities) <= set(cities_covered)
    # Attractions are required on their own: events never stand in for them.
    city_days = p.get('city_days') or {}
    attr_by_day = {d: sum(c['visit_date'] == d and c['kind'] != 'event' for c in sched) for d in days}
    attr_by_city = {x: sum(c['city'] == x and c['kind'] != 'event' for c in sched) for x in cities}
    attr_min_day = {d: min(target_by_day[d], 2 if target_by_day[d] >= 3 else 1) for d in days}
    # A late-arrival evening has one slot; a dated event there is the better use of it.
    for d in days:
        if target_by_day[d] <= 1 and any(c['visit_date'] == d and c['kind'] == 'event' for c in sched):
            attr_min_day[d] = 0
    attr_min_city = {x: (8 if len(days) >= 7 and len(cities) == 2 else 0) or
                     sum(attr_min_day[d] for d in days if city_days.get(d, cities[0]) == x) for x in cities}
    short_days = [f'{d} ({attr_by_day[d]}/{attr_min_day[d]})' for d in days if attr_by_day[d] < attr_min_day[d]]
    short_cities = [f'{x} ({attr_by_city[x]}/{attr_min_city[x]})' for x in cities if attr_by_city[x] < attr_min_city[x]]
    attractions_met = not short_days and not short_cities
    if not attractions_met:
        warnings.append('Attraction target not met: ' + '; '.join(
            (['days ' + ', '.join(short_days)] if short_days else []) + (['cities ' + ', '.join(short_cities)] if short_cities else [])) + '.')
    coverage_met = coverage_met and attractions_met
    target_stops = sum(target_by_day.values())
    n = len(sched)
    distinct_images = len({a['url'] for a in accepted.values()})
    visual_target_met = requirements_met and distinct_images >= min(3, n) and n > 0
    blocking = [w for w in warnings if w.startswith('REQUIRED EVENT')]
    complete = requirements_met and coverage_met and events_met and not blocking
    deviations = list(p.get('target_notes', []))
    if p.get('transfer'):
        t = p['transfer']
        deviations.append(f"{t['date']}: target 2 stops instead of 3 because {t['reserved']} is reserved for the {t['from_city']} → {t['to_city']} transfer.")
    short = [d for d in days if by_day[d] < target_by_day[d]]
    if short:
        warnings.append('Days below the stop target (insufficient accepted evidence or capacity): ' + ', '.join(f'{d} ({by_day[d]}/{target_by_day[d]})' for d in short))
    if set(cities) - set(cities_covered):
        warnings.append('No accepted stops in: ' + ', '.join(sorted(set(cities) - set(cities_covered))))
    if distinct_images < 3:
        warnings.append(f'Image target not met: {distinct_images} accessible, candidate-specific reference image(s) of 3.')
    # ---- Render (all warnings are final before this point) ----
    status_word = 'COMPLETE' if complete else 'PARTIAL — see notices'
    lines = [f"# {md(ctx['city'])} · trip guide", f"**{ctx['start']} → {ctx['end']}** · Status: **{status_word}**", '']
    if ctx.get('resolution_note'):
        lines += [f"*{md(ctx['resolution_note'])}*", '']
    lines += ['## Required events', '']
    for r, v in req.items():
        mark = '✅ scheduled' if v['status'] == 'scheduled' else f"❌ NOT scheduled ({v['status']})"
        lines.append(f'- **{md(r)}** — {mark}' + ('' if v['status'] == 'scheduled' else ' — ' + md('; '.join(dict.fromkeys(v['reasons']))[:300])))
    if not req:
        lines.append('- None requested')
    lines += ['', 'Suggested times allow 30 minutes of local transport between stops plus lunch (12:00–13:00) and dinner (18:00–19:00) breaks. These are planning estimates, not live routes. Descriptions are source excerpts; photos are reference images whose URLs were checked to return image content, but whose pixels were not inspected.', '']
    if p.get('transfer'):
        t = p['transfer']
        lines += [f"**City transfer:** {t['date']} {t['reserved']} — {md(t['from_city'])} → {md(t['to_city'])}. {md(t['basis'])}", '']
    if p.get('advisories'):
        lines += ['**Transport advisories found (check before travelling):**'] + [f"- {md(a['excerpt'][:240])} ([source](<{a['url']}>))" for a in p['advisories']] + ['']
    if warnings:
        lines += ['**Notices:**'] + [f'- {md(w)}' for w in warnings] + ['']
    if deviations:
        lines += ['**Pace and coverage adjustments:**'] + [f'- {md(d)}' for d in deviations] + ['']
    for d in days:
        lines += [f"## {date.fromisoformat(d):%A, %d %B %Y} · {md(p.get('city_days', {}).get(d, ''))} · {by_day[d]}/{target_by_day[d]} stops · {attr_by_day[d]} attractions", '']
        group = [c for c in sched if c['visit_date'] == d]
        if p.get('transfer') and p['transfer']['date'] == d:
            lines += [f"**{p['transfer']['reserved']} · Transfer to {md(p['transfer']['to_city'])}** (check-out, border crossing, luggage, check-in)", '']
        if not group:
            lines += [('Arrival and rest day; no timed activity is planned.' if target_by_day[d] == 0 else 'No source-backed stop could be assigned for this date.'), '']
        for c in group:
            end_t = minutes(c['visit_time']) + c['duration_minutes']
            tag = ' · ⭐ required event' if c['required_event'] else ''
            lines += [f"### {md(c['name'])}", f"**{c['visit_time']}–{end_t//60:02}:{end_t%60:02} · {md(c['venue'])} · {md(c['city'])}**{tag}",
                      f"*{c['kind'].capitalize()} · {md(c['hours_label'])}*", '']
            if c['id'] in accepted:
                a = accepted[c['id']]
                lines += [f"![{md(c['name'])} — {a['label']}](<{a['url']}>)", f"*{md(a['label'])} — {md(a['description'][:140])}*", '']
            lines += [md(c['description']), '', md(c['notes']), '', f"[Event / venue source](<{c['source_url']}>)", '']
    lines += [f"**Coverage:** {n}/{target_stops} stops ({n - sum(c['kind'] == 'event' for c in sched)} attractions) · cities {', '.join(cities_covered) or 'none'} · {distinct_images} accessible reference images."]
    report = dict(
        execution_succeeded=True, requirements_met=requirements_met, coverage_met=coverage_met,
        current_events_met=events_met, event_target=event_target,
        visual_target_met=visual_target_met, complete=complete,
        resolved_inputs=dict(cities=cities, start=ctx['start'], end=ctx['end'], required_events=list(req),
                             interests=ctx.get('interests', ''), resolution_note=ctx.get('resolution_note', '')),
        required_events={r: v['status'] == 'scheduled' for r, v in req.items()}, required_event_status=req,
        candidates=len(p['candidates']), scheduled=n, events=sum(c['kind'] == 'event' for c in sched),
        schedule_check=p.get('schedule_check', {}),
        attractions=n - sum(c['kind'] == 'event' for c in sched), attractions_met=attractions_met,
        attractions_by_day=attr_by_day, attractions_by_city=attr_by_city, attraction_minimum_by_day=attr_min_day, attraction_minimum_by_city=attr_min_city,
        stops_by_day=by_day, target_by_day=target_by_day, target_stops=target_stops, target_deviations=deviations,
        days_covered=sum(v > 0 for v in by_day.values()), cities_covered=cities_covered, city_days=p.get('city_days', {}),
        transfer=p.get('transfer'), transport_advisories=p.get('advisories', []),
        matched_image_urls=distinct_images, image_checks=checks, images_dropped=diag.get('dropped', []),
        image_accessibility='HTTP status and Content-Type checked for each selected URL',
        image_identity='candidate name/venue checked against search description; wrong-city and stock descriptions rejected; pixels not verified',
        opening_hours_verified=sum(c['hours_verified'] for c in sched),
        opening_hours_unverified=[c['id'] for c in sched if not c['hours_verified']],
        description_count=sum(bool(c['description']) for c in sched),
        description_type='exact source excerpts naming the stop and venue; truth of the web source not independently verified',
        date_interpretation='explicit ISO, Chinese, and English dates independently parsed; ambiguous dates rejected',
        source_domains=len({urlparse(c['source_url']).hostname for c in sched}),
        rejected=p['rejected'], unscheduled=p.get('unscheduled', {}),
        unscheduled_candidate_ids=[c['id'] for c in p['candidates'] if c['id'] not in {x['id'] for x in sched}],
        warnings=warnings, search_diagnostics=p.get('search_diagnostics', {}))
    return {'itinerary': '\n'.join(lines), 'quality_report': json.dumps(report, ensure_ascii=False),
            'candidate_database': json.dumps(p['candidates'], ensure_ascii=False)}

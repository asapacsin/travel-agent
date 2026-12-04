def main(plan: str, images: str, text: str, image_diagnostics: str = '[]') -> dict:
    p = json.loads(plan)
    im = {x['id']: x for x in json.loads(images)}
    scheduled = {c['id']: c for c in p['scheduled']}
    accepted, used = {}, set()
    obj = parse_json(text, None)
    selections = obj.get('matches', []) if isinstance(obj, dict) else []
    warnings = list(p.get('warnings', [])) + parse_json(image_diagnostics, [])
    if not isinstance(obj, dict) or 'matches' not in obj:
        warnings.append('Image matching failed or returned invalid JSON; no images accepted.')
    if not isinstance(selections, list):
        selections = []
        warnings.append('Image matching returned invalid data; no images accepted.')
    for x in selections[:100]:
        if not isinstance(x, dict):
            continue
        if not isinstance(x.get('image_id'), str) or not isinstance(x.get('candidate_id'), str):
            continue
        a = im.get(x.get('image_id'))
        cid = x.get('candidate_id')
        c = scheduled.get(cid)
        if not a or not c or a['candidate_id'] != cid or cid in accepted or a['url'] in used:
            continue
        # A model-selected ID alone is insufficient. Require an actual target name in the description.
        if not any(norm(s) and norm(s) in norm(a['description']) for s in (c['name'], c['venue'])):
            continue
        # Search descriptions cannot establish an event edition or date.
        label = 'reference photo'
        accepted[cid] = (a, label)
        used.add(a['url'])
    ctx = p['context']
    lines = [f"# {md(ctx['city'])} · trip guide", f"**{ctx['start']} → {ctx['end']}**", '',
        'Suggested times include a 30-minute transfer allowance. Confirm actual routes, hours, admission, and availability with the venue. Descriptions below are source excerpts. Photos are unverified reference images.', '']
    if warnings:
        lines += ['**Retrieval / processing notices:**'] + [f'- {md(w)}' for w in warnings] + ['']
    for d in p['days']:
        lines += ['---', f"## {date.fromisoformat(d):%A, %d %B %Y} · {md(p.get('city_days',{}).get(d,''))}", '']
        group = [c for c in p['scheduled'] if c['visit_date'] == d]
        if not group:
            lines += ['No source-backed stop could be assigned for this date.', '']
        for c in group:
            lines += [f"### {md(c['name'])}", f"**{c['visit_time']} · {md(c['venue'])}**", f"*{c['kind'].capitalize()} · {c['duration_minutes']} minutes*", '']
            if c['id'] in accepted:
                a, label = accepted[c['id']]
                lines += [f"![{md(c['name'])} — {label}](<{a['url']}>)", f"*Reference photo — {md(a['description'][:140])}*", '']
            lines += [md(c['description']), '', md(c['notes']), '', f"[Event / venue source](<{c['source_url']}>)", '']
    n = len(p['scheduled'])
    by_day = {d: sum(c['visit_date'] == d for c in p['scheduled']) for d in p['days']}
    unscheduled = [c['id'] for c in p['candidates'] if c['id'] not in scheduled]
    required=ctx.get('required_events',[])
    required_status={r:any(c.get('required_event')==r for c in p['scheduled']) for r in required}
    if any(not v for v in required_status.values()):
        warnings.append('Some required events could not be verified and scheduled: '+', '.join(k for k,v in required_status.items() if not v))
    report = dict(candidates=len(p['candidates']), scheduled=n, events=sum(c['kind']=='event' for c in p['scheduled']),
        stops_by_day=by_day, days_covered=sum(v > 0 for v in by_day.values()),
        event_days=len({c['visit_date'] for c in p['scheduled'] if c['kind']=='event'}), matched_image_urls=len(accepted),
        description_count=n, source_domains=len({urlparse(c['source_url']).hostname for c in p['scheduled']}),
        rejected=p['rejected'], unscheduled_candidate_ids=unscheduled, warnings=warnings,
        image_accessibility='not checked', image_identity='name checked against search description; pixels not verified',
        date_interpretation='explicit ISO, Chinese full dates, or supported full English month dates independently parsed; ambiguous dates rejected',
        description_type='exact source excerpts; truth of the web source not independently verified',
        opening_hours_verified=sum(c['hours_verified'] for c in p['scheduled']),
        target_stops=3*len(p['days']), visual_target_met=all(v == 3 for v in by_day.values()) and len(accepted) >= min(3, n),
        required_events=required_status, city_days=p.get('city_days',{}),
        cities_covered=sorted({c.get('city',ctx['city']) for c in p['scheduled']}),
        cross_border_transfer='City blocks require a hotel/luggage transfer; no transport booking or real-time route verification performed',
        complete=all(v == 3 for v in by_day.values()) and all(required_status.values()), search_diagnostics=p.get('search_diagnostics', {}))
    if not report['complete']:
        lines += ['---', '**Partial itinerary:** there was insufficient accepted evidence or schedule capacity for three distinct stops per day.', '']
    lines += ['---', f"**Coverage:** {n}/{3*len(p['days'])} stops · {report['events']} dated events · {len(accepted)} reference image URLs. Image availability and pixels have not been independently checked."]
    return {'itinerary': '\n'.join(lines), 'quality_report': json.dumps(report, ensure_ascii=False),
            'candidate_database': json.dumps(p['candidates'], ensure_ascii=False)}

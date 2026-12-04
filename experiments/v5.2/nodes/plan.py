def main(text: str, sources: str, context: str, diagnostics: str = '{}') -> dict:
    ctx = json.loads(context)
    src = {s['id']: s for s in json.loads(sources)}
    start, end = date.fromisoformat(ctx['start']), date.fromisoformat(ctx['end'])
    days = [(start + timedelta(days=i)).isoformat() for i in range((end-start).days+1)]
    cities=ctx.get('cities') or [ctx['city']]
    required=ctx.get('required_events',[])
    parsed = parse_json(text, None)
    rows = parsed.get('candidates') if isinstance(parsed, dict) else None
    warnings = parse_json(diagnostics, {}).get('errors', [])
    if not isinstance(rows, list):
        rows = []
        warnings.append('The extraction model returned invalid JSON or failed. No candidates were accepted.')
    candidates, rejected, seen = [], [], set()
    for c in rows[:80]:
        try:
            if not isinstance(c, dict):
                raise ValueError('candidate must be an object')
            s = src.get(c.get('source_id'))
            if not s:
                raise ValueError('unknown source ID')
            name, venue = str(c.get('name') or '').strip(), str(c.get('venue') or '').strip()
            if not norm(name) or not norm(venue) or norm(venue) == norm(ctx['city']):
                raise ValueError('missing specific name or venue')
            corpus = norm(s['title'] + ' ' + s['text'])
            evidence = str(c.get('evidence') or '').strip()
            if len(evidence) < 20 or len(evidence) > 600 or not norm(evidence) or norm(evidence) not in corpus:
                raise ValueError('activity excerpt must be 20-600 characters copied from the cited source')
            if norm(name) not in norm(evidence) or norm(venue) not in norm(evidence):
                raise ValueError('activity excerpt must support both the name and specific venue')
            key = norm(name)
            if key in seen:
                continue
            kind = c.get('kind')
            candidate_city=c.get('city') or (cities[0] if len(cities)==1 else '')
            if candidate_city not in cities:
                raise ValueError('candidate city must be one of the requested destinations')
            dq = str(c.get('date_evidence') or '').strip()
            if kind == 'event':
                if not dq or len(dq) > 800 or norm(dq) not in corpus or norm(name) not in norm(dq):
                    raise ValueError('event date excerpt must name this event and appear in the source')
                a, b = date.fromisoformat(c.get('start', '')), date.fromisoformat(c.get('end', ''))
                proven = date_set(dq)
                claimed = {a + timedelta(days=i) for i in range((b-a).days+1)} if 0 <= (b-a).days <= 370 else set()
                if not claimed or not claimed.issubset(proven):
                    raise ValueError('claimed dates are not independently supported by the explicit date excerpt')
                allowed = [d for d in days if date.fromisoformat(d) in claimed]
                if not allowed:
                    raise ValueError('event is outside the trip')
            elif kind == 'attraction':
                allowed = days.copy()
            else:
                raise ValueError('unsupported kind')
            # Only use a supplied time window if its exact 24-hour expression is in the source excerpt.
            window_start, window_end = 9*60, 19*60
            te = str(c.get('time_evidence') or '')
            op, cl = c.get('opening_time'), c.get('closing_time')
            if op or cl:
                if minutes(op) is None or minutes(cl) is None or minutes(cl) <= minutes(op):
                    raise ValueError('invalid opening window')
                if not te or norm(te) not in corpus or norm(name) not in norm(te) or (minutes(op),minutes(cl)) not in time_ranges(te):
                    raise ValueError('opening window needs an independently parsed source-backed time range')
                window_start, window_end = minutes(op), minutes(cl)
            try:
                duration = max(30, min(int(c.get('duration_minutes', 75)), 180))
            except (TypeError, ValueError, OverflowError):
                duration = 75
            req=c.get('required_event','')
            if req and (req not in required or norm(req) not in norm(s['title']+' '+evidence+' '+dq)):
                raise ValueError('required-event identity is not supported by the evidence')
            seen.add(key)
            candidates.append(dict(id=f'C{len(candidates)+1}', name=name[:200], venue=venue[:200], description=evidence,
                kind=kind, source_url=s['url'], source_id=s['id'], evidence=evidence, date_evidence=dq,
                start=c.get('start', '') if kind == 'event' else '', end=c.get('end', '') if kind == 'event' else '',
                allowed=allowed, city=candidate_city, required_event=req,
                proposed_date=c.get('visit_date'), proposed_time=c.get('visit_time'),
                duration_minutes=duration, window_start=window_start, window_end=window_end,
                notes='Confirm admission, booking, local travel, and opening hours with the linked venue.',
                hours_verified=bool(op and cl)))
        except (ValueError, TypeError, KeyError) as e:
            rejected.append(dict(name=str(c.get('name', '?'))[:200] if isinstance(c, dict) else '?', reason=str(e)[:240]))
    # Scarce event days first, then flexible attractions. Each stop appears only once.
    # Keep city blocks contiguous and avoid unsupported daily cross-border hops.
    order=list(cities)
    anchors=sorted((c for c in candidates if c['required_event'] and c['kind']=='event'),key=lambda c:max(c['allowed']))
    if anchors and len(order)>1:
        order=[anchors[0]['city']]+[x for x in order if x!=anchors[0]['city']]
    split=(len(days)+1)//2
    city_days={d:(order[0] if len(order)==1 or i<split else order[1]) for i,d in enumerate(days)}
    scheduled = []
    for c in sorted(candidates, key=lambda x: (not bool(x['required_event']), len(x['allowed']), x['kind'] != 'event', x['id'])):
        choices = []
        for d in c['allowed']:
            if city_days[d]!=c['city']:
                continue
            group = sorted((x for x in scheduled if x['visit_date'] == d), key=lambda x: x['visit_time'])
            if len(group) >= 3:
                continue
            preferred = minutes(c.get('proposed_time'))
            trials = sorted(set([c['window_start'], 9*60, 12*60, 15*60] +
                [minutes(x['visit_time']) + x['duration_minutes'] + 30 for x in group]))
            if preferred is not None:
                trials = [preferred] + [t for t in trials if t != preferred]
            for t in trials:
                if t < c['window_start'] or t + c['duration_minutes'] > c['window_end']:
                    continue
                if any(not (t + c['duration_minutes'] + 30 <= minutes(x['visit_time']) or
                            minutes(x['visit_time']) + x['duration_minutes'] + 30 <= t) for x in group):
                    continue
                choices.append((len(group), d != c.get('proposed_date'), d, t))
                break
        if choices:
            _, _, d, t = min(choices)
            item = dict(c, visit_date=d, visit_time=f'{t//60:02}:{t%60:02}')
            scheduled.append(item)
    scheduled.sort(key=lambda c: (c['visit_date'], c['visit_time']))
    targets = []
    for d in days:
        group = [c for c in scheduled if c['visit_date'] == d]
        if group:
            targets.append(group[0])
    targets.extend(c for c in scheduled if c not in targets)
    targets = targets[:3]
    plan = dict(context=ctx, days=days, city_days=city_days, candidates=candidates, scheduled=scheduled, rejected=rejected,
                image_targets=targets, warnings=warnings, search_diagnostics=parse_json(diagnostics, {}))
    out = {'plan': json.dumps(plan, ensure_ascii=False)}
    # Keep all outputs within the default Dify code string limit, including hostile model output.
    while len(out['plan']) > 70000 and candidates:
        drop = candidates.pop()
        scheduled[:] = [c for c in scheduled if c['id'] != drop['id']]
        targets[:] = [c for c in targets if c['id'] != drop['id']]
        out['plan'] = json.dumps(plan, ensure_ascii=False)
    for i in range(3):
        c = targets[i] if i < len(targets) else None
        out[f'body_{i+1}'] = json.dumps(dict(query=(f"{c['name']} {c['venue']} {ctx['city']} official photos" if c else 'No eligible itinerary photo target'),
            search_depth='basic', max_results=3, include_images=True, include_image_descriptions=True))
    return out

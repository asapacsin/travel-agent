TRANSFER = (9*60, 12*60+30)   # check-out, border crossing, luggage, check-in: planning estimate
MEALS = [(12*60, 13*60), (18*60, 19*60)]
GAP = 30                       # in-city local transport allowance (estimate, not live routing)
ADVISORY_TERMS = ['marathon', '馬拉松', '马拉松', 'road closure', 'traffic arrangement', '封路', '交通管制', '交通安排', 'border', '口岸']


def split_days(days, cities, anchors, candidates=(), today='', first_available=0):
    """Choose contiguous city blocks that let the most required events fall inside their own city's block."""
    if len(cities) == 1:
        return {d: cities[0] for d in days}, None
    best = None
    for order in (cities, cities[::-1]):
        for k in range(1, len(days)):
            block = {d: (order[0] if i < k else order[1]) for i, d in enumerate(days)}
            fit = sum(any(block[d] == a['city'] for d in a['allowed']) for a in anchors)
            capacity = 0
            for city in cities:
                available = sum(any(block[d] == city for d in c['allowed']) for c in candidates if c['city'] == city)
                slots = sum((1 if d == today and first_available >= 16*60 else 2 if d == days[k] else 3)
                            for d in days if block[d] == city)
                capacity += min(available, slots)
            score = (fit, capacity, -abs(k - len(days) / 2), order == cities)
            if best is None or score > best[0]:
                best = (score, block, days[k])
    if len(days) == 1:
        return {days[0]: cities[0]}, None
    return best[1], best[2]


def main(text: str, sources: str, context: str, diagnostics: str = '{}', sources_2: str = '[]', text_2: str = '') -> dict:
    ctx = json.loads(context)
    all_sources = json.loads(sources) + (parse_json(sources_2, []) or [])
    src = {s['id']: s for s in all_sources}
    start, end = date.fromisoformat(ctx['start']), date.fromisoformat(ctx['end'])
    days = [(start + timedelta(days=i)).isoformat() for i in range((end-start).days+1)]
    cities = ctx.get('cities') or [ctx['city']]
    required = ctx.get('required_events', [])
    today = ctx.get('client_date', '')
    now_minutes = minutes(ctx.get('client_time'))
    # With no client clock, reserve today for arrival instead of guessing a past time.
    first_available = now_minutes + 60 if now_minutes is not None else 24*60
    parsed = parse_json(text, None)
    rows = parsed.get('candidates') if isinstance(parsed, dict) else None
    extra = parse_json(text_2, None)
    if isinstance(rows, list) and isinstance(extra, dict) and isinstance(extra.get('candidates'), list):
        rows = rows + extra['candidates']   # top-up pass; duplicates are dropped by the identity check below
    diag = parse_json(diagnostics, {})
    warnings = list(diag.get('errors', []))
    if ctx.get('resolution_note'):
        warnings.append(ctx['resolution_note'])
    if not isinstance(rows, list):
        rows = []
        warnings.append('The extraction model returned invalid JSON or failed. No candidates were accepted.')
    req_status = {r: dict(status='requested', reasons=[]) for r in required}
    candidates, rejected, seen = [], [], set()
    for c in rows[:80]:
        req = c.get('required_event', '') if isinstance(c, dict) else ''
        req = req if isinstance(req, str) else ''
        try:
            if not isinstance(c, dict):
                raise ValueError('candidate must be an object')
            if req:
                if req not in required:
                    raise ValueError('required_event is not one of the requested required events')
                req_status[req]['status'] = 'found'
            s = src.get(c.get('source_id'))
            if not s:
                raise ValueError('unknown source ID')
            name, venue = str(c.get('name') or '').strip(), str(c.get('venue') or '').strip()
            if not norm(name) or not norm(venue) or norm(venue) == norm(ctx['city']) or any(norm(venue) == norm(x) for x in cities):
                raise ValueError('missing specific name or venue')
            raw = s['title'] + '\n' + s['text']
            corpus = norm(raw)
            # Swap each model excerpt for the real source passage it came from (paraphrases are common).
            for key in ('evidence', 'date_evidence', 'time_evidence', 'closure_evidence'):
                if str(c.get(key) or '').strip():
                    c[key] = ground(c[key], raw)
            if not str(c.get('evidence') or '').strip():
                # Model summary not traceable to one passage: show the real sentence that names the place.
                c['evidence'] = name_passage(name, venue, raw)
            if not str(c.get('evidence') or '').strip() and c.get('kind') == 'attraction':
                # Wrong source ID: cite another retrieved source that really names this place.
                for alt in all_sources:
                    alt_raw = alt['title'] + '\n' + alt['text']
                    passage = name_passage(name, venue, alt_raw)
                    if passage:
                        s, raw, corpus = alt, alt_raw, norm(alt_raw)
                        c['source_id'], c['evidence'] = alt['id'], passage
                        break
            evidence = str(c.get('evidence') or '').strip()
            if len(evidence) < 20 or len(evidence) > 800 or not norm(evidence) or norm(evidence) not in corpus:
                raise ValueError('activity excerpt must be 20-800 characters found in the cited source')
            if c.get('kind') == 'event' and coverage(venue, raw) < 0.75 and source_venue(raw):
                # Multi-site events: models write "Various Locations"; use a specific place the source names.
                venue = c['venue'] = source_venue(raw)
            if c.get('kind') == 'attraction' and coverage(venue, raw) < 0.75 and coverage(name, raw) >= 0.75:
                # Permanent attraction: its own name is a valid venue when the model invents a longer one.
                venue = c['venue'] = name
            if coverage(name, s['title'] + ' ' + evidence) < 0.75 or coverage(venue, raw) < 0.75:
                raise ValueError('activity excerpt must support both the name and specific venue')
            kind = c.get('kind')
            candidate_city = c.get('city') or (cities[0] if len(cities) == 1 else '')
            if candidate_city not in cities:
                raise ValueError('candidate city must be one of the requested destinations')
            dq = str(c.get('date_evidence') or '').strip()
            if kind == 'event' and c.get('start') and c.get('end'):
                try:
                    a0, b0 = date.fromisoformat(c['start']), date.fromisoformat(c['end'])
                    want = {a0 + timedelta(days=i) for i in range((b0-a0).days+1)} if 0 <= (b0-a0).days <= 370 else set()
                except ValueError:
                    want = set()
                if want and not (dq and norm(dq) in corpus and want <= date_set(dq)):
                    # Model date quote is a paraphrase: use the real sentence naming the event that proves the dates.
                    dq = c['date_evidence'] = date_passage(name, raw, want) or dq
            if kind == 'event':
                if not dq or len(dq) > 800 or norm(dq) not in corpus or coverage(name, s['title'] + ' ' + dq + ' ' + evidence) < 0.75:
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
                if req:
                    raise ValueError('a required event cannot be relabelled as a permanent attraction')
                allowed = days.copy()
            else:
                raise ValueError('unsupported kind')
            if req:
                # Identity: the requirement (or an explicit alias) must be named by the same source, and the
                # event city must be named too, so a similarly named event elsewhere cannot satisfy it.
                if not mentions(s['title'] + ' ' + evidence + ' ' + dq + ' ' + name, req):
                    raise ValueError('required-event identity is not supported by the evidence')
                if not mentions(s['title'] + ' ' + s['text'], candidate_city):
                    raise ValueError('source does not place the required event in the stated city')
            te = str(c.get('time_evidence') or '')
            op, cl = c.get('opening_time'), c.get('closing_time')
            window_start, window_end, hours_verified = 9*60, 18*60, False
            if op or cl:
                if minutes(op) is None or minutes(cl) is None or minutes(cl) <= minutes(op):
                    raise ValueError('invalid opening window')
                if te and norm(te) in corpus and (minutes(op), minutes(cl)) in time_ranges(te):
                    window_start, window_end, hours_verified = minutes(op), minutes(cl), True
                else:
                    # Hours not provable from the source: keep the stop, mark hours unverified.
                    c['opening_time'] = c['closing_time'] = ''
            # Weekly closures: from an explicit cited excerpt and from the evidence itself.
            ce = str(c.get('closure_evidence') or '')
            if ce and norm(ce) not in corpus:
                raise ValueError('closure excerpt is not in the cited source')
            closed = closed_weekdays(ce + ' ' + evidence + ' ' + te)
            allowed = [d for d in allowed if date.fromisoformat(d).weekday() not in closed]
            allowed = [d for d in allowed if not today or d >= today]
            if not allowed:
                raise ValueError('closed on every eligible trip day')
            evening = kind == 'event' and (is_evening(name + ' ' + evidence) or (hours_verified and window_start >= 17*60))
            # One place under several names must not inflate coverage.
            keys = {'name:' + norm_id(name).strip()} | ({'venue:' + norm_id(venue).strip()} if kind == 'attraction' else set())
            if keys & seen:
                continue
            seen |= keys
            try:
                duration = max(30, min(int(c.get('duration_minutes', 75)), 240))
            except (TypeError, ValueError, OverflowError):
                duration = 75
            # A stay as long as the whole opening window can never be placed around meals and travel gaps.
            if duration > (window_end - window_start) - 90:
                duration = max(30, (window_end - window_start) - 90)
            if req:
                req_status[req]['status'] = 'evidence-verified'
            candidates.append(dict(id=f'C{len(candidates)+1}', name=name[:200], venue=venue[:200], description=evidence,
                kind=kind, source_url=s['url'], source_id=s['id'], evidence=evidence, date_evidence=dq,
                start=c.get('start', '') if kind == 'event' else '', end=c.get('end', '') if kind == 'event' else '',
                allowed=allowed, city=candidate_city, required_event=req, evening=evening,
                closed_weekdays=sorted(closed), time_evidence=te if hours_verified else '',
                proposed_date=c.get('visit_date'), proposed_time=c.get('visit_time'),
                duration_minutes=duration, window_start=window_start, window_end=window_end,
                notes=c.get('admission') if isinstance(c.get('admission'), str) and norm(c.get('admission')) in corpus else
                      'Admission/registration not confirmed by the cited source; check with the organiser or venue.',
                hours_verified=hours_verified,
                hours_label=(f'{op}–{cl} (source-backed)' if hours_verified else 'Opening hours not verified')))
        except (ValueError, TypeError, KeyError) as e:
            rejected.append(dict(name=str(c.get('name', '?'))[:200] if isinstance(c, dict) else '?', reason=str(e)[:240],
                                 required_event=req))
            if req in req_status:
                req_status[req]['reasons'].append(str(e)[:240])
    anchors = [c for c in candidates if c['required_event']] or [c for c in candidates if c['kind'] == 'event']
    city_days, transfer_day = split_days(days, cities, anchors, candidates, today, first_available)
    target_by_day = {d: (2 if d == transfer_day else 3) for d in days}
    target_notes = []
    if today in days and first_available >= 16*60:
        target_by_day[today] = 1 if first_available < 21*60 else 0
        target_notes.append(f'{today}: late arrival, target {target_by_day[today]} stop(s). Allow arrival and rest after the current client time plus 60 minutes.')
    scheduled, unscheduled_reasons = [], {}

    def busy(d):
        # (start, end, gap): stops need a local-transport gap; meals are taken near the current stop.
        out = [(minutes(x['visit_time']), minutes(x['visit_time']) + x['duration_minutes'], GAP) for x in scheduled if x['visit_date'] == d]
        out += [(a, b, 0) for a, b in MEALS]
        if d == transfer_day:
            out.append((0, TRANSFER[1], GAP))
        return out

    order = sorted(candidates, key=lambda x: (not bool(x['required_event']), len(x['allowed']), x['kind'] != 'event', x['id']))
    for c in order:
        if c['evening'] and not c['hours_verified']:
            unscheduled_reasons[c['id']] = 'evening event without source-backed operating hours; not placed in a guessed slot'
            continue
        choices = []
        for d in c['allowed']:
            if city_days[d] != c['city']:
                continue
            count = sum(x['visit_date'] == d for x in scheduled)
            if count >= target_by_day[d] and not c['required_event']:
                continue
            group = busy(d)
            preferred = minutes(c.get('proposed_time'))
            trials = sorted(set([c['window_start'], 9*60, 10*60, 13*60, 14*60+30, 16*60, 19*60, 19*60+30, 20*60] +
                                [b + g for _, b, g in group]))
            if c['evening']:
                trials = [t for t in trials if t >= max(c['window_start'], 17*60)]
            if preferred is not None and preferred in trials:
                trials = [preferred] + [t for t in trials if t != preferred]
            for t in trials:
                if d == today and t < first_available:
                    continue
                if t < c['window_start'] or t + c['duration_minutes'] > c['window_end'] or t + c['duration_minutes'] > 23*60:
                    continue
                if any(not (t + c['duration_minutes'] + g <= a or b + g <= t) for a, b, g in group):
                    continue
                # Keep the extractor's geographic day groups where feasible before balancing counts.
                choices.append((d != c.get('proposed_date') if c.get('proposed_date') in days else False, count, d, t))
                break
        if choices:
            _, _, d, t = min(choices)
            scheduled.append(dict(c, visit_date=d, visit_time=f'{t//60:02}:{t%60:02}'))
        else:
            unscheduled_reasons[c['id']] = ('no allowed date falls in the city block for ' + c['city']) if not any(city_days[d] == c['city'] for d in c['allowed']) else 'no feasible slot within hours, capacity and gaps'
    scheduled.sort(key=lambda c: (c['visit_date'], c['visit_time']))
    for c in candidates:
        r = c['required_event']
        if r and any(x['id'] == c['id'] for x in scheduled):
            req_status[r]['status'] = 'scheduled'
        elif r and c['id'] in unscheduled_reasons:
            req_status[r]['reasons'].append(unscheduled_reasons[c['id']])
    for r, st in req_status.items():
        if st['status'] != 'scheduled':
            st['reasons'] = st['reasons'] or ['no source-backed candidate for this event was extracted from the retrieved evidence']
            warnings.append(f'REQUIRED EVENT NOT SCHEDULED — {r}: {st["status"]}; ' + '; '.join(dict.fromkeys(st['reasons']))[:400])
    # Image targets: required events first, then one stop per day.
    targets = [c for c in scheduled if c['required_event']]
    for d in days:
        g = [c for c in scheduled if c['visit_date'] == d and c not in targets]
        if g:
            targets.append(g[0])
    targets.extend(c for c in scheduled if c not in targets)
    targets = targets[:3]
    advisories = []
    for s in all_sources:
        if s.get('role') != 'advisory':
            continue
        for sent in re.split(r'(?<=[.。!！?？])\s*|\n+', s['text']):
            # Keep an advisory only if it names a date inside the trip; undated or other-date notices are irrelevant.
            iso = {date.fromisoformat(x) for x in re.findall(r'20\d{2}-\d{2}-\d{2}', sent)}
            mentioned = set(date_set(sent)) | iso
            relevant = any(start <= d <= end for d in mentioned) and (any(mentions(sent, c) for c in cities) or
                re.search(r'bridge|border|口岸|大橋|大桥', sent, re.I))
            if relevant and any(t in sent.casefold() for t in ADVISORY_TERMS) and 20 <= len(sent) <= 400:
                advisories.append(dict(url=s['url'], title=s['title'][:160], excerpt=sent.strip()))
                break
    transfer = None
    if transfer_day:
        transfer = dict(date=transfer_day, from_city=city_days[days[0]], to_city=city_days[transfer_day],
            reserved=f'{TRANSFER[0]//60:02}:{TRANSFER[0]%60:02}–{TRANSFER[1]//60:02}:{TRANSFER[1]%60:02}',
            basis='Planning estimate for hotel check-out, cross-border crossing (e.g. Gongbei–Border Gate or Hengqin port), luggage and check-in; not a verified live travel time. Entry eligibility and permits are not checked.')
    plan = dict(context=ctx, days=days, city_days=city_days, transfer=transfer, target_by_day=target_by_day, target_notes=target_notes,
                candidates=candidates, scheduled=scheduled, rejected=rejected, unscheduled=unscheduled_reasons,
                required_status=req_status, image_targets=targets, warnings=warnings, advisories=advisories[:5],
                search_diagnostics=diag)
    # Keep the plan within the Dify code string limit. Compact bulky diagnostics first; never drop a stop silently.
    plan['context'] = {k: v for k, v in ctx.items() if k not in ('queries', 'roles')}
    ret = diag.get('retention', [])
    plan['search_diagnostics'] = dict(diag, retention=dict(sources=len(ret), selected=sum(r.get('method') == 'selected' for r in ret),
        original_chars=sum(r.get('original_chars', 0) for r in ret), kept_chars=sum(r.get('kept_chars', 0) for r in ret)))
    for c in candidates:
        for k in ('date_evidence', 'time_evidence'):
            if c.get(k) == c['evidence']:
                c[k] = '(same as evidence)'
    out = {'plan': json.dumps(plan, ensure_ascii=False)}
    dropped = []
    while len(out['plan']) > 70000 and (rejected or candidates):
        if rejected:
            rejected.pop()
        else:
            victims = [c for c in candidates if not c['required_event'] and c['id'] not in {x['id'] for x in scheduled}] or                       [c for c in candidates if not c['required_event']] or candidates
            drop = victims[-1]
            candidates.remove(drop)
            dropped.append(drop['name'])
            scheduled[:] = [c for c in scheduled if c['id'] != drop['id']]
            targets[:] = [c for c in targets if c['id'] != drop['id']]
        out['plan'] = json.dumps(plan, ensure_ascii=False)
    if dropped:
        warnings.append('Output size limit: dropped candidate(s) ' + ', '.join(dropped))
        out['plan'] = json.dumps(plan, ensure_ascii=False)
    for i in range(3):
        c = targets[i] if i < len(targets) else None
        out[f'body_{i+1}'] = json.dumps(dict(query=(f"{c['name']} {c['venue']} {c['city']} photos" if c else 'No eligible itinerary photo target'),
            search_depth='basic', max_results=5, include_images=True, include_image_descriptions=True), ensure_ascii=False)
    return out

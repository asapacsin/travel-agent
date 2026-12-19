import json
import re
from datetime import date, timedelta

NIGHT = re.compile(r'night|evening|after dark|sunset|dusk|illuminat|light festival|light show|light up|lights? on|'
                   r'projection|neon|bar\b|cocktail|dinner|seafood street|夜|光影|燈|灯', re.I)
DAYTIME = re.compile(r'museum|temple|church|gallery|fortress|fort\b|archway|monastery|wet market|'
                     r'post office|science center|博物|廟|庙|寺', re.I)


def mins(t):
    m = re.fullmatch(r'(\d{1,2}):(\d{2})', str(t or '').strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def hhmm(v):
    return f'{v // 60:02d}:{v % 60:02d}'


def words(s):
    return [w for w in re.findall(r'[a-z0-9]+|[一-鿿]', str(s).lower()) if len(w) >= 4 or '一' <= w <= '鿿']


def supported(item, src):
    """The place must be named by the page it cites (loose match: most of its name words appear)."""
    s = src.get(str(item.get('source', '')).strip())
    if not s:
        return False
    text = (s['title'] + ' ' + s['text']).lower().replace('’', "'")
    w = words(str(item.get('name', '')).replace('’', "'"))
    return bool(w) and sum(x in text for x in w) / len(w) >= 0.6


def parse(text):
    text = str(text or '').strip()
    m = re.search(r'\{.*\}', text, re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except ValueError:
        return {}


WEEKDAYS = {'monday': 0, 'tuesday': 1, 'wednesday': 2, 'thursday': 3, 'friday': 4, 'saturday': 5, 'sunday': 6}
CN_DAYS = {'一': 0, '二': 1, '三': 2, '四': 3, '五': 4, '六': 5, '日': 6, '天': 6}


def date_set(phrase):
    """Accept only explicit, supported date expressions. Never infer a year."""
    phrase = phrase.replace('–', '-').replace('—', '-').replace('至', ' to ')
    found = []
    range_detected = False
    # Explicit Chinese ranges may omit the repeated month/year on the end day.
    pattern = r'(20\d{2})年\s*(\d{1,2})月\s*(\d{1,2})日?\s*(?:to|到|-)\s*(?:(20\d{2})年\s*)?(?:(\d{1,2})月\s*)?(\d{1,2})日'
    for m in re.finditer(pattern,phrase):
        y,mo,day,ey,em,ed=m.groups()
        end_month=int(em or mo)
        end_year=int(ey) if ey else int(y)+(end_month<int(mo))
        found.extend([date(int(y),int(mo),int(day)),date(end_year,end_month,int(ed))])
        range_detected=True
    if not found:
        # 12月5日至2027年1月10日: start year left out, taken only from the explicit end year (never guessed).
        for m in re.finditer(r'(?<![\d年])(\d{1,2})月\s*(\d{1,2})日\s*(?:to|到|-)\s*(20\d{2})年\s*(\d{1,2})月\s*(\d{1,2})日', phrase):
            mo, day, ey, em, ed = map(int, m.groups())
            found.extend([date(ey - (em < mo), mo, day), date(ey, em, ed)])
            range_detected = True
    # 2026.12.05 - 2027.01.10 (dotted ISO order, both years written).
    for m in re.finditer(r'\b(20\d{2})\.(\d{1,2})\.(\d{1,2})\s*-\s*(20\d{2})\.(\d{1,2})\.(\d{1,2})\b', phrase):
        y, mo, day, ey, em, ed = map(int, m.groups())
        found.extend([date(y, mo, day), date(ey, em, ed)])
        range_detected = True
    for m in re.finditer(r'\b(20\d{2})-(\d{1,2})-(\d{1,2})\b', phrase):
        found.append(date(*map(int, m.groups())))
    for m in re.finditer(r'(20\d{2})年\s*(\d{1,2})月\s*(\d{1,2})日?', phrase):
        found.append(date(*map(int, m.groups())))
    months = {name.lower(): i for i, name in enumerate(
        ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'), 1)}
    month_pattern = '(' + '|'.join(months) + ')'
    if not found:
        # Cross-month / cross-year: December 30, 2026 - January 2, 2027; 30 December 2026 to 2 January 2027;
        # December 30 - January 2, 2027 (start year inferred only from the explicit end year).
        mp = month_pattern
        for m in re.finditer(r'\b' + mp + r'\s+(\d{1,2})(?:,?\s+(20\d{2}))?\s*(?:-|to|through|until)\s*' + mp + r'\s+(\d{1,2}),?\s+(20\d{2})\b', phrase, re.I):
            m1, d1, y1, m2, d2, y2 = m.groups()
            sy = int(y1) if y1 else int(y2) - (months[m2.lower()] < months[m1.lower()])
            found = [date(sy, months[m1.lower()], int(d1)), date(int(y2), months[m2.lower()], int(d2))]
            range_detected = True
        for m in re.finditer(r'\b(\d{1,2})\s+' + mp + r'(?:\s+(20\d{2}))?\s*(?:-|to|through|until)\s*(\d{1,2})\s+' + mp + r'\s+(20\d{2})\b', phrase, re.I):
            d1, m1, y1, d2, m2, y2 = m.groups()
            sy = int(y1) if y1 else int(y2) - (months[m2.lower()] < months[m1.lower()])
            found = [date(sy, months[m1.lower()], int(d1)), date(int(y2), months[m2.lower()], int(d2))]
            range_detected = True
    if not found:
        # 28-29 November 2026, 28 November 2026, November 28-29, 2026.
        m = re.search(r'\b(\d{1,2})(?:\s*(?:-|to)\s*(\d{1,2}))?\s+' + month_pattern + r'[, ]+\s*(20\d{2})\b', phrase, re.I)
        if m:
            a, b, mon, year = m.groups()
            found = [date(int(year), months[mon.lower()], int(a))]
            if b:
                found.append(date(int(year), months[mon.lower()], int(b)))
        else:
            m = re.search(r'\b' + month_pattern + r'\s+(\d{1,2})(?:\s*(?:-|to)\s*(\d{1,2}))?[,]?\s+(20\d{2})\b', phrase, re.I)
            if m:
                mon, a, b, year = m.groups()
                found = [date(int(year), months[mon.lower()], int(a))]
                if b:
                    found.append(date(int(year), months[mon.lower()], int(b)))
    if not found and len(set(re.findall(r'\b(20\d{2})\b', phrase))) == 1:
        # Year stated once in the same sentence, e.g. "the 2026 Expo runs from 3 to 5 December".
        year = int(re.search(r'\b(20\d{2})\b', phrase).group(1))
        m = re.search(r'\b(\d{1,2})(?:\s*(?:-|to)\s*(\d{1,2}))?\s+' + month_pattern + r'\b', phrase, re.I) or None
        if m:
            a, b, mon = m.groups()
            found = [date(year, months[mon.lower()], int(a))] + ([date(year, months[mon.lower()], int(b))] if b else [])
        else:
            m = re.search(r'\b' + month_pattern + r'\s+(\d{1,2})(?:\s*(?:-|to)\s*(\d{1,2}))?\b', phrase, re.I)
            if m:
                mon, a, b = m.groups()
                found = [date(year, months[mon.lower()], int(a))] + ([date(year, months[mon.lower()], int(b))] if b else [])
    found = sorted(set(found))
    if not found or len(found) > 2:
        return set()
    # A two-date list is not a continuous date range.
    is_range = bool(re.search(r'\bto\b|\bthrough\b|\buntil\b|\d\s*-\s*(?:\d|[A-Za-z])', phrase, re.I))
    # ISO hyphens alone must not make "date and date" a range.
    cleaned = re.sub(r'20\d{2}-\d{1,2}-\d{1,2}', 'DATE', phrase)
    if 'DATE' in cleaned:
        is_range = bool(re.search(r'DATE\s*(?:-|to|through|until)\s*DATE', cleaned, re.I))
    if len(found) == 2 and (is_range or range_detected):
        if (found[1] - found[0]).days > 370:
            return set()
        return {found[0] + timedelta(days=i) for i in range((found[1] - found[0]).days + 1)}
    return set(found)

def time_ranges(phrase):
    result=[]
    for a,b in re.findall(r'(?<!\d)((?:[01]?\d|2[0-3]):[0-5]\d)\s*(?:-|–|—|to|至|~)\s*((?:[01]?\d|2[0-3]):[0-5]\d)',phrase,re.I):
        result.append((minutes(a.zfill(5)),minutes(b.zfill(5))))
    pattern=r'(上午|下午|晚上|傍晚|早上)?\s*(\d{1,2})[時时](?:\s*(\d{1,2})分)?\s*(?:至|到|–|—|-)\s*(上午|下午|晚上|傍晚|早上)?\s*(\d{1,2})[時时](?:\s*(\d{1,2})分)?'
    for period,a,am,end_period,b,bm in re.findall(pattern,phrase):
        ah,bh=int(a),int(b)
        if period in ('下午','晚上','傍晚') and ah<12:ah+=12
        if (end_period or period) in ('下午','晚上','傍晚') and bh<12:bh+=12
        result.append((ah*60+int(am or 0),bh*60+int(bm or 0)))
    for a,am_,ap,b,bm_,bp in re.findall(r'(?<!\d)(\d{1,2})(?::([0-5]\d))?\s*(am|pm|a\.m\.|p\.m\.)\s*(?:-|–|—|to)\s*(\d{1,2})(?::([0-5]\d))?\s*(am|pm|a\.m\.|p\.m\.)',phrase,re.I):
        h1=int(a)%12+(12 if ap.lower().startswith('p') else 0); h2=int(b)%12+(12 if bp.lower().startswith('p') else 0)
        if (h1*60+int(am_ or 0), h2*60+int(bm_ or 0)) not in result:
            result.append((h1*60+int(am_ or 0), h2*60+int(bm_ or 0)))
    for a,ap,b,bp in re.findall(r'\b(\d{1,2})\s*(am|pm|a\.m\.|p\.m\.)\s*(?:-|–|—|to)\s*(\d{1,2})\s*(am|pm|a\.m\.|p\.m\.)',phrase,re.I):
        result.append(((int(a)%12+(12 if ap.lower().startswith('p') else 0))*60,
                       (int(b)%12+(12 if bp.lower().startswith('p') else 0))*60))
    # Open public places: the source must say outright that there are no hours (never assumed for a venue).
    if re.search(r'no opening hours?\b(?! (?:listed|available|published|given|stated|found|yet))|open 24 hours|open around the clock|24/7|全天(?:候)?開放|全天(?:候)?开放|24小[時时]開放|24小[時时]开放', phrase, re.I):
        result.append((0, 23*60+59))
    return result

def minutes(value):
    if not isinstance(value, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', value):
        return None
    h, m = map(int, value.split(':'))
    return h * 60 + m

def closed_weekdays(phrase):
    """Weekly closures stated explicitly, e.g. 'Closed on Mondays' or '逢星期一休館'."""
    p, out = str(phrase), set()
    for m in re.finditer(r'closed\s+(?:on\s+|every\s+)?((?:(?:mon|tues|wednes|thurs|fri|satur|sun)days?(?:\s*(?:,|and|&)\s*)?)+)', p, re.I):
        for d in re.findall(r'(mon|tues|wednes|thurs|fri|satur|sun)day', m.group(1), re.I):
            out.add(WEEKDAYS[d.lower() + 'day'])
    for m in re.finditer(r'(mon|tues|wednes|thurs|fri|satur|sun)days?\s*(?::|-)?\s*closed', p, re.I):
        out.add(WEEKDAYS[m.group(1).lower() + 'day'])
    for m in re.finditer(r'(?:逢|每)?(?:星期|週|周|礼拜|禮拜)([一二三四五六日天])(?:及(?:星期|週|周)?([一二三四五六日天]))?\s*(?:休館|休馆|閉館|闭馆|休息|關閉|关闭)', p):
        out.update(CN_DAYS[x] for x in m.groups() if x)
    return out


def passage(item, src):
    """Keep evidence near the named item to avoid borrowing dates from other events."""
    source = src.get(str(item.get('source', '')).strip(), {})
    text = source.get('title', '') + ' ' + source.get('text', '')
    name = str(item.get('name', '')).strip()
    if not name:
        return ''
    matches = list(re.finditer(re.escape(name), text, re.I))
    if not matches:
        return ''
    passages = []
    for m in matches[:4]:
        tail = text[m.end():m.end() + 250]
        tail = re.split(r'(?<=[.!?])\s+(?=[A-Z])|[;。！？]', tail, maxsplit=1)[0]
        passages.append(text[m.start():m.end()] + tail)
    return ' '.join(passages)


def event_evidence(event, src, start, end):
    source = src.get(str(event.get('source', '')).strip(), {})
    text = source.get('title', '') + ' ' + source.get('text', '')
    try:
        dates = date_set(text)
        ranges = time_ranges(passage(event, src)) or time_ranges(text)
    except (ValueError, OverflowError):
        return None
    if start not in dates or end not in dates or end < start:
        return None
    if not ranges:
        single = re.search(r'\b(\d{1,2})(?::([0-5]\d))?\s*(am|pm)\b', text, re.I)
        if single and 1 <= int(single.group(1)) <= 12:
            hour = int(single.group(1)) % 12 + (12 if single.group(3).lower() == 'pm' else 0)
            start_time = hour * 60 + int(single.group(2) or 0)
            ranges = [(start_time, start_time)]
    return ranges


def main(plan: str, sources: str, context: str) -> dict:
    ctx = json.loads(context)
    src = {s['id']: s for s in json.loads(sources or '[]')}
    data = parse(plan)
    days = ctx['days']
    cities = ctx['cities']
    first_free = mins(ctx.get('first_day_available_from')) or 9 * 60
    fixes, dropped = [], []

    # Events: real (cited) and running during the trip.
    events = []
    for e in data.get('events', []) or []:
        try:
            a, b = date.fromisoformat(e.get('start', '')), date.fromisoformat(e.get('end') or e.get('start', ''))
        except (TypeError, ValueError):
            dropped.append(f"event {e.get('name')}: no usable dates"); continue
        if not supported(e, src):
            dropped.append(f"event {e.get('name')}: not named by its cited source"); continue
        if b.isoformat() < days[0] or a.isoformat() > days[-1]:
            dropped.append(f"event {e.get('name')}: not running during the trip"); continue
        ranges = event_evidence(e, src, a, b)
        if ranges is None:
            dropped.append(f"event {e.get('name')}: dates not supported by the cited passage")
            continue
        e['start'], e['end'] = a.isoformat(), b.isoformat()
        e['time'] = ''
        if ranges:
            start_time, end_time = ranges[0]
            e['time'] = f'from {hhmm(start_time)}' if start_time == end_time else f'{hhmm(start_time)}-{hhmm(end_time)}'
        e['window'] = list(ranges[0]) if ranges else []
        source = src[str(e['source']).strip()]
        source_text = (source['title'] + ' ' + source['text']).lower()
        if str(e.get('place') or '').lower() not in source_text:
            e['place'] = ''
        if not e.get('tickets') or str(e['tickets']).lower() not in source_text:
            e['tickets'] = 'Check with the organiser'
        events.append(e)
    by_event = {str(e['name']).lower(): e for e in events}

    used, out_days = set(), []
    plan_days = {d.get('date'): d for d in data.get('days', []) or [] if isinstance(d, dict)}
    alternatives = [a for a in data.get('alternatives', []) or [] if isinstance(a, dict)]
    switched = False
    previous_city = cities[0]
    for i, d in enumerate(days):
        pd = plan_days.get(d, {})
        city = pd.get('city') if pd.get('city') in cities else (cities[0] if i < (len(days) + 1) // 2 or len(cities) == 1 else cities[-1])
        if i == 0:
            city = cities[0]
        transfer = city != previous_city
        if transfer and switched:
            city = previous_city
            transfer = False
            fixes.append(f'{d}: kept the second city block contiguous')
        if transfer:
            switched = True
        previous_city = city
        stops = []
        for s in pd.get('stops', []) or []:
            if not isinstance(s, dict):
                continue
            name = str(s.get('name', '')).strip()
            key = name.lower()
            # A multi-night event (a light festival) may be visited on several evenings; places only once.
            if key in by_event:
                key = f'{key}|{d}'
            if not name or key in used:
                if name:
                    dropped.append(f'{d} {name}: already in the plan')
                continue
            if not supported(s, src):
                dropped.append(f'{d} {name}: not named by its cited source'); continue
            if date.fromisoformat(d).weekday() in closed_weekdays(passage(s, src)):
                dropped.append(f'{d} {name}: source states it is closed')
                continue
            ev = by_event.get(name.lower())
            if s.get('kind') == 'event' or ev:
                if not ev:
                    dropped.append(f'{d} {name}: event not in the verified events list'); continue
                if not ev['start'] <= d <= ev['end'] or (ev.get('city') and ev['city'] != city):
                    dropped.append(f'{d} {name}: event not running that day'); continue
                if not ev.get('window'):
                    dropped.append(f'{d} {name}: event time not supported'); continue
            stops.append(dict(s, name=name, kind='event' if ev else s.get('kind') or 'attraction'))
            used.add(key)
        # Fill thin days from the model's alternatives in the same city.
        target = 1 if i == 0 and first_free >= 16 * 60 else 3
        for a in alternatives:
            if len(stops) >= target:
                break
            key = str(a.get('name', '')).strip().lower()
            closed = date.fromisoformat(d).weekday() in closed_weekdays(passage(a, src))
            if key and key not in used and a.get('city', city) == city and supported(a, src) and not closed and a.get('kind') != 'event':
                stops.append(dict(a, time='')); used.add(key)
                fixes.append(f"{d}: added {a.get('name')} from alternatives")
        # Times: night things in the evening, day places in the day, nothing before 08:30 or before arrival.
        free_day = [9 * 60 + 30, 13 * 60 + 30, 15 * 60 + 30, 10 * 60 + 30]
        for s in stops:
            t = mins(s.get('time'))
            # Judge by what the place is (name, venue), not by the prose: a description mentioning
            # "the evening programme" or "neon" should not push a daytime garden walk to 19:30.
            blob = f"{s.get('name')} {s.get('place', '')}"
            is_event = s.get('kind') == 'event'   # event times come from the event's own source; keep them
            night = not is_event and bool(NIGHT.search(blob)) and not DAYTIME.search(str(s.get('name')))
            day_only = not is_event and bool(DAYTIME.search(str(s.get('name'))))
            new = t
            if t is None:
                new = 19 * 60 + 30 if night else None
            elif night and t < 17 * 60:
                new = 19 * 60 + 30
            elif day_only and (t >= 17 * 60 + 30 or t < 9 * 60):
                new = None
            elif t < 8 * 60 + 30:
                new = 9 * 60
            if new is None:
                new = free_day.pop(0) if free_day else 16 * 60
            if transfer and new < 12 * 60 + 30:
                new = 12 * 60 + 30
            if i == 0 and new < first_free:
                new = max(first_free, 19 * 60 if night else first_free)
            if new != t:
                fixes.append(f"{d} {s['name']}: {s.get('time') or 'no time'} -> {hhmm(new)}")
            s['time'] = hhmm(new)
        stops.sort(key=lambda s: mins(s['time']))
        scheduled = []
        for s in stops:
            t = mins(s['time'])
            if scheduled:
                t = max(t, mins(scheduled[-1]['time']) + 75)
            event = by_event.get(s['name'].lower()) if s.get('kind') == 'event' else None
            window = event.get('window') if event else None
            if window:
                t = max(t, window[0])
            if t > 22 * 60 or (window and t > window[1]) or (DAYTIME.search(s['name']) and t >= 17 * 60 + 30):
                dropped.append(f"{d} {s['name']}: no feasible time")
                continue
            s['time'] = hhmm(t)
            scheduled.append(s)
        stops = scheduled
        if i == 0:
            late = [s for s in stops if mins(s['time']) >= first_free]
            for s in stops:
                if s not in late:
                    dropped.append(f"{d} {s['name']}: before arrival")
            stops = late
        meals = {k: pd.get(k) for k in ('lunch', 'dinner') if isinstance(pd.get(k), dict) and supported(pd.get(k), src)}
        out_days.append(dict(date=d, weekday=ctx['weekdays'][d], city=city, theme=str(pd.get('theme') or f'{city} highlights'),
                             transfer=transfer, stops=stops, photo=str(pd.get('photo') or ''), **meals))

    tips = [t for t in data.get('tips', []) or [] if isinstance(t, dict) and t.get('text')][:6]
    itinerary = dict(title=str(data.get('title') or f"{' & '.join(cities)} in {len(days)} days"),
                     summary=str(data.get('summary') or ''), cities=cities, start=days[0], end=days[-1],
                     days=out_days, events=events, tips=tips)

    # Image searches: a hero image, then each day's headline stop.
    queries = [str(data.get('hero_query') or f'{cities[0]} skyline landmark')]
    for d in out_days:
        # Photograph the day's most picture-friendly sight: an outdoor landmark before a museum or market.
        sights = [s for s in d['stops'] if s.get('kind') != 'event']
        head = next((s for s in sights if not re.search(r'museum|market|street|restaurant', s['name'], re.I)),
                    sights[0] if sights else (d['stops'][0] if d['stops'] else None))
        name = str(d.get('photo') or '').strip() or (head['name'] if head else f"{d['city']} landmark")
        d['photo_of'] = name
        queries.append(name if d['city'].lower() in name.lower() else f"{name} {d['city']}")
    jobs = [json.dumps(dict(query=q, search_depth='basic', max_results=3, include_images=True,
                            include_image_descriptions=True), ensure_ascii=False) for q in queries]
    out = dict(itinerary=json.dumps(itinerary, ensure_ascii=False),  # after photo_of is set
               report=json.dumps(dict(fixes=fixes, dropped=dropped), ensure_ascii=False),
               image_jobs=jobs)
    return out

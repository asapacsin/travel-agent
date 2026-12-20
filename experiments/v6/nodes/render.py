import json
from datetime import date
from urllib.parse import urlparse

MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']


def nice(d):
    x = date.fromisoformat(d)
    return f'{x.day} {MONTHS[x.month - 1]}'


def esc(s):
    return str(s or '').replace('|', '/').replace('\n', ' ').strip()


def caption(text):
    text = esc(text)
    if len(text) <= 155:
        return text
    return text[:155].rsplit(' ', 1)[0].rstrip(',.') + '…'


def part(t):
    h = int(str(t)[:2])
    return 'Morning' if h < 12 else 'Afternoon' if h < 17 else 'Evening'


def main(itinerary: str, photos_data: list, sources: str, report: str, diagnostics: str) -> dict:
    it = json.loads(itinerary)
    src = {s['id']: s for s in json.loads(sources or '[]')}
    photos, credits, image_log, used_urls = {}, {}, [], set()
    for p in photos_data or []:
        if not p:
            continue
        k = p['slot']
        if p.get('url') in used_urls and p.get('backup_ok') and p.get('backup_url') not in used_urls:
            p = dict(p, url=p['backup_url'], description=p['backup_description'], ok=True)
        if p.get('url') in used_urls:
            p = dict(p, ok=False, backup_ok=False)
        image_log.append(p)
        if p.get('ok') or p.get('backup_ok'):
            photos[k] = p['url']
            used_urls.add(p['url'])
            credits[k] = str(p.get('description', '')).strip()
    cited = []

    def cite(sid):
        if sid in src and sid not in cited:
            cited.append(sid)

    days = it['days']
    L = [f"# {it['title']}", '',
         f"**{nice(it['start'])} – {nice(it['end'])} {it['end'][:4]} · {' & '.join(it['cities'])} · {len(days)} days**", '']
    if 1 in photos:
        L += [f"![{' & '.join(it['cities'])}]({photos[1]})", ''] + ([f"*Photo: {caption(credits[1])}*", ''] if credits.get(1) else [])
    if it.get('summary'):
        L += [it['summary'], '']

    L += ['## Trip at a glance', '', '| Day | City | Morning | Afternoon | Evening |', '|---|---|---|---|---|']
    for i, d in enumerate(days, 1):
        cols = {'Morning': [], 'Afternoon': [], 'Evening': []}
        for s in d['stops']:
            cols[part(s['time'])].append(esc(s['name']))
        L.append(f"| {d['weekday'][:3]} {nice(d['date'])} | {d['city']} | " +
                 ' | '.join(', '.join(cols[c]) or '—' for c in ('Morning', 'Afternoon', 'Evening')) + ' |')
    L.append('')

    if it.get('events'):
        L += ["## This week's events", '']
        for e in it['events']:
            cite(e.get('source'))
            when = nice(e['start']) if e['start'] == e['end'] else f"{nice(e['start'])} – {nice(e['end'])}"
            if e['start'][:4] != e['end'][:4]:
                when = f"{nice(e['start'])} {e['start'][:4]} – {nice(e['end'])} {e['end'][:4]}"
            bits = [when, e.get('time'), e.get('place'), e.get('city')]
            L.append(f"- **{esc(e['name'])}** — {' · '.join(esc(b) for b in bits if b)}")
            if e.get('tickets'):
                L.append(f"  *Tickets: {esc(e['tickets'])}*")
        L.append('')

    for i, d in enumerate(days, 1):
        L += [f"## Day {i} · {d['weekday']} {nice(d['date'])} · {d['city']}", '', f"*{esc(d['theme'])}*", '']
        if d.get('transfer'):
            L += ['Allow the morning for checkout, the border crossing and luggage. Begin sightseeing after 12:30.', '']
        if (i + 1) in photos and d['stops']:
            L += [f"![{esc(d.get('photo_of') or d['city'])}]({photos[i + 1]})", ''] + ([f"*Photo: {caption(credits[i + 1])}*", ''] if credits.get(i + 1) else [])
        for s in d['stops']:
            cite(s.get('source'))
            tag = ' · Event' if s.get('kind') == 'event' else ''
            L += [f"### {s['time']} · {esc(s['name'])}", '']
            if s.get('place') and s.get('place') != s['name']:
                L += [f"*{esc(s['place'])}{tag}*", '']
            elif tag:
                L += [f"*{tag[3:]}*", '']
            L += [esc(s.get('description')), '']
        meals = [(lbl, d[k]) for lbl, k in (('Lunch', 'lunch'), ('Dinner', 'dinner')) if d.get(k)]
        for lbl, m in meals:
            cite(m.get('source'))
            L.append(f"**{lbl}:** {esc(m.get('name'))}" + (f" — {esc(m.get('note'))}" if m.get('note') else ''))
            L.append('')
        if not d['stops']:
            L += ['Arrive, check in and take it easy tonight.', '']

    if it.get('tips'):
        L += ['## Practical tips', '']
        for t in it['tips']:
            cite(t.get('source'))
            L.append(f"- **{esc(t.get('title'))}:** {esc(t.get('text'))}")
        L.append('')

    if cited:
        L += ['## Sources', '']
        for n, sid in enumerate(cited, 1):
            label = esc(src[sid]['title']) or ('Source from ' + urlparse(src[sid]['url']).netloc)
            L.append(f"{n}. [{label}]({src[sid]['url']})")
        L.append('')

    rep = json.loads(report or '{}')
    rep.update(images=image_log, search=json.loads(diagnostics or '{}'),
               days=len(days), stops=sum(len(d['stops']) for d in days), events=len(it.get('events', [])),
               empty_days=[d['date'] for d in days if not d['stops']], photos=len(photos))
    scheduled_events = {s['name'].lower() for d in days for s in d['stops'] if s.get('kind') == 'event'}
    checks = {
        'every_day_has_stops': not rep['empty_days'],
        'daily_stop_count': all(1 <= len(d['stops']) <= 4 if d.get('late_arrival') else 3 <= len(d['stops']) <= 4 for d in days),
        'photos': len(photos) == len(days) + 1,
        'two_scheduled_events': len(scheduled_events) >= 2,
        'event_details': all(e.get('place') and e.get('time') and e.get('tickets') for e in it.get('events', [])),
        'meals': all((not d.get('lunch_required', True) or d.get('lunch')) and d.get('dinner') for d in days),
        'descriptions': all(s.get('description') for d in days for s in d['stops']),
        'summary': bool(it.get('summary')),
        'practical_tips': bool(it.get('tips')),
    }
    rep['checks'] = checks
    rep['complete'] = all(checks.values())
    return dict(guide='\n'.join(L), report=json.dumps(rep, ensure_ascii=False, indent=1))

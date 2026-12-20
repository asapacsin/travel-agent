import json
import re
from datetime import date

PER_SOURCE = 1400
TOTAL = 60000


def clean(text):
    text = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', text or '')
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'https?://\S+', ' ', text)
    text = re.sub(r'[#*_>|`]+', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def event_details(raw, context):
    """Retain complete date/time/venue blocks from event listings before clipping their text."""
    if not raw:
        return ''
    month = date.fromisoformat(context['start']).strftime('%B')
    year = context['start'][:4]
    sections = re.split(r'(?m)^#{2,6}\s+', raw)
    entries = []
    for section in sections[1:]:
        lines = section.splitlines()
        title = clean(lines[0])
        fields = []
        prose = []
        for line in lines[1:]:
            line = clean(line).lstrip('- ').strip()
            if re.match(r'^(?:date|time|venue|admission|tickets?|location)\s*:', line, re.I):
                fields.append(line)
            elif line:
                prose.append(line)
        dates = next((x for x in fields if x.lower().startswith('date')), '')
        if not dates or month.lower() not in dates.lower() or year not in dates or not any(x.lower().startswith('time') for x in fields):
            continue
        intro = ' '.join(prose)[:290]
        block = ' '.join([title, intro, *fields]).strip()
        entries.append((not bool(re.match(r'Date:\s*Until', dates, re.I)), block))
    entries.sort(key=lambda x: x[0], reverse=True)
    return ' [...] '.join(block for _, block in entries[:3])


def main(context: str, r1: str = '', r2: str = '', r3: str = '', r4: str = '', r5: str = '', r6: str = '',
         r7: str = '', r8: str = '') -> dict:
    ctx = json.loads(context)
    roles = ctx.get('roles', [])
    search_cities = ctx.get('search_cities', [])
    sources, seen, errors, used = [], set(), [], 0
    for i, raw in enumerate([r1, r2, r3, r4, r5, r6, r7, r8]):
        try:
            data = json.loads(raw or '{}')
        except ValueError:
            data = {}
        if not isinstance(data, dict) or 'results' not in data:
            errors.append(f'search {i + 1} returned no results')
            continue
        for r in data.get('results', []):
            url = str(r.get('url') or '')
            if not url or url in seen:
                continue
            seen.add(url)
            body = clean(r.get('content') or '') + ' … ' + clean(r.get('raw_content') or '')
            if i < len(roles) and roles[i] == 'events':
                details = event_details(r.get('raw_content') or '', ctx)
                if details:
                    body = details + ' [...] ' + body
            text = body[:PER_SOURCE]
            if len(text) < 80 or used + len(text) > TOTAL:
                continue
            used += len(text)
            sources.append(dict(id=f'S{len(sources) + 1}', role=roles[i] if i < len(roles) else 'other',
                                city=search_cities[i] if i < len(search_cities) else '',
                                url=url, title=clean(r.get('title') or '')[:160], text=text))
    brief = '\n\n'.join(f"[{s['id']}] ({s['city'] or 'both cities'}, {s['role']}) {s['title']}\n{s['text']}" for s in sources)
    return dict(sources=json.dumps(sources, ensure_ascii=False), brief=brief or '(no search results)',
                diagnostics=json.dumps(dict(sources=len(sources), errors=errors, chars=used)))

import json
import re

PER_SOURCE = 1400
TOTAL = 60000


def clean(text):
    text = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', text or '')
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'https?://\S+', ' ', text)
    text = re.sub(r'[#*_>|`]+', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def main(context: str, r1: str = '', r2: str = '', r3: str = '', r4: str = '', r5: str = '', r6: str = '',
         r7: str = '', r8: str = '') -> dict:
    ctx = json.loads(context)
    roles = ctx.get('roles', [])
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
            text = body[:PER_SOURCE]
            if len(text) < 80 or used + len(text) > TOTAL:
                continue
            used += len(text)
            sources.append(dict(id=f'S{len(sources) + 1}', role=roles[i] if i < len(roles) else 'other',
                                url=url, title=clean(r.get('title') or '')[:160], text=text))
    brief = '\n\n'.join(f"[{s['id']}] ({s['role']}) {s['title']}\n{s['text']}" for s in sources)
    return dict(sources=json.dumps(sources, ensure_ascii=False), brief=brief or '(no search results)',
                diagnostics=json.dumps(dict(sources=len(sources), errors=errors, chars=used)))

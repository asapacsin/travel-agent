def main(body_1: str, body_2: str, body_3: str, body_4: str = '{}', body_5: str = '{}', body_6: str = '{}', body_7: str = '{}') -> dict:
    sources, errors, seen = [], [], set()
    for i, body in enumerate((body_1, body_2, body_3, body_4, body_5, body_6, body_7), 1):
        if i>3 and body=='{}':
            continue
        obj = parse_json(body, {})
        results = obj.get('results') if isinstance(obj, dict) else None
        if not isinstance(results, list):
            errors.append(f'Search {i} failed or returned an invalid response; check API key, quota, and connectivity.')
            continue
        for r in results[:6]:
            if not isinstance(r, dict):
                continue
            url = safe_url(r.get('url'))
            if not url or url in seen:
                continue
            parts = [r.get('content'), r.get('raw_content')]
            text = '\n'.join(x for x in parts if isinstance(x, str) and x.strip()).strip()
            if not text:
                continue
            seen.add(url)
            sources.append(dict(id=f'S{len(sources)+1}', url=url, title=str(r.get('title') or url)[:300], text=text[:10000]))
    # Include JSON overhead and escaping in Dify's 80,000-character string budget.
    per_source = min(10000, 54000 // max(1, len(sources)))
    for s in sources:
        s['text'] = s['text'][:per_source]
    while len(json.dumps(sources, ensure_ascii=False)) > 65000:
        for s in sources:
            s['text'] = s['text'][:max(1, len(s['text']) * 9 // 10)]
    if not sources:
        errors.append('No usable web evidence was retrieved. No itinerary can be verified.')
    return {'sources': json.dumps(sources, ensure_ascii=False), 'search_diagnostics': json.dumps(dict(sources=len(sources), errors=errors))}

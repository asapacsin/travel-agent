def claude_results(msg):
    """Turn a Claude web_search/web_fetch reply into search results. Only page text Anthropic fetched
    and verbatim cited_text are kept as evidence; the model's own wording is never used as a source."""
    pages = {}
    def add(url, title, text):
        if isinstance(url, str) and isinstance(text, str) and text.strip():
            page = pages.setdefault(url, dict(url=url, title=title or url, parts=[]))
            if text.strip() not in page['parts']:
                page['parts'].append(text.strip())
    for block in msg.get('content') or []:
        if not isinstance(block, dict):
            continue
        if block.get('type') == 'web_fetch_tool_result':
            res = block.get('content') or {}
            doc = res.get('content') or {} if isinstance(res, dict) else {}
            src = doc.get('source') or {} if isinstance(doc, dict) else {}
            add(res.get('url') if isinstance(res, dict) else None, doc.get('title') if isinstance(doc, dict) else '', src.get('data') if isinstance(src, dict) else None)
        for c in block.get('citations') or []:
            if isinstance(c, dict):
                add(c.get('url'), c.get('title') or '', c.get('cited_text'))
    if not pages and msg.get('type') != 'message':
        return {}
    return {'results': [dict(url=p['url'], title=p['title'], content='\n'.join(p['parts'])) for p in pages.values()]}


def main(body_1: str, body_2: str, body_3: str, body_4: str = '{}', body_5: str = '{}', body_6: str = '{}', body_7: str = '{}',
         body_8: str = '{}', body_9: str = '{}', body_10: str = '{}', body_11: str = '{}', body_12: str = '{}', context: str = '{}') -> dict:
    ctx = parse_json(context, {})
    roles = ctx.get('roles') or []
    terms = list(ctx.get('required_events') or []) + list(ctx.get('cities') or [])
    bodies = (body_1, body_2, body_3, body_4, body_5, body_6, body_7, body_8, body_9, body_10, body_11, body_12)
    sources, errors, seen = [], [], set()
    for i, body in enumerate(bodies, 1):
        role = roles[i-1] if i-1 < len(roles) else ('events' if i <= 3 else '')
        if not role:
            continue
        obj = parse_json(body, {})
        if isinstance(obj, dict) and isinstance(obj.get('content'), list):
            obj = claude_results(obj)
        results = obj.get('results') if isinstance(obj, dict) else None
        if not isinstance(results, list):
            errors.append(f'Search {i} ({role}) failed or returned an invalid response; check API key, quota, and connectivity.')
            continue
        for r in results[:8]:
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
            sources.append(dict(id=f'S{len(sources)+1}', url=url, title=str(r.get('title') or url)[:300], role=role,
                                text=text[:60000], chars=len(text)))
    # Two output strings keep each within Dify's code-output string limit (80,000 chars incl. escaping).
    groups = {'primary': [s for s in sources if not s['role'].startswith('attractions')],
              'secondary': [s for s in sources if s['role'].startswith('attractions')]}
    retention = []
    for name, group in groups.items():
        budget = min(12000, 52000 // max(1, len(group)))
        for s in group:
            s['text'], method = select_chunks(s['text'], terms, budget)
            retention.append(dict(id=s['id'], role=s['role'], original_chars=s.pop('chars'), kept_chars=len(s['text']), method=method))
        while len(json.dumps(group, ensure_ascii=False)) > 65000:
            for s in group:
                s['text'] = s['text'][:max(1, len(s['text']) * 9 // 10)]
    if not sources:
        errors.append('No usable web evidence was retrieved. No itinerary can be verified.')
    for r in retention:
        r['kept_chars'] = len(next(s['text'] for s in sources if s['id'] == r['id']))
    return {'sources': json.dumps(groups['primary'], ensure_ascii=False),
            'sources_2': json.dumps(groups['secondary'], ensure_ascii=False),
            'search_diagnostics': json.dumps(dict(sources=len(sources), errors=errors, retention=retention), ensure_ascii=False)}

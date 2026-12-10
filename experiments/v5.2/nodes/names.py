def main(text: str) -> dict:
    obj = parse_json(text, {})
    rows = obj.get('candidates') if isinstance(obj, dict) else None
    seen = []
    for r in rows if isinstance(rows, list) else []:
        n = str(r.get('name') or '').strip() if isinstance(r, dict) else ''
        if n and n not in seen:
            seen.append(n)
    return {'names': '\n'.join('- ' + n for n in seen) or '(none)'}

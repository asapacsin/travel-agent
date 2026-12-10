def main(plan: str, body_1: str, body_2: str, body_3: str) -> dict:
    p = json.loads(plan)
    cities = p['context'].get('cities') or [p['context']['city']]
    targets, images, seen, errors, dropped = p['image_targets'], [], set(), [], []
    for i, body in enumerate((body_1, body_2, body_3)):
        if i >= len(targets):
            break
        obj = parse_json(body, {})
        rows = obj.get('images') if isinstance(obj, dict) else None
        if not isinstance(rows, list):
            errors.append(f'Image search {i+1} failed or returned invalid data.')
            continue
        t = targets[i]
        for item in rows[:8]:
            if not isinstance(item, dict):
                continue
            url, desc = safe_url(item.get('url')), item.get('description')
            if not url or not isinstance(desc, str) or not desc.strip() or (t['id'], url) in seen:
                continue
            # Wrong-place and generic stock imagery are rejected before the model sees them.
            wrong = [c for c in OTHER_CITIES if mentions(desc, c) and not any(mentions(c, x) for x in cities)]
            if wrong:
                dropped.append(dict(candidate_id=t['id'], url=url, reason='description places the image in ' + wrong[0]))
                continue
            if any(h in desc.casefold() for h in STOCK_HINTS):
                dropped.append(dict(candidate_id=t['id'], url=url, reason='generic/stock imagery'))
                continue
            seen.add((t['id'], url))
            images.append(dict(id=f'I{len(images)+1}', candidate_id=t['id'], url=url, description=desc[:800]))
    return {'images': json.dumps(images, ensure_ascii=False), 'image_diagnostics': json.dumps(dict(errors=errors, dropped=dropped), ensure_ascii=False)}

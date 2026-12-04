def main(plan: str, body_1: str, body_2: str, body_3: str) -> dict:
    p = json.loads(plan)
    targets, images, seen, errors = p['image_targets'], [], set(), []
    for i, body in enumerate((body_1, body_2, body_3)):
        if i >= len(targets):
            break
        obj = parse_json(body, {})
        rows = obj.get('images') if isinstance(obj, dict) else None
        if not isinstance(rows, list):
            errors.append(f'Image search {i+1} failed or returned invalid data.')
            continue
        for item in rows[:8]:
            if not isinstance(item, dict):
                continue
            url, desc = safe_url(item.get('url')), item.get('description')
            if not url or not isinstance(desc, str) or not desc.strip() or (targets[i]['id'], url) in seen:
                continue
            seen.add((targets[i]['id'], url))
            images.append(dict(id=f'I{len(images)+1}', candidate_id=targets[i]['id'], url=url, description=desc[:800]))
    return {'images': json.dumps(images, ensure_ascii=False), 'image_diagnostics': json.dumps(errors)}

def main(plan: str, images: str, text: str) -> dict:
    p = json.loads(plan)
    im = {x['id']: x for x in json.loads(images)}
    scheduled = {c['id']: c for c in p['scheduled']}
    accepted, used, notes = [], set(), []
    obj = parse_json(text, None)
    selections = obj.get('matches', []) if isinstance(obj, dict) else []
    if not isinstance(obj, dict) or 'matches' not in obj:
        notes.append('Image matching failed or returned invalid JSON; no images accepted.')
    if not isinstance(selections, list):
        selections = []
        notes.append('Image matching returned invalid data; no images accepted.')
    for x in selections[:100]:
        if not isinstance(x, dict) or not isinstance(x.get('image_id'), str) or not isinstance(x.get('candidate_id'), str):
            continue
        a, cid = im.get(x['image_id']), x['candidate_id']
        c = scheduled.get(cid)
        if not a or not c or a['candidate_id'] != cid or any(y['candidate_id'] == cid for y in accepted) or a['url'] in used:
            continue
        # A model-selected ID alone is insufficient: the description must name the stop or its specific venue.
        if not any(norm(s) and (norm(s) in norm(a['description']) or mentions(a['description'], s)) for s in (c['name'], c['venue'])):
            continue
        label = 'venue reference photo' if not c['required_event'] else 'event/venue reference photo (edition and date not proven by the image)'
        accepted.append(dict(candidate_id=cid, image_id=a['id'], url=a['url'], description=a['description'][:300], label=label))
        used.add(a['url'])
    # The matching model sometimes skips stops: fill them from images whose own description names the stop.
    names_stop = lambda a, c: any(norm(s) and (norm(s) in norm(a['description']) or mentions(a['description'], s)) for s in (c['name'], c['venue']))
    for t in p.get('image_targets', []):
        c = scheduled.get(t['id'])
        if not c or any(y['candidate_id'] == c['id'] for y in accepted):
            continue
        a = next((a for a in im.values() if a['candidate_id'] == c['id'] and a['url'] not in used and names_stop(a, c)), None)
        if a:
            label = 'venue reference photo' if not c['required_event'] else 'event/venue reference photo (edition and date not proven by the image)'
            accepted.append(dict(candidate_id=c['id'], image_id=a['id'], url=a['url'], description=a['description'][:300], label=label))
            used.add(a['url'])
    accepted = accepted[:3]
    # Backup per stop (slot i+3 belongs to stop i): another searched image naming the same stop, used if the first URL is blocked.
    backups = []
    for a0 in accepted:
        c = scheduled[a0['candidate_id']]
        alt = next((a for a in im.values() if a['candidate_id'] == c['id'] and a['url'] not in used and any(
            norm(s) and (norm(s) in norm(a['description']) or mentions(a['description'], s)) for s in (c['name'], c['venue']))), None)
        if alt:
            used.add(alt['url'])
            backups.append(dict(a0, image_id=alt['id'], url=alt['url'], description=alt['description'][:300], backup=True))
        else:
            backups.append(dict(a0, backup=True))   # no alternative: re-check the same URL
    out = {'selection': json.dumps(dict(accepted=accepted, backups=backups, notes=notes), ensure_ascii=False)}
    for i in range(3):
        out[f'url_{i+1}'] = accepted[i]['url'] if i < len(accepted) else ''
        out[f'url_{i+4}'] = backups[i]['url'] if i < len(backups) else ''
    return out

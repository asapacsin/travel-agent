import json
import re


def main(job: str, index: int, response: str) -> dict:
    query = json.loads(job)['query']
    try:
        images = json.loads(response or '{}').get('images', []) or []
    except (ValueError, AttributeError):
        images = []
    images = [x if isinstance(x, dict) else dict(url=x, description='') for x in images]
    images = [x for x in images if re.search(r'\.(?:jpe?g|png|webp)(?:$|[?#])', str(x.get('url', '')), re.I)]
    words = [w for w in re.findall(r'[a-z]{4,}', query.lower())
             if w not in ('macau', 'macao', 'zhuhai', 'landmark', 'skyline')]

    def score(image):
        text = (str(image.get('description', '')) + ' ' + str(image.get('url', ''))).lower()
        return (sum(w in text for w in words), 'wikimedia.org' not in text)

    if words:
        images = [image for image in images if score(image)[0] > 0]
    images.sort(key=score, reverse=True)
    best = images[0] if images else {}
    backup = next((x for x in images[1:] if x.get('url') != best.get('url')), {})
    selected = dict(slot=index + 1, query=query, url=best.get('url', ''),
                    description=str(best.get('description', ''))[:200],
                    backup_url=backup.get('url', ''), backup_description=str(backup.get('description', ''))[:200])
    return dict(selected=json.dumps(selected, ensure_ascii=False),
                url=selected['url'] or 'https://example.com/no-image',
                backup=selected['backup_url'] or selected['url'] or 'https://example.com/no-image')

def main(city: str, start_date: str, end_date: str, interests: str) -> dict:
    if not isinstance(city, str) or not city.strip():
        raise ValueError('Destination is required')
    if not all(isinstance(s, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', s) for s in (start_date, end_date)):
        raise ValueError('Use YYYY-MM-DD for both dates')
    try:
        a, b = date.fromisoformat(start_date), date.fromisoformat(end_date)
    except ValueError:
        raise ValueError('Use valid calendar dates in YYYY-MM-DD')
    if b < a or (b - a).days > 6:
        raise ValueError('Use a trip of 1-7 days; end must be on or after start')
    city = city.strip()
    interests = interests.strip() if isinstance(interests, str) else ''
    if len(city) > 200 or len(interests) > 200:
        raise ValueError('City and interests must each be at most 200 characters')
    queries = [
        f'{city} official tourism events calendar {start_date} to {end_date} exhibitions festivals',
        f'{city} cultural bureau events exhibitions {start_date} to {end_date} venues opening hours',
        f'{city} {interests} events attractions {start_date} to {end_date} official organiser opening hours',
    ]
    out = {'context': json.dumps(dict(city=city, start=start_date, end=end_date, interests=interests), ensure_ascii=False)}
    for i, q in enumerate(queries, 1):
        out[f'body_{i}'] = json.dumps(dict(query=q, search_depth='advanced', max_results=6, include_raw_content='markdown', include_images=False))
    return out

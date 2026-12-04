def main(city: str, start_date: str, end_date: str, interests: str, must_visits: str = '') -> dict:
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
    cities = [s.strip() for s in re.split(r'[,;，、]|\band\b',city,flags=re.I) if s.strip()]
    if not 1 <= len(cities) <= 2:
        raise ValueError('Enter one or two destinations, separated by a comma')
    required = [s.strip() for s in re.split(r'[;；\n]',must_visits or '') if s.strip()]
    if len(required) > 2 or any(len(s)>150 for s in required):
        raise ValueError('Enter up to two required events, separated by a semicolon')
    queries = [f'{event} {a.year} 官方 official dates venue opening hours {start_date} to {end_date}' for event in required]
    while len(queries)<2:
        queries.append(f'{city} {interests} official events dates venues {start_date} to {end_date}')
    queries.extend([
        f'{cities[0]} official tourism visitor attractions historic landmarks museums cultural walking route',
        f'{cities[-1]} official tourism visitor attractions historic landmarks museums cultural walking route',
        f'{cities[0]} official tourism parks waterfront heritage villages visitor guide opening hours',
        f'{cities[-1]} official tourism parks waterfront heritage villages visitor guide opening hours',
        f'{city} cultural exhibitions local food attractions official calendar {start_date} to {end_date}',
    ])
    out = {'context': json.dumps(dict(city=city, cities=cities, required_events=required,
        start=start_date, end=end_date, interests=interests), ensure_ascii=False)}
    for i, q in enumerate(queries, 1):
        out[f'body_{i}'] = json.dumps(dict(query=q, search_depth='advanced', max_results=6, include_raw_content='markdown', include_images=False))
    return out

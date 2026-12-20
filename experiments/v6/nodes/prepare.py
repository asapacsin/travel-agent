import json
import re
from datetime import date, timedelta

SEARCHES = 8
WEEKDAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']


def resolve_dates(request, start_date, end_date, client_date):
    today = date.fromisoformat(client_date) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', client_date or '') else date.today()
    text = (request or '').lower()
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', start_date or ''):
        start = date.fromisoformat(start_date)
    else:
        start = today
        m = re.search(r'(?:this|next)\s+(' + '|'.join(WEEKDAYS) + ')', text)
        if m:
            ahead = (WEEKDAYS.index(m.group(1)) - today.weekday()) % 7
            start = today + timedelta(days=ahead + (7 if text[m.start():].startswith('next') and ahead == 0 else 0))
        elif 'tomorrow' in text:
            start = today + timedelta(days=1)
        elif 'next week' in text:
            start = today + timedelta(days=7 - today.weekday())
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', end_date or ''):
        end = date.fromisoformat(end_date)
    else:
        n = 7
        m = re.search(r'(\d+)\s*(?:-|\s)?days?', text)
        if m:
            n = int(m.group(1))
        elif 'weekend' in text:
            n = 2
        elif re.search(r'two weeks|2 weeks|fortnight', text):
            n = 14
        end = start + timedelta(days=max(1, n) - 1)
    if end < start:
        end = start
    if (end - start).days >= 14:
        raise ValueError('Please request up to fourteen days per guide.')
    return start, end, today


def main(request: str = '', cities: str = '', start_date: str = '', end_date: str = '', interests: str = '',
         client_date: str = '', client_time: str = '') -> dict:
    city_list = [c.strip() for c in re.split(r'[,;/、，]| and ', cities or '') if c.strip()][:2] or ['Macau']
    start, end, today = resolve_dates(request, start_date, end_date, client_date)
    days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
    when = f'{start.strftime("%B %Y")}' if start.month == end.month else f'{start.strftime("%B")} {end.strftime("%B %Y")}'
    span = f'{start.isoformat()} to {end.isoformat()}'
    queries = []
    for c in city_list:
        queries.append(f'{c} events festivals exhibitions concerts {span} dates venue tickets')
        queries.append(f'{c} top attractions museums temples old streets parks opening hours')
        queries.append(f'{c} best local food streets markets restaurants where to eat')
    if len(city_list) == 2:
        queries.append(f'{city_list[0]} {city_list[1]} border crossing transport travel tips {when}')
        queries.append(f'{city_list[0]} {city_list[1]} what\'s on this week {when} official tourism events')
    else:
        queries.append(f'{city_list[0]} travel tips transport money weather {when}')
        queries.append(f'{city_list[0]} night views evening activities light shows night markets')
    if len(city_list) == 1:
        c = city_list[0]
        queries += [f'{c} official tourism museums cultural heritage closing days',
                    f'{c} waterfront walks scenic parks visitor information',
                    f'{c} {span} festival exhibition programme official schedule']
    queries = queries[:SEARCHES]
    roles = ['events', 'attractions', 'food'] * len(city_list) + ['tips', 'events']
    search_cities = [c for c in city_list for _ in range(3)] + (['', ''] if len(city_list) == 2 else [city_list[0]] * 5)
    if len(city_list) == 1:
        roles += ['attractions', 'attractions', 'events']
    arrival = ''
    if client_time and re.fullmatch(r'\d{1,2}:\d{2}', client_time) and start == today:
        h, m = map(int, client_time.split(':'))
        t = h * 60 + m + 60
        arrival = f'{min(t, 23 * 60) // 60:02d}:{min(t, 23 * 60) % 60:02d}'
    context = dict(request=request, cities=city_list, start=days[0], end=days[-1], days=days,
                   weekdays={d: WEEKDAYS[date.fromisoformat(d).weekday()].title() for d in days},
                   interests=interests or 'culture, local food, sights', client_date=today.isoformat(),
                   first_day_available_from=arrival or '09:00', roles=roles[:SEARCHES], search_cities=search_cities)
    out = {'context': json.dumps(context, ensure_ascii=False)}
    for i, q in enumerate(queries, 1):
        out[f'body_{i}'] = json.dumps(dict(query=q, search_depth='advanced', max_results=6, include_raw_content=True,
                                           include_images=False), ensure_ascii=False)
    return out

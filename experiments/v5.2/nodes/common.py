import json
import re
import html
from datetime import date, timedelta
from urllib.parse import urlparse, quote


def norm(value):
    return re.sub(r'[^\w]+', ' ', str(value).casefold()).strip()


def parse_json(value, fallback):
    if not isinstance(value, str):
        return fallback
    try:
        return json.loads(re.sub(r'^```(?:json)?\s*|\s*```$', '', value.strip(), flags=re.I))
    except (ValueError, TypeError):
        return fallback


def safe_url(value):
    if not isinstance(value, str) or len(value) > 2048 or any(ord(c) < 33 for c in value):
        return ''
    try:
        p = urlparse(value)
        if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
            return ''
        if p.hostname in ('localhost', '127.0.0.1', '::1'):
            return ''
        return quote(value, safe=':/?=&%#@+;,~!$*-._')
    except ValueError:
        return ''


def md(value):
    value = html.escape(str(value).replace('\n', ' ').replace('\r', ' '))
    return re.sub(r'([\\`*_{}\[\]()#!|>])', r'\\\1', value)


def date_set(phrase):
    """Accept only explicit, supported date expressions. Never infer a year."""
    phrase = phrase.replace('–', '-').replace('—', '-').replace('至', ' to ')
    found = []
    range_detected = False
    # Explicit Chinese ranges may omit the repeated month/year on the end day.
    pattern = r'(20\d{2})年\s*(\d{1,2})月\s*(\d{1,2})日?\s*(?:to|到|-)\s*(?:(20\d{2})年\s*)?(?:(\d{1,2})月\s*)?(\d{1,2})日'
    for m in re.finditer(pattern,phrase):
        y,mo,day,ey,em,ed=m.groups()
        end_month=int(em or mo)
        end_year=int(ey) if ey else int(y)+(end_month<int(mo))
        found.extend([date(int(y),int(mo),int(day)),date(end_year,end_month,int(ed))])
        range_detected=True
    for m in re.finditer(r'\b(20\d{2})-(\d{1,2})-(\d{1,2})\b', phrase):
        found.append(date(*map(int, m.groups())))
    for m in re.finditer(r'(20\d{2})年\s*(\d{1,2})月\s*(\d{1,2})日?', phrase):
        found.append(date(*map(int, m.groups())))
    months = {name.lower(): i for i, name in enumerate(
        ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'), 1)}
    month_pattern = '(' + '|'.join(months) + ')'
    if not found:
        # 28-29 November 2026, 28 November 2026, November 28-29, 2026.
        m = re.search(r'\b(\d{1,2})(?:\s*(?:-|to)\s*(\d{1,2}))?\s+' + month_pattern + r'[, ]+\s*(20\d{2})\b', phrase, re.I)
        if m:
            a, b, mon, year = m.groups()
            found = [date(int(year), months[mon.lower()], int(a))]
            if b:
                found.append(date(int(year), months[mon.lower()], int(b)))
        else:
            m = re.search(r'\b' + month_pattern + r'\s+(\d{1,2})(?:\s*(?:-|to)\s*(\d{1,2}))?[,]?\s+(20\d{2})\b', phrase, re.I)
            if m:
                mon, a, b, year = m.groups()
                found = [date(int(year), months[mon.lower()], int(a))]
                if b:
                    found.append(date(int(year), months[mon.lower()], int(b)))
    found = sorted(set(found))
    if not found or len(found) > 2:
        return set()
    # A two-date list is not a continuous date range.
    is_range = bool(re.search(r'\bto\b|\bthrough\b|\buntil\b|\d\s*-\s*(?:\d|[A-Za-z])', phrase, re.I))
    # ISO hyphens alone must not make "date and date" a range.
    cleaned = re.sub(r'20\d{2}-\d{1,2}-\d{1,2}', 'DATE', phrase)
    if 'DATE' in cleaned:
        is_range = bool(re.search(r'DATE\s*(?:-|to|through|until)\s*DATE', cleaned, re.I))
    if len(found) == 2 and (is_range or range_detected):
        if (found[1] - found[0]).days > 370:
            return set()
        return {found[0] + timedelta(days=i) for i in range((found[1] - found[0]).days + 1)}
    return set(found)


def time_ranges(phrase):
    result=[]
    for a,b in re.findall(r'((?:[01]\d|2[0-3]):[0-5]\d)\s*(?:-|–|—|to|至|~)\s*((?:[01]\d|2[0-3]):[0-5]\d)',phrase,re.I):
        result.append((minutes(a),minutes(b)))
    pattern=r'(上午|下午|晚上|傍晚|早上)?\s*(\d{1,2})[時时](?:\s*(\d{1,2})分)?\s*(?:至|到|–|—|-)\s*(上午|下午|晚上|傍晚|早上)?\s*(\d{1,2})[時时](?:\s*(\d{1,2})分)?'
    for period,a,am,end_period,b,bm in re.findall(pattern,phrase):
        ah,bh=int(a),int(b)
        if period in ('下午','晚上','傍晚') and ah<12:ah+=12
        if (end_period or period) in ('下午','晚上','傍晚') and bh<12:bh+=12
        result.append((ah*60+int(am or 0),bh*60+int(bm or 0)))
    for a,ap,b,bp in re.findall(r'\b(\d{1,2})\s*(am|pm|a\.m\.|p\.m\.)\s*(?:-|–|—|to)\s*(\d{1,2})\s*(am|pm|a\.m\.|p\.m\.)',phrase,re.I):
        result.append(((int(a)%12+(12 if ap.lower().startswith('p') else 0))*60,
                       (int(b)%12+(12 if bp.lower().startswith('p') else 0))*60))
    return result


def minutes(value):
    if not isinstance(value, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', value):
        return None
    h, m = map(int, value.split(':'))
    return h * 60 + m

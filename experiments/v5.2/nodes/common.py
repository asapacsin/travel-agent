import json
import re
import html
from datetime import date, timedelta
from urllib.parse import urlparse, quote


def norm(value):
    return re.sub(r'[^\w]+', ' ', str(value).casefold()).strip()


def coverage(part, whole):
    """Share of part's word tokens that occur in whole (CJK counted per character)."""
    stem = lambda t: t[:-1] if len(t) > 3 and t.endswith('s') and not t.endswith('ss') else t   # temples -> temple
    toks = lambda v: [stem(t) for t in re.findall(r'[\u4e00-\u9fff]|[^\W_\u4e00-\u9fff]+', norm(v))]
    a, b = toks(part), set(toks(whole))
    return sum(t in b for t in a) / len(a) if a else 0.0


def ground(quote, source, max_len=800, threshold=0.8):
    """Return the real source passage a quoted excerpt came from, or '' if none covers it.
    Models often paraphrase 'exact' excerpts; we keep only text that is really in the source."""
    quote = str(quote or '').strip()
    if not norm(quote):
        return ''
    if norm(quote) in norm(source):
        return quote
    segs = [x.strip() for x in re.split(r'(?<!\bSt\.)(?<!\bMt\.)(?<!\bDr\.)(?<=[.!?\u3002\uff01\uff1f])\s+|\n+', str(source)) if x.strip()]
    best, best_cov = '', 0.0
    for i in range(len(segs)):
        win = ''
        for j in range(i, min(i + 3, len(segs))):
            win = (win + ' ' + segs[j]).strip()
            if len(win) > max_len:
                break
            cov = coverage(quote, win)
            if cov > best_cov or (cov == best_cov and best and len(win) < len(best)):
                best, best_cov = win, cov
    return best if best_cov >= threshold else ''


def name_passage(name, venue, source, max_len=600):
    """Real source sentence that best names this place (used when a model quote cannot be matched)."""
    segs = [x.strip() for x in re.split(r'(?<!\bSt\.)(?<!\bMt\.)(?<!\bDr\.)(?<=[.!?\u3002\uff01\uff1f])\s+|\n+|\s…\s|\s\|\s', str(source)) if x.strip()]
    best, score = '', 0.0
    for seg in segs:
        if len(seg) < 20 or len(seg) > max_len:
            continue
        sc = coverage(name, seg) + 0.5 * coverage(venue, seg)
        if sc > score:
            best, score = seg, sc
    return best if best and coverage(name, best) >= 0.75 else ''


def source_venue(source):
    """A specific named place in the source (e.g. 'Macao Science Center', '南灣湖水上活動中心'), or ''."""
    m = re.search(r"\b((?:[A-Z][\w'\u2019-]*\s+){1,4}(?:Center|Centre|Square|Park|Lake|Tower|Museum|Hall|Plaza|Gardens?|Pier|Fortress|Temple|Theatre|Theater|Expo|Stadium))\b", str(source))
    if m:
        return m.group(1).strip()
    m = re.search(r'([\u4e00-\u9fff]{2,12}(?:中心|廣場|广场|公園|公园|塔|博物館|博物馆|會展|会展))', str(source))
    return m.group(1) if m else ''


def date_passage(name, source, claimed):
    """Real source sentence that names the event and proves every claimed date, or ''."""
    segs = [x.strip() for x in re.split(r'(?<!\bSt\.)(?<!\bMt\.)(?<!\bDr\.)(?<=[.!?\u3002\uff01\uff1f])\s+|\n+|\s…\s|\s\|\s|:\s', str(source)) if x.strip()]
    for seg in segs:
        if 20 <= len(seg) <= 800 and coverage(name, seg) >= 0.5 and claimed and claimed <= date_set(seg):
            return seg
    return ''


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
    value = html.escape(str(value).replace('\n', ' ').replace('\r', ' '), quote=False)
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
    if not found:
        # 12月5日至2027年1月10日: start year left out, taken only from the explicit end year (never guessed).
        for m in re.finditer(r'(?<![\d年])(\d{1,2})月\s*(\d{1,2})日\s*(?:to|到|-)\s*(20\d{2})年\s*(\d{1,2})月\s*(\d{1,2})日', phrase):
            mo, day, ey, em, ed = map(int, m.groups())
            found.extend([date(ey - (em < mo), mo, day), date(ey, em, ed)])
            range_detected = True
    # 2026.12.05 - 2027.01.10 (dotted ISO order, both years written).
    for m in re.finditer(r'\b(20\d{2})\.(\d{1,2})\.(\d{1,2})\s*-\s*(20\d{2})\.(\d{1,2})\.(\d{1,2})\b', phrase):
        y, mo, day, ey, em, ed = map(int, m.groups())
        found.extend([date(y, mo, day), date(ey, em, ed)])
        range_detected = True
    for m in re.finditer(r'\b(20\d{2})-(\d{1,2})-(\d{1,2})\b', phrase):
        found.append(date(*map(int, m.groups())))
    for m in re.finditer(r'(20\d{2})年\s*(\d{1,2})月\s*(\d{1,2})日?', phrase):
        found.append(date(*map(int, m.groups())))
    months = {name.lower(): i for i, name in enumerate(
        ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'), 1)}
    month_pattern = '(' + '|'.join(months) + ')'
    if not found:
        # Cross-month / cross-year: December 30, 2026 - January 2, 2027; 30 December 2026 to 2 January 2027;
        # December 30 - January 2, 2027 (start year inferred only from the explicit end year).
        mp = month_pattern
        for m in re.finditer(r'\b' + mp + r'\s+(\d{1,2})(?:,?\s+(20\d{2}))?\s*(?:-|to|through|until)\s*' + mp + r'\s+(\d{1,2}),?\s+(20\d{2})\b', phrase, re.I):
            m1, d1, y1, m2, d2, y2 = m.groups()
            sy = int(y1) if y1 else int(y2) - (months[m2.lower()] < months[m1.lower()])
            found = [date(sy, months[m1.lower()], int(d1)), date(int(y2), months[m2.lower()], int(d2))]
            range_detected = True
        for m in re.finditer(r'\b(\d{1,2})\s+' + mp + r'(?:\s+(20\d{2}))?\s*(?:-|to|through|until)\s*(\d{1,2})\s+' + mp + r'\s+(20\d{2})\b', phrase, re.I):
            d1, m1, y1, d2, m2, y2 = m.groups()
            sy = int(y1) if y1 else int(y2) - (months[m2.lower()] < months[m1.lower()])
            found = [date(sy, months[m1.lower()], int(d1)), date(int(y2), months[m2.lower()], int(d2))]
            range_detected = True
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
    if not found and len(set(re.findall(r'\b(20\d{2})\b', phrase))) == 1:
        # Year stated once in the same sentence, e.g. "the 2026 Expo runs from 3 to 5 December".
        year = int(re.search(r'\b(20\d{2})\b', phrase).group(1))
        m = re.search(r'\b(\d{1,2})(?:\s*(?:-|to)\s*(\d{1,2}))?\s+' + month_pattern + r'\b', phrase, re.I) or None
        if m:
            a, b, mon = m.groups()
            found = [date(year, months[mon.lower()], int(a))] + ([date(year, months[mon.lower()], int(b))] if b else [])
        else:
            m = re.search(r'\b' + month_pattern + r'\s+(\d{1,2})(?:\s*(?:-|to)\s*(\d{1,2}))?\b', phrase, re.I)
            if m:
                mon, a, b = m.groups()
                found = [date(year, months[mon.lower()], int(a))] + ([date(year, months[mon.lower()], int(b))] if b else [])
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
    for a,b in re.findall(r'(?<!\d)((?:[01]?\d|2[0-3]):[0-5]\d)\s*(?:-|–|—|to|至|~)\s*((?:[01]?\d|2[0-3]):[0-5]\d)',phrase,re.I):
        result.append((minutes(a.zfill(5)),minutes(b.zfill(5))))
    pattern=r'(上午|下午|晚上|傍晚|早上)?\s*(\d{1,2})[時时](?:\s*(\d{1,2})分)?\s*(?:至|到|–|—|-)\s*(上午|下午|晚上|傍晚|早上)?\s*(\d{1,2})[時时](?:\s*(\d{1,2})分)?'
    for period,a,am,end_period,b,bm in re.findall(pattern,phrase):
        ah,bh=int(a),int(b)
        if period in ('下午','晚上','傍晚') and ah<12:ah+=12
        if (end_period or period) in ('下午','晚上','傍晚') and bh<12:bh+=12
        result.append((ah*60+int(am or 0),bh*60+int(bm or 0)))
    for a,am_,ap,b,bm_,bp in re.findall(r'(?<!\d)(\d{1,2})(?::([0-5]\d))?\s*(am|pm|a\.m\.|p\.m\.)\s*(?:-|–|—|to)\s*(\d{1,2})(?::([0-5]\d))?\s*(am|pm|a\.m\.|p\.m\.)',phrase,re.I):
        h1=int(a)%12+(12 if ap.lower().startswith('p') else 0); h2=int(b)%12+(12 if bp.lower().startswith('p') else 0)
        if (h1*60+int(am_ or 0), h2*60+int(bm_ or 0)) not in result:
            result.append((h1*60+int(am_ or 0), h2*60+int(bm_ or 0)))
    for a,ap,b,bp in re.findall(r'\b(\d{1,2})\s*(am|pm|a\.m\.|p\.m\.)\s*(?:-|–|—|to)\s*(\d{1,2})\s*(am|pm|a\.m\.|p\.m\.)',phrase,re.I):
        result.append(((int(a)%12+(12 if ap.lower().startswith('p') else 0))*60,
                       (int(b)%12+(12 if bp.lower().startswith('p') else 0))*60))
    # Open public places: the source must say outright that there are no hours (never assumed for a venue).
    if re.search(r'no opening hours?\b(?! (?:listed|available|published|given|stated|found|yet))|open 24 hours|open around the clock|24/7|全天(?:候)?開放|全天(?:候)?开放|24小[時时]開放|24小[時时]开放', phrase, re.I):
        result.append((0, 23*60+59))
    return result


def minutes(value):
    if not isinstance(value, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', value):
        return None
    h, m = map(int, value.split(':'))
    return h * 60 + m


def start_pattern(hhmm):
    """Regex for a start time written as 18:00 / 6pm / 6 p.m. / 6:00 PM (24-hour HH:MM input)."""
    h, m = map(int, hhmm.split(':'))
    h12, suffix = (h % 12 or 12), ('p' if h >= 12 else 'a')
    clock = rf'0?{h}:{m:02d}(?!\d)'
    ampm = rf'{h12}(?::{m:02d})?' if m == 0 else rf'{h12}:{m:02d}'
    return rf'(?:{clock}|{ampm}\s*{suffix}\.?\s*m\b\.?)'


# Traditional -> simplified mapping for characters that occur in the benchmark identities.
T2S = str.maketrans('門國際節覽會館術藝廣場島廟歷東來華灣臺台這週燈夜澳區藍電聯臨關車馬傳統灣橋線', '门国际节览会馆术艺广场岛庙历东来华湾台台这周灯夜澳区蓝电联临关车马传统湾桥线')

# Explicit identity map. Keys are canonical names; values are accepted aliases in any script.
IDENTITY = {
    'Macau': ['Macau', 'Macao', '澳門', '澳门'],
    'Zhuhai': ['Zhuhai', '珠海'],
    'Hong Kong': ['Hong Kong', '香港'],
    '澳門國際光影節': ['澳門國際光影節', '澳門光影節', 'Macao International Light Festival', 'Macau International Light Festival',
                 'Macao Light Festival', 'Macau Light Festival', 'Light Up Macao', '澳门国际光影节', '澳门光影节'],
    # AIE has no verified expansion; only the literal acronym is accepted until an organiser source confirms aliases.
    'AIE': ['AIE'],
    '中国航展': ['中国航展', '中國航展', '中国国际航空航天博览会', 'Airshow China',
               'China International Aviation and Aerospace Exhibition', 'China International Aviation & Aerospace Exhibition'],
    'Macao Science Center': ['Macao Science Center', 'Macau Science Center', '澳門科學館', '澳门科学馆'],
    'Lovers’ Road': ['Lovers’ Road', "Lovers' Road", "Lover's Road", 'Lovers Road', '情侣路', '情侶路'],
    '媽閣站': ['媽閣站', '妈阁站', 'Barra Station', 'Barra LRT Station'],
    '暖冬市集': ['暖冬市集', 'Warm Winter Market', 'Barra Winter Market'],
}
# Other cities whose names in a photo description indicate the wrong place.
OTHER_CITIES = ['Hong Kong', '香港', 'Shenzhen', '深圳', 'Guangzhou', '广州', '廣州', 'Taipei', '台北', '臺北', 'Tainan', '台南',
    'Xiamen', '厦门', 'Singapore', 'Shanghai', '上海', 'Beijing', '北京', 'Penghu', '澎湖', 'Lisbon']
EVENING_HINTS = ['光影', '燈光', '灯光', 'light festival', 'night market', 'night show', '夜', 'illumination', 'projection mapping', 'fireworks']
STOCK_HINTS = ['stock photo', 'couple', 'wedding', 'romantic couple', 'clipart', 'illustration', 'vector']


def norm_id(value):
    return ' ' + norm(str(value).translate(T2S)) + ' '


def aliases(name):
    n = norm_id(name)
    for key, group in IDENTITY.items():
        if any(norm_id(a) == n for a in group):
            return [norm_id(a) for a in group]
    return [n]


def mentions(text, name):
    """True when text names the identity, using whole-token matching for Latin aliases."""
    t = norm_id(text)
    for a in aliases(name):
        core = a.strip()
        if not core:
            continue
        if re.fullmatch(r'[a-z0-9 ]+', core):
            if a in t:
                return True
        elif core.replace(' ', '') in t.replace(' ', ''):
            return True
    return False


def is_evening(text):
    t = str(text).casefold()
    return any(h in t for h in EVENING_HINTS)


WEEKDAYS = {'monday': 0, 'tuesday': 1, 'wednesday': 2, 'thursday': 3, 'friday': 4, 'saturday': 5, 'sunday': 6}
CN_DAYS = {'一': 0, '二': 1, '三': 2, '四': 3, '五': 4, '六': 5, '日': 6, '天': 6}


def closed_weekdays(phrase):
    """Weekly closures stated explicitly, e.g. 'Closed on Mondays' or '逢星期一休館'."""
    p, out = str(phrase), set()
    for m in re.finditer(r'closed\s+(?:on\s+|every\s+)?((?:(?:mon|tues|wednes|thurs|fri|satur|sun)days?(?:\s*(?:,|and|&)\s*)?)+)', p, re.I):
        for d in re.findall(r'(mon|tues|wednes|thurs|fri|satur|sun)day', m.group(1), re.I):
            out.add(WEEKDAYS[d.lower() + 'day'])
    for m in re.finditer(r'(mon|tues|wednes|thurs|fri|satur|sun)days?\s*(?::|-)?\s*closed', p, re.I):
        out.add(WEEKDAYS[m.group(1).lower() + 'day'])
    for m in re.finditer(r'(?:逢|每)?(?:星期|週|周|礼拜|禮拜)([一二三四五六日天])(?:及(?:星期|週|周)?([一二三四五六日天]))?\s*(?:休館|休馆|閉館|闭馆|休息|關閉|关闭)', p):
        out.update(CN_DAYS[x] for x in m.groups() if x)
    return out


DATE_HINT = re.compile(r'20\d{2}|\d{1,2}月\d{1,2}日|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d', re.I)
TIME_HINT = re.compile(r'\d{1,2}:\d{2}|\d{1,2}\s*(?:am|pm)|[時时]|opening hours|開放時間|开放时间', re.I)


def select_chunks(text, terms, budget):
    """Requirement-aware retention: keep the lead plus the highest-value passages anywhere in the page."""
    text = str(text)
    if len(text) <= budget:
        return text, 'full'
    parts = [x.strip() for x in re.split(r'\n+|(?<=[。！？!?])', text) if x.strip()]
    scored = []
    for i, part in enumerate(parts):
        s = 0
        for term in terms:
            if mentions(part, term):
                s += 5
        s += 3 if DATE_HINT.search(part) else 0
        s += 2 if TIME_HINT.search(part) else 0
        s += 1 if closed_weekdays(part) else 0
        scored.append((s, i, part[:1200]))
    keep, used = {0}, len(scored[0][2]) if scored else 0
    for s, i, part in sorted(scored, key=lambda x: (-x[0], x[1])):
        if i in keep or s <= 0:
            continue
        if used + len(part) + 3 > budget:
            continue
        keep.add(i)
        used += len(part) + 3
    out = ' … '.join(scored[i][2] for i in sorted(keep))
    return out[:budget], 'selected'

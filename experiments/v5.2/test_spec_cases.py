from pathlib import Path
"""Semantic regression cases required by SPEC.md section 10.

All model responses here are deterministic fixtures. Passing these checks shows that the workflow's own code
enforces the spec's rules. It is not live acceptance (SPEC L3/L4).
"""
import copy
import json
import unittest
from datetime import date

from build import build
from simulate import run, code, ROOT

APP = build()
WEEK = dict(city='Zhuhai, Macau', start_date='2026-12-05', end_date='2026-12-11',
            interests='AI and technology, culture, local food', must_visits='AIE; 澳門國際光影節')
CTX = dict(city='Zhuhai, Macau', cities=['Zhuhai', 'Macau'], required_events=['AIE', '澳門國際光影節'],
           start='2026-12-05', end='2026-12-11', interests='culture')


def attraction(city, i, extra=''):
    name, venue = f'{city} Heritage Sight {i}', f'{city} Heritage Sight {i} Hall'
    ev = f'{name} at {venue} offers galleries, a guided walk and local history displays for visitors.{extra}'
    url = f'https://tourism.fixture/{city.lower()}/{i}'
    return dict(_url=url, name=name, venue=venue, city=city, kind='attraction', evidence=ev, duration_minutes=90), \
        dict(url=url, title=f'{name} | {city} official tourism', content=ev)


def aie(day_start='2026-12-05', day_end='2026-12-07', city='Zhuhai'):
    url = 'https://organiser.fixture/aie-2026'
    ev = f'AIE 2026 at Fixture Convention Centre presents AI products, robotics demonstrations and talks for visitors in {city}.'
    de = f'AIE 2026 runs {day_start} to {day_end}.' if day_start != day_end else f'AIE 2026 runs on {day_start}.'
    te = 'AIE 2026 exhibition hall hours 10:00-17:00.'
    row = dict(_url=url, name='AIE 2026', venue='Fixture Convention Centre', city=city, kind='event', required_event='AIE',
               start=day_start, end=day_end, date_evidence=de, evidence=ev, time_evidence=te,
               opening_time='10:00', closing_time='17:00', duration_minutes=180, visit_date=day_start, visit_time='10:00')
    return row, dict(url=url, title='AIE 2026 official site', content=f'{ev} {de} {te}')


def light(hours=True, simplified=False):
    name = '澳门国际光影节 2026' if simplified else '澳門國際光影節 2026'
    url = 'https://gov.fixture/light-2026'
    ev = f'{name} 於 Fixture Square 舉行，以光影投影及燈光裝置點亮澳門城區，供市民及旅客欣賞。'
    de = f'{name} 日期：2026年12月5日至2026年12月31日'
    te = f'{name} 每晚 19:00-22:00 亮燈' if hours else ''
    row = dict(_url=url, name=name, venue='Fixture Square', city='Macau', kind='event', required_event='澳門國際光影節',
               start='2026-12-05', end='2026-12-11', date_evidence=de, evidence=ev, duration_minutes=90)
    if hours:
        row.update(time_evidence=te, opening_time='19:00', closing_time='22:00', visit_time='19:00')
    return row, dict(url=url, title=f'{name} 澳門 Macao official release', content=' '.join(x for x in (ev, de, te) if x))


def week_scenario(n_attr=12, with_light=True, light_hours=True, aie_args=()):
    rows, results = [], []
    for item in ([aie(*aie_args)] + ([light(light_hours)] if with_light else [])):
        rows.append(item[0]); results.append(item[1])
    for city in ('Zhuhai', 'Macau'):
        for i in range(1, n_attr + 1):
            r, s = attraction(city, i)
            rows.append(r); results.append(s)
    bodies = [{'results': results[i::10]} for i in range(10)]
    images = {'images': [dict(url=f'https://img.fixture/{k}.jpg', description=f'{r["name"]} at {r["venue"]}') for k, r in enumerate(rows)]}
    return dict(candidates=rows, search_bodies=bodies, image_body=images, images_by_query=True)


def overlaps(sched):
    by = {}
    for c in sched:
        h, m = map(int, c['visit_time'].split(':'))
        by.setdefault(c['visit_date'], []).append((h*60+m, h*60+m+c['duration_minutes']))
    return any(a[1] > b[0] for g in by.values() for a, b in zip(sorted(g), sorted(g)[1:]))


def plan_direct(rows, ctx=CTX):
    srcs, out = [], []
    for i, (r, s) in enumerate(rows, 1):
        srcs.append(dict(id=f'S{i}', url=s['url'], title=s['title'], text=s['content'], role='events'))
        r = dict(r); r.pop('_url', None); r['source_id'] = f'S{i}'; out.append(r)
    return json.loads(code(APP, 'plan', text=json.dumps({'candidates': out}, ensure_ascii=False),
                           sources=json.dumps(srcs, ensure_ascii=False), context=json.dumps(ctx, ensure_ascii=False))['plan'])


class SpecRegressionChecks(unittest.TestCase):
    def test_from_now_resolves_seven_days_and_distinct_discovery_queries(self):
        result = code(APP, 'prepare', city='Macau, Zhuhai', start_date='', end_date='',
                      interests='AI longevity events', request='one week from now with real events',
                      client_date='2026-12-10', client_time='17:25')
        ctx = json.loads(result['context'])
        self.assertEqual((ctx['start'],ctx['end']), ('2026-12-10','2026-12-16'))
        self.assertEqual(len(ctx['queries']), len(set(ctx['queries'])))
        self.assertEqual(ctx['event_target'],2)

    def test_sold_out_tickets_are_flagged(self):
        row, src = light()
        note = '澳門國際光影節 2026 導賞團門票已售罄。'
        row = dict(row, admission=note); src = dict(src, content=src['content'] + ' ' + note)
        p = plan_direct([(row, src)] + [attraction(c,i) for c in ('Zhuhai','Macau') for i in range(10)],
                        dict(CTX, required_events=['澳門國際光影節']))
        stop = next(c for c in p['scheduled'] if c['required_event'])
        self.assertTrue(stop['notes'].startswith('TICKETS REPORTED UNAVAILABLE'))
        self.assertTrue(any('reported unavailable' in w for w in p['warnings']))

    def test_light_festival_date_forms_and_open_hours(self):
        import sys; sys.path.insert(0, str(Path(__file__).resolve().parent/'nodes'))
        from common import date_set, time_ranges
        for t in ('2026澳門國際光影節（12月5日至2027年1月10日）', '2026.12.05 — 2027.01.10'):
            d = date_set(t)
            self.assertEqual((min(d).isoformat(), max(d).isoformat()), ('2026-12-05', '2027-01-10'), t)
        self.assertEqual(date_set('12月5日至1月10日'), set())  # no year anywhere: never guessed
        self.assertIn((0, 1439), time_ranges("There is no gate, no ticket booth, no opening hour on Lovers' Road."))
        self.assertNotIn((0, 1439), time_ranges('Opening hours not listed; check before going.'))

    def test_replay_week_1210_is_complete_with_both_events(self):
        import subprocess, sys
        r = subprocess.run([sys.executable, 'replay_week_1210.py'], cwd=Path(__file__).resolve().parent, capture_output=True, text=True, timeout=600)
        self.assertIn("'complete': True", r.stdout, r.stdout + r.stderr)
        self.assertIn("'events': 2", r.stdout)

    def test_events_cannot_stand_in_for_attractions(self):
        render_for = lambda p: json.loads(code(APP, 'render', plan=json.dumps(p), selection='{"accepted":[]}')['quality_report'])
        rows = [aie('2026-12-05','2026-12-11'), light()] + [attraction(c,i) for c in ('Zhuhai','Macau') for i in range(2)]
        q = render_for(plan_direct(rows))
        self.assertFalse(q['attractions_met'])
        self.assertFalse(q['coverage_met'])
        self.assertTrue(any(w.startswith('Attraction target not met') for w in q['warnings']))
        full = render_for(plan_direct([aie('2026-12-05','2026-12-05'), light()] + [attraction(c,i) for c in ('Zhuhai','Macau') for i in range(12)]))
        self.assertTrue(full['attractions_met'], full['warnings'])
        self.assertGreaterEqual(min(full['attractions_by_city'].values()), 8)

    def test_today_never_gets_a_past_morning_slot(self):
        ctx = dict(CTX, client_date='2026-12-05', client_time='17:25')
        p = plan_direct([aie('2026-12-05','2026-12-05'),light()] + [attraction(c,i) for c in ('Zhuhai','Macau') for i in range(10)],ctx)
        for c in p['scheduled']:
            if c['visit_date']=='2026-12-05':
                h,m=map(int,c['visit_time'].split(':'))
                self.assertGreaterEqual(h*60+m,18*60+25)
        self.assertTrue(p['target_notes'])
        self.assertNotEqual(p['required_status']['AIE']['status'],'scheduled')

    def test_missing_clock_reserves_today_for_arrival(self):
        p = plan_direct([attraction(c,i) for c in ('Zhuhai','Macau') for i in range(10)],
                        dict(CTX,required_events=[],client_date='2026-12-05'))
        self.assertFalse(any(c['visit_date']=='2026-12-05' for c in p['scheduled']))
        self.assertEqual(p['target_by_day']['2026-12-05'],0)

    def test_bilingual_and_possessive_image_names(self):
        # Reproduce the two matches incorrectly rejected by the December 10 live run.
        for name,desc in [('中国国际航空航天博览会','China International Aviation & Aerospace Exhibition at Zhuhai'),
                          ('Lovers’ Road',"Fisher Girl on the Lover's Road in Zhuhai"),
                          ('Macao Science Center','Macau Science Center waterfront')]:
            p=dict(scheduled=[dict(id='C1',name=name,venue=name,required_event='')])
            images=[dict(id='I1',candidate_id='C1',url='https://images.fixture/a.jpg',description=desc)]
            selected=code(APP,'select',plan=json.dumps(p),images=json.dumps(images),
                          text='{"matches":[{"candidate_id":"C1","image_id":"I1"}]}')
            self.assertEqual(len(json.loads(selected['selection'])['accepted']),1,name)

    @classmethod
    def setUpClass(cls):
        cls.out, cls.trace = run(APP, week_scenario(), WEEK)
        cls.r = json.loads(cls.out['quality_report'])
        (ROOT/'reports').mkdir(exist_ok=True)
        (ROOT/'reports/benchmark-simulated-itinerary.md').write_text(
            '> SIMULATED BENCHMARK — deterministic fixture sources and model responses; not live travel advice and not SPEC L3/L4 acceptance.\n\n'
            + cls.out['text'], encoding='utf-8')
        (ROOT/'reports/benchmark-simulated-quality.json').write_text(json.dumps(cls.r, ensure_ascii=False, indent=2), encoding='utf-8')

    def test_benchmark_week_meets_semantic_targets(self):
        r = self.r
        self.assertTrue(r['requirements_met'] and r['coverage_met'] and r['visual_target_met'] and r['complete'], r['warnings'])
        self.assertEqual(r['cities_covered'], ['Macau', 'Zhuhai'])
        self.assertEqual(len(r['stops_by_day']), 7)
        self.assertGreaterEqual(r['scheduled'], r['target_stops'])  # evening events come on top
        self.assertEqual(r['target_stops'], 20)            # 6 x 3 + transfer day 2, reported as deviation
        self.assertEqual(len(r['target_deviations']), 1)
        self.assertGreaterEqual(r['matched_image_urls'], 3)
        self.assertIn('Status: **COMPLETE**', self.out['text'])

    def test_benchmark_schedule_is_feasible(self):
        # The same candidate set through the plan node directly, to inspect exact times.
        p = plan_direct([aie(), light()] + [attraction(c, i) for c in ('Zhuhai', 'Macau') for i in range(1, 13)])
        self.assertFalse(overlaps(p['scheduled']))
        for c in p['scheduled']:
            self.assertEqual(p['city_days'][c['visit_date']], c['city'])
        transfer = p['transfer']['date']
        self.assertTrue(all(c['visit_time'] >= '13:00' for c in p['scheduled'] if c['visit_date'] == transfer))
        a = next(c for c in p['scheduled'] if c['required_event'] == 'AIE')
        self.assertTrue('2026-12-05' <= a['visit_date'] <= '2026-12-07')
        l = next(c for c in p['scheduled'] if c['required_event'] == '澳門國際光影節')
        self.assertGreaterEqual(l['visit_time'], '19:00')
        self.assertEqual(p['city_days'][l['visit_date']], 'Macau')
        self.assertEqual(p['city_days'], self.r['city_days'])

    def test_required_event_missing_despite_many_attractions(self):
        out, _ = run(APP, week_scenario(n_attr=14, with_light=False), WEEK)
        r = json.loads(out['quality_report'])
        self.assertGreaterEqual(r['scheduled'], 19)
        self.assertFalse(r['requirements_met'])
        self.assertFalse(r['complete'])
        self.assertFalse(r['visual_target_met'])
        self.assertEqual(r['required_event_status']['澳門國際光影節']['status'], 'requested')
        self.assertIn('NOT scheduled', out['text'])
        self.assertIn('PARTIAL', out['text'])
        self.assertNotIn('Status: **COMPLETE**', out['text'])

    def test_aie_only_on_first_day_drives_city_order(self):
        p = plan_direct([aie('2026-12-05', '2026-12-05', 'Macau'), light()] + [attraction(c, i) for c in ('Zhuhai', 'Macau') for i in range(1, 13)])
        a = next(c for c in p['scheduled'] if c['required_event'] == 'AIE')
        self.assertEqual(a['visit_date'], '2026-12-05')
        self.assertEqual(p['city_days']['2026-12-05'], 'Macau')
        self.assertEqual(p['required_status']['AIE']['status'], 'scheduled')

    def test_evening_festival_without_hours_is_not_guessed(self):
        p = plan_direct([aie(), light(hours=False)] + [attraction('Macau', i) for i in range(1, 4)])
        st = p['required_status']['澳門國際光影節']
        self.assertEqual(st['status'], 'evidence-verified')
        self.assertTrue(any('evening' in x for x in st['reasons']))
        self.assertFalse(any(c['required_event'] == '澳門國際光影節' for c in p['scheduled']))

    def test_scripts_and_aliases_both_cities(self):
        p = plan_direct([aie(), light(simplified=True)])
        self.assertEqual(p['required_status']['澳門國際光影節']['status'], 'scheduled')

    def test_similar_event_in_other_city_rejected(self):
        row, src = light()
        row = dict(row, name='台北光影節 2026', evidence=row['evidence'].replace('澳門國際光影節', '台北光影節').replace('澳門', '台北'),
                   date_evidence=row['date_evidence'].replace('澳門國際光影節', '台北光影節'),
                   time_evidence=row['time_evidence'].replace('澳門國際光影節', '台北光影節'))
        src = dict(src, title='台北光影節 2026 Taipei', content=' '.join((row['evidence'], row['date_evidence'], row['time_evidence'])))
        p = plan_direct([(row, src)])
        self.assertEqual(p['candidates'], [])
        self.assertNotEqual(p['required_status']['澳門國際光影節']['status'], 'scheduled')

    def test_wrong_city_and_stock_images_rejected(self):
        p = plan_direct([attraction('Macau', 1)], dict(CTX, required_events=[]))
        t = p['scheduled'][0]
        body = json.dumps({'images': [
            dict(url='https://img.fixture/a.jpg', description=f'{t["name"]} A-Ma Temple, Taipei'),
            dict(url='https://img.fixture/b.jpg', description=f'{t["name"]} romantic couple stock photo'),
            dict(url='https://img.fixture/c.jpg', description=f'{t["name"]} at {t["venue"]} facade')]})
        out = code(APP, 'images', plan=json.dumps(p, ensure_ascii=False), body_1=body, body_2='{}', body_3='{}')
        self.assertEqual([x['url'] for x in json.loads(out['images'])], ['https://img.fixture/c.jpg'])
        self.assertEqual(len(json.loads(out['image_diagnostics'])['dropped']), 2)

    def test_known_museum_closure(self):
        r, s = attraction('Macau', 1, ' Closed on Mondays.')
        p = plan_direct([(r, s)], dict(CTX, required_events=[], cities=['Macau'], city='Macau'))
        c = p['candidates'][0]
        self.assertNotIn('2026-12-07', c['allowed'])                     # 2026-12-07 is a Monday
        self.assertTrue(all(date.fromisoformat(x['visit_date']).weekday() != 0 for x in p['scheduled']))

    def test_new_year_ranges(self):
        ctx = dict(CTX, start='2026-12-30', end='2027-01-03', required_events=[], cities=['Macau'], city='Macau')
        for de in ('Fixture Fair 2026 runs December 30, 2026 - January 2, 2027.', 'Fixture Fair 2026 日期：2026年12月30日至1月2日'):
            with self.subTest(de=de):
                url = 'https://gov.fixture/fair'
                ev = 'Fixture Fair 2026 at Fixture Plaza brings craft stalls and performances for visitors.'
                row = dict(name='Fixture Fair 2026', venue='Fixture Plaza', city='Macau', kind='event', start='2026-12-30', end='2027-01-02',
                           date_evidence=de, evidence=ev)
                p = plan_direct([(row, dict(url=url, title='Fixture Fair', content=ev + ' ' + de))], ctx)
                self.assertEqual(p['candidates'][0]['allowed'], ['2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02'])

    def test_separate_recurring_dates_not_bridged(self):
        ev = 'Fixture Night 2026 at Fixture Plaza brings craft stalls and performances for visitors.'
        de = 'Fixture Night 2026 runs on 2026-12-05 and 2026-12-07.'
        row = dict(name='Fixture Night 2026', venue='Fixture Plaza', city='Macau', kind='event', start='2026-12-05', end='2026-12-07',
                   date_evidence=de, evidence=ev)
        p = plan_direct([(row, dict(url='https://x.fixture/n', title='n', content=ev + ' ' + de))], dict(CTX, required_events=[]))
        self.assertEqual(p['candidates'], [])

    def test_required_fact_at_end_of_long_page_is_retained(self):
        filler = 'General visitor information paragraph without dates. ' * 900
        fact = '澳門國際光影節 2026 日期：2026年12月5日至2026年12月31日，每晚 19:00-22:00。'
        bodies = {f'body_{i}': json.dumps({'results': [dict(url=f'https://p.fixture/{i}/{j}', title='t', content='lead',
                  raw_content=filler + ('\n' + fact if (i, j) == (3, 0) else '')) for j in range(6)]}, ensure_ascii=False) for i in range(1, 11)}
        ctx = code(APP, 'prepare', **WEEK)['context']
        out = code(APP, 'normalize', context=ctx, **bodies)
        self.assertIn(fact, out['sources'] + out['sources_2'])
        d = json.loads(out['search_diagnostics'])
        self.assertTrue(all(len(out[k]) <= 65000 for k in ('sources', 'sources_2')))
        self.assertTrue(any(x['method'] == 'selected' for x in d['retention']))

    def test_unavailable_photos_keep_text_plan(self):
        out, _ = run(APP, dict(week_scenario(), broken_images='all'), WEEK)
        r = json.loads(out['quality_report'])
        self.assertEqual(r['matched_image_urls'], 0)
        self.assertTrue(r['image_checks'] and not any(c['accessible'] for c in r['image_checks']))
        self.assertFalse(r['visual_target_met'])
        self.assertTrue(r['requirements_met'])
        self.assertGreaterEqual(r['scheduled'], 19)
        self.assertNotIn('![', out['text'])

    def test_non_image_content_rejected(self):
        sc = week_scenario()
        sc['html_images'] = [f'https://img.fixture/{k}.jpg' for k in range(40)]
        out, _ = run(APP, sc, WEEK)
        self.assertEqual(json.loads(out['quality_report'])['matched_image_urls'], 0)

    def test_partial_search_failure_is_reported(self):
        sc = week_scenario()
        sc['search_bodies'] = sc['search_bodies'][:9] + ['{"error":"search_request_failed"}']
        out, _ = run(APP, sc, WEEK)
        r = json.loads(out['quality_report'])
        self.assertTrue(any('failed' in w for w in r['warnings']))
        self.assertTrue(r['execution_succeeded'])
        self.assertFalse(r['complete'] and r['scheduled'] < r['target_stops'])

    def test_cross_border_transfer_is_not_a_30_minute_hop(self):
        p = plan_direct([aie(), light()] + [attraction(c, i) for c in ('Zhuhai', 'Macau') for i in range(1, 13)])
        cities_per_day = {}
        for c in p['scheduled']:
            cities_per_day.setdefault(c['visit_date'], set()).add(c['city'])
        self.assertTrue(all(len(v) == 1 for v in cities_per_day.values()))
        self.assertIsNotNone(p['transfer'])
        self.assertIn('not a verified live travel time', p['transfer']['basis'])

    def test_natural_language_request_resolves_dates(self):
        out = code(APP, 'prepare', city='Zhuhai, Macau', start_date='', end_date='', interests='culture', must_visits='AIE; 澳門國際光影節',
                   request='Starting this Saturday, travel for one week across Zhuhai and Macau, and attend AIE and 光影節.', client_date='2026-12-04')
        ctx = json.loads(out['context'])
        self.assertEqual((ctx['start'], ctx['end']), ('2026-12-05', '2026-12-11'))
        self.assertIn('2026-12-04', ctx['resolution_note'])
        self.assertEqual(sum(r.startswith('required:') for r in ctx['roles']), 4)

    def test_duplicate_place_under_two_names(self):
        r1, s1 = attraction('Macau', 1)
        r2 = dict(r1, name='Old Sight', evidence=r1['evidence'].replace(r1['name'], 'Old Sight'))
        s2 = dict(s1, url='https://tourism.fixture/dup', content=r2['evidence'])
        p = plan_direct([(r1, s1), (r2, s2)], dict(CTX, required_events=[]))
        self.assertEqual(len(p['candidates']), 1)

    def test_size_limit_never_drops_silently(self):
        big = [attraction(c, i, ' ' + 'Extra visitor detail. ' * 20) for c in ('Zhuhai', 'Macau') for i in range(1, 40)]
        p = plan_direct([aie(), light()] + big)
        names = {c['name'] for c in p['candidates']}
        missing = {r['name'] for r, _ in big} - names
        if missing:
            self.assertTrue(any('Output size limit' in w for w in p['warnings']))
        self.assertEqual(p['required_status']['AIE']['status'], 'scheduled')

    def test_advisories_outside_trip_dates_ignored(self):
        srcs = [dict(id='S1', url='https://gov.fixture/a', title='a', role='advisory',
                     text='Special traffic arrangements for the half marathon on 2026-11-15 with road closure. '
                          'Road closure for Macao marathon on 2026-12-06 from 05:00. '
                          '2026-12-11 road closure arrangements on Fanling Highway.')]
        p = json.loads(code(APP, 'plan', text='{"candidates":[]}', sources=json.dumps(srcs), context=json.dumps(CTX))['plan'])
        self.assertEqual(len(p['advisories']), 1)
        self.assertIn('2026-12-06', p['advisories'][0]['excerpt'])

    def test_searches_are_trip_specific_and_distinct(self):
        for kw in (dict(city='Tokyo', start_date='2026-12-30', end_date='2027-01-03', interests='art'),
                   dict(WEEK)):
            q = json.loads(code(APP, 'prepare', **kw)['context'])['queries']
            self.assertEqual(len(q), len(set(q)))
            if kw['city'] == 'Tokyo':
                self.assertFalse([x for x in q if any(w in x for w in ('Macau', 'Macao', 'Zhuhai', 'mlm.com.mo'))])

    def test_one_digit_hours_and_chinese_names_parse(self):
        ns = {}
        exec(open(ROOT / 'nodes/common.py', encoding='utf-8').read(), ns)
        self.assertEqual(ns['time_ranges']('Mount Fortress opens daily 7:00-19:00'), [(420, 1140)])
        self.assertEqual(ns['time_ranges']('111:00-12:00'), [])
        self.assertEqual(ns['coverage']('澳門國際光影節', '2026澳門國際光影節展期為'), 1.0)


if __name__ == '__main__':
    unittest.main(verbosity=2)

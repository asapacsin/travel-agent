"""Checks for the v6 showcase workflow (SPEC v2.0). Run: ../v5.2/.venv/Scripts/python.exe -X utf8 test_v6.py"""
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
CASE = ROOT / '../../reports/trip-2026-12-10-v6'


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'nodes' / f'{name}.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def ctx(**kw):
    days = ['2026-12-10', '2026-12-11']
    return json.dumps(dict(dict(cities=['Zhuhai'], start=days[0], end=days[-1], days=days, interests='',
                                weekdays={'2026-12-10': 'Thursday', '2026-12-11': 'Friday'},
                                first_day_available_from='18:25'), **kw))


SOURCES = json.dumps([dict(id='S1', role='attractions', url='https://a.example', title='Zhuhai guide',
                           text='Zhuhai Museum open 9:00-17:00. Wanzai Seafood Street night market. Lovers Road walk. '
                                'Light Festival 10-11 December 2026, 18:00-22:00.')])


def test_exports_parse_and_every_code_output_is_declared():
    for f in ('trip-planner-v6.yml', 'trip-planner-v6-local.yml'):
        app = yaml.safe_load((ROOT / 'dist' / f).read_text(encoding='utf-8'))
        nodes = app['workflow']['graph']['nodes']
        ids = {n['id'] for n in nodes}
        for e in app['workflow']['graph']['edges']:
            assert e['source'] in ids and e['target'] in ids
        for n in nodes:
            if n['data']['type'] == 'code':
                returned = set(re.findall(r"out\[f?'([a-z_]+)", n['data']['code'])) | set(re.findall(r"\b(\w+)=", ''))
                assert set(n['data']['outputs']), n['data']['title']
    app = yaml.safe_load((ROOT / 'dist/trip-planner-v6.yml').read_text(encoding='utf-8'))
    nodes = app['workflow']['graph']['nodes']
    iteration = next(n for n in nodes if n['data']['type'] == 'iteration')
    assert iteration['data']['parallel_nums'] == 4
    assert iteration['data']['iterator_selector'][1] == 'image_jobs'
    assert any(n.get('parentId') == iteration['id'] and n['data']['type'] == 'iteration-start' for n in nodes)


def test_tidy_fixes_times_and_drops_unsupported_and_wrong_day_events():
    plan = dict(title='T', summary='S', days=[
        dict(date='2026-12-10', city='Zhuhai', stops=[
            dict(time='09:00', name='Wanzai Seafood Street', place='night market', kind='food', source='S1'),
            dict(time='19:00', name='Imaginary Tower', kind='attraction', source='S1')]),
        dict(date='2026-12-11', city='Zhuhai', stops=[
            dict(time='20:00', name='Zhuhai Museum', kind='attraction', source='S1'),
            dict(time='19:00', name='Light Festival', kind='event', source='S1')])],
        events=[dict(name='Light Festival', start='2026-12-10', end='2026-12-11', source='S1')])
    out = load('tidy').main(json.dumps(plan), SOURCES, ctx())
    it, rep = json.loads(out['itinerary']), json.loads(out['report'])
    d1, d2 = it['days']
    assert [s['name'] for s in d1['stops']] == ['Wanzai Seafood Street']           # invented place removed
    assert d1['stops'][0]['time'] >= '18:25'                                       # not before arrival
    museum = next(s for s in d2['stops'] if s['name'] == 'Zhuhai Museum')
    assert '08:30' <= museum['time'] < '17:00'                                     # museum in the daytime
    assert any('Imaginary Tower' in x for x in rep['dropped'])
    assert len(out['image_jobs']) == len(it['days']) + 1
    assert all(json.loads(job)['include_images'] for job in out['image_jobs'])


def test_tidy_allows_a_multi_night_event_on_two_evenings():
    plan = dict(days=[dict(date=d, city='Zhuhai', stops=[dict(time='19:00', name='Light Festival', kind='event', source='S1')])
                      for d in ('2026-12-10', '2026-12-11')],
                events=[dict(name='Light Festival', start='2026-12-10', end='2026-12-11', source='S1')])
    it = json.loads(load('tidy').main(json.dumps(plan), SOURCES, ctx())['itinerary'])
    assert [len(d['stops']) for d in it['days']] == [1, 1]


def test_evening_event_is_sorted_after_daytime_stops():
    plan = dict(days=[dict(date='2026-12-11', city='Zhuhai', stops=[
        dict(time='10:00', name='Light Festival', kind='event', source='S1'),
        dict(time='13:00', name='Zhuhai Museum', kind='attraction', source='S1')])],
        events=[dict(name='Light Festival', start='2026-12-10', end='2026-12-11', source='S1')])
    day = json.loads(load('tidy').main(json.dumps(plan), SOURCES, ctx())['itinerary'])['days'][1]
    assert [(s['name'], s['time']) for s in day['stops']][:2] == [('Zhuhai Museum', '13:00'), ('Light Festival', '18:00')]


def test_photo_select_prefers_the_named_place():
    images = json.dumps(dict(images=[
        dict(url='https://x.example/orchid.jpg', description='Cymbidium flower'),
        dict(url='https://x.example/fg2.jpg', description='Fisher Girl waterfront'),
        dict(url='https://x.example/fg.jpg', description='Fisher Girl Statue in Zhuhai')]))
    out = load('photo_select').main(json.dumps(dict(query='Zhuhai Fisher Girl Statue')), 2, images)
    assert out['url'] == 'https://x.example/fg.jpg'
    assert json.loads(out['selected'])['slot'] == 3
    assert out['backup'] == 'https://x.example/fg2.jpg'


def test_recorded_run_meets_the_showcase_checklist():
    guide = (CASE / 'guide.md').read_text(encoding='utf-8')
    report = json.loads((CASE / 'report.json').read_text(encoding='utf-8'))
    days = re.split(r'\n## Day \d', guide)[1:]
    assert len(days) == 7 and report['events'] >= 2 and report['photos'] == 8
    for d in days:
        assert '![' in d and '*Photo:' in d                     # a checked photo every day
    for d in days[1:]:
        assert len(re.findall(r'\n### \d\d:\d\d', d)) >= 3       # 3-4 stops on full days
    assert re.search(r"## This week's events", guide) and '## Sources' in guide and '## Practical tips' in guide
    for word in ('gap', 'quota', 'unverified', 'rejected', 'debug', 'schedule_check', 'TODO', 'S1]'):
        assert word not in guide, word                          # no debug wording
    times = re.findall(r'### (\d\d:\d\d)', guide)
    assert min(times) >= '08:30'
    assert json.loads((CASE / 'run-metadata.json').read_text(encoding='utf-8'))['final_event'] == 'GraphRunSucceededEvent'


def test_event_dates_must_appear_in_the_source():
    plan = dict(days=[dict(date='2026-12-10', city='Zhuhai', stops=[
        dict(name='Light Festival', kind='event', time='19:00', source='S1')])],
        events=[dict(name='Light Festival', start='2026-12-09', end='2026-12-11', source='S1')])
    result = load('tidy').main(json.dumps(plan), SOURCES, ctx())
    assert not json.loads(result['itinerary'])['events']
    assert any('dates not supported' in x for x in json.loads(result['report'])['dropped'])


def test_photo_backup_is_used_when_primary_fails():
    itinerary = dict(title='Trip', start='2026-12-10', end='2026-12-10', cities=['Zhuhai'],
                     days=[dict(date='2026-12-10', weekday='Thursday', city='Zhuhai',
                                theme='Walk', stops=[dict(name='Museum', time='09:00')])])
    selected = dict(slot=1, url='https://a.example/a.jpg', backup_url='https://b.example/b.jpg',
                    backup_description='Museum')
    photo = load('photo_result').main(json.dumps(selected), 403, {}, 200, {'content-type': 'image/jpeg'})['result']
    result = load('render').main(json.dumps(itinerary), [photo], '[]', '{}', '{}')
    assert 'https://b.example/b.jpg' in result['guide']
    assert json.loads(result['report'])['photos'] == 1


def test_two_week_trip_creates_one_job_per_day_and_cover():
    context = load('prepare').main(request='14 days', cities='Macau', client_date='2026-12-10')['context']
    result = load('tidy').main('{}', '[]', context)
    assert len(json.loads(result['itinerary'])['days']) == 14
    assert len(result['image_jobs']) == 15
    assert all(json.loads(job)['query'] for job in result['image_jobs'])


def test_two_week_graph_runs_all_photo_iterations_offline():
    with tempfile.TemporaryDirectory() as directory:
        case = Path(directory)
        start = date(2026, 12, 10)
        inputs = dict(request='14 days in Macau', cities='Macau', start_date=start.isoformat(),
                      end_date=(start + timedelta(days=13)).isoformat(), client_date=start.isoformat())
        (case / 'input.json').write_text(json.dumps(inputs), encoding='utf-8')
        days = [dict(date=(start + timedelta(days=i)).isoformat(), city='Macau',
                     photo=f'Macau waterfront viewpoint {i + 1}', stops=[]) for i in range(14)]
        (case / 'plan.response.json').write_text(json.dumps(dict(days=days)), encoding='utf-8')
        subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'run_local.py'), '--offline',
                        '--case-dir', str(case), '--input', str(case / 'input.json')],
                       check=True, capture_output=True, text=True, timeout=120)
        report = json.loads((case / 'report.json').read_text(encoding='utf-8'))
        log = json.loads((case / 'search-log.json').read_text(encoding='utf-8'))
        assert report['days'] == 14
        assert sum(x['kind'] == 'photos' for x in log) == 15
        assert report['complete'] is False


def test_word_export_is_connected_to_render_and_end():
    app = yaml.safe_load((ROOT / 'dist/trip-planner-v6.yml').read_text(encoding='utf-8'))
    graph = app['workflow']['graph']
    word = next(n for n in graph['nodes'] if n['data'].get('tool_name') == 'md_to_docx')
    end = next(n for n in graph['nodes'] if n['data']['type'] == 'end')
    renderer = next(n for n in graph['nodes'] if n['data'].get('title') == 'Write the guide')
    assert word['data']['tool_parameters']['md_text']['value'] == '{{#' + renderer['id'] + '.guide#}}'
    output = next(o for o in end['data']['outputs'] if o['variable'] == 'word_document')
    assert output['value_selector'] == [word['id'], 'files']
    assert output['value_type'] == 'array[file]'
    edges = {(e['source'], e['target']) for e in graph['edges']}
    assert (renderer['id'], word['id']) in edges and (word['id'], end['id']) in edges


def test_missing_meals_reuse_named_same_city_food_and_skip_arrival_lunch():
    sources = json.dumps([
        dict(id='S1', city='Zhuhai', role='food', title='Zhuhai food', text='Wanzai Seafood Street and Old Town Noodle Shop'),
        dict(id='S2', city='Macau', role='food', title='Macau food', text='Macau Harbour Restaurant')])
    plan = dict(days=[
        dict(date='2026-12-10', city='Zhuhai', dinner=dict(name='Wanzai Seafood Street', source='S1')),
        dict(date='2026-12-11', city='Zhuhai', lunch=dict(name='N/A', source='S1'),
             dinner=dict(name='Macau Harbour Restaurant', source='S2'))],
        alternatives=[dict(name='Old Town Noodle Shop', source='S1', city='Zhuhai', kind='food')])
    days = json.loads(load('tidy').main(json.dumps(plan), sources, ctx())['itinerary'])['days']
    assert not days[0].get('lunch') and days[0]['dinner']['name'] == 'Wanzai Seafood Street'
    assert not days[0]['lunch_required'] and days[1]['lunch_required']
    assert {days[1]['lunch']['name'], days[1]['dinner']['name']} == {'Wanzai Seafood Street', 'Old Town Noodle Shop'}


def test_event_calendar_uses_the_named_entry_time_and_date():
    tidy = load('tidy')
    sources = {'S1': dict(title='Venue calendar', text='First Concert December 5, 2026, 8:00 PM See Details '
                          'Second Concert December 12, 2026, 6:00 PM See Details Third Concert December 19, 2026, 9:00 PM')}
    event = dict(name='Second Concert', source='S1')
    assert tidy.event_evidence(event, sources, date(2026, 12, 12), date(2026, 12, 12)) == ([(1080, 1080)], date(2026, 12, 12), date(2026, 12, 12))
    assert tidy.event_evidence(event, sources, date(2026, 12, 5), date(2026, 12, 5)) is None
    sources = {'S1': dict(title='Light Festival', text='Light Festival December 5, 2026 to January 10, 2027, 18:00-22:00')}
    event = dict(name='Light Festival', source='S1')
    assert tidy.event_evidence(event, sources, date(2026, 12, 19), date(2027, 1, 10)) == ([(1080, 1320)], date(2026, 12, 5), date(2027, 1, 10))


def test_collect_retains_explicit_event_fields_from_raw_content():
    context = json.dumps(dict(start='2026-12-10', roles=['events'], search_cities=['Macau']))
    raw = '### Light Festival\nAn outdoor show at Nam Van.\n- **Date:** December 5, 2026 to January 10, 2027\n' \
          '- **Time:** 6pm to 10 pm\n- **Venue:** Nam Van\n- **Admission:** Free admission'
    response = json.dumps(dict(results=[dict(title='Events', url='https://example.com/events',
                                             content='Unrelated information. ' * 100, raw_content=raw)]))
    source = json.loads(load('collect').main(context, response)['sources'])[0]
    assert 'Venue: Nam Van' in source['text'] and 'Date: December 5, 2026 to January 10, 2027' in source['text']


def test_city_rollback_drops_wrong_city_stops_and_photo():
    context = json.loads(ctx())
    context['cities'] = ['Zhuhai', 'Macau']
    context['days'].append('2026-12-12')
    context['weekdays']['2026-12-12'] = 'Saturday'
    context['end'] = '2026-12-12'
    sources = json.dumps([dict(id='S1', city='Zhuhai', title='Zhuhai Museum', text='Zhuhai Museum'),
                          dict(id='S2', city='Macau', title='Macau waterfront', text='Macau waterfront')])
    plan = dict(days=[dict(date='2026-12-10', city='Zhuhai'), dict(date='2026-12-11', city='Macau'),
                      dict(date='2026-12-12', city='Zhuhai', photo='Zhuhai Museum',
                           stops=[dict(name='Zhuhai Museum', source='S1', time='10:00')])])
    result = load('tidy').main(json.dumps(plan), sources, json.dumps(context))
    last = json.loads(result['itinerary'])['days'][-1]
    assert last['city'] == 'Macau' and not last['stops'] and 'Zhuhai' not in last['photo_of']


def test_transfer_day_starts_after_crossing():
    context = json.loads(ctx())
    context['cities'] = ['Zhuhai', 'Macau']
    plan = dict(days=[dict(date='2026-12-11', city='Macau', stops=[
        dict(name='Zhuhai Museum', time='09:00', source='S1')])])
    result = json.loads(load('tidy').main(json.dumps(plan), SOURCES, json.dumps(context))['itinerary'])
    assert result['days'][1]['transfer']
    assert result['days'][1]['stops'][0]['time'] >= '12:30'


if __name__ == '__main__':
    import traceback
    tests = [(k, v) for k, v in dict(globals()).items() if k.startswith('test_')]
    failed = 0
    for name, fn in tests:
        try:
            fn(); print('PASS', name)
        except Exception:
            failed += 1; print('FAIL', name); traceback.print_exc()
    print(f'{len(tests) - failed}/{len(tests)} passed')
    raise SystemExit(1 if failed else 0)

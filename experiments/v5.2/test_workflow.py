"""Regression and real-engine integration checks. Run with python test_workflow.py."""
import copy
import hashlib
import json
import logging
import re
from pathlib import Path
import unittest
import zipfile
import yaml
from build import build
from simulate import run, code, fixture, ROOT, DEFAULT_INPUT, LocalExecutionError

logging.getLogger('graphon').setLevel(logging.CRITICAL)
APP = build()
BASE = yaml.safe_load((ROOT/'workflow/base.yaml').read_text(encoding='utf-8'))


def plan_for(app, rows=None, sources=None, context=None, **kw):
    f = fixture()
    sources = sources or [dict(id=f'S{i+1}', url=r['url'],title=r['title'],text=r['content']) for i,r in enumerate(f['search_body']['results'])]
    ctx = dict(city='Macau',start='2026-12-05',end='2026-12-06',interests='AI')
    ctx.update(context or {})
    data = code(app, 'plan', text=json.dumps({'candidates':rows if rows is not None else f['candidates']}),
                sources=json.dumps(sources), context=json.dumps(ctx), **kw)
    return json.loads(data['plan'])


def minutes(v):
    h,m=map(int,v.split(':')); return h*60+m


def _start_pattern(hhmm):
    ns = {}
    exec((ROOT/'nodes/common.py').read_text(encoding='utf-8'), ns)
    return ns['start_pattern'](hhmm)


def _ds(phrase):
    ns = {}
    exec((ROOT/'nodes/common.py').read_text(encoding='utf-8'), ns)
    return ns['date_set'](phrase)


class WorkflowChecks(unittest.TestCase):
    def assert_own_images_only(self, out):
        # Fixture image N is the searched photo of candidate CN; nothing else may be attached to a stop.
        checks=[(c['candidate_id'],c['url']) for c in json.loads(out['quality_report'])['image_checks']]
        for cid,url in checks:
            self.assertEqual(url,f"https://images.example/{cid[1:]}.jpg")
        return checks

    def test_word_export_receives_the_rendered_guide_and_returns_files(self):
        from graphon.dsl import inspect
        path = ROOT/'dist/trip-planner-v5.2-word.yaml'
        inspect(path.read_text(encoding='utf-8'))
        with zipfile.ZipFile(path.with_suffix('.ifpkg')) as package:
            self.assertEqual(package.read('app.yaml'), path.read_bytes())
        app = yaml.safe_load(path.read_text(encoding='utf-8'))
        graph = app['workflow']['graph']
        tool = next(n for n in graph['nodes'] if n['data'].get('tool_name') == 'md_to_docx')
        end = next(n for n in graph['nodes'] if n['data']['type'] == 'end')
        outputs = {item['variable']: item for item in end['data']['outputs']}
        renderer, field = outputs['text']['value_selector']
        self.assertEqual(tool['data']['tool_parameters']['md_text']['value'], '{{#'+renderer+'.'+field+'#}}')
        self.assertEqual(outputs['word_document']['value_selector'], [tool['id'], 'files'])
        self.assertEqual(outputs['word_document']['value_type'], 'array[file]')
        edges = {(e['source'],e['target']) for e in graph['edges']}
        self.assertTrue({(renderer,tool['id']), (tool['id'],end['id'])} <= edges)
        self.assertIn(tool['data']['plugin_unique_identifier'],
                      [d['value']['marketplace_plugin_unique_identifier'] for d in app['dependencies']])

    def test_package_integrity_and_no_secret(self):
        with zipfile.ZipFile(ROOT/'dist/trip-planner-v5.2.ifpkg') as z:
            manifest = yaml.safe_load(z.read('manifest.yaml'))
            app = z.read('app.yaml')
            self.assertEqual(set(z.namelist()), {'manifest.yaml','app.yaml'})
            self.assertEqual(manifest['format_version'],2)
            self.assertEqual(manifest['apps'][0]['size'],len(app))
            self.assertEqual(manifest['apps'][0]['sha256'],hashlib.sha256(app).hexdigest())
            self.assertNotIn(b'tvly-',app)
            self.assertTrue(all(v['value']=='' for v in yaml.safe_load(app)['workflow']['environment_variables']))

    def test_written_exports_run_and_declare_every_code_output(self):
        # Regression: build() returned a graph declaring ask_1..12, but the written Tavily/Word files did not,
        # so Dify failed the first code node ("Not all output parameters are validated").
        written = {name: yaml.safe_load((ROOT/f'dist/{name}.yaml').read_text(encoding='utf-8'))
                   for name in ('trip-planner-v5.2', 'trip-planner-v5.2-word', 'trip-planner-v5.2-sonnet')}
        for name, app in written.items():
            nodes = {n['id']: n['data'] for n in app['workflow']['graph']['nodes']}
            in_memory = {n['id']: n['data'] for n in APP['workflow']['graph']['nodes']}
            for nid, data in nodes.items():
                if data['type'] == 'code':
                    self.assertEqual(set(data['outputs']), set(in_memory[nid]['outputs']), (name, nid))
        output, _ = run(written['trip-planner-v5.2'], fixture())
        self.assertEqual(json.loads(output['quality_report'])['scheduled'], 6)

    def test_real_engine_happy_path(self):
        output, trace = run(APP,fixture())
        r = json.loads(output['quality_report'])
        self.assertEqual(r['scheduled'],6)
        self.assertEqual(r['matched_image_urls'],3)
        self.assertTrue(r['visual_target_met'])
        # This fixture has only events: under the attractions rule it is a partial result, never complete.
        self.assertEqual(r['attractions'],0)
        self.assertFalse(r['complete'])
        self.assertTrue(any(w.startswith('Attraction target not met') for w in r['warnings']))
        self.assertTrue(all(c['accessible'] for c in r['image_checks']))
        completed = {e['node_id'] for e in trace if e['event']=='NodeRunSucceededEvent'}
        self.assertEqual(len(completed),len(APP['workflow']['graph']['nodes']))
        (ROOT/'reports/engine-happy-path.json').write_text(json.dumps(trace,indent=2),encoding='utf-8')

    def test_blocked_image_falls_back_to_backup_url(self):
        f=fixture(); imgs=f['image_body']['images']
        f['image_body']={'images':imgs+[dict(url=a['url'].replace('.jpg','-b.jpg'),description=a['description']) for a in imgs]}
        out,_=run(APP,dict(f,broken_images=[imgs[0]['url']]))
        r=json.loads(out['quality_report'])
        self.assertEqual(r['matched_image_urls'],3)
        self.assertTrue(r['visual_target_met'])
        self.assertTrue(any(c['url']==imgs[0]['url'] and not c['accessible'] for c in r['image_checks']))

    def test_blocked_image_without_backup_still_fails_visual_target(self):
        f=fixture()
        out,_=run(APP,dict(f,broken_images=[f['image_body']['images'][0]['url']]))
        self.assertFalse(json.loads(out['quality_report'])['visual_target_met'])

    def test_images_the_matcher_skipped_are_filled_from_named_descriptions(self):
        out,_=run(APP,dict(fixture(),match_text='{"matches":[]}'))
        r=json.loads(out['quality_report'])
        self.assertEqual(r['matched_image_urls'],3)
        self.assertTrue(r['visual_target_met'])

    def test_schedule_gap_is_filled_by_regeneration_round(self):
        f=fixture(); missing=f['candidates'][-1]
        out,_=run(APP,dict(f,candidates=f['candidates'][:-1],gapfill_candidates=[[missing],[]]))
        r=json.loads(out['quality_report'])
        self.assertEqual(r['scheduled'],6)
        rounds=r['schedule_check']['regeneration_rounds']
        self.assertEqual({k:rounds[0][k] for k in ('round','proposed','accepted')},dict(round=1,proposed=1,accepted=1))
        self.assertTrue(any('2026-12-05 in Macau: needs' in g for g in rounds[0]['gaps_requested']),rounds[0])
        self.assertFalse(any(' stops,' in x and x.split(' stops,')[0].endswith(('2/3','1/3','0/3')) for x in r['schedule_check']['failures']))

    def test_free_entry_and_unknown_hours_are_not_misread(self):
        import re as _re
        ns={}; exec((ROOT/'nodes/common.py').read_text(encoding='utf-8'),ns)
        self.assertEqual(ns['time_ranges']('There are no opening hours listed for this pavilion.'),[])
        self.assertEqual(ns['time_ranges']('The promenade has no opening hours.'),[(0,1439)])
        plan_src=(ROOT/'nodes/plan.py').read_text(encoding='utf-8')
        pat=_re.search(r"re\.search\(r'(sold\[ -\]\?out[^']*)'", plan_src).group(1)
        self.assertFalse(_re.search(pat,'Admission is free, no tickets required.',_re.I))
        self.assertTrue(_re.search(pat,'Sorry, no tickets left for Saturday.',_re.I) or _re.search(pat,'Sold out.',_re.I))

    def test_check_flags_evening_event_in_daytime(self):
        ns={}; exec((ROOT/'nodes/common.py').read_text(encoding='utf-8')+'\n'+(ROOT/'nodes/plan.py').read_text(encoding='utf-8'),ns)
        c=dict(name='Light Up Macao',visit_date='2026-12-05',visit_time='10:00',duration_minutes=60,window_start=540,window_end=1320,
               kind='event',evening=True,city='Macau')
        chk=ns['check_schedule'](['2026-12-05'],{'2026-12-05':'Macau'},{'2026-12-05':1},None,'2026-12-04',0,['Macau'],[c],{},lambda d:[])
        self.assertTrue(any('evening event placed in daytime' in f for f in chk['failures']),chk)

    def test_gaps_are_code_computed_with_free_windows(self):
        src=[dict(id='S1',url='https://a.example/mo',title='Macau guide',
                  text='Senado Square is the heart of old Macau. A-Ma Temple honours the sea goddess. Mount Fortress overlooks the city.')]
        mk=lambda n,t:dict(name=n,venue=n,city='Macau',kind='attraction',source_id='S1',evidence=f'{n} is a Macau sight worth a visit.',
                           visit_date='2026-12-05',visit_time=t,duration_minutes=90)
        ctx=dict(city='Macau',cities=['Macau'],start='2026-12-05',end='2026-12-05',client_date='2026-12-04',client_time='09:00')
        rows=[mk('Senado Square','09:00'),mk('A-Ma Temple','13:00'),mk('Mount Fortress','15:00')]
        def plan_code(r):
            return code(APP,'plan',text=json.dumps({'candidates':r}),sources=json.dumps(src),context=json.dumps(ctx))
        short=plan_code(rows[:2])
        self.assertEqual(short['gaps'],'2026-12-05 in Macau: needs 1 more attraction(s) open during 15:00-18:00')
        self.assertIn('- Senado Square',short['names'])
        p=json.loads(short['plan'])
        self.assertFalse(p['schedule_check']['passed'])
        full=plan_code(rows)
        self.assertEqual(full['gaps'],'none')
        self.assertTrue(json.loads(full['plan'])['schedule_check']['passed'])

    def test_local_sim_1213_late_arrival_evening_event_is_the_days_stop(self):
        # 2026-12-13 local simulation: Light Up Macao filled the arrival evening, yet the check said
        # "0/1 stops" and asked the model for a daytime attraction on a day with no daytime left.
        src=[dict(id='S1',url='https://lum.example/',title='Light Up Macao 2026',
                  text='Light Up Macao 2026 at Macao Science Center runs from 5 December 2026 to 10 January 2027, nightly 18:00–22:00.')]
        row=dict(name='Light Up Macao 2026',venue='Macao Science Center',city='Macau',kind='event',source_id='S1',start='2026-12-05',end='2027-01-10',
                 evidence=src[0]['text'],date_evidence=src[0]['text'],visit_date='2026-12-10',visit_time='19:00',duration_minutes=120,
                 opening_time='18:00',closing_time='22:00',time_evidence=src[0]['text'])
        ctx=dict(city='Macau',cities=['Macau'],start='2026-12-10',end='2026-12-10',client_date='2026-12-10',client_time='17:25')
        out=code(APP,'plan',text=json.dumps({'candidates':[row]}),sources=json.dumps(src),context=json.dumps(ctx))
        p=json.loads(out['plan'])
        self.assertEqual([c['name'] for c in p['scheduled']],['Light Up Macao 2026'])
        # The day itself passes; only the city-wide attraction minimum (events never count as attractions) remains.
        self.assertEqual(p['schedule_check']['failures'],['Macau: 0/1 attractions'])
        self.assertNotIn('2026-12-10 in Macau',out['gaps'])
        # With nothing placed that evening, the request names the real evening window, not "any daytime window".
        out=code(APP,'plan',text=json.dumps({'candidates':[]}),sources=json.dumps(src),context=json.dumps(ctx))
        self.assertIn('2026-12-10 in Macau: needs 1 more attraction(s) open during 19:00-22:00 (evening only',out['gaps'])

    def test_local_sim_1213_start_only_pm_time_and_bad_hours_keep_the_event(self):
        # "from 3pm" was not read as a start time and the whole festival was rejected ("invalid opening window").
        text=('SAVE THE DATE: the 12th Come Together Music Festival 📅 Saturday 12 December 2026, from 3pm '
              '📍 LETS Livehouse, Zhuhai 🎸 7 live bands and food all day.')
        src=[dict(id='S1',url='https://fb.example/ctc',title='Come Together Music Festival',text=text)]
        row=dict(name='12th Come Together Music Festival',venue='LETS Livehouse',city='Zhuhai',kind='event',source_id='S1',
                 start='2026-12-12',end='2026-12-12',evidence=text,date_evidence=text,visit_date='2026-12-12',visit_time='15:00',
                 duration_minutes=180,opening_time='15:00',closing_time='',time_evidence=text)
        ctx=dict(city='Zhuhai',cities=['Zhuhai'],start='2026-12-12',end='2026-12-12',client_date='2026-12-10',client_time='09:00')
        p=plan_for(APP,[row],src,context=ctx)
        self.assertEqual(len(p['candidates']),1,p['rejected'])
        c=p['candidates'][0]
        self.assertTrue(c['hours_verified'])
        self.assertEqual(c['hours_label'],'from 15:00 (source-backed); end time not stated')
        # A start time the source does not state, with no end: kept, hours unverified (never rejected for it).
        p=plan_for(APP,[dict(row,opening_time='16:30')],src,context=ctx)
        self.assertEqual(len(p['candidates']),1,p['rejected'])
        self.assertFalse(p['candidates'][0]['hours_verified'])
        self.assertTrue(re.search('from ' + _start_pattern('15:00'), 'from 3 p.m.'))
        self.assertTrue(re.search('from ' + _start_pattern('18:00'), 'from 18:00'))
        self.assertFalse(re.search('from ' + _start_pattern('15:00'), 'from 3am'))

    def test_local_sim_1213_duplicate_place_is_reported_not_silently_dropped(self):
        src=[dict(id='S1',url='https://a.example/mo',title='Macau guide',
                  text='Taipa Village keeps old lanes and pastel houses. The best street food is on Rua Do Cunha in Taipa Village.')]
        mk=lambda n,v,e:dict(name=n,venue=v,city='Macau',kind='attraction',source_id='S1',evidence=e,visit_date='2026-12-05',visit_time='10:00',duration_minutes=60)
        p=plan_for(APP,[mk('Taipa Village','Taipa Village','Taipa Village keeps old lanes and pastel houses.'),
                        mk('Rua Do Cunha','Taipa Village','The best street food is on Rua Do Cunha in Taipa Village.')],src,
                   context=dict(city='Macau',cities=['Macau']))
        self.assertEqual([c['name'] for c in p['candidates']],['Taipa Village'])
        self.assertEqual([(r['name'],r['reason']) for r in p['rejected']],[('Rua Do Cunha','same name or venue as a place already accepted')])

    def test_unfilled_gaps_stop_after_two_rounds_and_are_reported(self):
        import simulate
        f=fixture()
        out,trace=run(APP,dict(f,candidates=f['candidates'][:-1],gapfill_candidates=[[],[]]))
        r=json.loads(out['quality_report'])
        self.assertEqual(r['scheduled'],5)
        self.assertEqual([x['round'] for x in r['schedule_check']['regeneration_rounds']],[1,2])
        self.assertFalse(r['complete'])
        self.assertIn('Schedule check failed',out['text'])
        self.assertIn('PARTIAL',out['text'])
        gap_calls=[e for e in trace if e['node_id'] in ('1795700000072','1795700000073') and e['event']=='NodeRunSucceededEvent']
        self.assertEqual(len(gap_calls),2)

    def test_dify_run5_long_attraction_does_not_crowd_out_third_stop(self):
        # 2026-12-05 in run 0439e206: a 240-minute Chimelong visit filled the afternoon and Tangjiawan got no slot.
        src=[dict(id='S1',url='https://a.example/zh',title='Zhuhai guide',
                  text='Zhuhai Museum shows city history. Chimelong Ocean Kingdom on Hengqin Island is a marine theme park. Tangjiawan Old Town keeps old lanes and ancestral halls.')]
        mk=lambda n,t,d:dict(name=n,venue=n,city='Zhuhai',kind='attraction',source_id='S1',evidence=n+' is in Zhuhai and worth a visit.',
                             visit_date='2026-12-05',visit_time=t,duration_minutes=d)
        p=plan_for(APP,[mk('Zhuhai Museum','09:00',180),mk('Chimelong Ocean Kingdom','13:00',240),mk('Tangjiawan Old Town','16:00',120)],src,
                   context=dict(city='Zhuhai',cities=['Zhuhai'],start='2026-12-05',end='2026-12-05',client_date='2026-12-04',client_time='09:00'))
        self.assertEqual(len(p['scheduled']),3,(p.get('unscheduled'),p.get('rejected')))
        self.assertTrue(all(c['duration_minutes']<=150 for c in p['scheduled']))
        self.assertTrue(p['schedule_check']['passed'],p['schedule_check'])

    def test_one_day_target_scales(self):
        out,_ = run(APP,fixture(1),dict(DEFAULT_INPUT,end_date='2026-12-05'))
        r = json.loads(out['quality_report'])
        self.assertEqual(r['scheduled'],3)
        self.assertTrue(r['visual_target_met'])

    def test_recorded_live_search_excerpts(self):
        snapshot=json.loads((ROOT/'fixtures/recorded-search-excerpts.json').read_text(encoding='utf-8'))
        out,_=run(APP,snapshot)
        r=json.loads(out['quality_report'])
        self.assertEqual(r['scheduled'],2)
        self.assertFalse(r['complete'])
        self.assertEqual(r['matched_image_urls'],0)
        (ROOT/'reports/recorded-evidence-itinerary.txt').write_text(
            'RECORDED SEARCH REPLAY. Model extraction is a manually supplied fixture; source truth and current availability are not verified.\n\n'+out['text'],encoding='utf-8')

    def test_http_quota_failure_returns_honest_empty_itinerary(self):
        out,_ = run(APP,dict(fixture(),http_failure=True))
        r=json.loads(out['quality_report'])
        self.assertEqual(r['scheduled'],0)
        self.assertFalse(r['complete'])
        self.assertTrue(r['warnings'])

    def test_timeout_returns_honest_empty_itinerary(self):
        out,_ = run(APP,dict(fixture(),timeout=True))
        self.assertEqual(json.loads(out['quality_report'])['scheduled'],0)

    def test_image_api_failure_keeps_text_itinerary(self):
        out,_ = run(APP,dict(fixture(),image_failure=True))
        r = json.loads(out['quality_report'])
        self.assertEqual(r['scheduled'],6)
        self.assertEqual(r['matched_image_urls'],0)
        self.assertFalse(r['visual_target_met'])
        self.assertTrue(r['warnings'])

    def test_model_unavailable_has_recovery_path(self):
        out,_=run(APP,dict(fixture(),model_failure=True))
        r=json.loads(out['quality_report'])
        self.assertEqual(r['scheduled'],0)
        self.assertFalse(r['complete'])
        self.assertTrue(r['warnings'])

    def test_malformed_model_json(self):
        out,_=run(APP,dict(fixture(),model_text='not JSON'))
        self.assertEqual(json.loads(out['quality_report'])['scheduled'],0)

    def test_malformed_image_json(self):
        out,_=run(APP,dict(fixture(),match_text='not JSON'))
        r=json.loads(out['quality_report'])
        self.assert_own_images_only(out)
        self.assertTrue(any('Image matching failed' in w for w in r['warnings']))

    def test_wrong_type_match_ids_cannot_crash_renderer(self):
        out,_=run(APP,dict(fixture(),match_text=json.dumps({'matches':[None,dict(candidate_id=[],image_id=[])]})))
        self.assert_own_images_only(out)

    def test_cross_candidate_images_rejected(self):
        out,_=run(APP,dict(fixture(),match_text=json.dumps({'matches':[dict(candidate_id='C4',image_id='I1',label='event photo')]})))
        checks=self.assert_own_images_only(out)
        self.assertNotIn(('C4','https://images.example/1.jpg'),checks)

    def test_generic_city_photo_rejected(self):
        out,_=run(APP,dict(fixture(),image_body={'images':[dict(url='https://images.example/city.jpg',description='Macau skyline')]}))
        self.assertEqual(json.loads(out['quality_report'])['matched_image_urls'],0)

    def test_bad_image_rows(self):
        out,_=run(APP,dict(fixture(),image_body={'images':[None,42,{'url':'javascript:alert(1)','description':'x'},{'url':'https://images.example/x','description':None}]}))
        self.assertEqual(json.loads(out['quality_report'])['matched_image_urls'],0)

    def test_empty_search_results(self):
        out,_=run(APP,dict(fixture(),search_bodies=[{'results':[]}]))
        self.assertEqual(json.loads(out['quality_report'])['scheduled'],0)

    def test_invalid_candidate_rows_ignored(self):
        p=plan_for(APP,[None,3,'bad',{'source_id':'missing'}])
        self.assertEqual(p['candidates'],[])
        self.assertEqual(len(p['rejected']),4)

    def test_unrelated_evidence_reproduced_and_fixed(self):
        row=dict(fixture()['candidates'][0],name='Invented Concert',venue='Invented Hall')
        self.assertEqual(len(plan_for(BASE,[row])['candidates']),1)
        self.assertEqual(len(plan_for(APP,[row])['candidates']),0)

    def test_wrong_date_interpretation_reproduced_and_fixed(self):
        f=fixture(); row=dict(f['candidates'][0],start='2026-12-06',end='2026-12-06',visit_date='2026-12-06')
        self.assertEqual(len(plan_for(BASE,[row])['candidates']),1)
        self.assertEqual(len(plan_for(APP,[row])['candidates']),0)

    def test_missing_year_rejected(self):
        f=fixture(); row=f['candidates'][0]
        row['date_evidence']=row['name']+' runs on December 5.'
        src=[dict(id='S1',url='https://fixture.example/1',title=row['name'],text=row['evidence']+' '+row['date_evidence'])]
        self.assertEqual(len(plan_for(APP,[row],src)['candidates']),0)

    def test_recurring_dates_not_bridged(self):
        row=fixture()['candidates'][0]
        row.update(start='2026-12-05',end='2026-12-07',date_evidence=row['name']+' runs on 2026-12-05 and 2026-12-07.')
        src=[dict(id='S1',url='https://fixture.example/1',title=row['name'],text=row['evidence']+' '+row['date_evidence'])]
        self.assertEqual(len(plan_for(APP,[row],src)['candidates']),0)

    def test_supported_english_range(self):
        row=fixture()['candidates'][0]
        row.update(start='2026-12-05',end='2026-12-06',date_evidence=row['name']+' runs December 5-6, 2026.')
        src=[dict(id='S1',url='https://fixture.example/1',title=row['name'],text=row['evidence']+' '+row['date_evidence'])]
        self.assertEqual(len(plan_for(APP,[row],src)['candidates']),1)

    def test_supported_chinese_full_date(self):
        row=fixture()['candidates'][0]
        row['date_evidence']=row['name']+' 日期：2026年12月5日。'
        src=[dict(id='S1',url='https://fixture.example/1',title=row['name'],text=row['evidence']+' '+row['date_evidence'])]
        self.assertEqual(len(plan_for(APP,[row],src)['candidates']),1)

    def test_outside_trip_rejected(self):
        row=fixture()['candidates'][0]
        row.update(start='2026-12-10',end='2026-12-10',date_evidence=row['name']+' runs on 2026-12-10.')
        src=[dict(id='S1',url='https://fixture.example/1',title=row['name'],text=row['evidence']+' '+row['date_evidence'])]
        self.assertEqual(len(plan_for(APP,[row],src)['candidates']),0)

    def test_collisions_reproduced_and_fixed(self):
        rows=fixture(1)['candidates']
        for r in rows:r['visit_time']='12:00'
        self.assertEqual(len(plan_for(BASE,rows)['scheduled']),1)
        p=plan_for(APP,rows)
        self.assertEqual(len(p['scheduled']),3)
        times=sorted((int(c['visit_time'][:2])*60+int(c['visit_time'][3:]),c['duration_minutes']) for c in p['scheduled'])
        self.assertTrue(all(times[i+1][0] >= times[i][0]+times[i][1]+30 for i in range(len(times)-1)))

    def test_permanent_attractions_fill_days_without_fake_events(self):
        rows=fixture()['candidates']
        for r in rows:r.update(kind='attraction',visit_date='2026-12-05')
        p=plan_for(APP,rows)
        self.assertEqual(len(p['scheduled']),6)
        self.assertEqual(sum(c['kind']=='event' for c in p['scheduled']),0)
        self.assertEqual({d:sum(c['visit_date']==d for c in p['scheduled']) for d in p['days']},{'2026-12-05':3,'2026-12-06':3})

    def test_opening_hours_enforced(self):
        row=fixture()['candidates'][0]
        row.update(opening_time='14:00',closing_time='16:00',time_evidence=row['name']+' opens 14:00-16:00.',visit_time='09:00')
        src=[dict(id='S1',url='https://fixture.example/1',title=row['name'],text=row['evidence']+' '+row['date_evidence']+' '+row['time_evidence'])]
        p=plan_for(APP,[row],src)
        self.assertEqual(p['scheduled'][0]['visit_time'],'14:00')
        self.assertTrue(p['scheduled'][0]['hours_verified'])

    def test_unproven_opening_window_is_not_trusted(self):
        # Hours the source cannot prove are discarded; the stop stays, flagged unverified.
        row=dict(fixture()['candidates'][0],opening_time='14:00',closing_time='16:00',time_evidence='made up')
        c=plan_for(APP,[row])['candidates']
        self.assertEqual(len(c),1)
        self.assertFalse(c[0]['hours_verified'])
        self.assertEqual(c[0]['time_evidence'],'')

    def test_paraphrased_excerpt_is_replaced_by_source_text(self):
        row=dict(fixture()['candidates'][0])
        real=row['evidence']
        row['evidence']=real.replace('presents','shows').replace('hands-on ','')
        src=[dict(id='S1',url='https://fixture.example/1',title=row['name'],text=real+' '+row['date_evidence'])]
        c=plan_for(APP,[row],src)['candidates']
        self.assertEqual(len(c),1)
        self.assertEqual(c[0]['evidence'],real)

    def test_dify_run_light_festival_date_sentence_without_name(self):
        # Real source text and gpt-4o-mini output from the 2026-12-10 Dify run.
        text=('The Macau International Light Festival (LIGHT UP MACAO) is a winter light event organized by the Macao Government Tourism Office. '
              'The 2026 edition runs from December 5, 2026 to January 10, 2027, 37 nights in all. Its four zones hold 30 installations, '
              'open 18:00–22:00 every night, and a projection mapping show plays on the facade of the Macao Science Center.')
        src=[dict(id='S13',url='https://wiki.uutrip.ai/en/articles/events/macau-light-festival',role='required:澳門國際光影節',
                  title='Macau Light Festival 2026 (Light Up Macao): Dates, Hours, Mapping Show and Zones',text=text)]
        row=dict(name='Macau International Light Festival',venue='Macao Science Center',city='Macau',required_event='澳門國際光影節',kind='event',
                 source_id='S13',start='2026-12-05',end='2027-01-10',date_evidence='The 2026 edition runs from December 5, 2026 to January 10, 2027',
                 evidence='The Macau International Light Festival (LIGHT UP MACAO) is a winter light event organized by the Macao Government Tourism Office.',
                 visit_date='2026-12-05',visit_time='18:00',duration_minutes=120,opening_time='18:00',closing_time='22:00',
                 time_evidence='open 18:00–22:00 every night')
        p=plan_for(APP,[row],src,context=dict(city='Macau',cities=['Macau'],required_events=['澳門國際光影節']))
        self.assertEqual([c['name'] for c in p['candidates']],['Macau International Light Festival'], p.get('rejected'))

    def test_dify_run_various_locations_venue_is_repaired_from_source(self):
        text=('The Macau International Light Festival (LIGHT UP MACAO) is a winter light event organized by the Macao Government Tourism Office. '
              'The 2026 edition runs from December 5, 2026 to January 10, 2027. Its four zones hold 30 installations, '
              'open 18:00–22:00 every night, and a projection mapping show plays on the facade of the Macao Science Center.')
        src=[dict(id='S13',url='https://wiki.uutrip.ai/en/articles/events/macau-light-festival',role='required:澳門國際光影節',
                  title='Macau Light Festival 2026 (Light Up Macao)',text=text)]
        row=dict(name='Macau International Light Festival',venue='Various Locations',city='Macau',required_event='澳門國際光影節',kind='event',
                 source_id='S13',start='2026-12-05',end='2027-01-10',date_evidence='The 2026 edition runs from December 5, 2026 to January 10, 2027',
                 evidence='The Macau International Light Festival (LIGHT UP MACAO) is a winter light event organized by the Macao Government Tourism Office.',
                 visit_date='2026-12-05',visit_time='18:00',duration_minutes=120,opening_time='18:00',closing_time='22:00',time_evidence='open 18:00–22:00 every night')
        p=plan_for(APP,[row],src,context=dict(city='Macau',cities=['Macau'],required_events=['澳門國際光影節']))
        self.assertEqual(len(p['candidates']),1,p.get('rejected'))
        self.assertEqual(p['candidates'][0]['venue'],'Macao Science Center')

    def test_wrong_source_id_is_reassigned_to_a_source_naming_the_place(self):
        src=[dict(id='S1',url='https://a.example/zhuhai',title='Zhuhai guide',text='Lovers Road runs along the Zhuhai seafront for an evening walk.'),
             dict(id='S2',url='https://b.example/opera',title='Zhuhai sights',text='Zhuhai Grand Theatre stands on Yeli Island as two shell-shaped buildings.')]
        row=dict(name='Zhuhai Grand Theatre',venue='Zhuhai Grand Theatre',city='Zhuhai',kind='attraction',source_id='S1',
                 evidence='Zhuhai Grand Theatre is a striking opera house.',visit_date='2026-12-06',visit_time='10:00',duration_minutes=90)
        p=plan_for(APP,[row],src,context=dict(city='Zhuhai',cities=['Zhuhai']))
        self.assertEqual(len(p['candidates']),1,p.get('rejected'))
        self.assertEqual(p['candidates'][0]['source_id'],'S2')
        self.assertIn('Yeli Island',p['candidates'][0]['evidence'])

    def test_dify_run2_abbreviation_and_invented_venue(self):
        src=[dict(id='S1',url='https://a.example/macau',title='Macau guide',
                  text='See Senado Square and the Ruins of St. Paul\u2019s, then choose a museum. Macau Tower is one of the world\u2019s top independent observation towers.')]
        rows=[dict(name="Ruins of St. Paul's",venue="Ruins of St. Paul's",city='Macau',kind='attraction',source_id='S1',
                   evidence='The Ruins of St. Paul is one of the most iconic landmarks in all of Macau.',visit_date='2026-12-08',visit_time='10:00',duration_minutes=60),
              dict(name='Macau Tower',venue='Macau Tower Convention and Entertainment Centre',city='Macau',kind='attraction',source_id='S1',
                   evidence='Macau Tower is one of the world\u2019s top independent observation towers.',visit_date='2026-12-08',visit_time='14:00',duration_minutes=60)]
        p=plan_for(APP,rows,src,context=dict(city='Macau',cities=['Macau']))
        self.assertEqual(len(p['candidates']),2,p.get('rejected'))

    def test_dify_run3_required_events_and_plural_title(self):
        f=json.loads((ROOT.parent.parent/'reports/case-2026-12-05/dify-run3/fixture.json').read_text(encoding='utf-8'))
        ctx=dict(city='Zhuhai, Macau',cities=['Zhuhai','Macau'],required_events=['AIE','澳門國際光影節'],start='2026-12-05',end='2026-12-11',
                 client_date='2026-12-04',client_time='09:00')
        p=plan_for(APP,f['rows'],f['sources'],context=ctx)
        self.assertEqual(sorted(c['name'] for c in p['candidates']),['A-Ma Temple','AIE Expo 2026','Macau International Light Festival'],p['rejected'])

    def test_year_must_be_in_the_same_sentence(self):
        from simulate import code
        self.assertEqual(len(_ds('the 2026 Expo runs from 3 to 5 December')),3)
        self.assertEqual(_ds('the Expo runs from 3 to 5 December'),set())
        self.assertEqual(_ds('In 2025 and 2026 the Expo runs from 3 to 5 December'),set())

    def test_dify_run4_whole_window_stay_is_shortened_and_placed(self):
        f=json.loads((ROOT.parent.parent/'reports/case-2026-12-05/dify-run3/fixture.json').read_text(encoding='utf-8'))
        row=dict(f['rows'][1],duration_minutes=240)
        ctx=dict(city='Macau',cities=['Macau'],required_events=['澳門國際光影節'],start='2026-12-05',end='2026-12-06',client_date='2026-12-04',client_time='09:00')
        p=plan_for(APP,[row],f['sources'],context=ctx)
        self.assertEqual(p['required_status']['澳門國際光影節']['status'],'scheduled',p.get('unscheduled'))
        s=p['scheduled'][0]
        self.assertGreaterEqual(s['visit_time'],'19:00')
        self.assertLessEqual(minutes(s['visit_time'])+s['duration_minutes'],22*60)

    def test_dify_run_model_summary_falls_back_to_real_sentence(self):
        text=('Knowledge Corner, and the museum regularly hosts exchange exhibitions. View more Zhuhai Museum Address: 88 Haihong Road '
              'Zhuhai Museum Opening times: Open: 9:00 AM–5:00 PM(Admission ends at 4:30 PM) Open')
        src=[dict(id='S24',url='https://www.trip.com/moments/poi-zhuhai-museum-75883',title='Zhuhai Museum',text=text)]
        row=dict(name='Zhuhai Museum',venue='Zhuhai Museum',city='Zhuhai',kind='attraction',source_id='S24',
                 evidence='Zhuhai Museum is free to enter and open from 9:00 AM to 5:00 PM.',visit_date='2026-12-06',visit_time='10:00',
                 duration_minutes=120,opening_time='09:00',closing_time='17:00',time_evidence='Open: 9:00 AM–5:00 PM')
        p=plan_for(APP,[row],src,context=dict(city='Zhuhai',cities=['Zhuhai']))
        self.assertEqual(len(p['candidates']),1, p.get('rejected'))
        c=p['candidates'][0]
        self.assertIn('Opening times', c['evidence'])
        self.assertTrue(c['hours_verified'])

    def test_made_up_excerpt_is_never_shown(self):
        made_up='A completely different museum hosts a jazz night by the harbour.'
        row=dict(fixture()['candidates'][0],evidence=made_up)
        c=plan_for(APP,[row])['candidates']
        self.assertTrue(all(x['evidence']!=made_up for x in c))
        self.assertTrue(all(x['name'] in x['evidence'] for x in c))

    def test_place_the_source_never_names_is_rejected(self):
        row=dict(fixture()['candidates'][0],name='Imaginary Harbour Pavilion',venue='Imaginary Harbour Pavilion',
                 evidence='Imaginary Harbour Pavilion hosts a jazz night by the harbour.')
        self.assertEqual(plan_for(APP,[row])['candidates'],[])

    def test_duplicate_candidates(self):
        row=fixture()['candidates'][0]
        self.assertEqual(len(plan_for(APP,[row,row])['candidates']),1)

    def test_description_is_evidence_not_model_invention(self):
        row=dict(fixture()['candidates'][0],description='Fabricated celebrity performance')
        p=plan_for(APP,[row])
        self.assertEqual(p['candidates'][0]['description'],row['evidence'])

    def test_retrieval_string_budget_reproduced_and_fixed(self):
        bodies=[json.dumps({'results':[dict(url=f'https://fixture.example/{i}/{j}',title='x',content='\\'*10000) for j in range(6)]}) for i in range(3)]
        kwargs=dict(zip(('body_1','body_2','body_3'),bodies))
        self.assertGreater(len(code(BASE,'normalize',**kwargs)['sources']),80000)
        self.assertLessEqual(len(code(APP,'normalize',**kwargs)['sources']),65000)

    def test_sonnet_export_searches_with_claude_not_tavily(self):
        from graphon.dsl import inspect
        path = ROOT/'dist/trip-planner-v5.2-sonnet.yaml'
        inspect(path.read_text(encoding='utf-8'))
        app = yaml.safe_load(path.read_text(encoding='utf-8'))
        nodes = [n['data'] for n in app['workflow']['graph']['nodes']]
        search = [d for d in nodes if d['type'] == 'http-request' and 'Sonnet web search' in d['title']]
        self.assertEqual(len(search), 12)
        for d in search:
            self.assertEqual(d['url'], 'https://api.anthropic.com/v1/messages')
            self.assertIn('{{#env.ANTHROPIC_API_KEY#}}', d['headers'])
            self.assertRegex(d['body']['data'][0]['value'], r'^\{\{#1795700000001\.ask_\d+#\}\}$')
        self.assertTrue(any(d.get('tool_name') == 'md_to_docx' for d in nodes))
        self.assertTrue(all(v['value'] == '' for v in app['workflow']['environment_variables']))
        out = code(APP, 'prepare', city='Zhuhai, Macau', start_date='2026-12-10', end_date='2026-12-16', interests='events',
                   must_visits='', request='one week starting now', client_date='2026-12-10', client_time='09:00')
        ask = json.loads(out['ask_1'])
        self.assertEqual(ask['model'], 'claude-sonnet-5-5')
        self.assertEqual({t['name'] for t in ask['tools']}, {'web_search', 'web_fetch'})
        self.assertIn('2026-12-10', ask['messages'][0]['content'])

    def test_claude_reply_keeps_only_fetched_text_and_cited_quotes(self):
        page = 'Macao Light Festival 2026 runs from 5 December 2026 to 1 January 2027, 19:00-22:00 nightly at Nam Van Lake.'
        reply = {'type': 'message', 'stop_reason': 'end_turn', 'content': [
            {'type': 'server_tool_use', 'id': 'srv1', 'name': 'web_search', 'input': {'query': 'x'}},
            {'type': 'web_search_tool_result', 'tool_use_id': 'srv1', 'content': [
                {'type': 'web_search_result', 'url': 'https://www.macaotourism.gov.mo/', 'title': 'MGTO', 'encrypted_content': 'abc'}]},
            {'type': 'web_fetch_tool_result', 'tool_use_id': 'srv2', 'content': {'type': 'web_fetch_result', 'url': 'https://www.macaotourism.gov.mo/light',
                'content': {'type': 'document', 'title': 'Macao Light Festival', 'source': {'type': 'text', 'media_type': 'text/plain', 'data': page}}}},
            {'type': 'text', 'text': 'The festival is wonderful and open all night.'},
            {'type': 'text', 'text': 'Winter market dates', 'citations': [{'type': 'web_search_result_location', 'url': 'https://www.iacm.gov.mo/market',
                'title': 'Winter Market', 'cited_text': 'Winter Market at A-Ma Temple square, 12-14 December 2026, 12:00-21:00.'}]}]}
        result = code(APP, 'normalize', body_1=json.dumps(reply), body_2='{"type":"error","error":{"type":"authentication_error"}}', body_3='{}')
        sources = json.loads(result['sources'])
        self.assertEqual({s['url'] for s in sources}, {'https://www.macaotourism.gov.mo/light', 'https://www.iacm.gov.mo/market'})
        text = ' '.join(s['text'] for s in sources)
        self.assertIn('19:00-22:00', text)
        self.assertNotIn('open all night', text)
        self.assertTrue(any('Search 2' in e for e in json.loads(result['search_diagnostics'])['errors']))

    def test_malformed_search_rows(self):
        data=json.dumps({'results':[None,3,dict(url='javascript:alert(1)',content='bad'),dict(url='https://fixture.example',content=None)]})
        result=code(APP,'normalize',body_1=data,body_2='[]',body_3='bad')
        self.assertEqual(json.loads(result['sources']),[])

    def test_oversized_url_does_not_hang_normalization(self):
        data=json.dumps({'results':[dict(url='https://fixture.example/'+'x'*70000,content='test evidence')]})
        result=code(APP,'normalize',body_1=data,body_2='{}',body_3='{}')
        self.assertEqual(json.loads(result['sources']),[])

    def test_render_escapes_web_markdown(self):
        rows=fixture(1)['candidates']
        rows[0]['evidence'] += ' <script>alert(1)</script> [click](javascript:alert(1))'
        sources=[dict(id=f'S{i+1}',url=f'https://fixture.example/{i}',title=r['name'],text=r['evidence']+' '+r['date_evidence']) for i,r in enumerate(rows)]
        p=plan_for(APP,rows,sources)
        out=code(APP,'render',plan=json.dumps(p),selection='{"accepted":[]}')
        self.assertNotIn('<script>',out['itinerary'])
        self.assertNotIn('[click](javascript:',out['itinerary'])

    def test_input_validation(self):
        for change in (dict(city=''),dict(start_date='20261205'),dict(end_date='2026-12-04'),dict(end_date='2026-12-12'),dict(start_date='2026-02-30')):
            with self.subTest(change=change), self.assertRaises(LocalExecutionError):
                code(APP,'prepare',**dict(DEFAULT_INPUT,**change))

    def test_cross_month_query_has_full_dates(self):
        result=code(APP,'prepare',city='Macau',start_date='2026-12-30',end_date='2027-01-03',interests='art')
        ctx=json.loads(result['context'])
        dated=[i for i,r in enumerate(ctx['roles'],1) if r in ('events','advisory')]
        self.assertTrue(dated)
        for i in dated:
            self.assertIn('2027-01-03',json.loads(result[f'body_{i}'])['query'])

    def test_seven_day_coverage_requires_twenty_one(self):
        out,_=run(APP,fixture(),dict(DEFAULT_INPUT,end_date='2026-12-11'))
        r=json.loads(out['quality_report'])
        self.assertEqual(r['target_stops'],21)
        self.assertFalse(r['complete'])
        # SPEC section 8: coverage has its own flag; visual_target_met covers images and required events only.
        self.assertFalse(r['coverage_met'])
        self.assertIn('Days below the stop target', ' '.join(r['warnings']))


if __name__=='__main__':
    (ROOT/'reports').mkdir(exist_ok=True)
    from test_spec_cases import SpecRegressionChecks
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(WorkflowChecks),unittest.defaultTestLoader.loadTestsFromTestCase(SpecRegressionChecks)])
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    summary=dict(tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),successful=result.wasSuccessful(),
        engine='graphon',commit='4fa22141774dff80e90e4dfa98ea3e6fbf0421bb',dify_reference='1.19.0',
        external_services='deterministic adapters; no live LLM or plugin daemon',code_executor='fresh local Python subprocess; not Linux dify-sandbox')
    (ROOT/'reports/test-results.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)

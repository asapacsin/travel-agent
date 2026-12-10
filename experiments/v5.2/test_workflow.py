"""Regression and real-engine integration checks. Run with python test_workflow.py."""
import copy
import hashlib
import json
import logging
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

    def test_real_engine_happy_path(self):
        output, trace = run(APP,fixture())
        r = json.loads(output['quality_report'])
        self.assertEqual(r['scheduled'],6)
        self.assertEqual(r['matched_image_urls'],3)
        self.assertTrue(r['visual_target_met'])
        self.assertTrue(r['complete'])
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

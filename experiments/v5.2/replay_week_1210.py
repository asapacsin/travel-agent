"""Labelled test run of the Dec 10-16 Zhuhai/Macau case on the fixed workflow code.

Search content: the real pages saved from the Dec 10 live run (reports/private-cache/week-2026-12-10-final).
Model answer: written by the assistant from those pages (not Sonnet, not gpt-4o-mini).
No network calls. This is NOT a SPEC L3/L4 run.
"""
import json
from pathlib import Path
from test_workflow import code, APP

ROOT = Path(__file__).resolve().parent
CACHE = ROOT/'../../reports/private-cache/week-2026-12-10-final'
OUT = ROOT/'../../reports/trip-2026-12-10-attractions-test'

inp = json.loads((CACHE/'input.json').read_text(encoding='utf-8'))
prep = code(APP, 'prepare', **inp)
norm = json.loads((CACHE/'1795700000005.outputs.json').read_text(encoding='utf-8'))
LUM = dict(id='S90', role='events', url='https://lum.macaotourism.gov.mo/en/', title='Light up Macao 2026｜LIGHT UP MACAO',
           text='Light up Macao 2026 LIGHT UP MACAO | ILUMINAR MACAU Starlight‧Transformation: The Light Journey in Macao 2026.12.05 — 2027.01.10 '
                'Explore the Lights → View the Programme → Lights on at 18:00 › EVENT INFORMATION What’s On Tonight Discover the lights of Macao and begin your night-time journey '
                'Route Map Explore the city’s installations Venue All Nam Van District Northern District NAPE District ZAPE District INTERACTIVE GAME Find Butterfly Stamps Collect 9 butterfly stamps across the city')
GT = dict(id='S91', role='events', url='https://www.globaltimes.cn/page/202607/1366720.shtml',
          title='16th China Airshow rescheduled to December 7-13 in Zhuhai, featuring multiple new equipment displays - Global Times',
          text="The 16th China International Aviation and Aerospace Exhibition, also known as Airshow China, will be held from December 7 to 13, 2026, in Zhuhai, South China's Guangdong Province, following relevant approvals, the Zhuhai Airshow Group Co Ltd said in an announcement on Friday.")
src = json.loads(norm['sources']); src.append(LUM); src.append(GT); norm['sources'] = json.dumps(src, ensure_ascii=False)


def stop(name, venue, city, sid, evidence, date, time, minutes=90, kind='attraction', **extra):
    return dict(dict(name=name, venue=venue, city=city, required_event='', kind=kind, source_id=sid, start='', end='',
                     date_evidence='', evidence=evidence, visit_date=date, visit_time=time, duration_minutes=minutes,
                     opening_time='', closing_time='', time_evidence='', closure_evidence='', admission=''), **extra)


Z, M = 'Zhuhai', 'Macau'
candidates = [
    # Current events found on the saved pages
    stop('Airshow China 2026', 'Zhuhai International Airshow Center', Z, 'S11',
         'Airshow China 2026 (16th China International Aviation & Aerospace Exhibition) starts on December 7, 2026 at Zhuhai International Airshow Center.',
         '2026-12-11', '10:00', 180, kind='event', start='2026-12-07', end='2026-12-13', date_source_id='S91',
         date_evidence="The 16th China International Aviation and Aerospace Exhibition, also known as Airshow China, will be held from December 7 to 13, 2026, in Zhuhai, South China's Guangdong Province, following relevant approvals, the Zhuhai Airshow Group Co Ltd said in an announcement on Friday."),
    stop('Light up Macao 2026', 'Nam Van District', M, 'S90',
         'Light up Macao 2026 LIGHT UP MACAO | ILUMINAR MACAU Starlight‧Transformation: The Light Journey in Macao 2026.12.05 — 2027.01.10',
         '2026-12-15', '19:00', 120, kind='event', start='2026-12-05', end='2027-01-10',
         date_evidence='Light up Macao 2026 LIGHT UP MACAO | ILUMINAR MACAU Starlight‧Transformation: The Light Journey in Macao 2026.12.05 — 2027.01.10',
         opening_time='18:00', time_evidence='Lights on at 18:00'),
    # Zhuhai attractions
    stop("Lovers' Road", "Lovers' Road", Z, 'S33',
         "What surprised us was how much of the coast is free. There is no gate, no ticket booth, no opening hour on Lovers' Road. You just step onto the promenade and walk.",
         '2026-12-10', '19:00', 60, opening_time='00:00', closing_time='23:59',
         time_evidence="There is no gate, no ticket booth, no opening hour on Lovers' Road."),
    stop('Zhuhai Museum', 'Zhuhai Museum', Z, 'S34',
         '🏺 Discovering Song-Era Ceramics at Zhuhai Museum I enjoyed exploring this ceramics exhibition at Zhuhai Museum. The displays introduced the history and artistry of Chaozhou porcelain, with elegant bowls, vases and kiln pieces that revealed the skill behind each shape and glaze.',
         '2026-12-12', '09:30', 120, opening_time='09:00', closing_time='17:00',
         time_evidence='Zhuhai Museum Opening times: Open: 9:00 AM–5:00 PM(Admission ends at 4:30 PM)'),
    stop('Zhuhai Grand Theater (Sun and Moon Shells)', 'Yeli Island', Z, 'S33',
         'The Zhuhai Grand Theater, two shell-shaped structures on Yeli Island, is free to approach and free to photograph from outside. Performances are ticketed separately.',
         '2026-12-12', '16:00', 60),
    stop('Zhuhai Fisher Girl Statue', 'Zhuhai Fisher Girl Statue', Z, 'S54',
         'Stop by the iconic Zhuhai Fisher Girl Statue: Symbolizing the beauty and purity of Zhuhai, this seaside statue is a must-see landmark and a fantastic photo opportunity.',
         '2026-12-11', '16:00', 60),
    stop('Doumen Old Street', 'Doumen Old Street', Z, 'S54',
         "Start your journey at Doumen Old Street: This historic street gives a glimpse into traditional Chinese architecture and culture, offering a blend of old-time charm with a serene environment. It's a perfect place to start your exploration of Zhuhai’s history.",
         '2026-12-12', '13:30'),
    stop('Love Post Office', 'Love Post Office', Z, 'S54',
         'Visit the Love Post Office: A unique romantic spot, this small yet charming post office is perfect for taking pictures and even sending love letters, making it a popular attraction for couples.',
         '2026-12-11', '17:00', 45),
    stop('Wanzai Seafood Street', 'Wanzai Seafood Street', Z, 'S51',
         "Dinner at Wanzai Seafood Street, Zhuhai's most famous food strip, right next to the Macau border with views of the Macau casino skyline glittering across the water.",
         '2026-12-12', '19:00'),
    stop('Jingshan Park', 'Jingshan (Prospect Hill) Park', Z, 'S51',
         "Hike up Jingshan (Prospect Hill) Park, Zhuhai's highest point with a panoramic view of the city, the coast, and Macau in the distance. The 1-hour trail winds through subtropical forest with exercise stations along the way.",
         '2026-12-11', '09:00'),
    stop('Hengqin Island', 'Hengqin New Area', Z, 'S53',
         'Hengqin Island is an integral part of Zhuhai and has been developed as a special economic zone known as the Hengqin New Area. It is connected to Macau by the Lotus Bridge and features a number of major developments, including the University of Macau campus, theme parks, luxury resorts, and a financial district.',
         '2026-12-13', '09:30'),
    stop('Chimelong Ocean Kingdom', 'Chimelong Ocean Kingdom', Z, 'S12',
         'Dive into the magic of Chimelong Ocean Kingdom. Home to a massive aquarium, adorable penguins, and thrilling rides, the day wraps up with a spectacular night show you won\'t want to miss.',
         '2026-12-13', '10:00', 240),
    stop('New Yuanming Palace', 'New Yuanming Palace', Z, 'S12',
         'DAY 3 | Heritage and Culture 🏯 Admire the traditional Chinese architecture at New Yuanming Palace.',
         '2026-12-12', '10:00', 120),
    stop('Beishan Village', 'Beishan Village', Z, 'S12',
         'Afterward, wander through Beishan Village, a trendy historic neighborhood packed with chic cafes and',
         '2026-12-12', '14:30'),
    # Macau attractions
    stop('Senado Square', 'Senado Square', M, 'S30',
         'For one day in Macau, focus on the historic centre: see Senado Square and the Ruins of St. Paul’s, then choose a museum or A-Ma Temple.',
         '2026-12-14', '09:30', 60),
    stop("Ruins of St. Paul's", "Ruins of St. Paul's", M, 'S30',
         'For one day in Macau, focus on the historic centre: see Senado Square and the Ruins of St. Paul’s, then choose a museum or A-Ma Temple.',
         '2026-12-14', '10:45', 60),
    stop('Macao Museum', 'Macao Museum', M, 'S30',
         'Macao Museum is a good choice if you want to add a museum visit to the day; its schedule and admission rules are worth checking before you set out. It is open from 10:00 to 18:00, with last entry at 17:30, and is closed on Mondays except on public holidays.',
         '2026-12-15', '10:00', 120, opening_time='10:00', closing_time='18:00',
         time_evidence='It is open from 10:00 to 18:00, with last entry at 17:30, and is closed on Mondays except on public holidays.',
         closure_evidence='It is open from 10:00 to 18:00, with last entry at 17:30, and is closed on Mondays except on public holidays.'),
    stop('Monte Fort', 'Monte Fort', M, 'S26',
         'Today, Monte Fort offers panoramic views over Macau and the historic ruins below, surrounded by gardens and historic cannons that recall its military past.',
         '2026-12-15', '12:30', 60),
    stop('A-Ma Temple', 'A-Ma Temple', M, 'S48',
         'The A-Ma Temple gets its most atmospheric incense before 9 AM.', '2026-12-16', '09:00', 60),
    stop('Macau Tower', 'Macau Tower', M, 'S26',
         'Macau Tower is one of the world’s top independent observation towers, ranking among the ten tallest of its kind and a proud member of the World Federation of Great Towers. Standing at 338 meters (1,109 feet) tall with 58 floors, it is one of Macau’s most recognizable landmarks and offers breathtaking panoramic views of the city and neighboring Zhuhai.',
         '2026-12-16', '16:00'),
    stop('Taipa Village', 'Taipa Village', M, 'S46',
         'Across the water from the Macau Peninsula, Taipa Village preserves a more intimate, low-rise version of the city’s heritage. Narrow lanes lined with pastel townhouses, small temples and local restaurants invite slow wandering, while restored heritage houses showcase how Macanese and Portuguese families once lived.',
         '2026-12-13', '15:00', 120),
    stop('Coloane Village', 'Coloane Village', M, 'S46',
         'Coloane Village still feels like a quiet fishing settlement, with a main square facing the waterfront, small churches and simple eateries serving fresh seafood and traditional snacks.',
         '2026-12-16', '13:30', 120),
    stop('Three Lamps food lanes', 'Rotunda de Carlos da Maia', M, 'S43',
         "Around the Rotunda de Carlos da Maia ('Three Lamps') the lanes hide Macao's Southeast Asian kitchens — Ya Xin Burmese Restaurant on Rua de Fernão Mendes Pinto is the name everyone gives, plus congee at Luk Kee and dim sum at Lung Wah.",
         '2026-12-15', '15:00', 60),
    stop('Kun Iam Statue Waterfront', 'Leisure Area of Kun Iam Statue Waterfront', M, 'S4',
         'The first stop is the Leisure Area of Kun Iam Statue Waterfront, a long waterfront park where you can gaze at the Hong Kong-Zhuhai-Macau Bridge and the glittering sea up close—every snapshot looks like a postcard.',
         '2026-12-14', '14:00', 60),
    stop('Macao Grand Prix Museum', 'New Reclamation Area (Shanghai Street)', M, 'S4',
         'The second stop is the New Reclamation Area (Shanghai Street), close to the Macao Grand Prix Museum, where racing fans can immerse themselves in the speed and thrill of the Grand Prix.',
         '2026-12-14', '15:30'),
]

plan = code(APP, 'plan', text=json.dumps({'candidates': candidates}, ensure_ascii=False), text_2='{"candidates":[]}',
            sources=norm['sources'], sources_2=norm['sources_2'], context=prep['context'], diagnostics=norm['search_diagnostics'])
# Images: Wikimedia Commons files (the workflow's Tavily image search is not used here); each URL is checked live.
import urllib.request
PHOTOS = {"Ruins of St. Paul's": ('https://thumb.wikimedia.org/wikipedia/commons/thumb/5/55/The_Ruins_of_St._Paul%27s_in_Macau.jpg/1280px-The_Ruins_of_St._Paul%27s_in_Macau.jpg', "Ruins of St. Paul's, Macau — BenjPhoto, CC BY-SA 4.0, Wikimedia Commons"),
          'Zhuhai Fisher Girl Statue': ('https://thumb.wikimedia.org/wikipedia/commons/thumb/5/5b/Zhuhai_Fisher_Girl_statue_dllu.jpg/1280px-Zhuhai_Fisher_Girl_statue_dllu.jpg', 'Fisher Girl statue, Zhuhai — Dllu, CC BY-SA 4.0, Wikimedia Commons'),
          'Senado Square': ('https://thumb.wikimedia.org/wikipedia/commons/thumb/f/f1/Senado_Square%2C_Macau_-_20101117.jpg/1280px-Senado_Square%2C_Macau_-_20101117.jpg', 'Senado Square, Macau — Jacklee, CC BY-SA 3.0, Wikimedia Commons')}
sched = json.loads(plan['plan'])['scheduled']
accepted, st = [], {}
for c in sched:
    if c['name'] in PHOTOS and len(accepted) < 3:
        url, label = PHOTOS[c['name']]
        import time; time.sleep(3)
        r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'trip-guide-builder/1.0'}), timeout=30)
        i = len(accepted) + 1
        st[f'status_{i}'], st[f'headers_{i}'] = r.status, {'content-type': r.headers.get('Content-Type', '')}
        accepted.append(dict(candidate_id=c['id'], url=url, label=label, description=label))
out = code(APP, 'render', plan=plan['plan'], selection=json.dumps({'accepted': accepted}), **st)
q = json.loads(out['quality_report'])
OUT.mkdir(parents=True, exist_ok=True)
(OUT/'workflow-itinerary.md').write_text(out['itinerary'], encoding='utf-8')
(OUT/'quality-report.json').write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding='utf-8')
(OUT/'candidate-database.json').write_text(out['candidate_database'], encoding='utf-8')
(OUT/'run-metadata.json').write_text(json.dumps(dict(
    inputs=inp, label='LABELLED TEST RUN - not SPEC L3/L4',
    search='real pages saved from the 2026-12-10 live run (no new searches)',
    model='assistant-written answer from those pages; NOT Claude Sonnet via Dify, NOT gpt-4o-mini',
    images='3 Wikimedia Commons files, URL checked live (status and content type)', dify_server=False), ensure_ascii=False, indent=1), encoding='utf-8')
print({k: q[k] for k in ('requirements_met', 'coverage_met', 'attractions_met', 'current_events_met', 'complete', 'scheduled', 'target_stops', 'attractions', 'events')})
print(q['stops_by_day']); print(q['attractions_by_day']); print(q['attractions_by_city'])
print(json.dumps(q['rejected'], ensure_ascii=False)[:2500])
print(json.dumps(q.get('unscheduled', {}), ensure_ascii=False)[:1500])
print(q['warnings'])

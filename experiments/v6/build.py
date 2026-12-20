"""Build the v6 showcase trip-planner workflow (Dify DSL) from nodes/*.py.

Graph: start -> prepare -> searches -> collect -> plan -> tidy -> photo iteration
       -> render -> Word export -> end
"""
import copy
import json
import uuid
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT.parent / 'v5.2/dist/trip-planner-v5.2-word.yaml'
DIST = ROOT / 'dist'
P = 1796000000000
ID = {name: str(P + offset) for name, offset in
      [('start', 0), ('prepare', 1), ('collect', 2), ('plan', 3), ('tidy', 4), ('render', 6), ('word', 7), ('end', 8)]}
SEARCH = [str(P + 100 + i) for i in range(1, 9)]
PHOTO = {k: str(P + 500 + i) for i, k in enumerate(
    ['iteration', 'start', 'search', 'select', 'check', 'backup', 'result'])}
# Some image hosts (e.g. Wikimedia) reject checks without a User-Agent that names a contact URL; set one after import.
USER_AGENT = 'TripPlannerWorkflow/2.0 (Dify workflow; photo URL check)'

SYSTEM = '''You are an expert local travel planner writing a polished, ready-to-use trip guide.
Use ONLY places, events, restaurants and facts found in the numbered web sources. Never invent a place, event, date, venue, price or opening hour. Every item must cite the source id (e.g. "S4") of a page that names it.

Return JSON only, in exactly this shape:
{"title":"short inviting trip title",
 "summary":"3-4 warm sentences selling the trip: what makes these days special",
 "hero_query":"image search for one iconic landmark of the trip, e.g. 'Ruins of St. Paul's Macau'",
 "events":[{"name":"","start":"YYYY-MM-DD","end":"YYYY-MM-DD","time":"e.g. 18:00-22:00 nightly","place":"venue","city":"","tickets":"admission/ticket note from the source, or 'Check with the organiser'","source":"S1"}],
 "days":[{"date":"YYYY-MM-DD","city":"","theme":"one-line theme","photo":"the day's most photogenic outdoor landmark, for the photo search, e.g. 'Zhuhai Grand Theatre'",
          "stops":[{"time":"HH:MM","name":"place or event name as written in the source","place":"venue / area","kind":"attraction|event|food","description":"2-3 vivid sentences in your own words: what the traveller sees and does there","source":"S1"}],
          "lunch":{"name":"","note":"one line","source":"S1"},
          "dinner":{"name":"","note":"one line","source":"S1"}}],
 "alternatives":[{"name":"","place":"","city":"","kind":"attraction|food","description":"","source":"S1"}],
 "tips":[{"title":"Border crossing","text":"1-2 practical sentences","source":"S1"}]}

Planning rules:
- One entry in "days" for every trip date, every day filled: 3-4 stops on full days. On the first day only plan from the given arrival time (often just one relaxed evening stop or dinner).
- Two cities: choose one transfer date before writing the daily plan. Stay in the first city until that date, then stay in the second city for EVERY remaining day. Never return to the first city, even on the last day. Match the transfer date to dated events and leave the transfer morning free.
- "events": write the event's actual complete start and end dates as published, even if it begins before or ends after the trip. Do not shorten the dates to fit the itinerary. Pick at least two distinct events with a specific date, time, venue and admission evidence from a page naming the event (official venue or organiser listings preferred). Schedule each as a stop (kind "event", same name) on its actual day and in its city. Do not schedule events with unspecified hours or trade-only sessions.
- For every event, copy a specific venue or named festival zone exactly as written in that event's cited source. Prefer the official organiser's information when available. Include source-supported admission information; if it is unavailable, say 'Check with the organiser'.
- Sensible times: light festivals, night views, night markets and seafood dinners in the evening (after 18:30); museums, temples and parks in the daytime; nothing before 08:30; leave time for lunch (12:00-13:30) and travel between stops. Avoid a museum's stated closing day.
- Every full day needs both lunch and dinner, even on festival and transfer days. A late-arrival day needs dinner only. Name real restaurants or food streets using the exact wording and source ID of the food page; choose a place in the day's city and near the planned sights. Never use 'N/A', 'local eateries', or unnamed festival stalls as a meal. Repeat a good food district if necessary.
- Mix famous sights with local food streets and waterfront walks; match the traveller's interests.
- Each day's photo must name a specific real stop in that day's city, and the stop names should be the exact place names, without prefixes such as 'Visit' or 'Lunch at'.
- Give 6-10 extra "alternatives" in both cities, including at least two sourced food options per city, and 4-5 "tips" (border crossing if relevant, transport, money, weather, etiquette). Cite the individual page that actually supports each tip.
JSON only.'''

USER = '''Trip: {{#%s.context#}}

Web sources:
{{#%s.brief#}}''' % (ID['prepare'], ID['collect'])


def edge(a, b, ta, tb):
    return dict(data=dict(isInIteration=False, isInLoop=False, sourceType=ta, targetType=tb),
                id=f'{a}-source-{b}-target', source=a, sourceHandle='source', target=b, targetHandle='target', type='custom', zIndex=0)


def node(nid, data, x, y):
    return dict(data=dict(dict(desc='', selected=False), **data), height=90, id=nid, position=dict(x=x, y=y),
                positionAbsolute=dict(x=x, y=y), selected=False, sourcePosition='right', targetPosition='left',
                type='custom', width=242, zIndex=0)


def code_node(nid, title, file, variables, outputs, x, y):
    return node(nid, dict(type='code', title=title, code_language='python3',
                          code=(ROOT / 'nodes' / file).read_text(encoding='utf-8'),
                          variables=[dict(variable=v, value_selector=sel) for v, sel in variables],
                          outputs={o: dict(type=t, children=None) for o, t in outputs}), x, y)


def http_node(nid, title, method, url, headers, body_ref, x, y, timeout=(10, 30, 10), retries=1):
    body = dict(type='raw-text', data=[dict(id=str(uuid.uuid5(uuid.NAMESPACE_URL, nid)), key='', type='text', value=body_ref)]) \
        if body_ref else dict(type='none', data=[])
    return node(nid, dict(type='http-request', title=title, method=method, url=url, headers=headers, params='', body=body,
                          authorization=dict(config=None, type='no-auth'), ssl_verify=True, variables=[],
                          timeout=dict(connect=timeout[0], read=timeout[1], write=timeout[2], max_connect_timeout=0,
                                       max_read_timeout=0, max_write_timeout=0),
                          retry_config=dict(max_retries=retries, retry_interval=1000, retry_enabled=retries > 0),
                          error_strategy='default-value',
                          default_value=[dict(key='body', type='string', value='{"error":"request_failed"}'),
                                         dict(key='status_code', type='number', value=0),
                                         dict(key='headers', type='object', value={})]), x, y)


def photo_iteration(tav):
    """Search and verify one photo per job, with bounded parallelism."""
    container = node(PHOTO['iteration'], dict(type='iteration', title='Find and check photos',
                     start_node_id=PHOTO['start'], iterator_selector=[ID['tidy'], 'image_jobs'],
                     output_selector=[PHOTO['result'], 'result'], output_type='array[object]',
                     is_parallel=True, parallel_nums=4, error_handle_mode='terminated', flatten_output=False),
                     1800, 400)
    container.update(width=1500, height=420, zIndex=1)
    start = dict(id=PHOTO['start'], type='custom-iteration-start', parentId=PHOTO['iteration'],
                 extent='parent', draggable=False, selectable=False, width=44, height=48, zIndex=1002,
                 position=dict(x=24, y=100), positionAbsolute=dict(x=1824, y=500),
                 data=dict(type='iteration-start', title='', desc='', isInIteration=True))
    search = http_node(PHOTO['search'], 'Search photo', 'post', 'https://api.tavily.com/search', tav,
                       '{{#%s.item#}}' % PHOTO['iteration'], 120, 100)
    select = code_node(PHOTO['select'], 'Select photo candidates', 'photo_select.py',
                       [('job', [PHOTO['iteration'], 'item']), ('index', [PHOTO['iteration'], 'index']),
                        ('response', [PHOTO['search'], 'body'])],
                       [('selected', 'string'), ('url', 'string'), ('backup', 'string')], 380, 100)
    headers = 'Range:bytes=0-2047\nAccept:image/*\nUser-Agent:{{#env.PHOTO_CHECK_USER_AGENT#}}'
    check = http_node(PHOTO['check'], 'Check photo', 'get', '{{#%s.url#}}' % PHOTO['select'],
                      headers, None, 640, 60, timeout=(5, 10, 5), retries=0)
    backup = http_node(PHOTO['backup'], 'Check backup', 'get', '{{#%s.backup#}}' % PHOTO['select'],
                       headers, None, 640, 220, timeout=(5, 10, 5), retries=0)
    result = code_node(PHOTO['result'], 'Choose checked photo', 'photo_result.py',
                       [('selected', [PHOTO['select'], 'selected']),
                        ('status', [PHOTO['check'], 'status_code']), ('headers', [PHOTO['check'], 'headers']),
                        ('backup_status', [PHOTO['backup'], 'status_code']),
                        ('backup_headers', [PHOTO['backup'], 'headers'])],
                       [('result', 'object')], 920, 100)
    children = [start, search, select, check, backup, result]
    for child in children:
        child['parentId'] = PHOTO['iteration']
        child['extent'] = 'parent'
        child['data'].update(isInIteration=True, iteration_id=PHOTO['iteration'])
        if child is not start:
            child['positionAbsolute'] = dict(x=1800 + child['position']['x'], y=400 + child['position']['y'])
    links = [(start, search), (search, select), (select, check), (select, backup), (check, result), (backup, result)]
    edges = []
    for source, target in links:
        link = edge(source['id'], target['id'], source['data']['type'], target['data']['type'])
        link['data'].update(isInIteration=True, iteration_id=PHOTO['iteration'])
        edges.append(link)
    return [container] + children, edges


def build():
    tpl = yaml.safe_load(TEMPLATE.read_text(encoding='utf-8'))
    tnodes = {n['id']: n for n in tpl['workflow']['graph']['nodes']}
    app = copy.deepcopy({k: v for k, v in tpl.items() if k != 'workflow'})
    for dependency in app.get('dependencies', []):
        identifier = dependency['value'].get('marketplace_plugin_unique_identifier', '')
        if identifier.startswith('langgenius/openai:'):
            dependency['value']['marketplace_plugin_unique_identifier'] = 'langgenius/openai:1.3.0@0104077dc29a3f6547dd53763c7817da71fcafda6f8ae2b5b404fbf21f7a2792'
    app['app'].update(name='Trip Planner · showcase guide (v6)', icon='🧳',
                      description='Searches events, sights and food for one or two cities, plans every day with one model call, '
                                  'fixes timings in code, adds checked photos and exports a polished Word guide.')
    app['site']['title'] = 'Trip Planner'
    wf = copy.deepcopy(tpl['workflow'])
    wf['environment_variables'] = [dict(description='Tavily search API key; enter privately after importing.',
                                        id='6a8c6f62-31c4-4b5e-9a57-6c3f0f6f2a01', name='TAVILY_API_KEY',
                                        selector=['env', 'TAVILY_API_KEY'], value='', value_type='secret'),
                                   dict(description='User-Agent for the photo checks. Add your contact URL, e.g. "TripPlanner/2.0 (+https://your.site)"; '
                                                    'some hosts block checks without one.',
                                        id='6a8c6f62-31c4-4b5e-9a57-6c3f0f6f2a02', name='PHOTO_CHECK_USER_AGENT',
                                        selector=['env', 'PHOTO_CHECK_USER_AGENT'], value=USER_AGENT, value_type='string')]
    start = copy.deepcopy(tnodes['1795700000000'])
    start['id'] = ID['start']
    start['data']['title'] = 'Trip request'
    start['data']['variables'] = [
        dict(variable='request', label='What trip do you want?', type='paragraph', required=True, max_length=600, options=[],
             default='I want a one week trip from now, include real events this week for Zhuhai and Macau'),
        dict(variable='cities', label='Cities (one or two, comma separated)', type='text-input', required=True, max_length=100,
             options=[], default='Zhuhai, Macau'),
        dict(variable='interests', label='Interests', type='text-input', required=False, max_length=200, options=[],
             default='AI and technology, festivals and markets, culture, local food, waterfront walks'),
        dict(variable='start_date', label='Start date (YYYY-MM-DD, optional)', type='text-input', required=False, max_length=10, options=[], default=''),
        dict(variable='end_date', label='End date (YYYY-MM-DD, optional)', type='text-input', required=False, max_length=10, options=[], default=''),
        dict(variable='client_date', label="Today's date (YYYY-MM-DD)", type='text-input', required=False, max_length=10, options=[], default=''),
        dict(variable='client_time', label='Current time (HH:MM, if the trip starts today)', type='text-input', required=False, max_length=5, options=[], default=''),
    ]
    st = ID['start']
    nodes = [start,
             code_node(ID['prepare'], 'Understand the request', 'prepare.py',
                       [(v, [st, v]) for v in ('request', 'cities', 'start_date', 'end_date', 'interests', 'client_date', 'client_time')],
                       [('context', 'string')] + [(f'body_{i}', 'string') for i in range(1, 9)], 300, 400)]
    edges = [edge(st, ID['prepare'], 'start', 'code')]
    tav = 'Content-Type:application/json\nAuthorization:Bearer {{#env.TAVILY_API_KEY#}}'
    for i, sid in enumerate(SEARCH, 1):
        nodes.append(http_node(sid, f'Search {i}', 'post', 'https://api.tavily.com/search', tav,
                               '{{#%s.body_%d#}}' % (ID['prepare'], i), 600, (i - 1) * 110))
        edges += [edge(ID['prepare'], sid, 'code', 'http-request'), edge(sid, ID['collect'], 'http-request', 'code')]
    nodes.append(code_node(ID['collect'], 'Collect search results', 'collect.py',
                           [('context', [ID['prepare'], 'context'])] + [(f'r{i}', [sid, 'body']) for i, sid in enumerate(SEARCH, 1)],
                           [('sources', 'string'), ('brief', 'string'), ('diagnostics', 'string')], 900, 400))
    llm = copy.deepcopy(tnodes['1795700000006'])
    llm['id'] = ID['plan']
    llm['position'] = llm['positionAbsolute'] = dict(x=1200, y=400)
    llm['data'].update(title='Plan the whole trip', model=dict(completion_params=dict(temperature=0.4, max_tokens=16000),
                                                               mode='chat', name='gpt-4o-mini', provider='langgenius/openai/openai'),
                       prompt_template=[dict(id=str(uuid.uuid5(uuid.NAMESPACE_URL, 'v6-system')), role='system', text=SYSTEM),
                                        dict(id=str(uuid.uuid5(uuid.NAMESPACE_URL, 'v6-user')), role='user', text=USER)],
                       default_value=[dict(key='text', type='string', value='{}')])
    nodes.append(llm)
    edges.append(edge(ID['collect'], ID['plan'], 'code', 'llm'))
    nodes.append(code_node(ID['tidy'], 'Tidy timings and check places', 'tidy.py',
                           [('plan', [ID['plan'], 'text']), ('sources', [ID['collect'], 'sources']), ('context', [ID['prepare'], 'context'])],
                           [('itinerary', 'string'), ('report', 'string'), ('image_jobs', 'array[string]')], 1500, 400))
    edges.append(edge(ID['plan'], ID['tidy'], 'llm', 'code'))
    photo_nodes, photo_edges = photo_iteration(tav)
    nodes += photo_nodes
    edges += photo_edges
    edges.append(edge(ID['tidy'], PHOTO['iteration'], 'code', 'iteration'))
    nodes.append(code_node(ID['render'], 'Write the guide', 'render.py',
                           [('itinerary', [ID['tidy'], 'itinerary']), ('photos_data', [PHOTO['iteration'], 'output']),
                            ('sources', [ID['collect'], 'sources']), ('report', [ID['tidy'], 'report']),
                            ('diagnostics', [ID['collect'], 'diagnostics'])],
                           [('guide', 'string'), ('report', 'string')], 3400, 400))
    edges.append(edge(PHOTO['iteration'], ID['render'], 'iteration', 'code'))
    word = copy.deepcopy(tnodes['1795700000030'])
    word['id'] = ID['word']
    word['position'] = word['positionAbsolute'] = dict(x=3700, y=400)
    word['data']['title'] = 'Export to Word'
    word['data']['tool_parameters'] = dict(md_text=dict(type='mixed', value='{{#%s.guide#}}' % ID['render']),
                                           output_filename=dict(type='mixed', value='Trip-guide'))
    end = copy.deepcopy(tnodes['1795700000014'])
    end['id'] = ID['end']
    end['position'] = end['positionAbsolute'] = dict(x=4000, y=400)
    end['data']['title'] = 'Trip guide'
    end['data']['outputs'] = [dict(variable='word_document', value_type='array[file]', value_selector=[ID['word'], 'files']),
                              dict(variable='guide', value_type='string', value_selector=[ID['render'], 'guide']),
                              dict(variable='report', value_type='string', value_selector=[ID['render'], 'report'])]
    nodes += [word, end]
    edges += [edge(ID['render'], ID['word'], 'code', 'tool'), edge(ID['word'], ID['end'], 'tool', 'end')]
    wf['graph'] = dict(nodes=nodes, edges=edges, viewport=dict(x=0, y=0, zoom=0.6))
    app['workflow'] = wf
    return app


def without_word(app):
    """Same graph ending at the guide text (for the local engine, which has no Dify plugin daemon)."""
    app = copy.deepcopy(app)
    g = app['workflow']['graph']
    g['nodes'] = [n for n in g['nodes'] if n['id'] != ID['word']]
    g['edges'] = [e for e in g['edges'] if ID['word'] not in (e['source'], e['target'])] + [edge(ID['render'], ID['end'], 'code', 'end')]
    end = next(n for n in g['nodes'] if n['id'] == ID['end'])
    end['data']['outputs'] = [o for o in end['data']['outputs'] if o['variable'] != 'word_document']
    app['dependencies'] = [d for d in app['dependencies'] if 'md_exporter' not in d['value']['marketplace_plugin_unique_identifier']]
    return app


def write(app, name):
    DIST.mkdir(exist_ok=True)
    text = yaml.safe_dump(app, allow_unicode=True, sort_keys=False, width=4096)
    (DIST / f'{name}.yml').write_text(text, encoding='utf-8')
    return text


if __name__ == '__main__':
    app = build()
    write(app, 'trip-planner-v6')
    write(without_word(app), 'trip-planner-v6-local')
    print('nodes', len(app['workflow']['graph']['nodes']))

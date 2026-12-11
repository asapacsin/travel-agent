"""Run the actual Graphon engine pinned by Dify 1.19.0 with controlled adapters.

HTTP request and LLM nodes are real Graphon nodes; replace only external HTTP /
model transports and the Linux sandbox executor. This is not a Dify server.
Only run trusted local workflow code: LocalExecutor is not a security sandbox.
"""
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
import copy
import json
import subprocess
import sys
import threading
import yaml

from graphon.dsl import loads, inspect
from graphon.http import HttpResponse
from graphon.variables.segments import ArrayFileSegment
from graphon.engine_events.graph import GraphRunSucceededEvent, GraphRunPartialSucceededEvent
from graphon.model_runtime.entities.common_entities import I18nObject
from graphon.model_runtime.entities.llm_entities import LLMResult, LLMUsage
from graphon.model_runtime.entities.message_entities import AssistantPromptMessage
from graphon.model_runtime.entities.model_entities import AIModelEntity, FetchFrom, ModelType

ROOT = Path(__file__).resolve().parent
IDS = {'prepare':'1795700000001','normalize':'1795700000005','plan':'1795700000007',
       'images':'1795700000011','select':'1795700000015','render':'1795700000013'}
DEFAULT_INPUT = dict(city='Macau', start_date='2026-12-05', end_date='2026-12-06', interests='AI, exhibitions')


class LocalExecutionError(ValueError):
    pass


class LocalExecutor:
    def __init__(self, *args, **kwargs):
        pass

    def execute(self, *, language, code, inputs):
        assert str(language) == 'python3'
        # Fresh process mimics serialization and code isolation. No network is used by code nodes.
        runner = "import json,sys\np=json.load(sys.stdin)\nns={}\nexec(compile(p['code'],'workflow-node','exec'),ns)\nprint(json.dumps(ns['main'](**p['inputs']),ensure_ascii=False))"
        result = subprocess.run([sys.executable, '-I', '-X', 'utf8', '-c', runner], input=json.dumps(dict(code=code, inputs=inputs)),
            text=True, encoding='utf-8', capture_output=True, timeout=15)
        if result.returncode:
            # Keep diagnostics useful without dumping a prompt, request, or environment.
            raise LocalExecutionError(result.stderr.strip().splitlines()[-1])
        return json.loads(result.stdout)

    def is_execution_error(self, error):
        return isinstance(error, (LocalExecutionError, subprocess.TimeoutExpired))


class ModelAdapter:
    def __init__(self, scenario, **kwargs):
        self.scenario = scenario
        self.provider = kwargs['provider']
        self.model_name = kwargs['model_name']
        self.parameters = kwargs.get('parameters', {})
        self.stop = []

    def get_model_schema(self):
        return AIModelEntity(model=self.model_name, label=I18nObject(en_US=self.model_name), model_type=ModelType.LLM,
            fetch_from=FetchFrom.CUSTOMIZABLE_MODEL, model_properties={}, parameter_rules=[])

    def get_llm_num_tokens(self, prompt_messages):
        return sum(len(str(m.content))//3 for m in prompt_messages)

    def invoke_llm(self, *, prompt_messages, **kwargs):
        content = '\n'.join(str(m.content) for m in prompt_messages)
        extraction = 'candidates' in str(prompt_messages[0].content)
        if self.scenario.get('model_failure'):
            raise ValueError('Simulated model unavailable')
        if extraction:
            gapfill = 'A code check of the current schedule found' in content
            topup = gapfill or 'Places already proposed' in content
            if gapfill:
                # Round k of the SPEC 5.1 loop; the prompt carries the code-computed gaps.
                k = self.gap_rounds = getattr(self, 'gap_rounds', 0) + 1
                self.gap_prompts = getattr(self, 'gap_prompts', []) + [content.split('A code check of the current schedule found', 1)[1][:2000]]
                rows = copy.deepcopy((self.scenario.get('gapfill_candidates') or [[], []])[k - 1] if k <= 2 else [])
            else:
                rows = copy.deepcopy(self.scenario.get('topup_candidates' if topup else 'candidates', []))
            if any(isinstance(r, dict) and '_url' in r for r in rows):
                # Parallel searches finish in any order, so fixtures cite sources by URL; resolve to this run's IDs.
                ids = {}
                for line in str(prompt_messages[-1].content).splitlines():
                    if 'sources:' in line:
                        for s in json.loads(line.split('sources:', 1)[1]):
                            ids[s['url']] = s['id']
                for r in rows:
                    if isinstance(r, dict) and '_url' in r:
                        r['source_id'] = ids.get(r.pop('_url'), 'missing')
            answer = json.dumps({'candidates': rows}, ensure_ascii=False) if topup else self.scenario.get('model_text', json.dumps({'candidates': rows}, ensure_ascii=False))
        else:
            user = str(prompt_messages[-1].content)
            plan_text, image_text = user.split('Images:',1)
            plan = json.loads(plan_text.split('Plan:',1)[1])
            images = json.loads(image_text)
            matches = []
            for c in plan['image_targets']:
                eligible = [a for a in images if a['candidate_id']==c['id'] and c['name'] in a['description']]
                if eligible:
                    matches.append(dict(candidate_id=c['id'],image_id=eligible[0]['id'],label='reference photo'))
            answer = self.scenario.get('match_text', json.dumps({'matches':matches}))
        if '{{#' in content:
            raise AssertionError('An unresolved variable reached the model')
        return LLMResult(model=self.model_name, prompt_messages=list(prompt_messages),
            message=AssistantPromptMessage(content=answer), usage=LLMUsage.empty_usage())


class SearchAdapter:
    request_error = ConnectionError
    max_retries_exceeded_error = ConnectionError

    def __init__(self, scenario):
        self.scenario = scenario
        self.lock = scenario.setdefault('_http_lock', threading.Lock())

    def unsupported(self, *args, **kwargs):
        raise AssertionError('Unexpected HTTP method')

    head = put = delete = patch = unsupported

    def get(self, url, max_retries=0, **kwargs):
        # Image URL accessibility check: only the first bytes are requested.
        assert kwargs['headers'].get('Range') == 'bytes=0-2047', kwargs['headers']
        broken = self.scenario.get('broken_images', ())
        if broken == 'all' or url in broken:
            return HttpResponse(status_code=404, headers={'Content-Type':'text/html'}, content=b'not found')
        if url in self.scenario.get('html_images', ()):
            return HttpResponse(status_code=200, headers={'Content-Type':'text/html'}, content=b'<html></html>')
        return HttpResponse(status_code=206, headers={'Content-Type':'image/jpeg'}, content=bytes([255, 216, 255]))

    def post(self, url, max_retries=0, **kwargs):
        assert url == 'https://api.tavily.com/search'
        body = kwargs.get('content') or kwargs.get('data') or kwargs.get('json')
        if isinstance(body, bytes):
            body = body.decode()
        request = json.loads(body) if isinstance(body, str) else body
        assert isinstance(request, dict) and request.get('query')
        assert kwargs['headers'].get('Authorization') == 'Bearer simulation-only'
        is_image = bool(request.get('include_images'))
        if self.scenario.get('http_failure') or (is_image and self.scenario.get('image_failure')):
            return HttpResponse(status_code=429, headers={'Content-Type':'application/json'}, content=b'{"error":"simulated quota exhausted"}')
        if self.scenario.get('timeout'):
            raise ConnectionError('Simulated timeout')
        response = self.scenario.get('image_body' if is_image else 'search_body', {})
        if is_image and self.scenario.get('images_by_query') and isinstance(response, dict):
            # Like the real API, an image search returns images for the queried stop, not one global list.
            response = {'images': [x for x in response.get('images', []) if x['description'].split(' at ')[0] in request['query']]}
        if not is_image and 'search_by_role' in self.scenario:
            # Replay: pick the saved result set whose key words all appear in the query.
            q = request['query']
            response = next((v for k, v in self.scenario['search_by_role'].items()
                             if all(w in q for w in k.split('|'))), {'results': []})
        elif not is_image and 'search_bodies' in self.scenario:
            with self.lock:
                i = self.scenario.get('_search_index', 0)
                self.scenario['_search_index'] = i + 1
            response = self.scenario['search_bodies'][i % len(self.scenario['search_bodies'])]
        return HttpResponse(status_code=200, headers={'Content-Type':'application/json'},
            content=(response if isinstance(response,str) else json.dumps(response,ensure_ascii=False)).encode('utf-8'))


def run(app, scenario, inputs=None):
    app = copy.deepcopy(app)
    scenario = dict(scenario)
    for var in app['workflow']['environment_variables']:
        var['value'] = 'simulation-only'
    text = yaml.safe_dump(app, allow_unicode=True, sort_keys=False)
    inspect(text)  # Dify DSL importer and concrete node schemas, not a bespoke graph interpreter.
    with ExitStack() as stack:
        stack.enter_context(patch('graphon.dsl.node_factory.SandboxCodeExecutor', LocalExecutor))
        stack.enter_context(patch('graphon.dsl.node_factory.SlimLLM', lambda **kw: ModelAdapter(scenario, **kw)))
        stack.enter_context(patch('graphon.nodes.http_request.node.HttpxHttpClient', lambda: SearchAdapter(scenario)))
        # Dify stores binary responses as tool files; this adapter has no file store, so image bytes are discarded.
        stack.enter_context(patch('graphon.nodes.http_request.node.HttpRequestNode.extract_files',
                                  lambda self, url, response: ArrayFileSegment(value=[])))
        engine = loads(text, start_inputs=inputs or DEFAULT_INPUT, workers=3,
            credentials={'model_credentials':[{'vendor':'openai', 'values':{'openai_api_key':'simulation-only'}}]})
        events = list(engine.run())
    successes = [e for e in events if isinstance(e,(GraphRunSucceededEvent, GraphRunPartialSucceededEvent))]
    trace = [dict(event=type(e).__name__, node_id=getattr(e,'node_id',None),
            error=getattr(e,'error',None)) for e in events if 'Stream' not in type(e).__name__]
    if not successes:
        raise RuntimeError(json.dumps(trace[-8:], default=str))
    return dict(successes[-1].outputs), trace


def code(app, node, **kwargs):
    data = next(n['data'] for n in app['workflow']['graph']['nodes'] if n['id']==IDS[node])
    return LocalExecutor().execute(language='python3', code=data['code'], inputs=kwargs)


def fixture(days=2):
    """Synthetic evidence, never present this fixture as live travel advice."""
    rows, results = [], []
    for i in range(days*3):
        day = f'2026-12-{5+i//3:02}'
        name, venue = f'Fixture Exhibit {i+1}', f'Fixture Gallery {i+1}'
        evidence = f'{name} at {venue} presents a hands-on exhibition of interactive design.'
        date_evidence = f'{name} runs on {day}.'
        rows.append(dict(name=name, venue=venue, description='model paraphrase', kind='event', source_id=f'S{i+1}',
            start=day,end=day,date_evidence=date_evidence,evidence=evidence,visit_date=day,
            visit_time=('09:00','12:00','15:00')[i%3],duration_minutes=75,tags=['exhibitions']))
        results.append(dict(url=f'https://fixture.example/exhibit/{i+1}',title=name,content=evidence+' '+date_evidence,raw_content=''))
    return dict(candidates=rows, search_body={'results':results},
        image_body={'images':[dict(url=f'https://images.example/{i+1}.jpg',description=f'{r["name"]} at {r["venue"]}') for i,r in enumerate(rows)]})


if __name__ == '__main__':
    app = yaml.safe_load((ROOT/'dist/trip-planner-v5.2.yaml').read_text(encoding='utf-8'))
    output, trace = run(app, fixture())
    dest = ROOT/'reports'
    dest.mkdir(exist_ok=True)
    for key, value in output.items():
        if key == 'text':
            value = '> SYNTHETIC TEST FIXTURE — not live travel advice.\n\n' + value
        (dest/('simulated-itinerary.md' if key=='text' else key+'.json')).write_text(value,encoding='utf-8')
    (dest/'simulation-trace.json').write_text(json.dumps(trace,indent=2),encoding='utf-8')
    print(output['quality_report'])

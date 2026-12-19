"""Preview the v6 workflow locally: every node of dist/trip-planner-v6-local.yml runs in the Graphon engine.

- Text searches: saved Tavily responses from the Dec 10 runs, chosen by city and topic (RECORDED). No paid searches.
- Photo searches: Openverse (free, CC-licensed photos), returned in Tavily's image shape.
- Photo checks: live GET with the workflow's own headers.
- The one model call: file bridge. The prompt is written to plan.request.json; the run stops (exit 3) until
  plan.response.json exists, then re-run.
Usage: ../v5.2/.venv/Scripts/python.exe -X utf8 run_local.py --case-dir <dir> [--input input.json]
"""
import argparse
import hashlib
import json
import os
import ssl
import sys
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'v5.2'))
import httpx  # noqa: E402
import truststore  # noqa: E402
import yaml  # noqa: E402
from graphon.dsl import loads  # noqa: E402
from graphon.engine_events.graph import GraphRunSucceededEvent, GraphRunPartialSucceededEvent  # noqa: E402
from graphon.http import HttpxHttpClient, HttpResponse  # noqa: E402
from graphon.model_runtime.entities.llm_entities import LLMResult, LLMUsage  # noqa: E402
from graphon.model_runtime.entities.message_entities import AssistantPromptMessage  # noqa: E402
from graphon.variables.segments import ArrayFileSegment  # noqa: E402
from simulate import ModelAdapter, LocalExecutor  # noqa: E402

CACHE = ROOT / '../../reports/private-cache'
WORKFLOW = ROOT / 'dist/trip-planner-v6-local.yml'
# (city or '', topic word in the query) -> saved Tavily response (run folder, index)
RECORDED = [
    ('Zhuhai', 'events festivals', ('week-2026-12-10-acceptance', 4)),
    ('Zhuhai', 'top attractions', ('week-2026-12-10', 4)),
    ('Zhuhai', 'local food', ('week-2026-12-10', 9)),
    ('Macau', 'events festivals', ('week-2026-12-10-output', 11)),
    ('Macau', 'top attractions', ('week-2026-12-10', 6)),
    ('Macau', 'local food', ('week-2026-12-10', 7)),
    ('', 'border crossing', ('week-2026-12-10-acceptance', 9)),
    ('', "what's on this week", ('week-2026-12-10-final', 9)),
]
SSL = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def openverse(query):
    r = httpx.get('https://api.openverse.org/v1/images/', params=dict(q=query, page_size=6, source='flickr'),
                  headers={'User-Agent': 'TripPlannerWorkflow/2.0 (local preview)'}, verify=SSL, timeout=30)
    r.raise_for_status()
    return [dict(url=x['url'], description=f"{x.get('title', '')} — {x.get('creator', '')}, {str(x.get('license', '')).upper()} "
                                             f"{x.get('license_version', '')}, via Openverse/{x.get('source', '')}")
            for x in r.json().get('results', []) if x.get('url')]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case-dir', type=Path, required=True)
    ap.add_argument('--input', type=Path)
    ap.add_argument('--offline', action='store_true',
                    help='Use synthetic photo results and HTTP checks without network access.')
    args = ap.parse_args()
    dest = args.case_dir.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    inputs = json.loads(args.input.read_text(encoding='utf-8')) if args.input else dict(
        request='I want a one week trip from now, include real events this week for Zhuhai and Macau',
        cities='Zhuhai, Macau', interests='AI and technology, festivals and markets, culture, local food, waterfront walks',
        start_date='', end_date='', client_date='2026-12-10', client_time='17:25')
    (dest / 'input.json').write_text(json.dumps(inputs, ensure_ascii=False, indent=1), encoding='utf-8')
    app = yaml.safe_load(WORKFLOW.read_text(encoding='utf-8'))
    for v in app['workflow']['environment_variables']:
        if v['name'] == 'TAVILY_API_KEY':
            v['value'] = 'local-preview-no-key'
    log = []
    photo_cache_file = dest / 'photo-search-cache.json'
    photo_cache = json.loads(photo_cache_file.read_text(encoding='utf-8')) if photo_cache_file.exists() else {}

    class Transport(HttpxHttpClient):
        @staticmethod
        def _normalize_request_kwargs(kwargs):
            result = HttpxHttpClient._normalize_request_kwargs(kwargs)
            result['verify'] = SSL
            return result

        def post(self, url, max_retries=0, **kwargs):
            assert url == 'https://api.tavily.com/search', url
            body = kwargs.get('content') or kwargs.get('data') or kwargs.get('json')
            req = json.loads(body) if isinstance(body, (str, bytes)) else body
            q = req['query']
            if req.get('include_images'):
                if args.offline:
                    digest = hashlib.sha256(q.encode()).hexdigest()[:16]
                    images = [dict(url=f'https://photos.example/{digest}.jpg', description=q),
                              dict(url=f'https://photos.example/{digest}-backup.jpg', description=q)]
                elif q not in photo_cache:
                    photo_cache[q] = openverse(q)
                    photo_cache_file.write_text(json.dumps(photo_cache, ensure_ascii=False, indent=1), encoding='utf-8')
                if not args.offline:
                    images = photo_cache[q]
                log.append(dict(query=q, kind='photos', answered_by='synthetic' if args.offline else 'Openverse'))
                text = json.dumps(dict(query=q, results=[], images=images), ensure_ascii=False)
            else:
                hit = next((r for c, topic, r in RECORDED if (not c or q.startswith(c)) and topic in q), None)
                if hit:
                    text = (CACHE / hit[0] / f'http-{hit[1]}.response.json').read_text(encoding='utf-8')
                    log.append(dict(query=q, kind='text', answered_by=f'saved Tavily response {hit[0]}#{hit[1]}'))
                else:
                    text = json.dumps(dict(query=q, results=[]))
                    log.append(dict(query=q, kind='text', answered_by='no saved response: empty'))
            return HttpResponse(status_code=200, headers={'Content-Type': 'application/json'}, content=text.encode('utf-8'))

        def get(self, url, max_retries=0, **kwargs):
            if args.offline:
                valid = url.startswith('https://photos.example/')
                return HttpResponse(status_code=200 if valid else 404,
                                    headers={'Content-Type': 'image/jpeg' if valid else 'text/plain'}, content=b'')
            return super().get(url, max_retries=max_retries, **kwargs)

    class Bridge(ModelAdapter):
        def __init__(self, **kwargs):
            super().__init__({}, **kwargs)

        def invoke_llm(self, *, prompt_messages, **kwargs):
            req, resp = dest / 'plan.request.json', dest / 'plan.response.json'
            text = json.dumps([dict(role=str(m.role), content=m.content) for m in prompt_messages], ensure_ascii=False, indent=1)
            if resp.exists() and req.exists() and req.read_text(encoding='utf-8') != text:
                print('PROMPT_CHANGED: the saved answer was for a different prompt', flush=True)
                os._exit(4)
            req.write_text(text, encoding='utf-8')
            if not resp.exists():
                (dest / 'search-log.json').write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding='utf-8')
                print(f'MODEL_REQUEST -> {req}', flush=True)
                os._exit(3)
            answer = resp.read_text(encoding='utf-8')
            return LLMResult(model=self.model_name, prompt_messages=list(prompt_messages),
                             message=AssistantPromptMessage(content=answer), usage=LLMUsage.empty_usage())

    code_ids = {hashlib.sha256(n['data']['code'].encode()).hexdigest(): n['id']
                for n in app['workflow']['graph']['nodes'] if n['data']['type'] == 'code'}

    class Captured(LocalExecutor):
        def execute(self, **kwargs):
            result = super().execute(**kwargs)
            nid = code_ids[hashlib.sha256(kwargs['code'].encode()).hexdigest()]
            (dest / f'node-{nid}.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
            return result

    with ExitStack() as stack:
        stack.enter_context(patch('graphon.dsl.node_factory.SandboxCodeExecutor', Captured))
        stack.enter_context(patch('graphon.dsl.node_factory.SlimLLM', Bridge))
        stack.enter_context(patch('graphon.nodes.http_request.node.HttpxHttpClient', Transport))
        stack.enter_context(patch('graphon.nodes.http_request.node.HttpRequestNode.extract_files',
                                  lambda self, url, response: ArrayFileSegment(value=[])))
        engine = loads(yaml.safe_dump(app, allow_unicode=True, sort_keys=False), start_inputs=inputs, workers=3,
                       credentials={'model_credentials': [{'vendor': 'openai', 'values': {'openai_api_key': 'model-bridge'}}]})
        events = list(engine.run())
    trace = [dict(event=type(e).__name__, node_id=getattr(e, 'node_id', None), error=getattr(e, 'error', None))
             for e in events if 'Stream' not in type(e).__name__]
    (dest / 'trace.json').write_text(json.dumps(trace, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    (dest / 'search-log.json').write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding='utf-8')
    final = [e for e in events if isinstance(e, (GraphRunSucceededEvent, GraphRunPartialSucceededEvent))]
    if not final:
        print('WORKFLOW_FAILED', json.dumps([t for t in trace if t['error']][-5:], default=str), flush=True)
        sys.exit(1)
    out = dict(final[-1].outputs)
    (dest / 'guide.md').write_text(out['guide'], encoding='utf-8')
    (dest / 'report.json').write_text(out['report'], encoding='utf-8')
    (dest / 'run-metadata.json').write_text(json.dumps(dict(
        workflow=WORKFLOW.name, workflow_sha256=hashlib.sha256(WORKFLOW.read_bytes()).hexdigest(),
        engine='pinned Graphon engine (Dify graph runtime), every node of the exported graph',
        text_search='saved Tavily responses from the Dec 10 runs, chosen by city and topic (no paid searches)',
        photo_search='synthetic' if args.offline else 'Openverse stand-in for Tavily image search',
        photo_checks='simulated' if args.offline else 'live',
        model='file bridge answered by Claude Code (on Dify: gpt-4o-mini)', final_event=type(final[-1]).__name__),
        ensure_ascii=False, indent=1), encoding='utf-8')
    print('WORKFLOW_COMPLETED', type(final[-1]).__name__, flush=True)


if __name__ == '__main__':
    main()

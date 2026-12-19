"""Run the whole exported workflow graph locally on recorded search evidence (no paid searches).

- Graph: the actual pinned Graphon engine runs every node of dist/trip-planner-v5.2.yaml
  (the Word export step is done afterwards by the case's build_docx.py, standing in for md_to_docx).
- Text searches (Tavily): answered from saved Tavily responses of earlier Dec 10 runs. A query with
  no exact recording gets the saved response of the nearest recorded query (SUBSTITUTES below);
  every answer and its origin is logged in search-log.json.
- Image searches (Tavily include_images): a recorded response if the exact query was recorded,
  otherwise Wikimedia Commons search (free) shaped like a Tavily image result. Labelled in the log.
- Image URL checks (GET, 2 KB range): live.
- LLM nodes: file bridge. Each model prompt is written to <stage>.request.json; the run stops
  until <stage>.response.json exists, then the whole graph is re-run from the start (code and
  replayed searches are deterministic) and saved answers are fed back in order.

Usage: .venv/Scripts/python.exe -X utf8 run_recorded.py --case-dir <dir>
Exit 0: workflow finished. Exit 3: a model answer is needed (see printed stage).
"""
import argparse
import hashlib
import json
import os
import ssl
import sys
import urllib.parse
import urllib.request
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import truststore
import yaml
from graphon.dsl import loads
from graphon.engine_events.graph import GraphRunSucceededEvent, GraphRunPartialSucceededEvent
from graphon.http import HttpxHttpClient, HttpResponse
from graphon.model_runtime.entities.llm_entities import LLMResult, LLMUsage
from graphon.model_runtime.entities.message_entities import AssistantPromptMessage
from graphon.variables.segments import ArrayFileSegment

from simulate import ModelAdapter, LocalExecutor

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / '../../reports/private-cache'
WORKFLOW = ROOT / 'dist/trip-planner-v5.2.yaml'
# Current query (prefix) -> recorded run#index used in its place, with the reason.
SUBSTITUTES = {
    'Macau night festival light show winter market': ('week-2026-12-10-output', 11, 'Light Up Macao official-dates search'),
    'Zhuhai concerts performances fairs': ('week-2026-12-10-final', 10, 'Zhuhai official event-calendar search'),
    'Macau old streets temples villages': ('week-2026-12-10-final', 6, 'Macau heritage streets / local food search (other run)'),
    'Zhuhai old streets temples villages': ('week-2026-12-10-output', 12, 'Zhuhai Doumen Old Street / Jintai Temple / Meixi Archways search'),
    'Macau seasonal festival events official tourism office': ('week-2026-12-10-final', 9, 'macaotourism.gov.mo events / winter market / light festival search'),
}


def recorded_index():
    index = {}
    for d in sorted(CACHE.glob('week-2026-12-10*')):
        f = d / 'http-requests.json'
        if not f.exists():
            continue
        for i, r in enumerate(json.loads(f.read_text(encoding='utf-8')), 1):
            if r.get('status') == 200 and (d / f'http-{i}.response.json').exists():
                index.setdefault((r['query'], bool(r.get('include_images'))), (d.name, i))
    return index


def commons_images(query):
    """Wikimedia Commons file search, returned in Tavily's image-result shape."""
    q = query.replace(' photos', '')
    url = 'https://commons.wikimedia.org/w/api.php?' + urllib.parse.urlencode(dict(
        action='query', format='json', generator='search', gsrsearch=q, gsrnamespace=6, gsrlimit=6,
        prop='imageinfo', iiprop='url|extmetadata', iiurlwidth=1280))
    req = urllib.request.Request(url, headers={'User-Agent': 'trip-guide-local-sim/1.0'})
    ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    data = json.loads(urllib.request.urlopen(req, timeout=30, context=ctx).read())
    images = []
    for page in sorted((data.get('query') or {}).get('pages', {}).values(), key=lambda p: p.get('index', 0)):
        info = (page.get('imageinfo') or [{}])[0]
        meta = info.get('extmetadata', {})
        desc = urllib.parse.unquote(page['title'].removeprefix('File:').rsplit('.', 1)[0]).replace('_', ' ')
        extra = (meta.get('ImageDescription', {}).get('value') or '')
        extra = __import__('re').sub(r'<[^>]+>', '', extra)[:200]
        lic = meta.get('LicenseShortName', {}).get('value', '')
        if info.get('thumburl', '').lower().split('?')[0].endswith(('.jpg', '.jpeg', '.png')):
            images.append(dict(url=info['thumburl'], description=f'{desc}. {extra} ({lic}, Wikimedia Commons)'.strip()))
    return images


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case-dir', type=Path, required=True)
    ap.add_argument('--input', type=Path, default=CACHE / 'week-2026-12-10-final/input.json')
    args = ap.parse_args()
    dest = args.case_dir.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    inputs = json.loads(args.input.read_text(encoding='utf-8'))
    app = yaml.safe_load(WORKFLOW.read_text(encoding='utf-8'))
    for var in app['workflow']['environment_variables']:
        var['value'] = 'recorded-replay-no-key'
    index = recorded_index()
    log, calls = [], {'n': 0}
    commons_cache = dest / 'commons-cache.json'
    commons = json.loads(commons_cache.read_text(encoding='utf-8')) if commons_cache.exists() else {}

    class Replay(HttpxHttpClient):
        @staticmethod
        def _normalize_request_kwargs(kwargs):
            result = HttpxHttpClient._normalize_request_kwargs(kwargs)
            result['verify'] = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            return result

        def post(self, url, max_retries=0, **kwargs):
            assert url == 'https://api.tavily.com/search', url
            body = kwargs.get('content') or kwargs.get('data') or kwargs.get('json')
            req = json.loads(body) if isinstance(body, (str, bytes)) else body
            q, img = req['query'], bool(req.get('include_images'))
            hit = index.get((q, img))
            origin = None
            if hit:
                origin = f'recorded exact: {hit[0]}#{hit[1]}'
            elif not img:
                for prefix, (run, i, why) in SUBSTITUTES.items():
                    if q.startswith(prefix):
                        hit, origin = (run, i), f'SUBSTITUTE {run}#{i} ({why})'
                        break
            if hit:
                text = (CACHE / hit[0] / f'http-{hit[1]}.response.json').read_text(encoding='utf-8')
            elif img:
                if q not in commons:
                    commons[q] = commons_images(q)
                    commons_cache.write_text(json.dumps(commons, ensure_ascii=False, indent=1), encoding='utf-8')
                text = json.dumps(dict(query=q, results=[], images=commons[q]), ensure_ascii=False)
                origin = f'Wikimedia Commons stand-in ({len(commons[q])} images)'
            else:
                text, origin = json.dumps(dict(query=q, results=[])), 'NOT RECORDED: empty result'
            log.append(dict(query=q, include_images=img, answered_by=origin))
            return HttpResponse(status_code=200, headers={'Content-Type': 'application/json'}, content=text.encode('utf-8'))

    class Bridge(ModelAdapter):
        def __init__(self, **kwargs):
            super().__init__({}, **kwargs)

        def invoke_llm(self, *, prompt_messages, **kwargs):
            content = '\n'.join(str(m.content) for m in prompt_messages)
            if 'candidates' not in str(prompt_messages[0].content):
                stage = 'match'
            elif 'A code check of the current schedule found' in content:
                calls['n'] += 1
                stage = f'gapfill-{calls["n"]}'
            elif 'Places already proposed' in content:
                stage = 'topup'
            else:
                stage = 'extract'
            req = dest / f'{stage}.request.json'
            msgs = [dict(role=str(m.role), content=m.content) for m in prompt_messages]
            text = json.dumps(msgs, ensure_ascii=False, indent=2)
            resp = dest / f'{stage}.response.json'
            if resp.exists() and req.exists() and req.read_text(encoding='utf-8') != text:
                print(f'PROMPT_CHANGED {stage}: saved answer was for a different prompt', flush=True)
                os._exit(4)
            req.write_text(text, encoding='utf-8')
            if not resp.exists():
                (dest / 'search-log.json').write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding='utf-8')
                print(f'MODEL_REQUEST {stage} -> {req}', flush=True)
                os._exit(3)
            answer = resp.read_text(encoding='utf-8')
            json.loads(answer)
            return LLMResult(model=self.model_name, prompt_messages=list(prompt_messages),
                             message=AssistantPromptMessage(content=answer), usage=LLMUsage.empty_usage())

    code_ids = {hashlib.sha256(n['data']['code'].encode()).hexdigest(): n['id']
                for n in app['workflow']['graph']['nodes'] if n['data']['type'] == 'code'}

    class Captured(LocalExecutor):
        def execute(self, **kwargs):
            result = super().execute(**kwargs)
            nid = code_ids[hashlib.sha256(kwargs['code'].encode()).hexdigest()]
            (dest / f'node-{nid}.outputs.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
            return result

    with ExitStack() as stack:
        stack.enter_context(patch('graphon.dsl.node_factory.SandboxCodeExecutor', Captured))
        stack.enter_context(patch('graphon.dsl.node_factory.SlimLLM', Bridge))
        stack.enter_context(patch('graphon.nodes.http_request.node.HttpxHttpClient', Replay))
        stack.enter_context(patch('graphon.nodes.http_request.node.HttpRequestNode.extract_files',
                                  lambda self, url, response: ArrayFileSegment(value=[])))
        engine = loads(yaml.safe_dump(app, allow_unicode=True, sort_keys=False), start_inputs=inputs, workers=1,
                       credentials={'model_credentials': [{'vendor': 'openai', 'values': {'openai_api_key': 'model-bridge'}}]})
        events = list(engine.run())
    trace = [dict(event=type(e).__name__, node_id=getattr(e, 'node_id', None), error=getattr(e, 'error', None))
             for e in events if 'Stream' not in type(e).__name__]
    (dest / 'trace.json').write_text(json.dumps(trace, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    (dest / 'search-log.json').write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding='utf-8')
    final = [e for e in events if isinstance(e, (GraphRunSucceededEvent, GraphRunPartialSucceededEvent))]
    if not final:
        print('WORKFLOW_FAILED', json.dumps(trace[-6:], default=str), flush=True)
        sys.exit(1)
    out = dict(final[-1].outputs)
    (dest / 'final-output.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    (dest / 'workflow-itinerary.md').write_text(out['text'], encoding='utf-8')
    (dest / 'run-metadata.json').write_text(json.dumps(dict(
        inputs=inputs, workflow=str(WORKFLOW.name), workflow_sha256=hashlib.sha256(WORKFLOW.read_bytes()).hexdigest(),
        engine='actual pinned Graphon engine, every node of the exported graph', final_event=type(final[-1]).__name__,
        text_search='recorded Tavily responses from Dec 10 runs; unrecorded queries use the nearest recorded query (see search-log.json)',
        image_search='recorded Tavily image response when the exact query was recorded, else Wikimedia Commons search stand-in',
        image_url_checks='live HTTP GET (2 KB range)',
        model_transport='Claude Code assistant via file bridge (answers in *.response.json); NOT gpt-4o-mini, NOT Dify',
        code_executor='local subprocess, not Linux Dify sandbox', dify_server=False,
        word_export='md_to_docx plugin not run; Word file built from workflow-itinerary.md by build_docx.py'),
        ensure_ascii=False, indent=1), encoding='utf-8')
    print('WORKFLOW_COMPLETED', type(final[-1]).__name__, flush=True)


if __name__ == '__main__':
    main()

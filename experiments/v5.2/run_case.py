"""Run an exported graph with live Tavily and an explicitly labeled model bridge.

Each actual LLM node writes its fully resolved prompt to a request file and waits
for a model response JSON. The current assistant can supply those responses;
this tests the graph, not the configured OpenAI provider or plugin daemon.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import ssl
import threading
import time
from unittest.mock import patch
import zipfile
import yaml
import truststore
from graphon.dsl import loads
from graphon.http import HttpxHttpClient, HttpResponse
from graphon.variables.segments import ArrayFileSegment
from graphon.engine_events.graph import GraphRunSucceededEvent, GraphRunPartialSucceededEvent
from graphon.model_runtime.entities.llm_entities import LLMResult, LLMUsage
from graphon.model_runtime.entities.message_entities import AssistantPromptMessage
from simulate import ModelAdapter, LocalExecutor


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--workflow',type=Path,required=True)
    parser.add_argument('--key-package',type=Path,required=True)
    parser.add_argument('--case-dir',type=Path,required=True)
    parser.add_argument('--input',type=Path,required=True)
    args=parser.parse_args()
    dest=args.case_dir.resolve()
    dest.mkdir(parents=True,exist_ok=True)
    inputs=json.loads(args.input.read_text(encoding='utf-8'))
    app=yaml.safe_load(args.workflow.read_text(encoding='utf-8'))
    with zipfile.ZipFile(args.key_package) as archive:
        original=yaml.safe_load(archive.read('app.yaml'))
    key=next(v['value'] for v in original['workflow']['environment_variables'] if v['name']=='TAVILY_API_KEY')
    for var in app['workflow']['environment_variables']:
        if var['name']=='TAVILY_API_KEY':var['value']=key
    code_ids={hashlib.sha256(n['data']['code'].encode()).hexdigest():n['id'] for n in app['workflow']['graph']['nodes'] if n['data']['type']=='code'}
    lock=threading.Lock()
    requests=[]

    class CapturedExecutor(LocalExecutor):
        def execute(self,**kwargs):
            result=super().execute(**kwargs)
            nid=code_ids[hashlib.sha256(kwargs['code'].encode()).hexdigest()]
            (dest/f'{nid}.outputs.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            return result

    class LiveSearch(HttpxHttpClient):
        @staticmethod
        def _normalize_request_kwargs(kwargs):
            result=HttpxHttpClient._normalize_request_kwargs(kwargs)
            result['verify']=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            return result

        def post(self,url,max_retries=0,**kwargs):
            if url!='https://api.tavily.com/search':
                raise ValueError('This case runner permits only the configured Tavily endpoint')
            body=kwargs.get('content') or kwargs.get('data') or kwargs.get('json')
            payload=json.loads(body) if isinstance(body,(str,bytes)) else body
            response=super().post(url,max_retries=max_retries,**kwargs)
            with lock:
                i=len(requests)+1
                requests.append(dict(query=payload.get('query'),include_images=payload.get('include_images'),status=response.status_code))
                (dest/f'http-{i}.response.json').write_text(response.text,encoding='utf-8')
                (dest/'http-requests.json').write_text(json.dumps(requests,ensure_ascii=False,indent=2),encoding='utf-8')
            return response

    class Bridge(ModelAdapter):
        def __init__(self,**kwargs):super().__init__({},**kwargs)

        def invoke_llm(self,*,prompt_messages,**kwargs):
            stage='extract' if 'candidates' in str(prompt_messages[0].content) else 'match'
            req=dest/f'{stage}.request.json'
            req.write_text(json.dumps([dict(role=str(m.role),content=m.content) for m in prompt_messages],ensure_ascii=False,indent=2),encoding='utf-8')
            print('MODEL_REQUEST',stage,flush=True)
            response=dest/f'{stage}.response.json'
            deadline=time.monotonic()+1200
            while not response.exists():
                if time.monotonic()>deadline:raise ValueError('Model bridge response timed out')
                time.sleep(0.25)
            answer=response.read_text(encoding='utf-8')
            json.loads(answer)
            return LLMResult(model=self.model_name,prompt_messages=list(prompt_messages),
                message=AssistantPromptMessage(content=answer),usage=LLMUsage.empty_usage())

    with ExitStack() as stack:
        stack.enter_context(patch('graphon.dsl.node_factory.SandboxCodeExecutor',CapturedExecutor))
        stack.enter_context(patch('graphon.dsl.node_factory.SlimLLM',Bridge))
        stack.enter_context(patch('graphon.nodes.http_request.node.HttpxHttpClient',LiveSearch))
        # Image URL checks fetch 2 KB; there is no Dify file store here, so the bytes are discarded after the status/type check.
        stack.enter_context(patch('graphon.nodes.http_request.node.HttpRequestNode.extract_files',lambda self,url,response:ArrayFileSegment(value=[])))
        engine=loads(yaml.safe_dump(app,allow_unicode=True,sort_keys=False),start_inputs=inputs,workers=3,
            credentials={'model_credentials':[{'vendor':'openai','values':{'openai_api_key':'model-bridge-no-live-openai-key'}}]})
        events=list(engine.run())
    final=[e for e in events if isinstance(e,(GraphRunSucceededEvent,GraphRunPartialSucceededEvent))][-1]
    outputs=dict(final.outputs)
    (dest/'final-output.json').write_text(json.dumps(outputs,ensure_ascii=False,indent=2),encoding='utf-8')
    (dest/'workflow-itinerary.md').write_text(outputs['text'],encoding='utf-8')
    trace=[dict(event=type(e).__name__,node_id=getattr(e,'node_id',None),error=getattr(e,'error',None)) for e in events if 'Stream' not in type(e).__name__]
    (dest/'trace.json').write_text(json.dumps(trace,ensure_ascii=False,indent=2),encoding='utf-8')
    meta=dict(inputs=inputs,workflow_sha256=hashlib.sha256(args.workflow.read_bytes()).hexdigest(),
        engine='actual pinned Graphon engine',live_http=True,model_transport='current assistant via file bridge; NOT gpt-4o-mini',
        code_executor='local subprocess, not Linux Dify sandbox',dify_server=False)
    (dest/'run-metadata.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    print('WORKFLOW_COMPLETED',outputs['quality_report'],flush=True)


if __name__=='__main__':main()

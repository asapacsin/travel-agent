"""Probe Tavily using the supplied package, keeping credentials and raw pages out of reports.

Usage: python live_probe.py --package <original.ifpkg> --private-cache <scratch-dir>
The original credential is read in memory and sent only to api.tavily.com.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import urllib.request
import urllib.error
import zipfile
import yaml
import truststore
from build import build
from simulate import code, DEFAULT_INPUT, ROOT


def probe(package, cache):
    truststore.inject_into_ssl()  # Use the OS certificate store; keep TLS verification enabled.
    app = build()
    with zipfile.ZipFile(package) as z:
        original = yaml.safe_load(z.read('app.yaml'))
    key = os.getenv('TAVILY_API_KEY') or next((v['value'] for v in original['workflow']['environment_variables'] if v['name']=='TAVILY_API_KEY'), '')
    if not key:
        raise RuntimeError('No Tavily credential configured')
    cache.mkdir(parents=True,exist_ok=True)
    queries = code(app,'prepare',**DEFAULT_INPUT)

    def request(body):
        req=urllib.request.Request('https://api.tavily.com/search',data=body.encode('utf-8'),
            headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
        try:
            with urllib.request.urlopen(req,timeout=60) as res:
                raw=res.read().decode('utf-8')
                return res.status,raw
        except urllib.error.HTTPError as error:
            # Report only status, never a request, credential, or provider error body.
            return error.code, '{"error":"provider_request_failed"}'
        except (urllib.error.URLError,TimeoutError):
            return 0,'{"error":"network_request_failed"}'

    with ThreadPoolExecutor(max_workers=3) as pool:
        responses=list(pool.map(request,[queries[f'body_{i}'] for i in range(1,4)]))
    normalized=code(app,'normalize',**{f'body_{i}':r[1] for i,r in enumerate(responses,1)})
    sources=json.loads(normalized['sources'])
    (cache/'sources.json').write_text(normalized['sources'],encoding='utf-8')
    image_status,image_raw=request(json.dumps(dict(query='Macau Science Center official photos',max_results=3,
        search_depth='basic',include_images=True,include_image_descriptions=True)))
    image_obj=json.loads(image_raw)
    (cache/'images.json').write_text(image_raw,encoding='utf-8')
    summary=dict(search_statuses=[r[0] for r in responses],usable_sources=len(sources),
        source_characters=len(normalized['sources']),raw_page_content_requested=True,
        diagnostics=json.loads(normalized['search_diagnostics']),
        image_search_status=image_status,image_urls=len(image_obj.get('images',[])),
        described_images=sum(isinstance(i,dict) and bool(i.get('description')) for i in image_obj.get('images',[])),
        openai_credential_available=bool(os.getenv('OPENAI_API_KEY')),
        live_llm_tested=False,dify_server_tested=False,
        credential_in_export=False,fixture_itinerary_is_live=False)
    (ROOT/'reports/live-search-results.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary))
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--package',type=Path,required=True)
    parser.add_argument('--private-cache',type=Path,required=True)
    args=parser.parse_args()
    probe(args.package,args.private_cache)

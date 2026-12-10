"""Replay the benchmark trip in the local Dify engine from saved search results and a saved model answer.
Uses no network: no Tavily searches, no model API calls."""
import json, sys
from pathlib import Path
from build import build
from simulate import run

R = Path(sys.argv[1] if len(sys.argv) > 1 else '../../reports/case-2026-12-05/replay')
sc = dict(search_by_role=json.loads((R/'search.json').read_text(encoding='utf-8')),
          candidates=json.loads((R/'candidates.json').read_text(encoding='utf-8')), image_body={'images': []})
if (R/'topup.json').exists():
    sc['topup_candidates'] = json.loads((R/'topup.json').read_text(encoding='utf-8'))
inputs = dict(city='Zhuhai, Macau', start_date='2026-12-05', end_date='2026-12-11',
              interests='AI and technology, culture, local food', must_visits='AIE; 澳門國際光影節',
              client_date='2026-12-04', client_time='09:00')
out = run(build(), sc, inputs)
out = out[0] if isinstance(out, tuple) else out
q = json.loads(out['quality_report'])
(R/'quality-report.json').write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding='utf-8')
(R/'workflow-itinerary.md').write_text(out['text'], encoding='utf-8')
print({k: q[k] for k in ('execution_succeeded', 'requirements_met', 'coverage_met', 'visual_target_met', 'complete', 'scheduled', 'target_stops')})
print(q['stops_by_day'])
print(json.dumps(q['required_event_status'], ensure_ascii=False))
print(json.dumps(q['rejected'], ensure_ascii=False)[:1200])

"""Combine test result files without turning skipped/blocked tests into passes."""
import argparse,json
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('inputs',nargs='+',type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();suites=[]
for path in a.inputs:
 try:
  records=json.loads(path.read_text())
  if not isinstance(records,list):raise ValueError('Expected result list')
  counts={}
  for row in records:
   state=row.get('result','UNKNOWN');counts[state]=counts.get(state,0)+1
  suites.append({'file':path.name,'counts':counts,'records':records})
 except (OSError,ValueError):suites.append({'file':path.name,'counts':{'BLOCKED':1},'reason':'missing_or_invalid_result_file'})
a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(suites,ensure_ascii=False,indent=2))
failed=any(s['counts'].get('FAIL',0) for s in suites);incomplete=any(any(k not in ['PASS','FAIL'] for k in s['counts']) for s in suites)
print(json.dumps({'suites':len(suites),'failed':failed,'incomplete':incomplete}))
raise SystemExit(1 if failed else 2 if incomplete else 0)

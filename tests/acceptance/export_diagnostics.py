"""Evidence for an isolated export: no credentials, full URI or raw SDK error bodies."""
import hashlib,json,re,shlex,time,threading
from pathlib import Path

class ExportDiagnostics:
    def __init__(self,shell,bundle,directory):
        if not bundle.startswith('com.example.har_scp.'):
            raise ValueError('An isolated bundle is required')
        self.shell,self.bundle,self.directory=shell,bundle,Path(directory)
        self.records=[]
        self.pid=None
        self.history=[]
        self.stop=threading.Event()
        self.worker=None

    def _size_hash(self,path):
        size=self.shell('stat -c %s '+shlex.quote(path)).strip()
        if not size.isdigit():return {'state':'missing_or_unreadable'}
        raw=self.shell('sha256sum '+shlex.quote(path)).split()
        if not raw or not re.fullmatch(r'[0-9a-f]{64}',raw[0]):return {'state':'read_failed','bytes':int(size)}
        return {'state':'readable','bytes':int(size),'sha256':raw[0]}

    def _trace(self):
        raw=self.shell('hilog','-x','-T','SftpRetest','-P',str(self.pid)) if self.pid else ''
        records=[]
        for line in raw.splitlines():
            match=re.search(r'seq=(\d+) phase=([a-z_]+) elapsed_ms=(\d+) code=(-?\d+)',line)
            if match:
                records.append({'sequence':int(match[1]),'phase':match[2],'elapsed_ms':int(match[3]),'code':int(match[4])})
            match=re.search(r'seq=(\d+) digest_kind=(cache|target) bytes=(\d+) sha256=([0-9a-f]{64})',line)
            if match:records.append({'sequence':int(match[1]),'digest_kind':match[2],'bytes':int(match[3]),'sha256':match[4]})
            match=re.search(r'seq=(\d+) target_bytes=(-?\d+)',line)
            if match:records.append({'sequence':int(match[1]),'target_bytes':int(match[2])})
            match=re.search(r'seq=(\d+) target_name=(hscp-.*?) directory_kind=(download|other)',line)
            if match:records.append({'sequence':int(match[1]),'target_name':match[2],'directory_kind':match[3]})
        for record in records:
            if record not in self.history:self.history.append(record)
        return list(self.history)

    def before(self,source,remote_name):
        process=self.shell('pidof',self.bundle).strip().split()
        assert process and process[0].isdigit(),'Cannot identify isolated test process'
        self.stop.set()
        if self.worker:self.worker.join(timeout=5)
        self.pid=int(process[0]);self.history=[]
        self.stop=threading.Event()
        source=Path(source);expected={'bytes':source.stat().st_size,'sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
        cache='/data/app/el2/100/base/'+self.bundle+'/haps/entry/cache'
        raw=self.shell('find '+shlex.quote(cache)+' -maxdepth 2 -type f -name payload')
        payloads=[line.strip() for line in raw.splitlines() if line.startswith(cache+'/sftp-') and line.endswith('/payload')]
        caches=[self._size_hash(path) for path in payloads]
        spaces=[]
        for mount in ['/data','/storage/media']:
            lines=self.shell('df','-Pk',mount).splitlines()
            for line in lines[1:]:
                parts=line.split()
                if len(parts)>=6 and parts[3].isdigit():spaces.append({'area':'app' if mount=='/data' else 'export','available_bytes':int(parts[3])*1024})
        trace=self._trace();baseline=max((r['sequence'] for r in trace),default=0)
        record={'sample':remote_name,'expected':expected,'cache':caches,'space':spaces,'trace_baseline':baseline}
        self.records.append(record);self.save()
        def collect():
            while not self.stop.wait(.5):self._trace()
        self.worker=threading.Thread(target=collect,daemon=True);self.worker.start()
        record['external_cache_lookup']='readable' if caches else 'unavailable'
        self.save()
        assert spaces and all(s['available_bytes']>=expected['bytes'] for s in spaces),'Insufficient or unreadable test storage space'
        return record

    def after(self,record,expected_name,timeout=30):
        end=time.monotonic()+timeout
        latest=[]
        while time.monotonic()<end:
            trace=[r for r in self._trace() if r['sequence']>record['trace_baseline']]
            sequence=max((r['sequence'] for r in trace),default=record['trace_baseline'])
            latest=[r for r in trace if r['sequence']==sequence]
            record['trace']=trace
            phases={r.get('phase') for r in latest}
            if 'finished' in phases or 'failed' in phases or 'inactive' in phases:break
            time.sleep(.3)
        self.stop.set()
        if self.worker:self.worker.join(timeout=5)
        phases={r.get('phase') for r in latest}
        cache=next((r for r in latest if r.get('digest_kind')=='cache'),None)
        target=next((r for r in latest if r.get('digest_kind')=='target'),None)
        metadata=next((r for r in latest if 'target_name' in r),None)
        record['cache_sdk']=cache;record['target_sdk']=target;record['target_metadata']=metadata
        expected=record['expected']
        if not cache:record['failure']='cache_hash_unavailable'
        elif cache['bytes']!=expected['bytes'] or cache['sha256']!=expected['sha256']:record['failure']='download_cache_mismatch'
        elif 'picker_returned' not in phases:record['failure']='picker_did_not_return'
        elif 'failed' in phases:record['failure']='sdk_export_stage_failed'
        elif 'closed' not in phases or 'finished' not in phases:record['failure']='export_not_finished'
        elif not target:record['failure']='target_hash_unavailable'
        elif not metadata or metadata['target_name']!=expected_name:record['failure']='unexpected_export_name'
        elif target['bytes']!=expected['bytes']:record['failure']='export_size_mismatch'
        elif target['sha256']!=expected['sha256']:record['failure']='export_hash_mismatch'
        else:record['result']='PASS'
        record['legacy_expected_path_check']=self._size_hash('/storage/media/100/local/files/Docs/Download/'+expected_name)
        self.save()
        assert record.get('result')=='PASS','Export diagnostic failure: '+record.get('failure','unknown')

    def save(self):
        self.directory.mkdir(parents=True,exist_ok=True)
        (self.directory/'export-diagnostics.json').write_text(json.dumps(self.records,ensure_ascii=False,indent=2))

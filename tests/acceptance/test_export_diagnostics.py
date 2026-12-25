"""The export verdict must use the current returned file, not stale UI or a guessed path."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from export_diagnostics import ExportDiagnostics

class ExportDiagnosticsTests(unittest.TestCase):
    def check(self,mutate=None,extra=None):
        with tempfile.TemporaryDirectory() as directory:
            diagnostic=ExportDiagnostics(lambda *args:'','com.example.har_scp.synthetic',directory)
            record={'sample':'synthetic.bin','expected':{'bytes':64,'sha256':'a'*64},'trace_baseline':0}
            diagnostic.records=[record]
            trace=[{'sequence':2,'phase':'picker_returned'},{'sequence':2,'phase':'closed'},
                   {'sequence':2,'phase':'finished'},
                   {'sequence':2,'digest_kind':'cache','bytes':64,'sha256':'a'*64},
                   {'sequence':2,'digest_kind':'target','bytes':64,'sha256':'a'*64},
                   {'sequence':2,'target_name':'hscp-synthetic.bin','directory_kind':'download'}]
            if mutate:mutate(trace)
            if extra:trace=extra+trace
            with patch.object(diagnostic,'_trace',return_value=trace),patch.object(diagnostic,'_size_hash',return_value={'state':'missing_or_unreadable'}):
                try:diagnostic.after(record,'hscp-synthetic.bin',timeout=0.01)
                except AssertionError:pass
            self.assertTrue((Path(directory)/'export-diagnostics.json').exists())
            return record

    def test_log_rollover_preserves_observed_cache_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            diagnostic=ExportDiagnostics(lambda *args:'','com.example.har_scp.synthetic',directory)
            diagnostic.pid=123
            diagnostic.shell=lambda *args:'seq=1 digest_kind=cache bytes=64 sha256='+('a'*64)
            diagnostic._trace()
            diagnostic.shell=lambda *args:'seq=1 phase=finished elapsed_ms=12 code=0'
            trace=diagnostic._trace()
            self.assertTrue(any(row.get('digest_kind')=='cache' for row in trace))
            self.assertTrue(any(row.get('phase')=='finished' for row in trace))

    def test_valid_returned_file_does_not_require_legacy_path(self):
        self.assertEqual(self.check()['result'],'PASS')

    def test_cache_mismatch_is_not_export_corruption(self):
        result=self.check(lambda trace:trace[3].update(sha256='b'*64))
        self.assertEqual(result['failure'],'download_cache_mismatch')

    def test_target_size_and_hash_are_distinct(self):
        self.assertEqual(self.check(lambda trace:trace[4].update(bytes=63))['failure'],'export_size_mismatch')
        self.assertEqual(self.check(lambda trace:trace[4].update(sha256='b'*64))['failure'],'export_hash_mismatch')

    def test_an_old_cancelled_attempt_does_not_override_current_success(self):
        result=self.check(extra=[{'sequence':1,'phase':'failed','code':13900042},{'sequence':1,'phase':'finished'}])
        self.assertEqual(result['result'],'PASS')

    def test_wrong_name_is_not_reported_as_content_damage(self):
        result=self.check(lambda trace:trace[5].update(target_name='hscp-other.bin'))
        self.assertEqual(result['failure'],'unexpected_export_name')

    def test_failed_sdk_step_cannot_pass_on_matching_file(self):
        result=self.check(lambda trace:trace.append({'sequence':2,'phase':'failed','code':13900042}))
        self.assertEqual(result['failure'],'sdk_export_stage_failed')

if __name__=='__main__':unittest.main()

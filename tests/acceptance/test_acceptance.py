"""Offline orchestration checks: planning is non-networked and trust failures skip safely."""
import importlib.util,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('runner',Path(__file__).with_name('run_openssh.py'));runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
class OrchestrationTests(unittest.TestCase):
 def arguments(self,root):
  for name in ['identity','known_hosts','client']:(root/name).write_text('synthetic')
  return ['run_openssh.py','--host','192.0.2.1','--user','synthetic','--identity',str(root/'identity'),'--known-hosts',str(root/'known_hosts'),'--client',str(root/'client'),'--output',str(root/'results.json')]
 def test_default_only_plans_without_network(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory)
   with patch.object(sys,'argv',self.arguments(root)),patch.object(runner.subprocess,'run') as execute:
    self.assertEqual(runner.main(),0);execute.assert_not_called()
   self.assertEqual(json.loads((root/'results.json').read_text())[0]['result'],'NOT_RUN')
 def test_strict_trust_failure_skips_without_setup(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory)
   with patch.object(sys,'argv',self.arguments(root)+['--execute']),patch.object(runner.subprocess,'run',return_value=subprocess.CompletedProcess([],255,stdout='',stderr='synthetic-sensitive-error')) as execute:
    self.assertEqual(runner.main(),0);self.assertEqual(execute.call_count,1)
    args=execute.call_args.args[0];self.assertIn('StrictHostKeyChecking=yes',args);self.assertIn('BatchMode=yes',args)
   text=(root/'results.json').read_text();self.assertNotIn('synthetic-sensitive-error',text);self.assertEqual(json.loads(text)[0]['result'],'SKIP')
 def test_timeout_skips_without_auth_retry(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory)
   with patch.object(sys,'argv',self.arguments(root)+['--execute']),patch.object(runner.subprocess,'run',side_effect=subprocess.TimeoutExpired('ssh',20)) as execute:
    self.assertEqual(runner.main(),0);self.assertEqual(execute.call_count,1)
 def test_cleanup_timeout_preserves_assertion_failure(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory)
   responses=[subprocess.CompletedProcess([],0,stdout='HARMONYSCP_READY\n',stderr=''),subprocess.CompletedProcess([],0,stdout=json.dumps({'root':'/tmp/harmonyscp-acceptance-synthetic','fingerprints':['SHA256:synthetic']}),stderr=''),subprocess.CompletedProcess([],1,stdout='{"case":"synthetic-native-assertion","result":"FAIL"}\n',stderr=''),subprocess.TimeoutExpired('ssh',20)]
   with patch.object(sys,'argv',self.arguments(root)+['--execute']),patch.object(runner.subprocess,'run',side_effect=responses):
    self.assertEqual(runner.main(),1)
   rows=json.loads((root/'results.json').read_text());self.assertEqual(rows[-1]['case'],'owned-remote-cleanup');self.assertEqual(rows[-1]['result'],'FAIL');self.assertTrue(any(r.get('reason')=='native_application_assertion_failed' for r in rows))
 def test_summary_does_not_promote_skips_to_pass(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);source=root/'input.json';output=root/'summary.json';source.write_text(json.dumps([{'case':'synthetic','result':'SKIP'}]))
   result=subprocess.run([sys.executable,str(Path(__file__).with_name('summarize.py')),str(source),'--output',str(output)],capture_output=True,text=True)
   self.assertEqual(result.returncode,2);self.assertEqual(json.loads(output.read_text())[0]['counts'],{'SKIP':1})
 def test_gui_refuses_production_bundle(self):
  with patch.dict(runner.os.environ,{'HARMONY_TEST_BUNDLE':'com.example.har_scp'}):
   specification=importlib.util.spec_from_file_location('production_guard_test',Path(__file__).with_name('gui.py'));module=importlib.util.module_from_spec(specification)
   with self.assertRaises(ValueError):specification.loader.exec_module(module)
 def test_hdc_zero_exit_with_install_error_is_not_success(self):
  specification=importlib.util.spec_from_file_location('install_output_test',Path(__file__).with_name('install_device.py'));module=importlib.util.module_from_spec(specification);specification.loader.exec_module(module)
  self.assertFalse(module.install_succeeded(0,'msg:error: failed to install bundle. code:9568337 error: install parse unexpected.'))
  self.assertTrue(module.install_succeeded(0,'msg:install bundle successfully.'))
if __name__=='__main__':unittest.main()

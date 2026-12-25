"""Offline runner regression: cleanup failure must not discard the summary."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import run_local
import sftp_driver


class RunnerCleanupTest(unittest.TestCase):
    def test_summary_survives_hdc_cleanup_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            native = root / 'native-test'
            native.touch()

            class Server:
                def __init__(self, *args, **kwargs):
                    self.data = Path(kwargs['env']['SSH_GUI_DATA'])
                    (self.data / 'credentials.json').write_text('{}')

                def terminate(self):
                    (self.data / 'credentials.json').unlink()

                def wait(self, timeout):
                    return 0

            def hdc(*args):
                if args[:2] == ('fport', 'rm'):
                    raise RuntimeError('Synthetic cleanup failure')
                return '[Empty]' if args == ('fport', 'ls') else ''

            with patch.object(run_local, 'ROOT', root), \
                 patch.object(run_local, 'hdc', hdc), \
                 patch.object(run_local.subprocess, 'Popen', Server), \
                 patch.object(run_local.subprocess, 'run') as execute, \
                 patch('sys.argv', ['run_local.py', '--native-client', str(native)]):
                execute.return_value.returncode = 0
                with self.assertRaises(SystemExit) as result:
                    run_local.main()
                self.assertEqual(result.exception.code, 1)
            summary = next((root / 'build').glob('*/summary.json'))
            results = json.loads(summary.read_text())
            self.assertIn({'case': 'cleanup', 'result': 'FAIL', 'reason': 'HDC cleanup failed'}, results)
            self.assertFalse((summary.parent / 'credentials.json').exists())


class PickerSelectorTest(unittest.TestCase):
    def test_picker_ignores_clickable_background(self):
        nodes = [{'type': 'SheetPage', 'bounds': '[0,164][1280,2832]', 'hierarchy': 'ROOT,1'}]
        for left, branch in [(52, 'ROOT,1,0'), (920, 'ROOT,1,1'), (1088, 'ROOT,1,2'), (700, 'ROOT,0,0')]:
            nodes.append({'type': 'Column', 'clickable': 'true', 'bounds': f'[{left},192][{left+140},332]', 'hierarchy': branch})
        with patch.object(sftp_driver.ui, 'layout', return_value=nodes), \
             patch.object(sftp_driver.ui, 'shell') as shell, \
             patch.object(sftp_driver.time, 'sleep'):
            sftp_driver.picker_icon(True)
        shell.assert_called_once_with('uitest', 'uiInput', 'click', 1158, 262)


if __name__ == '__main__':
    unittest.main()

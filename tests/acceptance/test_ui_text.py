import unittest
from ui_text import enter_verified_text

class TextEntryTests(unittest.TestCase):
    def test_retry_dropped_bulk_characters(self):
        state={'value':'','reset':0}
        def reset():state.update(value='',reset=state['reset']+1)
        def write(value):state['value']+=value[:-1] if state['reset']==1 else value
        attempt=enter_verified_text('hscp-synthetic-large.bin',reset,write,lambda:None,lambda:[state['value']])
        self.assertEqual(attempt,2)
        self.assertEqual(state['value'],'hscp-synthetic-large.bin')

    def test_persistent_mismatch_is_failure(self):
        with self.assertRaisesRegex(AssertionError,'Filename input'):
            enter_verified_text('synthetic.bin',lambda:None,lambda value:None,lambda:None,lambda:['stale.bin'])

    def test_first_correct_entry_passes(self):
        self.assertEqual(enter_verified_text('synthetic.bin',lambda:None,lambda value:None,lambda:None,lambda:['synthetic.bin']),1)

if __name__=='__main__':unittest.main()

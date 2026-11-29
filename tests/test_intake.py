import unittest
from oncall.intake import prepare_intake


class IntakeTests(unittest.TestCase):
    def test_paste_only_and_redaction(self):
        result = prepare_intake({'records': [], 'skipped': []},
            {'service':'checkout','symptoms':'500 responses','recent_changes':'password=hidden'},
            'INFO starting\nERROR connection refused\n')
        self.assertEqual(result['summary']['error_line_count'], 1)
        self.assertEqual(result['records'][0]['id'], 'E1')
        self.assertEqual(result['records'][1]['id'], 'E2')
        self.assertNotIn('hidden', str(result))
        self.assertTrue(result['summary']['missing_context'])

    def test_empty_is_rejected(self):
        with self.assertRaises(ValueError):
            prepare_intake({'records': [], 'skipped': []})

    def test_source_code_is_not_counted_as_error_log(self):
        result = prepare_intake({'records':[{'id':'E1','path':'app.py','text':'1: raise Exception("error")'}]})
        self.assertEqual(result['summary']['error_line_count'], 0)
        self.assertEqual(result['summary']['log_file_count'], 0)

    def test_oversized_context_rejected(self):
        with self.assertRaises(ValueError):
            prepare_intake({'records': []}, {'service':'a'*151})

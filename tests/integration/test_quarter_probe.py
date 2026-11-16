import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch

from scripts.probe_quarter_samples import probe


class QuarterProbeTest(unittest.TestCase):
    def test_bounded_pages_find_targets_without_leaking_key(self):
        def opener(url, timeout):
            quarter = url.rstrip('/').split('/')[-1]
            service = 'VwsmTrdarSelngQq' if 'VwsmTrdarSelngQq' in url else 'VwsmTrdarStorQq'
            first = '/1/2/' in url
            areas = ['3110002', '9999999'] if first else ['3110003']
            rows = [{'STDR_YYQU_CD': quarter, 'TRDAR_CD': a, 'SVC_INDUTY_CD': 'CS100010'} for a in areas]
            return io.BytesIO(json.dumps({service: {'RESULT': {'CODE': 'INFO-000'}, 'list_total_count': 3, 'row': rows}}).encode())

        with tempfile.TemporaryDirectory() as tmp, patch('scripts.probe_quarter_samples.PAGE_SIZE', 2):
            run, report = probe('privatekey9876', Path(tmp), opener)
            self.assertEqual(len(report['results']), 4)
            self.assertTrue(all(x['status'] == 'targets_found' and x['pages'] == 2 for x in report['results']))
            self.assertTrue(all(x['rows_read'] == 3 and x['outside_selection'] == 1 for x in report['results']))
            for path in run.iterdir():
                self.assertNotIn(b'privatekey9876', path.read_bytes())

    def test_repeated_pages_are_failed_and_other_sources_continue(self):
        def opener(url, timeout):
            quarter = url.rstrip('/').split('/')[-1]
            service = 'VwsmTrdarSelngQq' if 'VwsmTrdarSelngQq' in url else 'VwsmTrdarStorQq'
            rows = [{'STDR_YYQU_CD': quarter, 'TRDAR_CD': '9999999', 'SVC_INDUTY_CD': 'CS100010'}] * 2
            return io.BytesIO(json.dumps({service: {'RESULT': {'CODE': 'INFO-000'}, 'list_total_count': 10, 'row': rows}}).encode())

        with tempfile.TemporaryDirectory() as tmp, patch('scripts.probe_quarter_samples.PAGE_SIZE', 2):
            _, report = probe('privatekey9876', Path(tmp), opener)
            self.assertTrue(all(x['status'] == 'failed' and x['pages'] == 1 and x['calls'] == 2 for x in report['results']))
            self.assertTrue(all(x['rows_read'] == 2 and x['outside_selection'] == 2 for x in report['results']))

    def test_duplicate_target_page_is_not_counted_or_saved(self):
        def opener(url, timeout):
            quarter = url.rstrip('/').split('/')[-1]
            service = 'VwsmTrdarSelngQq' if 'VwsmTrdarSelngQq' in url else 'VwsmTrdarStorQq'
            rows = [{'STDR_YYQU_CD': quarter, 'TRDAR_CD': '3110002', 'SVC_INDUTY_CD': 'CS100010'}] * 2
            return io.BytesIO(json.dumps({service: {'RESULT': {'CODE': 'INFO-000'}, 'list_total_count': 2, 'row': rows}}).encode())
        with tempfile.TemporaryDirectory() as tmp, patch('scripts.probe_quarter_samples.PAGE_SIZE', 2):
            run, report = probe('privatekey9876', Path(tmp), opener, full_scan=True)
            self.assertTrue(all(x['error'] == 'duplicate_target' and x['pages'] == 0 and x['rows_read'] == 0 for x in report['results']))
            self.assertEqual([p.name for p in run.glob('*.json')], ['run.json'])

    def test_empty_key_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            probe('', Path(tmp), lambda *args, **kwargs: self.fail('unexpected request'))

    def test_page_limit_never_claims_a_complete_scan(self):
        def opener(url, timeout):
            quarter = url.rstrip('/').split('/')[-1]
            service = 'VwsmTrdarSelngQq' if 'VwsmTrdarSelngQq' in url else 'VwsmTrdarStorQq'
            rows = [{'STDR_YYQU_CD': quarter, 'TRDAR_CD': '9999999', 'SVC_INDUTY_CD': 'CS100010'}] * 2
            return io.BytesIO(json.dumps({service: {'RESULT': {'CODE': 'INFO-000'}, 'list_total_count': 10, 'row': rows}}).encode())

        with tempfile.TemporaryDirectory() as tmp, patch('scripts.probe_quarter_samples.PAGE_SIZE', 2), patch('scripts.probe_quarter_samples.MAX_PAGES', 1):
            _, report = probe('privatekey9876', Path(tmp), opener)
            self.assertTrue(all(x['status'] == 'page_limit' and not x['complete_scan'] for x in report['results']))

    def test_full_scan_does_not_stop_after_finding_targets(self):
        def opener(url, timeout):
            quarter = url.rstrip('/').split('/')[-1]
            service = 'VwsmTrdarSelngQq' if 'VwsmTrdarSelngQq' in url else 'VwsmTrdarStorQq'
            areas = ['3110002', '3110003'] if '/1/2/' in url else ['9999999']
            rows = [{'STDR_YYQU_CD': quarter, 'TRDAR_CD': a, 'SVC_INDUTY_CD': 'CS100010'} for a in areas]
            return io.BytesIO(json.dumps({service: {'RESULT': {'CODE': 'INFO-000'}, 'list_total_count': 3, 'row': rows}}).encode())

        with tempfile.TemporaryDirectory() as tmp, patch('scripts.probe_quarter_samples.PAGE_SIZE', 2):
            _, report = probe('privatekey9876', Path(tmp), opener, full_scan=True)
            self.assertEqual(report['actual_calls'], 8)
            self.assertTrue(all(x['status'] == 'targets_found' and x['complete_scan'] and x['pages'] == 2 for x in report['results']))

    def test_full_scan_stops_at_global_budget(self):
        def opener(url, timeout):
            quarter = url.rstrip('/').split('/')[-1]
            service = 'VwsmTrdarSelngQq' if 'VwsmTrdarSelngQq' in url else 'VwsmTrdarStorQq'
            page = url.rstrip('/').split('/')[-3]
            rows = [{'STDR_YYQU_CD': quarter, 'TRDAR_CD': page, 'SVC_INDUTY_CD': 'CS100010'}] * 2
            return io.BytesIO(json.dumps({service: {'RESULT': {'CODE': 'INFO-000'}, 'list_total_count': 20, 'row': rows}}).encode())

        with tempfile.TemporaryDirectory() as tmp, patch('scripts.probe_quarter_samples.PAGE_SIZE', 2), patch('scripts.probe_quarter_samples.FULL_MAX_CALLS', 3):
            _, report = probe('privatekey9876', Path(tmp), opener, full_scan=True)
            self.assertEqual(report['actual_calls'], 3)
            self.assertTrue(all(x['status'] == 'call_budget_exhausted' and not x['complete_scan'] for x in report['results']))

    def test_no_data_is_not_reported_as_zero_values(self):
        def opener(url, timeout):
            return io.BytesIO(b'{"RESULT":{"CODE":"INFO-200","MESSAGE":"no data"}}')

        with tempfile.TemporaryDirectory() as tmp:
            run, report = probe('privatekey9876', Path(tmp), opener, full_scan=True)
            self.assertEqual(report['actual_calls'], 4)
            self.assertTrue(all(x['status'] == 'targets_missing' and x['reason'] == 'source_no_data' for x in report['results']))
            self.assertTrue((run / 'sales-20251-1-1000.json').exists())

    def test_short_page_with_targets_is_not_claimed_complete(self):
        def opener(url, timeout):
            quarter = url.rstrip('/').split('/')[-1]
            service = 'VwsmTrdarSelngQq' if 'VwsmTrdarSelngQq' in url else 'VwsmTrdarStorQq'
            rows = [{'STDR_YYQU_CD': quarter, 'TRDAR_CD': a, 'SVC_INDUTY_CD': 'CS100010'} for a in ('3110002', '3110003')]
            return io.BytesIO(json.dumps({service: {'RESULT': {'CODE': 'INFO-000'}, 'list_total_count': 3, 'row': rows}}).encode())

        with tempfile.TemporaryDirectory() as tmp, patch('scripts.probe_quarter_samples.PAGE_SIZE', 3):
            _, report = probe('privatekey9876', Path(tmp), opener)
            self.assertTrue(all(x['status'] == 'failed' for x in report['results']))

    def test_interrupt_preserves_checkpoint_without_key(self):
        def opener(url, timeout):
            raise KeyboardInterrupt()

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(KeyboardInterrupt):
                probe('privatekey9876', Path(tmp), opener, full_scan=True)
            run = next(Path(tmp).iterdir())
            raw = (run / 'run.json').read_bytes()
            self.assertNotIn(b'privatekey9876', raw)
            saved = json.loads(raw)
            self.assertIsNone(saved['finished_utc'])
            self.assertEqual(saved['actual_calls'], 1)
            self.assertEqual(saved['results'][0]['status'], 'running')
            self.assertEqual(saved['results'][0]['pages'], 0)

    def test_restart_checks_saved_pages_and_does_not_change_previous_run(self):
        calls = 0
        def opener(url, timeout):
            nonlocal calls
            calls += 1
            quarter = url.rstrip('/').split('/')[-1]
            service = 'VwsmTrdarSelngQq' if 'VwsmTrdarSelngQq' in url else 'VwsmTrdarStorQq'
            areas = ['3110002', '9999999'] if '/1/2/' in url else ['3110003']
            rows = [{'STDR_YYQU_CD': quarter, 'TRDAR_CD': a, 'SVC_INDUTY_CD': 'CS100010'} for a in areas]
            return io.BytesIO(json.dumps({service: {'RESULT': {'CODE': 'INFO-000'}, 'list_total_count': 3, 'row': rows}}).encode())
        def interrupted(url, timeout):
            if calls == 1:
                raise KeyboardInterrupt()
            return opener(url, timeout)
        with tempfile.TemporaryDirectory() as tmp, patch('scripts.probe_quarter_samples.PAGE_SIZE', 2):
            with self.assertRaises(KeyboardInterrupt):
                probe('privatekey9876', Path(tmp), interrupted, full_scan=True)
            previous = next(Path(tmp).iterdir())
            old_manifest = (previous / 'run.json').read_bytes()
            run, report = probe('privatekey9876', Path(tmp), opener, full_scan=True, restart_from=previous)
            self.assertEqual(report['restarted_from'], previous.name)
            self.assertEqual(report['actual_calls'], 8)
            self.assertTrue(all(x['status'] == 'targets_found' for x in report['results']))
            self.assertEqual((previous / 'run.json').read_bytes(), old_manifest)
            self.assertNotEqual(run, previous)
            old_page = previous / 'sales-20251-1-2.json'
            old_page.write_bytes(old_page.read_bytes() + b' ')
            _, changed = probe('privatekey9876', Path(tmp), opener, full_scan=True, restart_from=previous)
            self.assertEqual(changed['results'][0]['error'], 'restart_source_changed')
            self.assertEqual(changed['results'][0]['pages'], 0)

    def test_timeout_is_retried_once_and_counted_within_budget(self):
        attempts = {}
        def opener(url, timeout):
            attempts[url] = attempts.get(url, 0) + 1
            if len(attempts) == 1 and attempts[url] == 1:
                raise TimeoutError()
            quarter = url.rstrip('/').split('/')[-1]
            service = 'VwsmTrdarSelngQq' if 'VwsmTrdarSelngQq' in url else 'VwsmTrdarStorQq'
            rows = [{'STDR_YYQU_CD': quarter, 'TRDAR_CD': a, 'SVC_INDUTY_CD': 'CS100010'} for a in ('3110002', '3110003')]
            return io.BytesIO(json.dumps({service: {'RESULT': {'CODE': 'INFO-000'}, 'list_total_count': 2, 'row': rows}}).encode())

        with tempfile.TemporaryDirectory() as tmp, patch('scripts.probe_quarter_samples.PAGE_SIZE', 2), patch('scripts.probe_quarter_samples.time.sleep'):
            _, report = probe('privatekey9876', Path(tmp), opener, full_scan=True)
            self.assertEqual(report['actual_calls'], 5)
            self.assertEqual(report['retry_count'], 1)
            self.assertEqual(report['results'][0]['calls'], 2)
            self.assertEqual(report['results'][0]['pages'], 1)
            self.assertTrue(all(x['status'] == 'targets_found' for x in report['results']))

    def test_rate_limit_is_not_retried(self):
        def opener(url, timeout):
            raise HTTPError(url, 429, 'limit', {}, None)

        with tempfile.TemporaryDirectory() as tmp, patch('scripts.probe_quarter_samples.time.sleep') as sleeper:
            _, report = probe('privatekey9876', Path(tmp), opener, full_scan=True)
            self.assertEqual(report['actual_calls'], 4)
            self.assertEqual(report['retry_count'], 0)
            self.assertTrue(all(x['status'] == 'failed' for x in report['results']))
            self.assertTrue(all(x['error'] == 'http_429' for x in report['results']))
            sleeper.assert_not_called()

    def test_api_error_code_is_recorded_without_message(self):
        def opener(url, timeout):
            return io.BytesIO(json.dumps({'RESULT': {'CODE': 'INFO-100', 'MESSAGE': url}}).encode())

        with tempfile.TemporaryDirectory() as tmp:
            run, report = probe('privatekey9876', Path(tmp), opener)
            self.assertTrue(all(x['status'] == 'failed' and x['error'] == 'response_contains_key' for x in report['results']))
            self.assertNotIn(b'privatekey9876', (run / 'run.json').read_bytes())

        def safe_opener(url, timeout):
            return io.BytesIO(b'{"RESULT":{"CODE":"INFO-100","MESSAGE":"invalid key"}}')

        with tempfile.TemporaryDirectory() as tmp:
            _, report = probe('privatekey9876', Path(tmp), safe_opener)
            self.assertTrue(all(x['error'] == 'api_error' and x['api_code'] == 'INFO-100' for x in report['results']))

    def test_progress_never_contains_private_key(self):
        messages = []
        def opener(url, timeout):
            quarter = url.rstrip('/').split('/')[-1]
            service = 'VwsmTrdarSelngQq' if 'VwsmTrdarSelngQq' in url else 'VwsmTrdarStorQq'
            rows = [{'STDR_YYQU_CD': quarter, 'TRDAR_CD': a, 'SVC_INDUTY_CD': 'CS100010'} for a in ('3110002', '3110003')]
            return io.BytesIO(json.dumps({service: {'RESULT': {'CODE': 'INFO-000'}, 'list_total_count': 2, 'row': rows}}).encode())

        with tempfile.TemporaryDirectory() as tmp, patch('scripts.probe_quarter_samples.PAGE_SIZE', 2):
            probe('privatekey9876', Path(tmp), opener, full_scan=True, progress=messages.append)
            self.assertEqual(len(messages), 4)
            self.assertTrue(all('privatekey9876' not in x for x in messages))


if __name__ == '__main__':
    unittest.main()

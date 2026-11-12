import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.collect_authenticated_sample import collect, main


class AuthenticatedSampleTest(unittest.TestCase):
    def test_partial_failures_do_not_expose_key(self):
        secret = "privatekey9876"

        def opener(url, timeout):
            self.assertIn(secret, url)
            if "VwsmTrdarSelngQq" in url:
                raise OSError(url)
            if "VwsmTrdarStorQq" in url:
                return io.BytesIO(json.dumps({"RESULT": {"CODE": "ERROR", "MESSAGE": url}}).encode())
            return io.BytesIO(b'{"RESULT":{"RESULT.CODE":"INFO-000"},"CITYDATA":{"AREA_CD":"POI009","LIVE_PPLTN_STTS":[{}]}}')

        with tempfile.TemporaryDirectory() as tmp:
            run, report = collect(secret, Path(tmp), opener)
            self.assertEqual(report["sources"]["sales"]["status"], "failed")
            self.assertEqual(report["sources"]["stores"]["status"], "failed")
            self.assertEqual(report["sources"]["population"]["status"], "success")
            for path in run.iterdir():
                self.assertNotIn(secret.encode(), path.read_bytes())

    def test_bad_keys_are_rejected_before_any_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            for key in ("", "sample", "bad/key", "key with spaces"):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    collect(key, Path(tmp), lambda *a, **k: self.fail("unexpected request"))

    def test_population_mismatch_is_not_saved(self):
        def opener(url, timeout):
            return io.BytesIO(b'{"RESULT":{"RESULT.CODE":"INFO-000"},"CITYDATA":{"AREA_CD":"POI109","LIVE_PPLTN_STTS":[{}]}}')

        with tempfile.TemporaryDirectory() as tmp:
            run, report = collect("privatekey9876", Path(tmp), opener)
            self.assertEqual(report["sources"]["population"]["status"], "failed")
            self.assertFalse((run / "population.json").exists())

    def test_cli_reports_key_and_directory_failures_separately(self):
        with patch("scripts.collect_authenticated_sample.getpass.getpass", return_value="  sample  "), patch("builtins.print") as output:
            self.assertEqual(main(["--acknowledge-http"]), 1)
            self.assertIn("Key format", output.call_args.args[0])
        with patch("scripts.collect_authenticated_sample.getpass.getpass", return_value=" validkey "), patch("scripts.collect_authenticated_sample.collect", side_effect=PermissionError), patch("builtins.print") as output:
            self.assertEqual(main(["--acknowledge-http"]), 1)
            self.assertIn("output directory", output.call_args.args[0])


if __name__ == "__main__":
    unittest.main()

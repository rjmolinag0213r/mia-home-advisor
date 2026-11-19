import os
os.environ["MIA_OFFLINE"] = "1"  # unit tests never call the real LLM / Google API
import tempfile
import unittest

from audit import pipeline


class PoisonedBatchTest(unittest.TestCase):
    def test_every_fixture_gets_its_expected_outcome(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = pipeline.run_fixtures(tmp)
        failed = [r for r in rows if not r["ok"]]
        self.assertEqual(failed, [])
        self.assertGreaterEqual(len(rows), 15)


if __name__ == "__main__":
    unittest.main()

"""Test the reusable action adapter independently of hosted Actions runners."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "contractdelta_action", Path(__file__).resolve().parents[1]/"scripts"/"action_entry.py")
action = importlib.util.module_from_spec(spec)
spec.loader.exec_module(action)


def settings():
    return {"CD_MANIFEST":"contracts.toml", "CD_BASE":"HEAD~1", "CD_CANDIDATE":"HEAD",
            "CD_REPO":".", "CD_REPORT_DIR":"reports", "CD_JOBS":"1", "CD_REPEAT":"2",
            "CD_SUMMARY_ONLY":"true"}


class ActionTests(unittest.TestCase):
    def test_defaults_and_argument_boundary(self):
        env = settings()
        env["CD_BASE"] = "branch; echo test"
        args = action.argv_from_env(env)
        self.assertIn("--base-ref=branch; echo test",args)
        self.assertIn("--summary-only",args)
        self.assertEqual(args[0],"compare-git")

    def test_summary_only_validated(self):
        env = settings()
        env["CD_SUMMARY_ONLY"] = "unexpected"
        with self.assertRaises(ValueError):
            action.argv_from_env(env)

    def test_record_only_writes_actual_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)/"github-output"
            env = {**settings(),"GITHUB_OUTPUT":str(output)}
            with patch.dict(os.environ,env,clear=True), patch.object(action,"main",return_value=1):
                self.assertEqual(action.run(record_only=True),0)
            self.assertEqual(output.read_text(),"status-code=1\n")

if __name__ == "__main__":
    unittest.main()

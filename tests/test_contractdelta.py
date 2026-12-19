import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from contractdelta.cli import main, safe
from contractdelta.core import (Case, ContractError, baseline_for, canonical, compare_cases,
                               load_manifest, observe, read_baseline, stable_observation)

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def manifest(self, content):
        p = self.root / "contracts.toml"
        p.write_text(content, encoding="utf-8")
        return p

    def invoke(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = main(list(map(str, args)))
        return status, out.getvalue(), err.getvalue()

    def test_manifest_parses_examples(self):
        cases = load_manifest(EXAMPLES / "contracts.toml")
        self.assertEqual([c.id for c in cases], ["single-item", "multi-item", "invalid-quantity"])
        self.assertEqual(cases[0].ignore_json, ("/build",))

    def test_duplicate_id(self):
        path = self.manifest('version=1\n[[case]]\nid="x"\nargv=["x"]\n[[case]]\nid="x"\nargv=["y"]\n')
        with self.assertRaisesRegex(ContractError, "duplicate"):
            load_manifest(path)

    def test_manifest_unknown_key(self):
        path = self.manifest('version=1\n[[case]]\nid="x"\nargv=["x"]\nextra=1\n')
        with self.assertRaises(ContractError):
            load_manifest(path)

    def test_manifest_traversal(self):
        path = self.manifest('version=1\n[[case]]\nid="x"\nargv=["x"]\ncwd="../outside"\n')
        with self.assertRaises(ContractError):
            load_manifest(path)

    def test_manifest_ignore_requires_json(self):
        path = self.manifest('version=1\n[[case]]\nid="x"\nargv=["x"]\nignore_json=["/x"]\n')
        with self.assertRaises(ContractError):
            load_manifest(path)

    def test_manifest_timeout_boolean(self):
        path = self.manifest('version=1\n[[case]]\nid="x"\nargv=["x"]\ntimeout=true\n')
        with self.assertRaises(ContractError):
            load_manifest(path)

    def test_json_canonical_key_order(self):
        c = Case("x", ("x",), stdout="json")
        self.assertEqual(canonical(b'{"b":1,"a":2}', "json", self.root,c,stdout=True),
                         canonical(b'{"a":2,"b":1}', "json", self.root,c,stdout=True))

    def test_json_ignore_nested_array_preserving_shape(self):
        c = Case("x", ("x",), stdout="json", ignore_json=("/list/1/a~1b",))
        value = canonical(b'{"list":[0,{"a/b":5}]}', "json", self.root,c,stdout=True)
        self.assertEqual(json.loads(value), {"list":[0,{"a/b":None}]})

    def test_json_ignore_missing_not_silent(self):
        c = Case("x", ("x",), stdout="json", ignore_json=("/missing",))
        with self.assertRaisesRegex(ContractError, "missing"):
            canonical(b'{}', "json", self.root,c,stdout=True)

    def test_json_reject_nonstandard_and_duplicates(self):
        c = Case("x", ("x",), stdout="json")
        for payload in (b'{"a":NaN}', b'{"a":1,"a":2}', b'broken', b'1e999'):
            with self.subTest(payload=payload), self.assertRaises(ContractError):
                canonical(payload, "json", self.root,c,stdout=True)

    def test_crlf_and_whitespace(self):
        c = Case("x", ("x",))
        self.assertEqual(canonical(b"a\r\n b \n", "text", self.root,c,stdout=True), "a\n b \n")

    def test_root_normalization(self):
        c = Case("x", ("x",), normalize_root=True, stdout="json")
        value = canonical(json.dumps({"path": str(self.root / "file")}).encode(),"json",self.root,c,stdout=True)
        self.assertTrue(json.loads(value)["path"].startswith("<ROOT>"))

    def test_command_stdin_and_exit_code(self):
        c = Case("stdin", ("{python}","-c","import sys; print(input()); print('err',file=sys.stderr); sys.exit(7)"),stdin="hello\n")
        result = observe(c,self.root)
        self.assertEqual((result.exit_code,result.stdout,result.stderr),(7,"hello\n","err\n"))

    def test_env_default_excludes_explicit_secret(self):
        key = "CONTRACTDELTA_TEST_SECRET"
        old = os.environ.get(key)
        os.environ[key] = "test-value"
        try:
            argv = ("{python}","-c",f"import os; print(os.environ.get('{key}', 'missing'))")
            self.assertEqual(observe(Case("x",argv), self.root).stdout, "missing\n")
            self.assertEqual(observe(Case("x",argv,inherit_env=(key,)), self.root).stdout, "test-value\n")
        finally:
            if old is None: os.environ.pop(key)
            else: os.environ[key] = old

    def test_explicit_env(self):
        c = Case("x",("{python}","-c","import os; print(os.environ['MODE'])"),env=(("MODE", "test"),))
        self.assertEqual(observe(c,self.root).stdout,"test\n")

    def test_no_shell_execution(self):
        c = Case("x", ("{python}", "-c", "import sys; print(sys.argv[1])", "hello; echo bad"))
        self.assertEqual(observe(c,self.root).stdout,"hello; echo bad\n")

    def test_timeout(self):
        c = Case("x", ("{python}","-c","import time; time.sleep(2)"), timeout=0.05)
        with self.assertRaisesRegex(ContractError,"timed out"):
            observe(c,self.root)

    def test_missing_executable(self):
        with self.assertRaisesRegex(ContractError,"execution failed"):
            observe(Case("x", ("contractdelta-no-such-executable-87700",)),self.root)

    def test_output_limit(self):
        c = Case("x",("{python}","-c","print('a' * 1048577)"))
        with self.assertRaisesRegex(ContractError,"output exceeded"):
            observe(c,self.root)

    def test_unstable_observation(self):
        c = Case("x",("{python}","-c",
                  "from pathlib import Path; p=Path('counter'); print(p.exists()); p.touch()"))
        with self.assertRaisesRegex(ContractError,"unstable"):
            stable_observation(c,self.root,2)

    def test_symlink_escape(self):
        outside = self.root.parent
        target = self.root / "outside"
        try: target.symlink_to(outside, target_is_directory=True)
        except OSError: self.skipTest("Symlinks unavailable")
        with self.assertRaisesRegex(ContractError,"escapes"):
            observe(Case("x",("{python}","-c","print(1)"),cwd="outside"),self.root)

    def test_compare_example(self):
        report, junit, md = self.root/"report.json",self.root/"junit.xml",self.root/"report.md"
        status, output, err = self.invoke("compare","--manifest",EXAMPLES/"contracts.toml",
            "--baseline-root",EXAMPLES/"baseline","--candidate-root",EXAMPLES/"candidate",
            "--report",report,"--junit",junit,"--markdown",md,"--repeat","2")
        self.assertEqual(status,1,err)
        self.assertIn("2 passed, 1 regressions, 0 errors",output)
        data = json.loads(report.read_text())
        self.assertEqual(data["results"][1]["changed"],["stdout"])
        self.assertEqual(ET.parse(junit).getroot().attrib["failures"], "1")
        self.assertIn("multi-item",md.read_text(encoding="utf-8"))

    def test_capture_check_stale_and_overwrite(self):
        manifest = self.root/"manifest.toml"
        manifest.write_text('version=1\n[[case]]\nid="a"\nargv=["{python}","-c","print(1)"]\n')
        baseline = self.root/"baseline.json"
        common = ["--manifest",manifest,"--root",self.root,"--baseline",baseline]
        self.assertEqual(self.invoke("capture",*common)[0],0)
        self.assertEqual(self.invoke("capture",*common)[0],2)
        self.assertEqual(self.invoke("check",*common)[0],0)
        manifest.write_text(manifest.read_text().replace("print(1)","print(2)"))
        self.assertEqual(self.invoke("check",*common)[0],2)
        self.assertEqual(self.invoke("capture",*common,"--force")[0],0)
        self.assertEqual(self.invoke("check",*common)[0],0)

    def test_candidate_error_is_distinct(self):
        case = Case("x",("{python}","script.py"))
        (self.root/"script.py").write_text("print('ok')")
        baseline = baseline_for([case],self.root,1)
        # A missing working directory is an execution error, not a pass.
        results = compare_cases([case],baseline,self.root/"missing",1)
        self.assertEqual(results[0]["status"],"error")

    def test_corrupt_baseline(self):
        case = Case("x",("x",))
        p = self.root/"bad.json"
        p.write_text('{"version":1, "cases":{"x":null}}')
        with self.assertRaises(ContractError):
            read_baseline(p,[case])

    def test_paths_protect_input(self):
        manifest = self.manifest('version=1\n[[case]]\nid="x"\nargv=["x"]\n')
        status,_,_ = self.invoke("capture","--manifest",manifest,"--baseline",manifest,"--force")
        self.assertEqual(status,2)
        self.assertTrue(manifest.read_text().startswith("version=1"))

    def test_escape_control_chars(self):
        self.assertNotIn("\x1b",safe("\x1b[31m"))
        self.assertIn("\\x1b",safe("\x1b[31m"))

if __name__ == "__main__":
    unittest.main()

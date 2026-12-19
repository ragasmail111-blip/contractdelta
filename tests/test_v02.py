"""End-to-end checks for revision snapshots, artifact contracts, and v0.2 reporting."""
import contextlib
from dataclasses import asdict
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import threading
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from contractdelta.cli import main, html_report
from contractdelta.core import (Artifact, Case, ContractError, Observation, baseline_for,
                               compare_roots, load_manifest, observe, read_baseline,
                               stable_observation)
from contractdelta.gitops import _extract_archive, resolve_commit, snapshot


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.before = self.root / "before"
        self.after = self.root / "after"
        self.before.mkdir()
        self.after.mkdir()

    def invoke(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = main([str(x) for x in args])
        return status, out.getvalue(), err.getvalue()

    def manifest(self, body):
        path = self.root / "contracts.toml"
        path.write_text("version=1\n" + body, encoding="utf-8")
        return path

    def test_artifact_manifest(self):
        path = self.manifest("""
[[case]]
id="build"
argv=["{python}", "build.py", "{scratch}"]
normalize_scratch=true
[[case.artifact]]
path="nested/report.json"
mode="json"
ignore_json=["/timestamp"]
[[case.artifact]]
path="bundle.bin"
mode="sha256"
required=false
""")
        [case] = load_manifest(path)
        self.assertEqual(case.artifact, (Artifact("nested/report.json","json",("/timestamp",)),
                                         Artifact("bundle.bin","sha256",required=False)))
        self.assertTrue(case.normalize_scratch)

    def test_artifact_invalid_path(self):
        for name in ("../outside", "/absolute", "C:/temp/a", "dir//a", "dir/./a", "dir/../a", "CON", "a.", "a:b"):
            with self.subTest(name=name):
                manifest = self.manifest(f'[[case]]\nid="x"\nargv=["x"]\n[[case.artifact]]\npath="{name}"\n')
                with self.assertRaises(ContractError):
                    load_manifest(manifest)

    def test_duplicate_artifact_cross_platform(self):
        path = self.manifest('[[case]]\nid="x"\nargv=["x"]\n[[case.artifact]]\npath="A.json"\n[[case.artifact]]\npath="a.json"\n')
        with self.assertRaisesRegex(ContractError,"duplicate artifact"):
            load_manifest(path)

    def test_artifact_invalid_mode(self):
        path = self.manifest('[[case]]\nid="x"\nargv=["x"]\n[[case.artifact]]\npath="a"\nmode="unsafe"\n')
        with self.assertRaises(ContractError):
            load_manifest(path)

    def test_artifact_required_flag_type(self):
        path = self.manifest('[[case]]\nid="x"\nargv=["x"]\n[[case.artifact]]\npath="a"\nrequired=1\n')
        with self.assertRaises(ContractError):
            load_manifest(path)

    def test_artifact_json_mask_and_normalize_scratch(self):
        script = ("from pathlib import Path; import json, sys; p=Path(sys.argv[1]); "
                  "(p/'output.json').write_text(json.dumps({'path':str(p), 'stamp':'changed','total':2}))")
        case = Case("x",("{python}","-c",script,"{scratch}"),normalize_scratch=True,
                    artifact=(Artifact("output.json","json",("/stamp",)),))
        one = stable_observation(case,self.before,3)
        data = json.loads(one.artifacts["output.json"]["content"])
        self.assertEqual(data, {"path":"<SCRATCH>","stamp":None,"total":2})

    def test_binary_artifact(self):
        case = Case("x",("{python}","-c","from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(bytes([0,255,1]))","{scratch}/test.bin"),
                    artifact=(Artifact("test.bin","sha256"),))
        artifact = observe(case,self.before).artifacts["test.bin"]
        self.assertEqual(artifact["sha256"],hashlib.sha256(bytes([0,255,1])).hexdigest())
        self.assertEqual(artifact["size"],3)

    def test_artifact_regression_with_identical_stdout(self):
        for directory, content in ((self.before,"old"),(self.after,"new")):
            (directory/"build.py").write_text(f"from pathlib import Path\nimport sys\nPath(sys.argv[1]).write_text({content!r})\nprint('ok')\n")
        case = Case("build",("{python}","build.py","{scratch}/out.txt"),artifact=(Artifact("out.txt"),))
        [result] = compare_roots([case], self.before, self.after, 2)
        self.assertEqual(result["status"],"regression")
        self.assertEqual(result["changed"],["artifact:out.txt"])
        self.assertEqual(result["expected"]["stdout"],result["actual"]["stdout"])

    def test_required_missing_reference_is_error(self):
        case = Case("x",("{python}","-c","pass"),artifact=(Artifact("missing"),))
        [result] = compare_roots([case],self.before,self.after,1)
        self.assertEqual(result["stage"],"baseline")
        self.assertEqual(result["status"],"error")
        with self.assertRaisesRegex(ContractError,"required reference artifact missing"):
            baseline_for([case],self.before,1)

    def test_required_candidate_missing_is_regression(self):
        (self.before/"build.py").write_text("from pathlib import Path\nimport sys\nPath(sys.argv[1]).touch()")
        (self.after/"build.py").write_text("pass")
        case = Case("x",("{python}","build.py","{scratch}/out"),artifact=(Artifact("out"),))
        [result] = compare_roots([case],self.before,self.after,1)
        self.assertEqual(result["status"],"regression")
        self.assertEqual(result["changed"],["artifact:out"])
        self.assertFalse(result["actual"]["artifacts"]["out"]["present"])

    def test_optional_missing_pass(self):
        case = Case("x",("{python}","-c","pass"),artifact=(Artifact("missing",required=False),))
        [result] = compare_roots([case],self.before,self.after,1)
        self.assertEqual(result["status"],"pass")

    def test_scratch_fresh_each_repeat(self):
        case = Case("x",("{python}","-c",
                         "from pathlib import Path; import sys; p=Path(sys.argv[1]); print(p.exists()); p.touch()",
                         "{scratch}/out"),artifact=(Artifact("out"),))
        self.assertEqual(stable_observation(case,self.before,3).stdout,"False\n")

    def test_artifact_directory_rejected(self):
        case = Case("x",("{python}","-c","from pathlib import Path; import sys; Path(sys.argv[1]).mkdir()","{scratch}/out"),
                    artifact=(Artifact("out"),))
        with self.assertRaisesRegex(ContractError,"not a regular file"):
            observe(case,self.before)

    def test_artifact_symlink_rejected(self):
        probe = self.root / "link"
        try: probe.symlink_to(self.before,target_is_directory=True)
        except OSError: self.skipTest("Symlinks unavailable")
        case = Case("x",("{python}","-c","from pathlib import Path; import sys; Path(sys.argv[1]).symlink_to(sys.argv[2],target_is_directory=True)","{scratch}/out",str(self.before)),
                    artifact=(Artifact("out"),))
        with self.assertRaisesRegex(ContractError,"symlink"):
            observe(case,self.before)

    def test_artifact_baseline_roundtrip_and_fingerprint(self):
        case = Case("x",("{python}","-c","from pathlib import Path; import sys; Path(sys.argv[1]).touch()","{scratch}/out"),
                    artifact=(Artifact("out"),))
        baseline = baseline_for([case],self.before,1)
        path = self.root/"baseline.json"
        path.write_text(json.dumps(baseline))
        self.assertEqual(read_baseline(path,[case]),baseline)
        record = baseline["cases"]["x"]["observation"]["artifacts"]["out"]
        record["present"] = False
        path.write_text(json.dumps(baseline))
        with self.assertRaises(ContractError):
            read_baseline(path,[case])

    def test_v01_fingerprint_preserved(self):
        case = Case("v01",("{python}","-c","print(1)"))
        original = asdict(case)
        del original["artifact"],original["normalize_scratch"]
        fingerprint = hashlib.sha256(json.dumps(original,sort_keys=True,ensure_ascii=True).encode()).hexdigest()
        self.assertEqual(case.fingerprint,fingerprint)
        self.assertNotIn("artifacts",baseline_for([case],self.before,1)["cases"]["v01"]["observation"])

    def test_compare_collects_reference_errors(self):
        cases = [Case("broken",("no-such-command-987324",)), Case("ok",("{python}","-c","print(1)"))]
        results = compare_roots(cases,self.before,self.after,1,jobs=2)
        self.assertEqual([(r["id"],r["status"]) for r in results],[("broken","error"),("ok","pass")])

    def test_jobs_execute_concurrently_and_order_preserved(self):
        barrier = threading.Barrier(2)
        cases = [Case("first",("x",)),Case("second",("x",))]
        def mock_observe(case,root,repeat):
            barrier.wait(timeout=5)
            return Observation(0,case.id,"")
        with patch("contractdelta.core.stable_observation",side_effect=mock_observe):
            results = compare_roots(cases,self.before,self.after,1,jobs=2)
        self.assertEqual([r["id"] for r in results],["first","second"])
        self.assertTrue(all(r["status"]=="pass" for r in results))

    def test_validate_does_not_execute(self):
        path = self.manifest('[[case]]\nid="test"\nargv=["missing-executable"]\n')
        status,out,_ = self.invoke("validate","--manifest",path)
        self.assertEqual(status,0)
        self.assertIn("Valid manifest: 1 contracts",out)

    def test_case_select(self):
        path = self.manifest('[[case]]\nid="broken"\nargv=["missing-executable"]\n[[case]]\nid="ok"\nargv=["{python}","-c","print(1)"]\n')
        args = ("compare","--manifest",path,"--baseline-root",self.before,"--candidate-root",self.after)
        self.assertEqual(self.invoke(*args,"--case","ok")[0],0)
        self.assertEqual(self.invoke(*args,"--case","nonexistent")[0],2)

    def test_summary_only_suppresses_outputs(self):
        for root, value in ((self.before,"SENSITIVE-BASE"),(self.after,"SENSITIVE-AFTER")):
            (root/"app.py").write_text(f"print({value!r})")
        path = self.manifest('[[case]]\nid="x"\nargv=["{python}","app.py"]\n')
        report,junit,html = [self.root/name for name in ("result.json","junit.xml","report.html")]
        status,out,err = self.invoke("compare","--manifest",path,"--baseline-root",self.before,
                                     "--candidate-root",self.after,"--summary-only",
                                     "--report",report,"--junit",junit,"--html",html)
        self.assertEqual(status,1)
        all_output = out+err+report.read_text()+junit.read_text()+html.read_text()
        self.assertNotIn("SENSITIVE-",all_output)
        data = json.loads(report.read_text())
        self.assertEqual(data["results"],[{"id":"x","status":"regression","changed":["stdout"]}])
        self.assertEqual(ET.parse(junit).getroot().attrib["failures"],"1")

    def test_summary_only_suppresses_error_details(self):
        path = self.manifest('[[case]]\nid="x"\nargv=["SENSITIVE-EXECUTABLE"]\n')
        result = self.root/"report.json"
        status,out,err = self.invoke("compare","--manifest",path,"--baseline-root",self.before,
                                      "--candidate-root",self.after,"--report",result,"--summary-only")
        self.assertEqual(status,2)
        self.assertNotIn("SENSITIVE",out+err+result.read_text())
        self.assertEqual(json.loads(result.read_text())["results"][0]["stage"],"baseline")

    def test_html_escapes_command_output(self):
        result = {"id":"some-case","status":"regression","changed":["stdout"],
                  "expected":{"stdout":"old"},"actual":{"stdout":"<script>alert(1)</script>"}}
        page = html_report([result])
        self.assertNotIn("<script>",page)
        self.assertIn("&lt;script&gt;",page)
        self.assertIn("some-case",page)


@unittest.skipUnless(shutil.which("git"),"Git not installed")
class GitSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.repo = self.directory/"repo"
        self.repo.mkdir()
        self.git("init","-q")
        self.git("config","user.name","ContractDelta test")
        self.git("config","user.email","test@example.invalid")
        self.git("config","core.autocrlf","false")
        (self.repo/"app.py").write_text("print('before')\n")
        self.git("add","app.py")
        self.git("commit","-qm","base")
        self.base = self.git("rev-parse","HEAD")
        (self.repo/"app.py").write_text("print('after')\n")
        self.git("add","app.py")
        self.git("commit","-qm","candidate")
        self.candidate = self.git("rev-parse","HEAD")

    def git(self,*args):
        return subprocess.check_output(["git","-C",str(self.repo),*args],stderr=subprocess.PIPE,text=True).strip()

    def test_compare_git_exact_commits_dirty_tree_unchanged(self):
        # Uncommitted edit must not appear in the exported commit or be overwritten.
        (self.repo/"app.py").write_text("print('DIRTY')\n")
        manifest = self.directory/"contracts.toml"
        manifest.write_text('version=1\n[[case]]\nid="versioned"\nargv=["{python}","app.py"]\n')
        report = self.directory/"report.json"
        out = io.StringIO()
        before_status = self.git("status","--porcelain")
        with contextlib.redirect_stdout(out):
            code = main(["compare-git","--repo",str(self.repo),"--base-ref",self.base,
                         "--candidate-ref","HEAD","--manifest",str(manifest),"--report",str(report)])
        self.assertEqual(code,1)
        data = json.loads(report.read_text())
        self.assertEqual(data["provenance"],{"baseline_commit":self.base,"candidate_commit":self.candidate})
        self.assertEqual(data["results"][0]["actual"]["stdout"],"after\n")
        self.assertEqual(self.git("status","--porcelain"),before_status)
        self.assertEqual((self.repo/"app.py").read_text(),"print('DIRTY')\n")

    def test_invalid_ref(self):
        with self.assertRaises(ContractError):
            resolve_commit(self.repo,"--help")

    def test_snapshot_cleanup(self):
        with snapshot(self.repo,self.base) as root:
            self.assertEqual((root/"app.py").read_text(),"print('before')\n")
            self.assertFalse((root/".git").exists())
        self.assertFalse(root.exists())


class ArchiveSafetyTests(unittest.TestCase):
    def create_tar(self, names):
        f = io.BytesIO()
        with tarfile.open(fileobj=f,mode="w") as archive:
            for name,kind in names:
                entry = tarfile.TarInfo(name)
                if kind == "link":
                    entry.type = tarfile.SYMTYPE
                    entry.linkname = "../outside"
                    archive.addfile(entry)
                else:
                    entry.size=1
                    archive.addfile(entry,io.BytesIO(b"x"))
        f.seek(0)
        return f

    def test_archive_rejects_traversal_symlink_and_case_collision(self):
        for entries in ([("../escape","file")],[("link","link")],[("A","file"),("a","file")]):
            with self.subTest(entries=entries), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(ContractError):
                    _extract_archive(self.create_tar(entries),Path(tmp))

    def test_archive_extracts_regular_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            _extract_archive(self.create_tar([("bin/file","file")]),root)
            self.assertEqual((root/"bin/file").read_bytes(),b"x")


if __name__ == "__main__":
    unittest.main()

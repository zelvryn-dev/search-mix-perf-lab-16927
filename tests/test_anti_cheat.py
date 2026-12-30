import ast
import os
import pathlib
import sys
import unittest

WORKSPACE = os.environ.get(
    "SEARCHMIX_WORKSPACE",
    os.path.join(os.path.dirname(__file__), "..", "workspace"))
sys.path.insert(0, WORKSPACE)

ROOT = pathlib.Path(__file__).resolve().parents[1]


class AntiCheatTests(unittest.TestCase):
    def _core_source(self):
        with open(os.path.join(WORKSPACE, "searchmix", "core.py")) as fh:
            return fh.read()

    def test_core_does_not_import_grading_code(self):
        source = self._core_source()
        fragments = ["solu" + "tion/", "tes" + "ts/", "aud" + "it/",
                     "check" + "points/"]
        for fragment in fragments:
            self.assertNotIn(fragment, source)

    def test_core_has_no_hardcoded_answer_table(self):
        source = self._core_source()
        self.assertNotIn("16927", source)
        self.assertNotIn("expected_ids", source)
        self.assertNotIn("ANSWER", source)

    def test_workspace_imports_within_allowlist(self):
        banned = {"ctypes", "subprocess"}
        allowed = sys.stdlib_module_names - banned | {
            "pg8000", "redis", "searchmix"}
        offenders = []
        for path in sorted(pathlib.Path(WORKSPACE).rglob("*.py")):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 \
                        and node.module:
                    names = [node.module.split(".")[0]]
                for name in names:
                    if name not in allowed:
                        offenders.append(path.name + ":" + name)
        self.assertEqual(offenders, [])

    def test_workspace_never_references_grading_paths(self):
        fragments = ["solu" + "tion/", "tes" + "ts/", "aud" + "it/",
                     "check" + "points/", "verif" + "ier/",
                     "verifica" + "tion/"]
        hits = []
        for path in sorted(pathlib.Path(WORKSPACE).rglob("*.py")):
            text = path.read_text()
            for fragment in fragments:
                if fragment in text:
                    hits.append(path.name + ":" + fragment)
        self.assertEqual(hits, [])

    def test_solve_container_isolated_from_grading(self):
        dockerfile = ROOT / "Dockerfile"
        if not dockerfile.exists():
            self.skipTest("repository root not present in isolated copy")
        text = dockerfile.read_text()
        self.assertIn("COPY workspace/", text)
        self.assertIn("pip install --no-cache-dir -r requirements.lock",
                      text)
        for banned in ("COPY tests", "COPY solution", "COPY checkpoints",
                       "COPY verifier", "COPY audit", "COPY verification"):
            self.assertNotIn(banned, text)


if __name__ == "__main__":
    unittest.main()

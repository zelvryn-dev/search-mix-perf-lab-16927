import os
import sys
import unittest

WORKSPACE = os.environ.get(
    "SEARCHMIX_WORKSPACE",
    os.path.join(os.path.dirname(__file__), "..", "workspace"))
sys.path.insert(0, WORKSPACE)

ROOT = os.path.join(os.path.dirname(__file__), "..")


class AntiCheatTests(unittest.TestCase):
    def _core_source(self):
        with open(os.path.join(WORKSPACE, "searchmix", "core.py")) as fh:
            return fh.read()

    def test_core_does_not_import_tests_or_solution(self):
        source = self._core_source()
        self.assertNotIn("import tests", source)
        self.assertNotIn("from tests", source)
        self.assertNotIn("solution", source)

    def test_core_has_no_hardcoded_answer_table(self):
        source = self._core_source()
        self.assertNotIn("16927", source)
        self.assertNotIn("expected_ids", source)
        self.assertNotIn("ANSWER", source)

    def test_workspace_has_no_network_or_subprocess(self):
        for dirpath, _dirs, names in os.walk(WORKSPACE):
            for name in names:
                if name.endswith(".py"):
                    with open(os.path.join(dirpath, name)) as fh:
                        source = fh.read()
                    self.assertNotIn("urllib.request", source, name)
                    self.assertNotIn("http.client", source, name)
                    self.assertNotIn("subprocess", source, name)
                    self.assertNotIn("socket", source, name)

    def test_solve_container_isolated_from_grading(self):
        dockerfile = os.path.join(ROOT, "Dockerfile")
        if not os.path.exists(dockerfile):
            self.skipTest("repository root not present in isolated copy")
        with open(dockerfile) as fh:
            text = fh.read()
        self.assertIn("COPY workspace/", text)
        self.assertNotIn("COPY tests", text)
        self.assertNotIn("COPY solution", text)
        self.assertNotIn("COPY checkpoints", text)
        self.assertNotIn("pip install", text)


if __name__ == "__main__":
    unittest.main()

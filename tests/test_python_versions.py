import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts/python_versions.py"
_SPEC = importlib.util.spec_from_file_location("python_versions", SCRIPT)
python_versions = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(python_versions)


class PythonVersionsTest(unittest.TestCase):
    def test_version_lists_are_well_formed(self):
        for listed in (python_versions.PYPI, python_versions.CONAN):
            self.assertTrue(listed)
            self.assertTrue(all(re.fullmatch(r"3\.\d+", v) for v in listed), listed)
            self.assertEqual(list(listed), sorted(set(listed), key=lambda v: int(v.split(".")[1])), listed)

    def test_conan_modes(self):
        conan = list(python_versions.CONAN)
        self.assertEqual(json.loads(python_versions.conan("none")["versions"]), [""])
        self.assertEqual(json.loads(python_versions.conan("required")["versions"]), conan)
        self.assertEqual(json.loads(python_versions.conan("optional")["versions"]), conan + [""])

    def test_the_tests_use_a_published_version(self):
        self.assertIn(python_versions.TEST, python_versions.CONAN)
        self.assertEqual(python_versions.conan("none")["test-version"], python_versions.TEST)

    def test_pypi_selector(self):
        selector = python_versions.pypi()["cibw-build"].split()
        self.assertEqual(selector[0], "cp39-*")
        self.assertIn("cp314t-*", selector)
        self.assertNotIn("cp39t-*", selector)
        self.assertEqual(len(selector), len(python_versions.PYPI) + len(python_versions.FREE_THREADED))
        self.assertLessEqual(set(python_versions.FREE_THREADED), set(python_versions.PYPI))

    def test_rejects_a_misspelt_python_mode(self):
        for mode in ("nnoe", "", "Optional"):
            with self.assertRaisesRegex(ValueError, f"python must be none, optional or required, not '{mode}'"):
                python_versions.conan(mode)

    def run_script(self, *args, **env):
        with tempfile.NamedTemporaryFile("r") as output:
            result = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                                    env={"PATH": os.environ["PATH"], "GITHUB_OUTPUT": output.name, **env})
            return result.returncode, result.stdout + result.stderr, output.read()

    def test_script(self):
        self.assertEqual(self.run_script("conan", PYTHON="none")[::2],
                         (0, f'versions=[""]\ntest-version={python_versions.TEST}\n'))
        self.assertEqual(self.run_script("pypi")[0], 0)
        self.assertNotEqual(self.run_script("conan")[0], 0, "PYTHON is required for conan")
        self.assertIn("Usage", self.run_script()[1])
        code, out, written = self.run_script("conan", PYTHON="reqired")
        self.assertEqual((code, written), (1, ""))
        self.assertIn("::error::python must be none, optional or required, not 'reqired'", out)

    def test_workflow_default_is_valid(self):
        conan = yaml.safe_load((ROOT / ".github/workflows/publish-conan.yml").read_text())[True]["workflow_call"]["inputs"]
        python_versions.conan(conan["python"]["default"])

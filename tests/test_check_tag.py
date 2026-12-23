import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Test Author",
    "GIT_AUTHOR_EMAIL": "author@example.com",
    "GIT_COMMITTER_NAME": "Test Committer",
    "GIT_COMMITTER_EMAIL": "committer@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def sh_git(repo, *args):
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          env={**os.environ, **GIT_ENV})
    if proc.returncode:
        raise AssertionError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc.stdout.strip()


_SPEC = importlib.util.spec_from_file_location("check_tag", Path(__file__).parent.parent / "scripts/check_tag.py")
check_tag = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(check_tag)


class CheckTagTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp(prefix="gh-actions-test-")).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        self.enterContext(mock.patch.dict(os.environ, GIT_ENV))
        self.clone = tmp / "clone"
        sh_git(tmp, "init", "-q", "-b", "main", str(self.clone))
        self.write_projects("26.11.2", "26.11.2")
        self.sha = self.commit("Add minimal release configuration.")
        self.refs, self.tag_objects, self.errors = {}, {}, {}
        os.chdir(self.clone)
        self.addCleanup(os.chdir, os.getcwd())

    def write_projects(self, version, dev_version):
        (self.clone / "pyproject.toml").write_text(f'[project]\nname = "pxr-foo"\nversion = "{version}"\n')
        (self.clone / "pyproject-dev.toml").write_text(f'[project]\nname = "pxr-foo-dev"\nversion = "{dev_version}"\n')

    def commit(self, message):
        sh_git(self.clone, "add", "-A")
        sh_git(self.clone, "commit", "-q", "--allow-empty", "-m", message)
        return sh_git(self.clone, "rev-parse", "HEAD")

    def fake_api(self, path):
        """The two GitHub endpoints the script reads, from self.refs and self.tag_objects."""
        if path in self.errors:
            check_tag.fail(f"GitHub API GET {path} failed with HTTP {self.errors[path]}")
        prefix = "repos/untwine/pxr-foo/git/"
        if path.startswith(prefix + "ref/tags/"):
            sha = self.refs.get(path.rsplit("/", 1)[1])
            if sha is None:
                return None
            return {"object": {"type": "tag" if sha in self.tag_objects else "commit", "sha": sha}}
        if path.startswith(prefix + "tags/"):
            return {"object": self.tag_objects[path.rsplit("/", 1)[1]]}
        raise AssertionError(f"unexpected GET {path}")

    def check(self, sha=None):
        """Run the script; return (exit code, output)."""
        env = {"GITHUB_REPOSITORY": "untwine/pxr-foo", "GITHUB_SHA": sha or self.sha, "GITHUB_TOKEN": "t"}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env), mock.patch.object(check_tag, "api", self.fake_api), \
                contextlib.redirect_stdout(out):
            try:
                check_tag.main()
            except SystemExit as exit:
                return exit.code, out.getvalue()
        return 0, out.getvalue()

    def assertFails(self, result, message):
        code, out = result
        self.assertNotEqual(code, 0, out)
        self.assertIn(f"::error::", out)
        self.assertIn(message, out)

    def test_passes_when_the_tag_names_the_commit(self):
        self.refs["v26.11.2"] = self.sha
        self.assertEqual(self.check(), (0, f"v26.11.2 names {self.sha}\n"))

    def test_a_missing_tag_fails(self):
        self.assertFails(self.check(), "v26.11.2 does not exist: tag")

    def test_a_tag_on_another_commit_fails(self):
        self.refs["v26.11.2"] = "f" * 40
        self.assertFails(self.check(), "v26.11.2 names " + "f" * 40)

    def test_annotated_tags_are_followed_to_their_commit(self):
        self.refs["v26.11.2"] = "tagobject"
        self.tag_objects["tagobject"] = {"type": "commit", "sha": self.sha}
        self.assertEqual(self.check()[0], 0)
        self.tag_objects["tagobject"] = {"type": "commit", "sha": "f" * 40}
        self.assertFails(self.check(), "names " + "f" * 40)

    def test_version_comes_from_the_commit_not_the_working_tree(self):
        self.refs["v26.11.2"] = self.sha
        self.write_projects("26.11.9", "26.11.9")
        self.assertEqual(self.check()[0], 0)

    def test_pyproject_files_must_share_the_version(self):
        self.write_projects("26.11.2", "26.11.3")
        sha = self.commit("Bump the dev wheel only.")
        self.refs["v26.11.2"] = sha
        self.assertFails(self.check(sha), "disagree on the version")

    def test_a_single_pyproject_file_is_enough(self):
        (self.clone / "pyproject.toml").unlink()
        sha = self.commit("Publish the dev wheel only.")
        self.refs["v26.11.2"] = sha
        self.assertEqual(self.check(sha)[0], 0)

    def test_needs_a_pyproject_file(self):
        (self.clone / "pyproject.toml").unlink()
        (self.clone / "pyproject-dev.toml").unlink()
        self.assertFails(self.check(self.commit("No packaging.")), "has neither pyproject.toml nor")

    def test_the_commit_must_be_checked_out(self):
        self.assertFails(self.check("b" * 40), "is not in this checkout")

    def test_api_errors_fail(self):
        self.errors["repos/untwine/pxr-foo/git/ref/tags/v26.11.2"] = 503
        self.assertFails(self.check(), "HTTP 503")

    def test_api_treats_only_404_as_missing(self):
        import urllib.error

        def respond(status):
            def urlopen(request, timeout):
                raise urllib.error.HTTPError(request.full_url, status, "", {}, io.BytesIO(b"boom"))
            return urlopen
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "t"}):
            with mock.patch("urllib.request.urlopen", respond(404)):
                self.assertIsNone(check_tag.api("repos/untwine/pxr-foo/git/ref/tags/v1"))
            out = io.StringIO()
            with mock.patch("urllib.request.urlopen", respond(500)), contextlib.redirect_stdout(out):
                with self.assertRaises(SystemExit):
                    check_tag.api("repos/untwine/pxr-foo/git/ref/tags/v1")
            self.assertIn("::error::GitHub API GET repos/untwine/pxr-foo/git/ref/tags/v1 failed with HTTP 500: boom",
                          out.getvalue())

# gh-actions

Shared GitHub Actions workflows and actions that build, test and release the
[untwine](https://github.com/untwine) `pxr-*` packages, the libraries of
[OpenUSD](https://github.com/PixarAnimationStudios/OpenUSD) split into one
repository each.

Every `pxr-*` repository keeps short caller workflows with its triggers,
permissions and inputs, and runs the jobs defined here. Changing the CI of
every repository is a change here, followed by moving the `v1` tag; no
`pxr-*` repository needs a new commit.

## Contents

Shared workflows, in `.github/workflows/` (GitHub only finds reusable
workflows there):

| Workflow | Called by | Inputs |
|---|---|---|
| `test-linux.yml`, `test-macos.yml`, `test-windows.yml` | `linux.yml`, `macos.yml`, `windows.yml` | `python`: `none`, `optional` or `required` |
| `publish-pypi.yml` | `pypi.yml` | `dev`, `vendor` |
| `publish-conan.yml` | `conan.yml` | `python` |

The Python versions published are listed once, at the top of
`scripts/python_versions.py`: PyPI wheels for 3.9 to 3.14
(free-threaded 3.14t included), Conan packages for 3.10 to 3.14, and the
version the tests build their bindings for, 3.12. Adding a version is a
change here and a move of `v1`. `workflow_call` has no choice
type, so `python` is checked before anything is built, and a misspelt value
fails the run.

`.github/workflows/canary.yml` and `tests.yml` are this repository's own CI.

Layout:

```
.github/workflows/   shared workflows (test-*, publish-*), and this repository's CI
check-tag/           action, both registries
conan/               actions: setup, package, upload, python
pypi/                actions: upload, cibw-build
scripts/             Python run by the actions, and by cibuildwheel for check_wheel.py
tests/               unit tests of scripts/
```

Actions and scripts:

* `check-tag`: run before building a release, on TestPyPI, PyPI and Conan
  alike. Fails unless `v<version>`, after the pyproject files of the released
  commit, names that commit, or when those files disagree on the version. The
  [toolbox](https://github.com/untwine/toolbox) creates the tags and the
  GitHub Releases; no workflow here writes to a repository.
* `conan/python` and `pypi/cibw-build`: give the Python
  versions of the Conan build for a `python` mode, or the cibuildwheel
  selector, of `publish-conan.yml` and `publish-pypi.yml`.
* `conan/setup`: installs Conan, adds the untwine remote on Cloudsmith and,
  on Linux x86-64, pins upstream's x86-64 baseline instead of the runner
  compiler's default. Used by the test workflows and `publish-conan.yml`.
* `conan/package` and `conan/upload`: the build and upload jobs of
  `publish-conan.yml`. `conan/package` builds one package variant, never a pxr-*
  dependency, and saves it as the artifact `conan-package-<id>`;
  `conan/upload` restores all of them, uploads them with retries, and reports
  the uploaded recipe revision.
* `pypi/upload`: uploads the wheels and source distribution to `testpypi`
  or `pypi`, from the upload job each repository keeps (see below).
* `scripts/check_wheel.py`: smoke-tests each wheel before upload, in a fresh
  environment holding the wheel and its dependencies from PyPI. A runtime
  wheel must open its libraries, load its Plug plugins, import its modules
  and register its schemas. A `-dev` wheel must let a CMake project find,
  include and link it.

## Uploads stay in each repository

PyPI's trusted publishing does not support uploads from a reusable workflow
([warehouse#11096](https://github.com/pypi/warehouse/issues/11096)), so each
repository's `pypi.yml` keeps its upload job: the `release` environment,
`id-token: write` and one `pypi/upload` step. A composite action runs in the
caller's job, so the token still names the caller's `pypi.yml`.

## Versions

Callers use `@v1`. Only an administrator can create, move or delete `v*`
tags or push to `main`. Move `v1` once the canary passes on the commit:

```bash
git tag -f v1 <commit> && git push -f origin v1
```

## Tests

```bash
python -m unittest discover -s tests -t .
```

The canary runs the shared workflows against pxr-arch (no Python) and
pxr-tf (Python bindings) on every push, tests both on Linux, macOS and
Windows, and builds pxr-arch's Conan package; it uploads nothing.

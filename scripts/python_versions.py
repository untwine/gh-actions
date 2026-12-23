"""Write the Python versions a shared publish workflow builds to GITHUB_OUTPUT.

Usage: python_versions.py conan|pypi
conan: reads PYTHON (none, optional or required), writes the versions to build as a JSON list ('' builds without
       bindings) and the version the tests build their bindings for.
pypi:  writes the CIBW_BUILD selector.
"""

import json
import os
import sys

# Python versions published: wheels to PyPI, Conan packages with bindings.
PYPI = ("3.9", "3.10", "3.11", "3.12", "3.13", "3.14")
# Free-threaded wheels too; cibuildwheel rejects a selector for a version without one.
FREE_THREADED = ("3.14",)
CONAN = ("3.10", "3.11", "3.12", "3.13", "3.14")
# The tests build their bindings against the published Conan packages, so this must be one of CONAN.
TEST = "3.12"


def conan(mode):
    """The Python versions of the Conan build for a python mode, failing on a misspelt one."""
    if mode not in ("none", "optional", "required"):
        raise ValueError(f"python must be none, optional or required, not '{mode}'")
    versions = {"none": [""], "required": list(CONAN), "optional": [*CONAN, ""]}[mode]
    return {"versions": json.dumps(versions), "test-version": TEST}


def pypi():
    """The cibuildwheel selector of every published wheel."""
    builds = [f"cp{v.replace('.', '')}-*" for v in PYPI] + [f"cp{v.replace('.', '')}t-*" for v in FREE_THREADED]
    return {"cibw-build": " ".join(builds)}


def main():
    """Run the command named on the command line."""
    if sys.argv[1:] == ["conan"]:
        compute = lambda: conan(os.environ["PYTHON"])
    elif sys.argv[1:] == ["pypi"]:
        compute = pypi
    else:
        sys.exit(__doc__.strip().splitlines()[2])
    try:
        result = compute()
    except ValueError as error:
        print(f"::error::{error}")
        sys.exit(1)
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        for key, value in result.items():
            print(f"{key}={value}", file=f)
            print(f"{key}: {value}")


if __name__ == "__main__":
    main()

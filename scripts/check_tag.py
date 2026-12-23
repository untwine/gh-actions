"""Fail unless the release tag v<version> names the commit GITHUB_SHA, before anything is published.

The version comes from the commit's pyproject files. The toolbox creates the tag; this script only reads.
"""

import json
import os
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request


def fail(message):
    """Report message as a GitHub error annotation and exit."""
    print(f"::error::{message}")
    sys.exit(1)


def api(path):
    """GET a GitHub REST API resource, or None if it does not exist."""
    url = f"{os.environ.get('GITHUB_API_URL', 'https://api.github.com')}/{path}"
    headers = {
        "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        fail(f"GitHub API GET {path} failed with HTTP {error.code}: {error.read().decode(errors='replace')[:500]}")


def version(sha):
    """Return the version shared by the pyproject files of the commit sha."""
    if subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], capture_output=True).returncode:
        fail(f"{sha} is not in this checkout; check out the released commit first")
    # Read the committed files, not the working tree, so the tag is checked against what is released.
    versions = {}
    for path in ("pyproject.toml", "pyproject-dev.toml"):
        result = subprocess.run(["git", "show", f"{sha}:{path}"], capture_output=True, text=True)
        if result.returncode == 0:
            project = tomllib.loads(result.stdout)["project"]
            versions[project["name"]] = project["version"]
    if not versions:
        fail(f"{sha} has neither pyproject.toml nor pyproject-dev.toml")
    if len(set(versions.values())) > 1:
        fail(f"the pyproject files of {sha} disagree on the version: {versions}; they share one release tag")
    return next(iter(versions.values()))


def tagged_commit(repo, tag):
    """Return the commit a tag names, or None if there is no such tag."""
    ref = api(f"repos/{repo}/git/ref/tags/{tag}")
    if ref is None:
        return None
    target = ref["object"]
    # An annotated tag points to a tag object, which points to the commit.
    while target["type"] == "tag":
        target = api(f"repos/{repo}/git/tags/{target['sha']}")["object"]
    return target["sha"]


def main():
    """Check the release tag of GITHUB_SHA in GITHUB_REPOSITORY."""
    repo, sha = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"]
    tag = f"v{version(sha)}"
    commit = tagged_commit(repo, tag)
    if commit is None:
        fail(f"{tag} does not exist: tag {sha} with 'untwine tag' before publishing it")
    if commit != sha:
        fail(f"{tag} names {commit}, not {sha}: publish the tagged commit, or bump the version")
    print(f"{tag} names {sha}")


if __name__ == "__main__":
    main()

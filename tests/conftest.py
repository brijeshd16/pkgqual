import copy
from datetime import datetime, timezone

import pytest

from pkgqual.sources import Sources

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def release(day: str, yanked: bool = False) -> list[dict]:
    return [
        {
            "filename": f"demo-{day}.whl",
            "digests": {"sha256": "ab" * 32},
            "upload_time_iso_8601": f"{day}T10:00:00.000000Z",
            "yanked": yanked,
        }
    ]


INFO = {
    "name": "demo",
    "version": "2.1.0",
    "summary": "A demo package.",
    "classifiers": ["Development Status :: 5 - Production/Stable"],
    "project_urls": {"Documentation": "https://demo.readthedocs.io", "Source": "https://github.com/acme/demo", "Changelog": "x"},
    "requires_dist": ["numpy>=2", "rich ; extra == 'cli'"],
    "license_expression": "MIT",
}

PROJECT = {
    "info": INFO,
    "releases": {
        "1.0.0": release("2025-01-10"),
        "2.0.0": release("2026-03-01"),
        "2.1.0": release("2026-10-20"),
    },
}

DEPSDEV_VERSION = {
    "licenses": ["MIT"],
    "links": [{"label": "SOURCE_REPO", "url": "https://github.com/acme/demo"}, {"label": "ISSUE_TRACKER", "url": "x"}],
    "relatedProjects": [{"projectKey": {"id": "github.com/acme/demo"}, "relationType": "SOURCE_REPO"}],
}

DEPSDEV_PROJECT = {
    "starsCount": 2400,
    "scorecard": {
        "overallScore": 7.5,
        "checks": [
            {"name": "Maintained", "score": 10, "reason": "30 commit(s) in the last 90 days"},
            {"name": "Code-Review", "score": 9},
            {"name": "CI-Tests", "score": 10},
        ],
    },
}

DOWNLOADS = {"data": {"last_month": 250_000}}


class FakeSources(Sources):
    """Answers from fixtures instead of the network. Tweak `data` per test."""

    def __init__(self):
        super().__init__()
        self.data = {
            "project": copy.deepcopy(PROJECT),
            "version": copy.deepcopy(DEPSDEV_VERSION),
            "repo": copy.deepcopy(DEPSDEV_PROJECT),
            "downloads": copy.deepcopy(DOWNLOADS),
            "osv": {},
        }

    def pypi(self, name, version=None):
        project = self.data["project"]
        if project is None or name.lower() != "demo":
            return None
        if version:
            return {"info": {**project["info"], "version": version}, "urls": project["releases"][version]}
        return project

    def osv(self, name, version):
        return self.data["osv"]

    def downloads(self, name):
        return self.data["downloads"]

    def depsdev_version(self, name, version):
        return self.data["version"]

    def depsdev_project(self, key):
        return self.data["repo"]


@pytest.fixture
def fake():
    return FakeSources()

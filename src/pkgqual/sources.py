"""Small readers for the public services pkgqual collects evidence from.

Each function returns parsed JSON, or None when the service has nothing or
can't be reached. Every call is recorded with its URL and time, so the report
can say exactly where each number came from.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone

USER_AGENT = "pkgqual (+https://github.com/brijeshd16/pkgqual)"
TIMEOUT = 20


@dataclass
class Fetch:
    url: str
    at: str
    ok: bool


@dataclass
class Sources:
    """Fetches JSON and keeps a log of every request."""

    log: list[Fetch] = field(default_factory=list)

    def get(self, url: str, body: dict | None = None) -> dict | None:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        if data is not None:
            req.add_header("Content-Type", "application/json")
        at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                result = json.load(resp)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            self.log.append(Fetch(url, at, False))
            return None
        self.log.append(Fetch(url, at, True))
        return result

    def pypi(self, name: str, version: str | None = None) -> dict | None:
        path = f"{name}/{version}" if version else name
        return self.get(f"https://pypi.org/pypi/{path}/json")

    def osv(self, name: str, version: str) -> dict | None:
        return self.get("https://api.osv.dev/v1/query", {"package": {"name": name, "ecosystem": "PyPI"}, "version": version})

    def downloads(self, name: str) -> dict | None:
        return self.get(f"https://pypistats.org/api/packages/{name}/recent")

    def depsdev_version(self, name: str, version: str) -> dict | None:
        q = urllib.parse.quote
        return self.get(f"https://api.deps.dev/v3/systems/pypi/packages/{q(name, safe='')}/versions/{q(version, safe='')}")

    def depsdev_project(self, key: str) -> dict | None:
        return self.get(f"https://api.deps.dev/v3/projects/{urllib.parse.quote(key, safe='')}")

"""Collect evidence about one package version and turn it into a risk level.

The approach follows the risk-based package assessment pharma teams use for R
(riskmetric and the R Validation Hub): gather facts about how a package is
built and maintained, score how much confidence they give, then weigh that
against how the package will be used.
"""

from __future__ import annotations

import platform
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .sources import Sources

IMPACTS = {
    "low": "Exploratory work. Results don't feed regulated decisions.",
    "medium": "Supports regulated work, and its results are checked another way.",
    "high": "Directly produces regulated results, such as analysis outputs for a submission.",
}

# Rows: confidence in the package. Columns: impact of its intended use.
GRID = {
    "high": {"low": "low", "medium": "low", "high": "medium"},
    "medium": {"low": "low", "medium": "medium", "high": "high"},
    "low": {"low": "medium", "medium": "high", "high": "high"},
}

ACTIONS = {
    "low": ["Record this assessment and pin the package to this version."],
    "medium": [
        "Record this assessment and pin the package to this version.",
        "Run the package's own test suite in your target environment and keep the log.",
    ],
    "high": [
        "Record this assessment and pin the package to this version.",
        "Run the package's own test suite in your target environment and keep the log.",
        "Write tests for the functions you rely on, against known results, or choose another package.",
    ],
}

WEIGHTS = {"maintenance": 0.30, "practices": 0.25, "community": 0.20, "transparency": 0.15, "footprint": 0.10}

REQUIREMENT = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(?:==\s*([^\s;,#]+))?")


@dataclass
class Metric:
    category: str
    name: str
    value: str
    score: float  # 0 = no confidence, 1 = full confidence
    source: str


@dataclass
class Assessment:
    name: str
    version: str
    impact: str
    pinned: bool
    metrics: list[Metric] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    vulnerabilities: list[dict] = field(default_factory=list)
    files: list[dict] = field(default_factory=list)
    summary: str = ""
    error: str = ""

    @property
    def confidence_score(self) -> int:
        total = 0.0
        for category, weight in WEIGHTS.items():
            scores = [m.score for m in self.metrics if m.category == category]
            total += weight * (sum(scores) / len(scores) if scores else 0.0)
        return round(100 * total)

    @property
    def confidence(self) -> str:
        s = self.confidence_score
        return "high" if s >= 75 else "medium" if s >= 50 else "low"

    @property
    def risk(self) -> str:
        if self.error or self.blockers:
            return "high"
        return GRID[self.confidence][self.impact]

    @property
    def actions(self) -> list[str]:
        if self.error:
            return ["Fix the problem above and assess again."]
        steps = list(ACTIONS[self.risk])
        if self.blockers:
            steps.insert(0, "Resolve the blockers before use: upgrade, or document why they don't apply to your use.")
        return steps


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_requirement(line: str) -> tuple[str, str | None] | None:
    """`pandas==2.2.3` -> ("pandas", "2.2.3"). Comments and options give None."""
    line = line.split("#", 1)[0].strip()
    if not line or line.startswith("-"):
        return None
    m = REQUIREMENT.match(line)
    return (m.group(1), m.group(2)) if m else None


def _days_since(iso: str, now: datetime) -> int:
    return (now - datetime.fromisoformat(iso.replace("Z", "+00:00"))).days


def _step(value: float, steps: list[tuple[float, float]], floor: float) -> float:
    for threshold, score in steps:
        if value >= threshold:
            return score
    return floor


def _maintenance(a: Assessment, project: dict, now: datetime) -> None:
    uploads = []
    for files in project["releases"].values():
        times = [f["upload_time_iso_8601"] for f in files if not f.get("yanked")]
        if times:
            uploads.append(min(times))
    if uploads:
        days = _days_since(max(uploads), now)
        a.metrics.append(
            Metric(
                "maintenance",
                "Latest release of the package",
                f"{days} days ago",
                _step(-days, [(-180, 1), (-365, 0.75), (-730, 0.4)], 0.1),
                "PyPI",
            )
        )
        year = sum(1 for u in uploads if _days_since(u, now) <= 365)
        a.metrics.append(
            Metric("maintenance", "Releases in the last 12 months", str(year), _step(year, [(4, 1), (2, 0.75), (1, 0.5)], 0.2), "PyPI")
        )

    status = next((c.split(" - ", 1)[-1] for c in project["info"].get("classifiers", []) if c.startswith("Development Status")), "")
    score = {"Production/Stable": 1, "Mature": 1, "Beta": 0.6, "Inactive": 0}.get(status, 0.3 if status else 0.5)
    a.metrics.append(Metric("maintenance", "Development status", status or "not declared", score, "PyPI classifiers"))


def _community(a: Assessment, downloads: dict | None, repo: dict | None) -> None:
    if downloads:
        n = downloads["data"]["last_month"]
        a.metrics.append(
            Metric(
                "community",
                "Downloads last month",
                f"{n:,}",
                _step(n, [(1e6, 1), (1e5, 0.8), (1e4, 0.5), (1e3, 0.3)], 0.1),
                "pypistats.org",
            )
        )
    else:
        a.metrics.append(Metric("community", "Downloads last month", "not available", 0, "pypistats.org"))
    if repo:
        stars = repo.get("starsCount", 0)
        a.metrics.append(
            Metric("community", "Repository stars", f"{stars:,}", _step(stars, [(5000, 1), (1000, 0.8), (100, 0.5)], 0.2), "deps.dev")
        )


def _practices(a: Assessment, repo: dict | None) -> None:
    card = (repo or {}).get("scorecard")
    if not card:
        a.metrics.append(Metric("practices", "OpenSSF Scorecard", "no scorecard for the source repository", 0, "deps.dev"))
        return
    a.metrics.append(Metric("practices", "OpenSSF Scorecard", f"{card['overallScore']:.1f} / 10", card["overallScore"] / 10, "deps.dev"))
    checks = {c["name"]: c for c in card.get("checks", [])}
    for check, label in (("Maintained", "Actively maintained"), ("Code-Review", "Changes are reviewed"), ("CI-Tests", "Tests run in CI")):
        score = checks.get(check, {}).get("score", -1)
        if score >= 0:
            a.metrics.append(Metric("practices", label, f"{score} / 10", score / 10, "OpenSSF Scorecard"))
    if "archived" in checks.get("Maintained", {}).get("reason", "").lower():
        a.blockers.append("The source repository is archived, so nobody will fix problems in it.")


def _transparency(a: Assessment, info: dict, version: dict | None) -> None:
    urls = {k.lower(): v for k, v in (info.get("project_urls") or {}).items()}
    labels = {link["label"] for link in (version or {}).get("links", [])}

    def has(*words: str) -> bool:
        return any(w in key for key in urls for w in words)

    for label, found in (
        ("Documentation", has("doc") or "DOCUMENTATION" in labels),
        ("Source code", has("source", "code", "repository", "github") or "SOURCE_REPO" in labels),
        ("Issue tracker", has("issue", "bug", "tracker") or "ISSUE_TRACKER" in labels),
        ("Changelog", has("change", "release", "history", "news")),
    ):
        a.metrics.append(Metric("transparency", label, "linked" if found else "not linked", 1 if found else 0, "PyPI project URLs"))

    licences = (version or {}).get("licenses") or []
    licence = " AND ".join(licences) or info.get("license_expression") or ""
    a.metrics.append(Metric("transparency", "Licence", licence or "not declared", 1 if licence else 0, "deps.dev, PyPI"))
    if not licence:
        a.blockers.append("No licence is declared, so the terms of use are unknown.")


def _footprint(a: Assessment, info: dict) -> None:
    deps = [d for d in info.get("requires_dist") or [] if "extra ==" not in d]
    n = len(deps)
    a.metrics.append(Metric("footprint", "Required dependencies", str(n), _step(-n, [(-3, 1), (-10, 0.7), (-25, 0.4)], 0.2), "PyPI"))


def _vulnerabilities(a: Assessment, osv: dict | None) -> None:
    seen: set[str] = set()
    for v in (osv or {}).get("vulns", []):
        if v["id"] in seen:
            continue
        seen.update([v["id"], *v.get("aliases", [])])
        fixed = sorted(
            {
                e["fixed"]
                for aff in v.get("affected", [])
                if normalise(aff.get("package", {}).get("name", "")) == normalise(a.name)
                for r in aff.get("ranges", [])
                for e in r.get("events", [])
                if "fixed" in e
            }
        )
        a.vulnerabilities.append({"id": v["id"], "aliases": v.get("aliases", []), "summary": v.get("summary", ""), "fixed": fixed})
    if a.vulnerabilities:
        ids = ", ".join(v["id"] for v in a.vulnerabilities)
        a.blockers.append(
            f"{len(a.vulnerabilities)} known vulnerabilit{'y' if len(a.vulnerabilities) == 1 else 'ies'} affect this version: {ids}."
        )
    a.metrics.append(
        Metric("practices", "Known vulnerabilities in this version", str(len(a.vulnerabilities)), 0 if a.vulnerabilities else 1, "OSV")
    )


def assess(
    name: str, version: str | None = None, impact: str = "medium", sources: Sources | None = None, now: datetime | None = None
) -> Assessment:
    """Assess one package. Without a version, the latest release is assessed."""
    if impact not in IMPACTS:
        raise ValueError(f"impact must be one of {', '.join(IMPACTS)}")
    sources = sources or Sources()
    now = now or datetime.now(timezone.utc)

    project = sources.pypi(name)
    if project is None:
        return Assessment(name, version or "", impact, version is not None, error=f"{name} was not found on PyPI.")
    name = project["info"]["name"]
    pinned = version is not None
    version = version or project["info"]["version"]
    if version not in project["releases"]:
        return Assessment(name, version, impact, pinned, error=f"{name} has no release {version} on PyPI.")

    release = sources.pypi(name, version) or {"info": project["info"], "urls": project["releases"][version]}
    a = Assessment(name, version, impact, pinned, summary=release["info"].get("summary") or "")
    a.files = [
        {
            "filename": f["filename"],
            "sha256": f["digests"]["sha256"],
            "uploaded": f["upload_time_iso_8601"][:10],
            "yanked": f.get("yanked", False),
        }
        for f in release["urls"]
    ]
    if a.files and all(f["yanked"] for f in a.files):
        a.blockers.append("This release was yanked from PyPI by its maintainers.")

    dd_version = sources.depsdev_version(normalise(name), version)
    repo_key = next(
        (p["projectKey"]["id"] for p in (dd_version or {}).get("relatedProjects", []) if p.get("relationType") == "SOURCE_REPO"),
        None,
    )
    repo = sources.depsdev_project(repo_key) if repo_key else None

    _maintenance(a, project, now)
    _practices(a, repo)
    _vulnerabilities(a, sources.osv(name, version))
    _community(a, sources.downloads(normalise(name)), repo)
    _transparency(a, release["info"], dd_version)
    _footprint(a, release["info"])
    if not pinned:
        a.blockers.append(f"Not pinned: assessed the latest release, {version}. Pin it so the assessment matches what you install.")
    return a


def environment() -> dict:
    from . import __version__

    return {
        "pkgqual": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "assessed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

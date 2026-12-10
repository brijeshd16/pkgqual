import pytest
from conftest import NOW

from pkgqual import assess, parse_requirement


def run(fake, version="2.1.0", impact="medium"):
    return assess("demo", version, impact, fake, now=NOW)


def metric(a, name):
    return next(m for m in a.metrics if m.name == name)


def test_well_kept_package_is_low_risk(fake):
    a = run(fake)
    assert a.blockers == []
    assert a.confidence == "high"
    assert a.risk == "low"
    assert a.actions == ["Record this assessment and pin the package to this version."]


def test_impact_moves_risk_along_the_grid(fake):
    assert run(fake, impact="low").risk == "low"
    assert run(fake, impact="high").risk == "medium"


def test_evidence_is_scored_from_the_sources(fake):
    a = run(fake)
    assert metric(a, "Latest release of the package").value == "41 days ago"
    assert metric(a, "Releases in the last 12 months").value == "2"
    assert metric(a, "Required dependencies").value == "1"  # extras don't count
    assert metric(a, "Issue tracker").score == 1  # found through deps.dev links
    assert metric(a, "OpenSSF Scorecard").score == 0.75


def test_vulnerabilities_are_counted_once_across_aliases(fake):
    fake.data["osv"] = {
        "vulns": [
            {
                "id": "GHSA-1111",
                "aliases": ["CVE-2026-1", "PYSEC-2026-9"],
                "summary": "Bad thing",
                "affected": [{"package": {"name": "Demo"}, "ranges": [{"events": [{"introduced": "0"}, {"fixed": "2.1.1"}]}]}],
            },
            {"id": "PYSEC-2026-9", "aliases": ["GHSA-1111"], "affected": []},
        ]
    }
    a = run(fake)
    assert [v["id"] for v in a.vulnerabilities] == ["GHSA-1111"]
    assert a.vulnerabilities[0]["fixed"] == ["2.1.1"]
    assert a.risk == "high"
    assert "1 known vulnerability affect" in a.blockers[0]


def test_unpinned_package_is_assessed_at_latest_and_flagged(fake):
    a = run(fake, version=None)
    assert a.version == "2.1.0"
    assert not a.pinned
    assert a.risk == "high"
    assert a.blockers[0].startswith("Not pinned")


def test_missing_licence_and_archived_repo_are_blockers(fake):
    fake.data["version"]["licenses"] = []
    fake.data["project"]["info"]["license_expression"] = None
    fake.data["repo"]["scorecard"]["checks"][0].update(score=0, reason="project is archived")
    a = run(fake)
    assert any("archived" in b for b in a.blockers)
    assert any("licence" in b for b in a.blockers)


def test_quiet_repository_scores_low_but_is_not_a_blocker(fake):
    fake.data["repo"]["scorecard"]["checks"][0].update(score=0, reason="0 commit(s) and 0 issue activity found in the last 90 days")
    a = run(fake)
    assert metric(a, "Actively maintained").score == 0
    assert a.blockers == []


def test_yanked_release_is_a_blocker(fake):
    fake.data["project"]["releases"]["2.1.0"][0]["yanked"] = True
    a = run(fake)
    assert any("yanked" in b for b in a.blockers)


def test_missing_evidence_lowers_confidence(fake):
    fake.data["repo"] = None
    fake.data["downloads"] = None
    a = run(fake)
    assert metric(a, "OpenSSF Scorecard").score == 0
    assert a.confidence_score < run(type(fake)()).confidence_score


@pytest.mark.parametrize(
    "name, version, error",
    [("nothere", "1.0", "not found on PyPI"), ("demo", "9.9.9", "no release 9.9.9")],
)
def test_unknown_package_or_version_is_an_error(fake, name, version, error):
    a = assess(name, version, "medium", fake, now=NOW)
    assert error in a.error
    assert a.risk == "high"


def test_bad_impact_is_rejected(fake):
    with pytest.raises(ValueError):
        run(fake, impact="extreme")


@pytest.mark.parametrize(
    "line, expected",
    [
        ("pandas==2.2.3", ("pandas", "2.2.3")),
        ("  scikit-learn[alldeps] == 1.6.1 ; python_version >= '3.10'", ("scikit-learn", "1.6.1")),
        ("numpy", ("numpy", None)),
        ("numpy>=2", ("numpy", None)),
        ("# a comment", None),
        ("-r other.txt", None),
        ("", None),
    ],
)
def test_parse_requirement(line, expected):
    assert parse_requirement(line) == expected

from types import SimpleNamespace

from pkgqual.cli import _license_violation, parse_pyproject_deps
from pkgqual.report import to_csv


def test_parse_pyproject_deps(tmp_path):
    p = tmp_path / "pyproject.toml"
    p.write_text('[project]\nname = "demo"\ndependencies = ["pandas>=2.2.0", "requests==2.32.0"]\n', encoding="utf-8")
    deps = parse_pyproject_deps(p)
    assert deps == [("pandas", None), ("requests", "2.32.0")]


def test_to_csv_renders_rows():
    rec = {
        "assessments": [
            {
                "name": "figcheck",
                "version": "0.1.0",
                "impact": "medium",
                "confidence": "high",
                "confidence_score": 0.9,
                "risk": "low",
                "blockers": [],
                "error": None,
            }
        ]
    }
    csv_out = to_csv(rec)
    assert "package,version,impact,confidence,confidence_score,risk,blockers,error" in csv_out
    assert "figcheck,0.1.0,medium,high,0.9,low,," in csv_out


def test_license_violation_matches_denied():
    a = SimpleNamespace(evidence=[SimpleNamespace(key="license", label="License", value="GPL-3.0-only")])
    assert _license_violation(a, ["GPL"]) == "GPL"
    assert _license_violation(a, ["AGPL"]) is None

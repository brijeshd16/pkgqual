import json

from pkgqual.cli import diff_baseline, parse_lockfile_deps


def test_parse_lockfile_deps(tmp_path):
    lock = tmp_path / "uv.lock"
    lock.write_text(
        'version = 1\n\n[[package]]\nname = "figcheck"\nversion = "0.1.0"\n\n[[package]]\nname = "httpx"\nversion = "0.28.1"\n',
        encoding="utf-8",
    )
    assert parse_lockfile_deps(lock) == [("figcheck", "0.1.0"), ("httpx", "0.28.1")]


def test_diff_baseline(tmp_path):
    old = tmp_path / "old.json"
    old.write_text(
        json.dumps(
            {"assessments": [{"name": "pandas", "version": "2.2.0", "risk": "low"}, {"name": "oldpkg", "version": "1.0", "risk": "low"}]}
        ),
        encoding="utf-8",
    )
    rec = {"assessments": [{"name": "pandas", "version": "2.2.3", "risk": "low"}, {"name": "figcheck", "version": "0.1.0", "risk": "low"}]}
    diff = diff_baseline(rec, old)
    assert any("~ pandas 2.2.0 -> 2.2.3" in d for d in diff)
    assert any("+ figcheck 0.1.0" in d for d in diff)
    assert any("- oldpkg 1.0" in d for d in diff)

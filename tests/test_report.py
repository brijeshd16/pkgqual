import hashlib
import json

from conftest import NOW

from pkgqual import assess, cli
from pkgqual.report import record, to_html, to_json, to_markdown


def test_record_hash_covers_the_body(fake):
    rec = record([assess("demo", "2.1.0", "high", fake, now=NOW)], fake)
    body = {k: v for k, v in rec.items() if k != "sha256"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    assert rec["sha256"] == hashlib.sha256(canonical).hexdigest()
    assert json.loads(to_json(rec))["assessments"][0]["risk"] == "medium"


def test_markdown_and_html_carry_the_same_record(fake):
    rec = record([assess("demo", "2.1.0", "high", fake, now=NOW), assess("nothere", "1.0", "high", fake)], fake)
    md, page = to_markdown(rec), to_html(rec)
    for text in (md, page):
        assert rec["sha256"] in text
        assert "Reviewed by" in text
        assert "not found on PyPI" in text
    assert "| demo | 2.1.0 | high | high (" in md
    assert "<script" not in page


def test_html_escapes_package_text(fake):
    fake.data["project"]["info"]["summary"] = "<img src=x onerror=alert(1)>"
    page = to_html(record([assess("demo", "2.1.0", "low", fake, now=NOW)], fake))
    assert "<img src=x" not in page
    assert "&lt;img src=x" in page


def test_cli_exit_code_follows_fail_on(fake, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "Sources", lambda: fake)
    out = tmp_path / "rec.html"
    assert cli.main(["demo==2.1.0", "--impact", "high", "-o", str(out)]) == 0
    assert out.read_text().startswith("<!doctype html>")
    assert cli.main(["demo==2.1.0", "--impact", "high", "--fail-on", "medium"]) == 1
    assert "# Package qualification record" in capsys.readouterr().out


def test_cli_reads_requirements(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "Sources", lambda: fake)
    reqs = tmp_path / "requirements.txt"
    reqs.write_text("# pinned\ndemo==2.1.0\ndemo==2.0.0\n")
    out = tmp_path / "rec.json"
    cli.main(["-r", str(reqs), "-o", str(out), "--fail-on", "never"])
    assert [a["version"] for a in json.loads(out.read_text())["assessments"]] == ["2.1.0", "2.0.0"]

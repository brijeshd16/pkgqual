"""Write assessments as JSON, Markdown or a single HTML file.

All three carry the same record: what was assessed, the evidence with its
source, the risk and what to do about it, the environment, every request made
and a SHA-256 of the record, so a printed or archived copy can be checked
against the JSON.
"""

from __future__ import annotations

import hashlib
import html
import json
from dataclasses import asdict

from .assess import IMPACTS, Assessment, environment
from .sources import Sources

CSS = """
body { margin: 0; font: 15px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; color: #1c1c1e; background: #fff; }
main { max-width: 980px; margin: 0 auto; padding: 40px 24px 60px; }
h1 { margin: 0 0 4px; font-size: 28px; }
h2 { margin: 0; font-size: 22px; }
h2 small { color: #666; font-weight: 400; }
h3 { margin: 22px 0 8px; font-size: 13px; text-transform: uppercase; letter-spacing: .08em; color: #8a6a2b; }
.meta { color: #555; margin: 0 0 24px; }
.sum { color: #444; margin: 6px 0 0; }
section { margin-top: 28px; padding: 24px; border: 1px solid #e3e0d8; border-radius: 14px; break-inside: avoid; }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
th, td { text-align: left; padding: 7px 10px; border-bottom: 1px solid #eee; vertical-align: top; }
th { font-weight: 600; color: #555; background: #faf8f3; }
code { font-size: 12px; word-break: break-all; }
.kpis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-top: 16px; }
.kpis div { padding: 12px 14px; background: #faf8f3; border-radius: 10px; }
.kpis span { display: block; font-size: 12px; color: #666; }
.kpis b { display: block; font-size: 20px; text-transform: capitalize; }
.kpis small { color: #666; }
.risk { text-transform: capitalize; font-weight: 600; }
.risk.low { color: #1d7a3a; }
.risk.medium { color: #a36a00; }
.risk.high { color: #b3261e; }
.block { color: #b3261e; }
.bar { display: inline-block; width: 60px; height: 6px; margin-right: 8px; background: #eee; border-radius: 3px; vertical-align: middle; }
.bar i { display: block; height: 100%; background: #8a6a2b; border-radius: 3px; }
.review td { height: 34px; }
.review td:first-child { width: 160px; font-weight: 600; }
footer { margin-top: 28px; font-size: 12.5px; color: #666; }
"""

CATEGORIES = ("maintenance", "practices", "community", "transparency", "footprint")


def record(assessments: list[Assessment], sources: Sources) -> dict:
    body = {
        "environment": environment(),
        "assessments": [
            {
                **asdict(a),
                "confidence_score": a.confidence_score,
                "confidence": a.confidence,
                "risk": a.risk,
                "actions": a.actions,
            }
            for a in assessments
        ],
        "requests": [asdict(f) for f in sources.log],
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    return {**body, "sha256": hashlib.sha256(canonical).hexdigest()}


def to_json(rec: dict) -> str:
    return json.dumps(rec, indent=2) + "\n"


def to_csv(rec: dict) -> str:
    """Render a compact CSV summary table for QA spreadsheets."""
    import csv
    import io

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["package", "version", "impact", "confidence", "confidence_score", "risk", "blockers", "error"])
    for a in rec["assessments"]:
        writer.writerow(
            [
                a["name"],
                a["version"],
                a["impact"],
                a["confidence"],
                a["confidence_score"],
                a["risk"],
                "; ".join(a.get("blockers") or []),
                a.get("error") or "",
            ]
        )
    return buf.getvalue()


def to_markdown(rec: dict) -> str:
    env = rec["environment"]
    out = [
        "# Package qualification record",
        "",
        f"Assessed {env['assessed_at']} with pkgqual {env['pkgqual']} on Python {env['python']} ({env['platform']}).",
        "",
        "| package | version | impact | confidence | risk |",
        "| --- | --- | --- | --- | --- |",
    ]
    for a in rec["assessments"]:
        conf = f"{a['confidence']} ({a['confidence_score']})" if not a["error"] else "n/a"
        out.append(f"| {a['name']} | {a['version']} | {a['impact']} | {conf} | **{a['risk']}** |")

    for a in rec["assessments"]:
        out += ["", f"## {a['name']} {a['version']}", ""]
        if a["summary"]:
            out += [a["summary"], ""]
        if a["error"]:
            out += [f"**Not assessed:** {a['error']}", ""]
            continue
        out += [
            f"**Intended use:** {a['impact']} impact. {IMPACTS[a['impact']]}",
            "",
            f"**Confidence:** {a['confidence']}, {a['confidence_score']} of 100. **Risk:** {a['risk']}.",
            "",
        ]
        if a["blockers"]:
            out += ["**Blockers**", "", *[f"- {b}" for b in a["blockers"]], ""]
        out += ["**What to do**", "", *[f"{i}. {s}" for i, s in enumerate(a["actions"], 1)], ""]
        out += ["| area | evidence | value | score | source |", "| --- | --- | --- | --- | --- |"]
        for m in sorted(a["metrics"], key=lambda m: CATEGORIES.index(m["category"])):
            out.append(f"| {m['category']} | {m['name']} | {m['value']} | {m['score']:.2f} | {m['source']} |")
        if a["vulnerabilities"]:
            out += ["", "| vulnerability | fixed in | summary |", "| --- | --- | --- |"]
            out += [f"| {v['id']} | {', '.join(v['fixed']) or 'no fix yet'} | {v['summary']} |" for v in a["vulnerabilities"]]
        if a["files"]:
            out += ["", "| file | sha256 |", "| --- | --- |", *[f"| {f['filename']} | `{f['sha256']}` |" for f in a["files"]]]

    out += [
        "",
        "## Review",
        "",
        "| | |",
        "| --- | --- |",
        "| Reviewed by | |",
        "| Date | |",
        "| Decision | Approved / Approved with conditions / Rejected |",
        "| Conditions | |",
        "",
        f"{len(rec['requests'])} requests made to PyPI, OSV, deps.dev and pypistats.org. Full list in the JSON record.",
        "",
        f"Record SHA-256: `{rec['sha256']}`",
        "",
    ]
    return "\n".join(out)


def to_html(rec: dict) -> str:
    e = html.escape
    env = rec["environment"]

    def conf(a: dict) -> str:
        return "n/a" if a["error"] else f"{a['confidence']} ({a['confidence_score']})"

    rows = "".join(
        f"<tr><td>{e(a['name'])}</td><td>{e(a['version'])}</td><td>{a['impact']}</td><td>{conf(a)}</td>"
        f"<td><span class='risk {a['risk']}'>{a['risk']}</span></td></tr>"
        for a in rec["assessments"]
    )
    parts = []
    for a in rec["assessments"]:
        p = [f"<section><h2>{e(a['name'])} <small>{e(a['version'])}</small></h2>"]
        if a["summary"]:
            p.append(f"<p class='sum'>{e(a['summary'])}</p>")
        if a["error"]:
            p.append(f"<p class='block'>Not assessed: {e(a['error'])}</p></section>")
            parts.append("".join(p))
            continue
        p.append(
            f"<div class='kpis'><div><span>Intended use</span><b>{a['impact']} impact</b><small>{e(IMPACTS[a['impact']])}</small></div>"
            f"<div><span>Confidence</span><b>{a['confidence']}</b><small>{a['confidence_score']} of 100</small></div>"
            f"<div><span>Risk</span><b class='risk {a['risk']}'>{a['risk']}</b><small>from the risk grid</small></div></div>"
        )
        if a["blockers"]:
            p.append("<h3>Blockers</h3><ul class='block'>" + "".join(f"<li>{e(b)}</li>" for b in a["blockers"]) + "</ul>")
        p.append("<h3>What to do</h3><ol>" + "".join(f"<li>{e(s)}</li>" for s in a["actions"]) + "</ol>")
        p.append("<h3>Evidence</h3><table><tr><th>area</th><th>evidence</th><th>value</th><th>score</th><th>source</th></tr>")
        for m in sorted(a["metrics"], key=lambda m: CATEGORIES.index(m["category"])):
            bar = f"<span class='bar'><i style='width:{m['score'] * 100:.0f}%'></i></span>"
            p.append(
                f"<tr><td>{m['category']}</td><td>{e(m['name'])}</td><td>{e(m['value'])}</td>"
                f"<td>{bar}{m['score']:.2f}</td><td>{e(m['source'])}</td></tr>"
            )
        p.append("</table>")
        if a["vulnerabilities"]:
            p.append("<h3>Known vulnerabilities</h3><table><tr><th>id</th><th>fixed in</th><th>summary</th></tr>")
            p += [
                f"<tr><td>{e(v['id'])}</td><td>{e(', '.join(v['fixed']) or 'no fix yet')}</td><td>{e(v['summary'])}</td></tr>"
                for v in a["vulnerabilities"]
            ]
            p.append("</table>")
        if a["files"]:
            p.append("<h3>Files on PyPI</h3><table><tr><th>file</th><th>sha256</th></tr>")
            p += [f"<tr><td>{e(f['filename'])}</td><td><code>{f['sha256']}</code></td></tr>" for f in a["files"]]
            p.append("</table>")
        parts.append("".join(p) + "</section>")

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Package qualification record</title>
<style>
{CSS}</style></head><body><main>
<h1>Package qualification record</h1>
<p class="meta">Assessed {env["assessed_at"]} with pkgqual {env["pkgqual"]} on Python {env["python"]} ({e(env["platform"])}).</p>
<table><tr><th>package</th><th>version</th><th>impact</th><th>confidence</th><th>risk</th></tr>{rows}</table>
{"".join(parts)}
<section><h2>Review</h2><table class="review"><tr><td>Reviewed by</td><td></td></tr><tr><td>Date</td><td></td></tr>
<tr><td>Decision</td><td>Approved / Approved with conditions / Rejected</td></tr><tr><td>Conditions</td><td></td></tr></table></section>
<footer>{len(rec["requests"])} requests made to PyPI, OSV, deps.dev and pypistats.org; the full list is in the JSON record.<br>
Record SHA-256: <code>{rec["sha256"]}</code></footer>
</main></body></html>
"""

"""Command line: pkgqual PACKAGE[==VERSION] ... or pkgqual -r requirements.txt"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .assess import IMPACTS, assess, parse_requirement
from .report import record, to_csv, to_html, to_json, to_markdown
from .sources import Sources

RANK = {"low": 0, "medium": 1, "high": 2}


def parse_pyproject_deps(path: Path) -> list[tuple[str, str | None]]:
    """Extract [project.dependencies] from a pyproject.toml file."""
    text = path.read_text(encoding="utf-8")
    try:
        import tomllib

        deps = tomllib.loads(text).get("project", {}).get("dependencies", [])
    except ModuleNotFoundError:
        import re

        m = re.search(r"(?ms)^\[project\].*?^dependencies\s*=\s*\[(.*?)\]", text)
        deps = re.findall(r'["\']([^"\']+)["\']', m.group(1)) if m else []
    parsed = [parse_requirement(dep) for dep in deps if isinstance(dep, str)]
    return [w for w in parsed if w]


def parse_lockfile_deps(path: Path) -> list[tuple[str, str | None]]:
    """Extract pinned (name, version) pairs from poetry.lock or uv.lock."""
    import re

    text = path.read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^\[\[package\]\]\s*$", text)[1:]
    deps: list[tuple[str, str | None]] = []
    seen: set[tuple[str, str | None]] = set()
    for block in blocks:
        name_m = re.search(r'(?m)^name\s*=\s*["\']([^"\']+)["\']', block)
        ver_m = re.search(r'(?m)^version\s*=\s*["\']([^"\']+)["\']', block)
        if name_m:
            item = (name_m.group(1).lower(), ver_m.group(1) if ver_m else None)
            if item not in seen:
                seen.add(item)
                deps.append(item)
    return deps


def diff_baseline(rec: dict, baseline_path: Path) -> list[str]:
    """Compare current assessments against a previous pkgqual JSON record."""
    import json

    old_data = json.loads(baseline_path.read_text(encoding="utf-8"))
    old_map = {a["name"].lower(): a for a in old_data.get("assessments", [])}
    new_map = {a["name"].lower(): a for a in rec.get("assessments", [])}
    lines: list[str] = []
    for name, a in new_map.items():
        if name not in old_map:
            lines.append(f"+ {name} {a['version']} (new, risk: {a['risk']})")
        elif old_map[name].get("version") != a.get("version"):
            lines.append(f"~ {name} {old_map[name].get('version')} -> {a['version']} (risk: {a['risk']})")
    for name in old_map:
        if name not in new_map:
            lines.append(f"- {name} {old_map[name].get('version')} (removed)")
    return lines


def _license_violation(assessment, denied: list[str]) -> str | None:
    if not denied:
        return None
    lic_text = ""
    for ev in getattr(assessment, "evidence", []):
        if getattr(ev, "key", "") == "license" or "license" in getattr(ev, "label", "").lower():
            lic_text += f" {ev.value}"
    lic_lower = lic_text.lower()
    for d in denied:
        if d.lower() in lic_lower:
            return d
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pkgqual", description="Qualify Python packages for use in regulated work.")
    ap.add_argument("packages", nargs="*", help="packages to assess, e.g. pandas==2.2.3")
    ap.add_argument("-r", "--requirements", type=Path, help="assess every package in a requirements file")
    ap.add_argument("--pyproject", type=Path, help="assess [project.dependencies] from a pyproject.toml file")
    ap.add_argument("--lockfile", type=Path, help="assess pinned packages from poetry.lock or uv.lock")
    ap.add_argument("--baseline", type=Path, help="compare against a previous pkgqual JSON record")
    ap.add_argument("--impact", choices=list(IMPACTS), default="medium", help="how the packages will be used (default: medium)")
    ap.add_argument(
        "--deny-license",
        action="append",
        default=[],
        help="fail if package license contains this string (e.g. GPL)",
    )
    ap.add_argument("-o", "--output", type=Path, help="write the record here; .html, .md, .csv or .json picks the format")
    ap.add_argument(
        "--fail-on", choices=["low", "medium", "high", "never"], default="high", help="exit 1 at this risk or above (default: high)"
    )
    ap.add_argument("--version", action="version", version=f"pkgqual {__version__}")
    args = ap.parse_args(argv)

    wanted = [parse_requirement(p) for p in args.packages]
    if args.requirements:
        wanted += [parse_requirement(line) for line in args.requirements.read_text().splitlines()]
    if args.pyproject:
        wanted += parse_pyproject_deps(args.pyproject)
    if args.lockfile:
        wanted += parse_lockfile_deps(args.lockfile)
    wanted = [w for w in wanted if w]
    if not wanted:
        ap.error("give at least one package, -r requirements.txt, --pyproject, or --lockfile")

    sources = Sources()
    assessments = []
    for name, version in wanted:
        print(f"Assessing {name}{'==' + version if version else ''} ...", file=sys.stderr)
        assessments.append(assess(name, version, args.impact, sources))
    rec = record(assessments, sources)
    if args.baseline:
        rec["baseline_diff"] = diff_baseline(rec, args.baseline)
        for line in rec["baseline_diff"]:
            print(f"diff: {line}", file=sys.stderr)

    if args.output:
        fmt = {".html": to_html, ".json": to_json, ".csv": to_csv}.get(args.output.suffix, to_markdown)
        args.output.write_text(fmt(rec), encoding="utf-8")
        print(f"Wrote {args.output}", file=sys.stderr)
    else:
        print(to_markdown(rec))

    denied_hits = []
    for a in assessments:
        hit = _license_violation(a, args.deny_license)
        if hit:
            denied_hits.append((a.name, hit))
        mark = "!" if a.blockers or a.error or hit else " "
        conf = "n/a" if a.error else f"{a.confidence} ({a.confidence_score})"
        extra = f" [denied license: {hit}]" if hit else ""
        print(f"{mark} {a.name} {a.version}: confidence {conf}, risk {a.risk}{extra}", file=sys.stderr)

    if denied_hits:
        return 1
    if args.fail_on == "never":
        return 0
    return 1 if any(RANK[a.risk] >= RANK[args.fail_on] for a in assessments) else 0


if __name__ == "__main__":
    sys.exit(main())

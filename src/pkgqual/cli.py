"""Command line: pkgqual PACKAGE[==VERSION] ... or pkgqual -r requirements.txt"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .assess import IMPACTS, assess, parse_requirement
from .report import record, to_html, to_json, to_markdown
from .sources import Sources

RANK = {"low": 0, "medium": 1, "high": 2}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pkgqual", description="Qualify Python packages for use in regulated work.")
    ap.add_argument("packages", nargs="*", help="packages to assess, e.g. pandas==2.2.3")
    ap.add_argument("-r", "--requirements", type=Path, help="assess every package in a requirements file")
    ap.add_argument("--impact", choices=list(IMPACTS), default="medium", help="how the packages will be used (default: medium)")
    ap.add_argument("-o", "--output", type=Path, help="write the record here; .html, .md or .json picks the format")
    ap.add_argument(
        "--fail-on", choices=["low", "medium", "high", "never"], default="high", help="exit 1 at this risk or above (default: high)"
    )
    ap.add_argument("--version", action="version", version=f"pkgqual {__version__}")
    args = ap.parse_args(argv)

    wanted = [parse_requirement(p) for p in args.packages]
    if args.requirements:
        wanted += [parse_requirement(line) for line in args.requirements.read_text().splitlines()]
    wanted = [w for w in wanted if w]
    if not wanted:
        ap.error("give at least one package, or -r requirements.txt")

    sources = Sources()
    assessments = []
    for name, version in wanted:
        print(f"Assessing {name}{'==' + version if version else ''} ...", file=sys.stderr)
        assessments.append(assess(name, version, args.impact, sources))
    rec = record(assessments, sources)

    if args.output:
        fmt = {".html": to_html, ".json": to_json}.get(args.output.suffix, to_markdown)
        args.output.write_text(fmt(rec), encoding="utf-8")
        print(f"Wrote {args.output}", file=sys.stderr)
    else:
        print(to_markdown(rec))

    for a in assessments:
        mark = "!" if a.blockers or a.error else " "
        conf = "n/a" if a.error else f"{a.confidence} ({a.confidence_score})"
        print(f"{mark} {a.name} {a.version}: confidence {conf}, risk {a.risk}", file=sys.stderr)

    if args.fail_on == "never":
        return 0
    return 1 if any(RANK[a.risk] >= RANK[args.fail_on] for a in assessments) else 0


if __name__ == "__main__":
    sys.exit(main())

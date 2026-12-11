# pkgqual

[![PyPI](https://img.shields.io/pypi/v/pkgqual)](https://pypi.org/project/pkgqual/)
[![test](https://github.com/brijeshd16/pkgqual/actions/workflows/test.yml/badge.svg)](https://github.com/brijeshd16/pkgqual/actions/workflows/test.yml)
[![Python 3.10 to 3.13](https://img.shields.io/badge/python-3.10%20to%203.13-3776ab)](https://github.com/brijeshd16/pkgqual/blob/main/pyproject.toml)
[![No dependencies](https://img.shields.io/badge/dependencies-none-2ea44f)](https://github.com/brijeshd16/pkgqual/blob/main/pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/brijeshd16/pkgqual/blob/main/LICENSE)

Qualify Python packages for use in regulated work.

If you use Python for GxP analysis in pharma, or for models a bank or insurer has to defend, sooner or later quality assurance asks: "how did you qualify pandas?" R users have an answer. The R Validation Hub's [riskmetric](https://github.com/pharmaR/riskmetric) collects evidence about a package and feeds a risk-based assessment that many companies have built their process on. Python teams mostly do the same thing by hand, in a Word template, one package at a time.

pkgqual does the collecting for you. Give it a package or a requirements file and the way the packages will be used, and it gathers the evidence from PyPI, OSV, deps.dev and pypistats, scores it, places each package on a risk grid and writes a record a reviewer can sign.

```
$ pkgqual -r requirements.txt --impact high -o record.html
  pandas 2.2.3: confidence high (85), risk medium
  numpy 2.1.3: confidence high (98), risk medium
  scipy 1.14.1: confidence high (93), risk medium
  statsmodels 0.14.4: confidence high (78), risk medium
  lifelines 0.30.0: confidence medium (60), risk high
! requests 2.31.0: confidence high (80), risk high
```

**Why and how:** [How to qualify Python packages for GxP work](https://brijeshd16.com/notes/python-gxp).

**See a full record:** [HTML](https://brijeshd16.github.io/pkgqual/example/record.html) · [Markdown](docs/example/record.md) · [JSON](docs/example/record.json), made from [this requirements file](docs/example/requirements.txt).

## Install

```
pip install pkgqual
```

Python 3.10 or newer. No dependencies.

## Use it

```
pkgqual pandas==2.2.3                      # print a Markdown record
pkgqual pandas==2.2.3 scipy==1.14.1 --impact low
pkgqual -r requirements.txt -o record.html # or .md or .json
```

To cover everything that actually gets installed, not just what you asked for, assess the frozen environment: `pip freeze > requirements.txt`.

The exit code is 1 when any package reaches the risk given by `--fail-on` (default `high`), so it can gate a pull request that adds or upgrades a dependency.

## Intended use

The same package carries different risk depending on what it's used for. `--impact` says which:

| impact | meaning |
| --- | --- |
| `low` | Exploratory work. Results don't feed regulated decisions. |
| `medium` | Supports regulated work, and its results are checked another way. |
| `high` | Directly produces regulated results, such as analysis outputs for a submission. |

## How the risk is worked out

Evidence is gathered in five areas. Each item gets a score from 0 to 1, and the areas are weighted into a confidence score out of 100. Missing evidence scores 0: less evidence, less confidence.

| area | weight | evidence |
| --- | --- | --- |
| maintenance | 30% | latest release, releases in the last 12 months, declared development status |
| practices | 25% | OpenSSF Scorecard, active maintenance, code review, tests in CI, known vulnerabilities in this version |
| community | 20% | downloads last month, repository stars |
| transparency | 15% | documentation, source code, issue tracker and changelog linked, licence |
| footprint | 10% | number of required dependencies |

Confidence is high from 75, medium from 50, low below that. It's then weighed against the intended use:

| confidence \ impact | low | medium | high |
| --- | --- | --- | --- |
| **high** | low | low | medium |
| **medium** | low | medium | high |
| **low** | medium | high | high |

Some findings make a package high risk whatever its score, and are listed as blockers: known vulnerabilities in the pinned version, a yanked release, no licence, an archived repository, and an unpinned requirement.

Each risk level comes with what to do:

- **low**: record the assessment and pin the version.
- **medium**: also run the package's own test suite in your target environment and keep the log.
- **high**: also write tests for the functions you rely on, against known results, or choose another package.

The thresholds and weights are a starting point, not a standard. They are in [`assess.py`](src/pkgqual/assess.py), short enough to read and to change to match your own SOP.

## What's in the record

Every format carries the same record:

- the package, version and intended use, the confidence score, the risk and the actions;
- each piece of evidence with its value, score and where it came from;
- known vulnerabilities with the versions that fix them;
- the files on PyPI with their SHA-256, so you can check that what you install is what was assessed;
- the Python version, platform and time of the assessment;
- every request made to the data sources;
- a review block for the name, date and decision;
- a SHA-256 of the whole record, so a printed or archived copy can be checked against the JSON.

## What it doesn't do

pkgqual collects evidence and suggests a risk level. It doesn't validate anything by itself, and a person still has to review the record and decide. It doesn't run a package's tests for you, and it assesses the packages you list, not their dependencies, unless you list those too. The scores rely on public data, which can be missing or out of date for small packages, and a package without a public repository will score lower because there's less to go on.

## In Python

```python
from pkgqual import assess

a = assess("pandas", "2.2.3", impact="high")
a.risk               # "medium"
a.confidence_score   # 85
a.blockers           # []
a.actions            # what to do next
```

## Development

```
pip install -e ".[test]"
pytest
```

The tests run on recorded answers and never touch the network.

## GitHub Action

```yaml
- uses: brijeshd16/pkgqual@0.1.2
  with:
    pyproject: pyproject.toml
    impact: high
    deny-license: GPL
    output: pkgqual-record.html
```

Also supports `-r requirements.txt`, `--pyproject pyproject.toml`, `--deny-license`, and `.csv` output (`-o report.csv`).

## Regulated AI toolkit

- [pkgqual](https://brijeshd16.com/pkgqual): qualify Python packages for GxP / regulated use
- [figcheck](https://github.com/brijeshd16/figcheck): catch made-up numbers in RAG answers
- [releaseproof](https://brijeshd16.com/releaseproof): bundle git history, `pkgqual`, and `figcheck` into a signable release evidence pack
- [regai-mcp](https://github.com/brijeshd16/regai-mcp): MCP server exposing all three tools to Claude Code, Cursor, and Windsurf

## License

MIT

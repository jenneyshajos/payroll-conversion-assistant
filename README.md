# Payroll Conversion Assistant

A bounded prototype of an AI-assisted tool that maps a client's legacy payroll
export onto a payroll import template, and that cannot release a mapping until a
person has approved it.

Built for CEN 4010, Principles of Software Engineering, as the final project
continuing Assignment 1 (problem briefing and requirements) and Assignment 2
(architecture and solution design).

[![tests](https://img.shields.io/badge/tests-91%20passing-brightgreen)](#running-the-tests)
[![python](https://img.shields.io/badge/python-3.10%2B-blue)](#prerequisites)
[![license](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

---

## The problem

Epiuse implements payroll software for client organizations. Every
implementation includes a data conversion phase that takes about eight weeks,
and four to six of those weeks are one person rearranging the client's legacy
export by hand so it fits the import template. The client's old system exports
in whatever layout that system used, which is almost never the layout the new
one needs.

The cost is not only time. If a column is matched to the wrong field, people get
paid incorrectly, and a migration that cannot be completed puts the client
relationship at risk.

The problem was described by Briana DiMascio, a consultant at Epiuse who works
on client implementation projects. Section 2.1 of the Solution Design Report
has her account of it.

## What this prototype does

It takes the slowest, most repetitive part of that phase — working out which
client column belongs in which template field — and does it in seconds, then
hands the result to a data miner to check.

```
  Client file (.xlsx / .csv)
          │
          ▼
  ┌───────────────────┐
  │ 1 File Ingestion  │  type check, file ID, headers, row count
  └─────────┬─────────┘
            ▼
  ┌───────────────────┐
  │ 2 Document Store  │  original kept read-only; bank and ID numbers
  │                   │  hidden before anything leaves
  └─────────┬─────────┘
            │  masked headers + 10 masked rows   (nothing else ever leaves)
            ▼
  ┌───────────────────┐        ┌──────────────────────┐
  │ 3 Column Matching │ ─ ─ ─> │ external AI service  │  optional
  │   Service         │ <─ ─ ─ │ (masked sample only) │  times out at 30s
  └─────────┬─────────┘        └──────────────────────┘
            ▼  one suggestion per template field, all "suggested"
  ┌───────────────────┐
  │ 4 Mapping Store   │  status moves only suggested → approved / rejected
  └─────────┬─────────┘
            ▼
  ┌───────────────────┐
  │ 5 Human Review    │  a data miner approves, corrects, or rejects
  │   Workbench       │  each match. CLI and browser.
  └─────────┬─────────┘
            ▼
  ┌───────────────────┐
  │ 6 Approval Log    │  records who approved and when.
  │   and Gate        │  NO approval record → NO release. No override.
  └─────────┬─────────┘
            ▼
     Approved mapping ──> components 7–9 (Validation, Export,
                          Implementation Team Review): designed, not built
```

The prototype never loads anything into a payroll system, and never decides
anything on its own. It prepares; people decide.

## What it does not do

Scope is bounded on purpose. See [docs/scope.md](docs/scope.md) for the full
list and the reasoning.

| Not built | Why |
|---|---|
| PDF ingestion (part of FR-01) | Excel and CSV cover the common case; PDF extraction is a separate problem |
| Validation of converted rows (FR-03) | Depends on an approved mapping, which is what this prototype produces |
| Flagged-row review (FR-05) | Follows validation |
| Export of the converted file (FR-06) | Follows validation |
| Implementation team review and client sign-off (FR-07) | Follows export |
| Response-time target (NFR-06) | Belongs to export, which is not built |
| Real authentication and at-rest encryption | Prototype runs locally on synthetic files; see [Known limitations](#known-limitations) |

## Quick start

### Prerequisites

- Python 3.10 or newer
- No network access needed at run time

### Setup

```bash
git clone https://github.com/<your-username>/payroll-conversion-assistant.git
cd payroll-conversion-assistant

python3 -m venv .venv
source .venv/bin/activate          # macOS or Linux
.venv\Scripts\activate             # Windows

pip install -r requirements.txt
```

### See the whole thing in one command

```bash
python -m payroll_conversion --user you@epiuse.com demo
```

This runs the normal path on a messy synthetic export, then walks six exception
paths: a PDF, a file with no rows, a write with nobody signed in, an account
column with a header that gives nothing away, an edit to the stored original,
and the AI service going down mid-run. The transcript it produces is saved in
[docs/demo-output.txt](docs/demo-output.txt).

### Use it a step at a time

```bash
python -m payroll_conversion --user you@epiuse.com ingest data/samples/messy_legacy_export.csv
python -m payroll_conversion --user you@epiuse.com match   <file-id>
python -m payroll_conversion --user you@epiuse.com review  <file-id>
python -m payroll_conversion --user you@epiuse.com approve <file-id>
python -m payroll_conversion --user you@epiuse.com release <file-id> --out mapping.json
```

`review` walks the matches one at a time and asks for a decision on each:
approve as suggested, correct the column, or reject.

`--user` and `--workspace` are global flags, so they go before the command:
`python -m payroll_conversion --workspace /tmp/demo --user you@epiuse.com status`.

### Use the browser workbench

```bash
python -m payroll_conversion.web.app
```

Then open <http://127.0.0.1:5000>. Sign in with any email, upload a file from
`data/samples/`, and review the suggestions.

![The review screen](docs/images/02-review.png)

The sample values come from the Document Store with bank and ID numbers already
hidden, so reviewing a match never means looking at an account number in full.
The approve button stays unavailable while any match is undecided, and the
count of what is left is shown beside it.

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `PCA_STORE_KEY` | unset | At-rest encryption key. Encryption is applied only when this is set *and* `cryptography` is installed. |
| `PCA_SECRET_KEY` | random per run | Signs the session cookie that remembers the reviewer's name. |

`--workspace` chooses where stored files, mappings, and logs live. It defaults
to `.workspace/` in the current directory, which is git-ignored.

## Running the tests

```bash
pytest
```

91 tests, organized by the implementation steps in Section 8.1 of the Solution
Design Report, so a test failure names the control it broke:

| File | Step | Proves |
|---|---|---|
| `test_step1_ingestion.py` | 1 | FR-01: a PDF is refused with a reason; accepted files report columns and rows that match the original |
| `test_step2_integrity.py` | 2 | NFR-03: the stored original is unchanged after a whole review, and tampering is detected |
| `test_step3_masking.py` | 3 | NFR-01: only the last four digits leave, including from a column whose header gives nothing away |
| `test_step4_matching.py` | 4 | FR-02: every template field gets a record; unmatched ones say "no match found" |
| `test_step5_workbench.py` | 5 | NFR-04: approval is refused while anything is undecided; every status change names a person |
| `test_step6_gate.py` | 6 | FR-04, NFR-08: release is blocked every time without an approval record, and the Gate has no override |
| `test_step7_outbound.py` | 7 | NFR-07: only masked headers and ten rows reach an external service |
| `test_web_workbench.py` | 5 | the same rules are reachable through the browser screens |

The controls are tested before the features, in the order the design says to
build them. Steps 6, 5, and 4 are the important ones: if the Gate test passes,
nothing can leave without a person's approval.

## Sample data

Everything in `data/samples/` is synthetic and generated by
`scripts/make_samples.py`. No client file, no real employee, and no real
account number appears anywhere in this repository.

| File | What it is for |
|---|---|
| `clean_payroll.xlsx` | 40 rows, every column already named like a template field |
| `messy_legacy_export.csv` | 35 rows, 18 columns: odd headers, three columns the template has no home for, two misleading names, fake bank and ID numbers |
| `unnamed_columns.csv` | an account column headed "Field 7", to show the hiding rule working on values rather than headers |
| `headers_only.csv` | headers and no rows, refused |
| `legacy_export.pdf` | refused by type |

**Do not upload a real client export to this prototype.**

## Project layout

```
payroll_conversion/
  models.py          data structures, states, and the errors raised on purpose
  masking.py         the hiding rule for bank and ID numbers (NFR-01)
  readers.py         Excel and CSV readers; PDF refused by name (FR-01)
  audit.py           access log (NFR-02) and outbound log (NFR-07)
  ingestion.py       Component 1
  document_store.py  Component 2
  matcher.py         Component 3
  mapping_store.py   Component 4
  cli.py             Component 5, terminal
  web/               Component 5, browser
  approval.py        Component 6
  pipeline.py        the wiring the CLI and the web app share
  demo.py            the runnable demonstration
tests/               one file per implementation step
data/samples/        synthetic client files
data/templates/      the import template definition
docs/                scope, limitations, validation evidence, AI assistance
scripts/             regenerates the sample files
```

## Known limitations

These are real, and they are the reason this is a prototype rather than
something to put in front of a client.

- **Sign-in is a name field, not authentication.** The prototype records who did
  what, which is what the traceability requirements ask for, but it does not
  verify that the person is who they say they are. A deployed version needs real
  identity and project-level access control (NFR-02).
- **At-rest encryption is off unless configured.** Files are stored with
  owner-only permissions. Encryption applies only when `PCA_STORE_KEY` is set.
- **The matcher reads names, not meaning.** It compares column headers against
  the template's field names and known aliases. It cannot tell that "Reference
  Date" is not a hire date; only a person who knows the client's old system can.
  That is why every match needs a decision.
- **Permission bits do not stop a privileged process.** The stored original is
  marked read-only, but a process running as root can still write to it. The
  SHA-256 check is what actually detects a change, and it detects it after the
  fact rather than preventing it.
- **No external AI service is wired up by default.** The matcher runs on name
  matching. The AI path is built and tested with a recording stand-in that
  proves only masked headers and ten rows would leave, but no vendor is
  configured and none has been approved.
- **Quality targets are unmeasured.** NFR-05 (a 100-column file reviewed in
  under 30 minutes) and NFR-06 (conversion under 10 minutes) are not tested
  here. NFR-06 belongs to export, which is not built.

Full detail in [docs/limitations.md](docs/limitations.md).

## Documentation

- [docs/scope.md](docs/scope.md) — what is built, what is designed, and why
- [docs/validation-evidence.md](docs/validation-evidence.md) — the evidence for each step
- [docs/limitations.md](docs/limitations.md) — the limitations above, in full
- [docs/ai-assistance.md](docs/ai-assistance.md) — where AI helped, what was rejected, what was verified
- [docs/demo-output.txt](docs/demo-output.txt) — the demonstration transcript

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The short version: the Approval Gate,
the status-change logic, and the hiding rule are read line by line before any
change to them is accepted, and no change to them is merged without a test.

## Security and privacy

See [SECURITY.md](SECURITY.md). Use synthetic data only. Do not commit client
files, personal data, credentials, or keys.

## License

[MIT](LICENSE).

## Author

Jenneysha Joseph — jenneyshajos2024@fau.edu
CEN 4010, Principles of Software Engineering, Florida Atlantic University.

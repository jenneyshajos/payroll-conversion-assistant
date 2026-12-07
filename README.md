# Payroll Conversion Assistant

A prototype that helps a person match columns in an old payroll file to a new
payroll template. A person reviews every match before the system releases it.

[GitHub repository](https://github.com/jenneyshajos/payroll-conversion-assistant)

[![tests](https://github.com/jenneyshajos/payroll-conversion-assistant/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/jenneyshajos/payroll-conversion-assistant/actions/workflows/tests.yml)
[![python](https://img.shields.io/badge/python-3.10%2B-blue)](#prerequisites)
[![license](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

---

## The problem

Epiuse helps organizations move to new payroll software. This can take about
eight weeks. For four to six weeks, a data miner may need to rearrange the
client's old payroll file so it fits the new system's template.

A wrong match could affect someone's pay. A slow or incomplete migration can
also delay the project.

The problem was described by Briana DiMascio, a consultant at Epiuse who works
on client implementation projects.

## What this prototype does

The prototype suggests which old-file columns match the new template's fields.
A data miner reviews each suggestion and makes the final decision.

```
  1. Upload an Excel or CSV file. The system records its columns and row count.
  2. The system suggests a match for each template field.
     Optional AI suggestions require an API key and internet access.
  3. A data miner reviews, corrects, approves, or rejects each suggestion.
  4. The system releases the approved matches only after the person approves
     the complete review.
```

The system does not convert payroll rows or load data into payroll software.
It prepares a mapping; people make the decisions.

## How it is built

The command-line app and the browser workbench are two front ends over one
Python pipeline. Neither front end holds rules of its own: every refusal comes
from the pipeline's components, which is why the tests exercise the pipeline
rather than the screens.

```
   Command line (cli.py)          Browser workbench (web/app.py)
            \                              /
             +------ ConversionPipeline ---+        pipeline.py
                           |
   1. File Ingestion  ---> 2. Document Store ---> hiding rule
      ingestion.py,           document_store.py     masking.py
      readers.py              (original + hash,
                               masked samples)
                           |
   3. Column Matching Service  <---  optional AI suggester
      matcher.py, template.py          ai_suggester.py
                           |
   4. Mapping Store  (suggested -> approved / rejected, by a person)
      mapping_store.py
                           |
   6. Approval Log and Gate  (releases approved matches only)
      approval.py
                           |
                     mapping.json

   Every component writes to the access log; anything sent to the AI
   service is written to the outbound log (audit.py).
```

| Component | File | Responsibility |
|---|---|---|
| 1. File Ingestion | `ingestion.py`, `readers.py` | Accepts `.xlsx` and `.csv`, refuses PDF and empty files with a reason, records columns and row count. |
| 2. Document Store | `document_store.py` | Keeps the original file with a hash for tamper detection, and hands out samples with bank and ID values masked. |
| Hiding rule | `masking.py` | Decides which values look like account or ID numbers and masks them everywhere they are shown or sent. |
| 3. Column Matching Service | `matcher.py`, `template.py`, `ai_suggester.py` | Suggests a client column, or "no match found", for every template field. Local by default; AI only when configured. |
| 4. Mapping Store | `mapping_store.py` | Holds each suggestion and enforces that only a person can approve or reject it. |
| 5. Human Review Workbench | `cli.py`, `web/` | The screens a data miner uses to review, correct, approve, or reject. |
| 6. Approval Log and Gate | `approval.py` | Refuses approval while any match is undecided, records who approved, and refuses release without that approval. No override. |
| Logs | `audit.py` | The access log (every read, write, and refusal) and the outbound log (everything sent to an external service). |

Shared data structures are in `models.py`. The target template's fields are in
[data/templates/epiuse_payroll_template.json](data/templates/epiuse_payroll_template.json).

## What it does not do

Scope is bounded on purpose. See [docs/scope.md](docs/scope.md) for the full
list and the reasoning.

| Not included | Why |
|---|---|
| PDF files | The prototype only reads Excel and CSV files. |
| Checking and correcting payroll rows | The prototype stops after people approve the column matches. |
| Creating an import file or loading payroll data | These are planned for a later version. |
| Team review and client sign-off | These happen after conversion, which is not included. |
| Real sign-in or data encryption | These protections are not implemented. See [Known limitations](#known-limitations). |

## Quick start

### Prerequisites

- Python 3.10 or newer
- No internet access needed unless you turn on optional AI suggestions

### Setup

```bash
git clone https://github.com/jenneyshajos/payroll-conversion-assistant.git
cd payroll-conversion-assistant

python3 -m venv .venv
```

Activate the environment. Run only the line for your system:

```bash
source .venv/bin/activate          # macOS or Linux
```

```powershell
.venv\Scripts\activate             # Windows
```

Then install the dependencies:

```bash
pip install -r requirements.txt
```

Optionally, install the project itself to get a `payroll-conversion` command.
It is the same as `python -m payroll_conversion`:

```bash
pip install -e .
payroll-conversion --user you@epiuse.com demo
```

### See the whole thing in one command

```bash
python -m payroll_conversion --user you@epiuse.com demo
```

This runs the usual review on a sample file, then shows six error cases,
including an unsupported PDF, missing data, and an unavailable AI service. The
sample transcript is in
[docs/demo-output.txt](docs/demo-output.txt).

### Use it a step at a time

```bash
python -m payroll_conversion --user you@epiuse.com ingest data/samples/messy_legacy_export.csv
python -m payroll_conversion --user you@epiuse.com match   <file-id>
python -m payroll_conversion --user you@epiuse.com review  <file-id>
python -m payroll_conversion --user you@epiuse.com approve <file-id>
python -m payroll_conversion --user you@epiuse.com release <file-id> --out mapping.json
```

`review` shows the suggestions one at a time. For each, the reviewer can accept
the suggestion, choose a different column, or reject it.

Put `--user` and `--workspace` before the command:
`python -m payroll_conversion --workspace /tmp/demo --user you@epiuse.com status`.

### Use the browser workbench

```bash
python -m payroll_conversion.web.app
```

Then open <http://127.0.0.1:5000>. Enter any email address to use the demo,
upload a file from `data/samples/`, and review the suggestions. This is not a
real sign-in; the app does not verify your identity.

**Files.** Upload a file and see every file in the workspace with its review
progress.

![The files screen](docs/images/01-files.png)

**Review.** The review screen shows a small sample of the file. Values
identified as bank account or government ID numbers are masked. The approve
button stays disabled until every suggestion has a decision.

![The review screen](docs/images/02-review.png)

**Logs.** The access log lists every read, write, and refusal, newest first.
The outbound log lists anything sent to an external AI service; it is empty
unless AI suggestions are turned on.

![The logs screen](docs/images/03-logs.png)

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `PCA_AI_API_KEY` | unset | Turns on optional AI suggestions. Without it, matching stays local. |
| `PCA_AI_BASE_URL` | `https://api.openai.com/v1` | HTTPS address of the AI service. |
| `PCA_AI_MODEL` | `gpt-4o-mini` | Name of the AI model to use. |
| `PCA_SECRET_KEY` | random each run | Protects the browser session cookie. It does not verify a user's identity. Because it changes each run by default, restarting the app signs everyone out. |

`--workspace` chooses where stored files, mappings, and logs live. It defaults
to `.workspace/` in the current directory, which is git-ignored, so a fresh
clone always starts with an empty workspace. To start over, delete that folder
or pass a new `--workspace` path.

Earlier versions read a `PCA_STORE_KEY` variable for file encryption. The app
now ignores it, and **stored files are not encrypted**. A test confirms that
setting it does not make the app claim otherwise.

To turn on AI suggestions, set `PCA_AI_API_KEY` before starting the app. You may
also choose another compatible service with `PCA_AI_BASE_URL` and
`PCA_AI_MODEL`.

The AI service receives template field names, column headers, sensitivity
labels, and up to 10 sample values per column. Identified bank-account and
government-ID values are masked; other values, such as names or salaries, may
be sent as written. The full file and API key are not sent. Requests are logged.
AI suggestions are never approved automatically; a person must review them.
Use synthetic files only unless the service has been explicitly approved for
the data you plan to send.

## Running the tests

```bash
pytest
```

The latest checked run passed all 98 tests. The checks cover:

| Test file | What it checks |
| --- | --- |
| `test_step1_ingestion.py` | Checks file types and confirms `PCA_STORE_KEY` does not encrypt files. |
| `test_step2_integrity.py` | Checks whether the stored original file has changed. |
| `test_step3_masking.py` | Checks masking of likely bank-account and ID values. |
| `test_step4_matching.py` | Checks that every template field gets a suggestion or a “no match found” result. |
| `test_step5_workbench.py` | Checks that every suggestion needs a person's decision. |
| `test_step6_gate.py` | Checks that a mapping cannot be released before approval. |
| `test_step7_outbound.py` | Checks the sample recorded for an external service. |
| `test_ai_suggester.py` | Checks optional AI requests and fallback behavior using a test response, not a live service. |
| `test_web_workbench.py` | Checks the browser review screens. |

## Sample data

All files in `data/samples/` are made-up examples. They contain no real client
or employee data. The account and ID numbers are fake.

| Sample file | What it shows |
|---|---|
| `clean_payroll.xlsx` | 40 rows, every column already named like a template field |
| `messy_legacy_export.csv` | 35 rows, 18 columns: odd headers, three columns the template has no home for, two misleading names, fake bank and ID numbers |
| `unnamed_columns.csv` | an account column headed "Field 7", to show the hiding rule working on values rather than headers |
| `headers_only.csv` | headers and no rows, refused |
| `legacy_export.pdf` | refused by type |

**Do not upload a real client export to this prototype.**

## Project files

```
payroll_conversion/        The application (pipeline, CLI, and web/ workbench)
tests/                     Automated checks, one file per implementation step
data/samples/              Made-up payroll examples
data/templates/            The payroll fields used for matching
docs/                      Project scope, test evidence, limitations, screenshots
scripts/make_samples.py    Regenerates the sample files
.github/workflows/         CI: tests and demo on Python 3.10, 3.11, and 3.12
.github/ISSUE_TEMPLATE/    Bug report and feature request forms
pyproject.toml             Package metadata and pytest settings
requirements.txt           Runtime and test dependencies
CHANGELOG.md               Notable changes by version
CONTRIBUTING.md            How to propose a change
CODE_OF_CONDUCT.md         Expected behavior in this project
SECURITY.md                Data handling and how to report a problem
```

## Known limitations

These are real, and they are the reason this is a prototype rather than
something to put in front of a client.

- **The demo sign-in does not check identity.** Anyone can enter a name or email.
- **Files are not encrypted.** The app limits file permissions, but this is not
  a substitute for encryption. `PCA_STORE_KEY` does not encrypt files.
- **A match can be wrong.** The local matcher compares names, not what the data
  means. Optional AI may also make mistakes. A person must check every match.
- **The original file can still be changed by a privileged user.** The system
  can detect a change later by comparing its saved hash.
- **External AI can receive sensitive sample data.** Bank-account and ID values
  identified by the masking rules are hidden; other values may be sent. The AI
  connection has not been tested with a live service.
- **Performance has not been measured.** The project has not tested the
  100-column review goal or the 10-minute conversion goal. Conversion is not
  part of this prototype.

Full detail in [docs/limitations.md](docs/limitations.md).

## Documentation

- [docs/scope.md](docs/scope.md) — what the prototype does and does not do
- [docs/validation-evidence.md](docs/validation-evidence.md) — what the tests checked
- [docs/limitations.md](docs/limitations.md) — known risks and limits
- [docs/ai-assistance.md](docs/ai-assistance.md) — how AI helped with the project
- [docs/demo-output.txt](docs/demo-output.txt) — a sample demonstration transcript

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The short version: the Approval Gate,
the status-change logic, and the hiding rule are read line by line before any
change to them is accepted, and no change to them is merged without a test.
Issues and pull requests use the templates in [.github/](.github/), and everyone
taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
Notable changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Security and privacy

See [SECURITY.md](SECURITY.md). Use synthetic data only. Do not commit client
files, personal data, credentials, or keys.

## License

[MIT](LICENSE).

## Author

Jenneysha Joseph — jenneyshajos2024@fau.edu
CEN 4010, Principles of Software Engineering, Florida Atlantic University.

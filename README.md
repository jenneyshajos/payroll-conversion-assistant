# Payroll Conversion Assistant

A prototype that helps a person match columns in an old payroll file to a new
payroll template. A person reviews every match before the system releases it.

[GitHub repository](https://github.com/jenneyshajos/payroll-conversion-assistant)

[![tests](https://img.shields.io/badge/tests-97%20passing-brightgreen)](#running-the-tests)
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

The command-line app and browser workbench use the same Python pipeline. The
pipeline stores the uploaded file, masks identified bank and ID values in
samples, suggests column matches locally, and records each person's review.
Optional AI can suggest matches when configured. The approval check releases
only matches that a person approved.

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
source .venv/bin/activate          # macOS or Linux
.venv\Scripts\activate             # Windows

pip install -r requirements.txt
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

![The review screen](docs/images/02-review.png)

The review screen shows a small sample of the file. Values identified as bank
account or government ID numbers are masked. The approve button stays disabled
until every suggestion has a decision.

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `PCA_AI_API_KEY` | unset | Turns on optional AI suggestions. Without it, matching stays local. |
| `PCA_AI_BASE_URL` | `https://api.openai.com/v1` | HTTPS address of the AI service. |
| `PCA_AI_MODEL` | `gpt-4o-mini` | Name of the AI model to use. |
| `PCA_SECRET_KEY` | random each run | Protects the browser session cookie. It does not verify a user's identity. |
| `PCA_STORE_KEY` | unset | **Does not currently encrypt files. Do not rely on this setting for protection.** |

`--workspace` chooses where stored files, mappings, and logs live. It defaults
to `.workspace/` in the current directory, which is git-ignored.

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

The latest checked run passed all 97 tests. The checks cover:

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
payroll_conversion/   The application
tests/                Automated checks
data/samples/         Made-up payroll examples
data/templates/       The payroll fields used for matching
docs/                 Project scope, test evidence, and limitations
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

## Security and privacy

See [SECURITY.md](SECURITY.md). Use synthetic data only. Do not commit client
files, personal data, credentials, or keys.

## License

[MIT](LICENSE).

## Author

Jenneysha Joseph — jenneyshajos2024@fau.edu
CEN 4010, Principles of Software Engineering, Florida Atlantic University.

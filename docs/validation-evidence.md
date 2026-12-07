# Validation evidence

The test suite was run on 6 December 2026. All 98 tests passed.

```
98 passed
```

The tests cover file upload, privacy checks, matching, human review, approval,
and release.

| Area | Test file | Tests | Result |
|---|---|---|---|
| File upload | `test_step1_ingestion.py` | 9 | passed |
| Original-file check | `test_step2_integrity.py` | 6 | passed |
| Masking | `test_step3_masking.py` | 27 | passed |
| Column matching | `test_step4_matching.py` | 13 | passed |
| Human review | `test_step5_workbench.py` | 9 | passed |
| Approval | `test_step6_gate.py` | 10 | passed |
| Outgoing-data checks | `test_step7_outbound.py` | 9 | passed |
| Optional AI connector | `test_ai_suggester.py` | 5 | passed |
| Browser workbench | `test_web_workbench.py` | 10 | passed |

---

## Step 1 — File Ingestion (FR-01)

The app reads Excel and CSV files and clearly refuses PDFs:

```
Refused: PDF files are not accepted in this prototype. Only Excel (.xlsx) and
CSV (.csv) are accepted. PDF ingestion is designed (FR-01) but deferred.
Rejected: legacy_export.pdf
```

The refusal is also written to the access log.

Other tests check an empty file, a missing file, and an action without a
provided user name. Accepted files report the correct columns and row counts.

---

## Step 2 — checking the original file (NFR-03)

A full review leaves the stored file unchanged
(`test_the_original_is_unchanged_after_a_whole_review`). A privileged process
can still change the file; the app detects and logs the change:

```
--- E5  Editing the stored original (NFR-03)
    Before: integrity check passes = True
    The write got through the permission bits (running as a privileged user).
    After:  integrity check passes = False
    The hash no longer matches the record, so the change is detected and logged.
```

The hash detects a change after it happens; it does not prevent one.
`test_tampering_is_detected_and_logged` checks that the change is recorded.

---

## Step 3 — the hiding rule (NFR-01)

The app masks bank-account and government-ID values it identifies before
showing or sharing the sample:

```
--- 2  What leaves the Document Store (NFR-01, NFR-07)
    10 sample rows leave the store, out of 35.
    'Bank Acct #' is bank_account, so it leaves as ********6070
    'SSN' is government_id, so it leaves as *****6696
```

Twenty-six tests cover this step. They check the masking rules and confirm that
the review screen does not show detected full account or ID numbers.

The app also checks sample values in columns with unclear names, such as
"Field 7". The `unnamed_columns.csv` sample tests this case:

```
--- E4  An account column with a header that gives nothing away (NFR-01)
    Field 1    plain   first value: E10300
    Field 2    plain   first value: Tanaka
    Field 3    plain   first value: Mateo
    Field 7    hidden  first value: ********6758
```

---

## Step 4 — Column Matching Service (FR-02)

On the sample file, the app created suggestions for all 14 template fields.
Thirteen had a source column; Work Email had no match.

Each suggestion includes a reason and still needs a person's decision. The
three extra source columns are not used.

One suggestion was wrong: "Reference Date" was matched to "Hire Date", even
though "Date of Joining" was the right column. This shows why people must check
the suggestions. A reviewer corrected it, and the app recorded the correction:

```
corrected 'Hire Date': 'Reference Date' replaced with 'Date of Joining'.
```

The optional AI connector has five tests. They use mock responses, not a live
AI service. The tests check that invalid suggestions are ignored, valid
suggestions still need human approval, and errors fall back to local matching.

```
--- E6  The AI service going down mid-run
    The suggester raised an error. The run finished anyway: 14/14 fields
    placed by name matching.
```

---

## Step 5 — the Workbench and the status rules (NFR-04)

The app will not approve a mapping while any suggestion is undecided. The
message names the field that still needs a decision:

```
Refused: 1 match(es) are still undecided: National ID. Decide every match
before approving.
```

The browser also disables the approve button and shows how many decisions are
left. Each decision is recorded with the name provided by the user.

---

## Step 6 — the Approval Gate (FR-04, NFR-08)

The app blocks release if no approval record exists and writes the attempt to
the log:

```
--- 5  The Gate before anyone approves (FR-04, NFR-08)
    Blocked: Release blocked: no approval record exists for file-20141c6c9c84.
    A data miner must approve the mapping first.
```

Tests check repeated blocked attempts and confirm that there is no way to skip
approval. After approval, release includes approved matches and the approver's
name and time. It does not load data into payroll software.

---

## Step 7 — what reaches an external AI service (NFR-07)

When AI is enabled, the app records the sample it is about to send:

```
--- 4  What the AI suggester was actually given (NFR-07)
    Destination: demo-echo-suggester
    Columns sent: 18, rows per column: 10
    Payload contains an unmasked account or ID number: False
```

Up to 10 sample rows per column are sent. Identified bank-account and
government-ID values are masked; other values may remain visible. With AI
disabled, no request is sent. The app refuses a sample that still contains a
value shaped like a full account or ID number:

```
ValueError: Refused to send: payload still contains a value that looks like a
full account or ID number. The hiding rule did not run.
```

---

## Events recorded in the log

The demo log includes normal actions and events that need attention:

```
release_blocked        blocked
approval_refused       refused
ingest_refused         refused     (the PDF)
ingest_refused         refused     (headers with no rows)
ingest_refused         refused     (nobody signed in)
verify_integrity       tampered
ai_suggester_failed    degraded
```

The log helps explain why an action was refused or an error occurred.

---

## What these tests do not prove

- **Review speed:** reviewing 100 columns in under 30 minutes has not been
  tested with a person and a timer.
- **Conversion speed:** converting a file in under 10 minutes is not tested
  because conversion is not built.
- **File encryption:** the current code does not encrypt stored files.
- **Real-world matching:** all test files use made-up data. Accuracy on real
  client files is unknown.
- **Live AI quality:** the connector tests use mock responses, not a real AI
  service.

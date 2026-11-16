# Validation evidence

Run on 16 November 2026, Python 3.13, with `pytest` from the repository root.
Every number below comes from a run of the suite, not from an estimate.

```
91 passed in 1.78s
```

The order follows Section 8.1 of the Solution Design Report, which builds and
tests the controls before the features. Steps 6, 5, and 4 are the ones that
matter most: if the Gate test passes, nothing can leave the prototype without a
person's approval.

| Step | File | Tests | Result |
|---|---|---|---|
| 1 | `test_step1_ingestion.py` | 8 | passed |
| 2 | `test_step2_integrity.py` | 6 | passed |
| 3 | `test_step3_masking.py` | 26 | passed |
| 4 | `test_step4_matching.py` | 13 | passed |
| 5 | `test_step5_workbench.py` | 9 | passed |
| 6 | `test_step6_gate.py` | 10 | passed |
| 7 | `test_step7_outbound.py` | 9 | passed |
| 5 (browser) | `test_web_workbench.py` | 10 | passed |

---

## Step 1 — File Ingestion (FR-01)

**Planned test.** Upload a PDF.
**Planned evidence.** Refused with a message saying only Excel and CSV are accepted.

**What happened.**

```
Refused: PDF files are not accepted in this prototype. Only Excel (.xlsx) and
CSV (.csv) are accepted. PDF ingestion is designed (FR-01) but deferred.
Rejected: legacy_export.pdf
```

The refusal is also written to the access log, because a refused upload is
still an access attempt (`test_refused_upload_is_still_logged`).

**Beyond the plan.** Three more refusal paths were added once the code existed:
a file with headers and no rows, a file that does not exist, and a write with
nobody signed in. Each refuses with its own message rather than a generic
error. Accepted files were checked against the originals: the messy CSV's 18
columns and 35 rows, and the clean workbook's 14 columns and 40 rows, both
match what is in the file.

---

## Step 2 — the original is never edited (NFR-03)

**Planned test.** Compare the stored file to the uploaded file after a review.
**Planned evidence.** The files are identical.

**What happened.** A full review — match, decide all fourteen fields, approve,
release — leaves the stored original byte-identical to the uploaded file. The
SHA-256 before and after are the same
(`test_the_original_is_unchanged_after_a_whole_review`).

**What the plan did not anticipate.** The read-only permission bits do not stop
a process running with elevated privileges. The demonstration shows this
plainly:

```
--- E5  Editing the stored original (NFR-03)
    Before: integrity check passes = True
    The write got through the permission bits (running as a privileged user).
    After:  integrity check passes = False
    The hash no longer matches the record, so the change is detected and logged.
```

So the control is detection, not prevention. `test_tampering_is_detected_and_logged`
confirms the mismatch is caught and written to the log with outcome `tampered`.
This is weaker than the Assignment 2 design implies, and
[docs/scope.md](scope.md) records the change.

---

## Step 3 — the hiding rule (NFR-01)

**Planned test.** Upload the CSV with fake bank numbers.
**Planned evidence.** Only the last four digits appear on screen and in the
outbound log.

**What happened.**

```
--- 2  What leaves the Document Store (NFR-01, NFR-07)
    10 sample rows leave the store, out of 35.
    'Bank Acct #' is bank_account, so it leaves as ********6070
    'SSN' is government_id, so it leaves as *****6696
```

Twenty-six tests cover this step, the most of any. Ten check header
classification, eight check value recognition, and the rest check the rule
end to end: no sample value anywhere in a file is a full account number, the
masked tail matches the real value's last four digits, and the browser page
rendered for a reviewer contains nothing shaped like a full account or ID
number (`test_the_review_screen_never_shows_a_full_account_number`).

**The case the plan missed.** A column headed "Field 7" holding twelve-digit
account numbers would pass a header-only rule untouched. `unnamed_columns.csv`
was written to test it:

```
--- E4  An account column with a header that gives nothing away (NFR-01)
    Field 1    plain   first value: E10300
    Field 2    plain   first value: Tanaka
    Field 3    plain   first value: Mateo
    Field 7    hidden  first value: ********6758
```

---

## Step 4 — Column Matching Service (FR-02)

**Planned test.** Upload the CSV with unmatched columns.
**Planned evidence.** Every template field has a record; unmatched ones say
"no match found".

**What happened.** On the messy export, all fourteen template fields got a
record. Thirteen were placed and one was not:

```
Employee ID            <- PERNR                  suggested
Last Name              <- Emp Surname            suggested
First Name             <- Given Name             suggested
Date of Birth          <- Birth Dt               suggested
Hire Date              <- Reference Date         suggested
Employment Status      <- Active Flag            suggested
Pay Group              <- Payroll Area           suggested
Annual Salary          <- Gross Annual           suggested
Currency               <- Curr                   suggested
Cost Center            <- Dept Code              suggested
Job Title              <- Designation            suggested
Work Email             <- (no match found)       suggested
Bank Account Number    <- Bank Acct #            suggested
National ID            <- SSN                    suggested
```

Every one carries a reason and the status `suggested`. None can be used yet.
The three columns the template has no home for — Legacy Union Code, Badge
Colour, Locker No. — are simply not used, and no client column is given to two
fields.

**The interesting failure.** Hire Date was matched to "Reference Date", which
is wrong. The export has both "Reference Date" and "Date of Joining", and the
matcher picked the one whose name is closer to nothing in particular. This is
the limitation working as described rather than a defect: the matcher reads
names, not meaning, which is why the design requires a person to decide every
match. In the demonstration a data miner corrects it, and the correction keeps
the original suggestion on the record:

```
corrected 'Hire Date': 'Reference Date' replaced with 'Date of Joining'.
```

**The AI path.** Three tests cover it without a network call. A suggestion
naming a column that is not in the file is dropped rather than passed through.
A suggestion naming a real column is used and labelled "AI suggested …;
confirm against the sample", and still starts as `suggested`. A suggester that
raises does not fail the run:

```
--- E6  The AI service going down mid-run
    The suggester raised an error. The run finished anyway: 14/14 fields
    placed by name matching.
```

---

## Step 5 — the Workbench and the status rules (NFR-04)

**Planned test.** Leave one match "suggested" and try to approve.
**Planned evidence.** Approve is disabled; the count of undecided matches is shown.

**What happened.** With thirteen of fourteen decided:

```
Refused: 1 match(es) are still undecided: National ID. Decide every match
before approving.
```

The refusal names the field, not just the count, so the reviewer knows where
to go. No approval record is written. In the browser the button is disabled
and the count appears beside it, and the underlying action refuses too — the
screen is not the only thing stopping it (`test_approve_stays_disabled_while_matches_are_undecided`).

**The other status rules.** A status change with nobody signed in is rejected
and logged. A decided match cannot be decided again. A correction records who
made it, when, and what the original suggestion was. Decisions survive being
reloaded from disk.

---

## Step 6 — the Approval Gate (FR-04, NFR-08)

**Planned test.** Try to release a mapping with no approval record.
**Planned evidence.** Blocked every time; the attempt appears in the log.

**What happened.**

```
--- 5  The Gate before anyone approves (FR-04, NFR-08)
    Blocked: Release blocked: no approval record exists for file-20141c6c9c84.
    A data miner must approve the mapping first.
```

"Every time" is tested literally: `test_release_is_blocked_every_single_time`
calls release five times in a row, expects five refusals, and then checks that
five blocked attempts appear in the log with the name of whoever tried.

**The test that is not about behavior.** `test_the_gate_has_no_override_parameter`
reads the source of `ApprovalGate` and fails if the words `force`, `override`,
`skip_approval`, or `bypass` appear anywhere in it, and checks that `release`
takes no third argument. NFR-08 says the Gate has no override; this is the only
way to keep one from being added quietly later.

**After approval.** Release works, carries the approver's name and time, and
excludes rejected matches. The released object contains eight keys — a
description of a mapping and its provenance. Nothing in it instructs anything
to load anything (`test_nothing_in_the_prototype_loads_a_payroll_system`).

---

## Step 7 — what reaches an external AI service (NFR-07)

**Planned test.** Log what is sent to the AI service.
**Planned evidence.** Only hidden headers and ten rows appear.

**What happened.**

```
--- 4  What the AI suggester was actually given (NFR-07)
    Destination: demo-echo-suggester
    Columns sent: 18, rows per column: 10
    Payload contains an unmasked account or ID number: False
```

The file has 35 rows; ten per column left. The bank and ID columns left with
their sensitivity labels and masked values. With no suggester configured,
nothing is sent at all and the outbound log stays empty.

**Checking the log cannot be fooled.** The logger and the suggester are handed
the same object, so a clean log cannot hide a dirty call
(`test_the_suggester_itself_only_ever_sees_the_masked_sample`). And the logger
refuses to write a payload that still contains something shaped like a full
account number, so a bug in the hiding rule stops the send:

```
ValueError: Refused to send: payload still contains a value that looks like a
full account or ID number. The hiding rule did not run.
```

---

## What the run leaves behind

The demonstration produces 67 access-log entries. Seven of them are not
ordinary reads and writes:

```
release_blocked        blocked
approval_refused       refused
ingest_refused         refused     (the PDF)
ingest_refused         refused     (headers with no rows)
ingest_refused         refused     (nobody signed in)
verify_integrity       tampered
ai_suggester_failed    degraded
```

That list is the point. Every refusal the prototype makes is recoverable from
the log by the project lead, without asking anyone what happened.

---

## What was not validated

- **NFR-05** (a 100-column file reviewed in under 30 minutes without a manual).
  Needs a data miner, a file, and a clock. Not measured.
- **NFR-06** (conversion in under 10 minutes). Belongs to Export, which is not
  built.
- **NFR-02 encryption.** The access log is tested. Encryption at rest is
  available but off unless `PCA_STORE_KEY` is configured, and was not exercised
  in this run.
- **Matching accuracy on real client files.** Every file used here is
  synthetic, and the synthetic files were written by the same person who wrote
  the matcher. The headers in a real legacy export will be stranger than these.

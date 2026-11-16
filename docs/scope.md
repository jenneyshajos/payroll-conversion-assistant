# Scope: what is built, what is designed

The Solution Design Report describes nine components. This prototype implements
six of them, end to end. The split is deliberate: components 1 to 6 produce an
*approved mapping*, and components 7 to 9 all consume one. Building the
consumers first would mean testing them against a mapping nobody had approved,
which is exactly the thing the design is built to prevent.

## Built

| # | Component | Module | Serves |
|---|---|---|---|
| 1 | File Ingestion | `ingestion.py`, `readers.py` | FR-01 (Excel and CSV) |
| 2 | Document Store | `document_store.py`, `masking.py` | NFR-01, NFR-02, NFR-03 |
| 3 | Column Matching Service | `matcher.py` | FR-02, NFR-07 |
| 4 | Mapping Store | `mapping_store.py` | NFR-03, NFR-04 |
| 5 | Human Review Workbench | `cli.py`, `web/` | FR-02, NFR-04, NFR-05 |
| 6 | Approval Log and Gate | `approval.py` | FR-04, NFR-08 |

## Designed, not built

| # | Component | Serves | Why it is out of scope |
|---|---|---|---|
| 7 | Validation | FR-03, FR-05 | Checks converted rows against the template guidelines. Needs an approved mapping to check against, which is what this prototype produces. |
| 8 | Export | FR-06, NFR-06 | Builds the converted file. Depends on validation. The response-time target belongs here. |
| 9 | Implementation Team Review | FR-07 | The team marks the final file ready or sends it back. Depends on export. |

## Partially built

**FR-01** says the system accepts PDF, Excel, and CSV. Excel and CSV are built.
PDF is refused by name, with a message that says so, rather than failing with a
generic error. PDF extraction is a different problem from table reading — it
needs layout analysis, and a misread table in a payroll file is worse than a
refused file.

**NFR-02** asks for encryption at rest and in transit, access limited to people
assigned to that client's project, and an access log. The access log is built
and tested. Encryption is available but off unless configured. Project-level
access control is not built, because the prototype has no real authentication
to hang it on.

**NFR-05** asks that a data miner review a 100-column file in under 30 minutes
without a manual. The workbench is built with that in mind — one row per
template field, the reason and the sample side by side — but the claim is
untested. It needs a person with the file in front of them and a clock.

## Changes from the Assignment 2 design

Three things changed once the code existed. Each is recorded here with what
prompted it.

### 1. The hiding rule reads values, not only headers

Assignment 2 Section 7.3 describes the hiding rule as running before any sample
leaves, without saying how a column is identified as sensitive. The obvious
implementation is to match the header.

That is not enough. Legacy exports arrive with headers like "Field 7", and a
header-only rule hands those columns out in full. `masking.py` now classifies a
column by its header *and* by its values, and treats a column as sensitive when
the majority of its sampled values look like account or ID numbers.

`data/samples/unnamed_columns.csv` exists to test this, and
`test_the_unnamed_account_column_is_hidden_end_to_end` is the evidence.

### 2. Traceability needed a hash, not only permissions

Assignment 2 Section 7.3 says any attempt to edit the original is blocked and
logged, and Step 2 of the implementation plan tests it by comparing the stored
file to the uploaded file.

Marking the file read-only does block an ordinary user. It does not block a
process running with elevated privileges, which means "the original is never
edited" could not be proven by permissions alone. The Document Store now
records the file's SHA-256 at ingestion and offers `verify_integrity()`, which
re-hashes and compares. The claim in NFR-03 rests on that check.

This is a weaker guarantee than the design implies — detection rather than
prevention — and the report says so rather than hiding it behind a passing test.

### 3. The outbound log became a control, not just a record

Assignment 2 treats the outbound log as evidence for Step 7: log what is sent,
then read the log to confirm only masked headers and ten rows appear.

Reading a log after the fact catches a leak that already happened. The logger
now checks the payload before it writes, and refuses the send if anything in it
still looks like a full account or ID number. A bug in the hiding rule now
fails loudly instead of being recorded quietly.

`test_the_outbound_log_refuses_a_payload_that_still_has_a_secret` is the
evidence.

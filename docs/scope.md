# Scope: what is included

The design has nine parts. This prototype includes the first six, which create
a column mapping that a person has reviewed and approved. The last three parts
would use that mapping to check and export payroll data, but they are not built.

## Built

| # | Part | What it does |
|---|---|---|
| 1 | File upload | Reads Excel and CSV files and records their columns and row count. |
| 2 | File storage | Keeps the original and provides a sample with detected bank-account and ID values masked. |
| 3 | Column matching | Suggests matches using names. Optional AI suggestions are available when configured. |
| 4 | Match records | Saves each suggestion and the reviewer's decision. |
| 5 | Review screens | Lets a person check, correct, approve, or reject suggestions in a browser or terminal. |
| 6 | Approval check | Releases approved matches only after the person completes the review and approves it. |

## Designed, not built

| # | Part | What it would do |
|---|---|---|
| 7 | Data checks | Check converted rows and let a reviewer fix problems. |
| 8 | File export | Create a payroll file in the new format. |
| 9 | Team review | Let the implementation team approve or return the finished file. |

## Requirements partly or not met

**File types.** The design calls for PDF, Excel, and CSV. The prototype reads
Excel and CSV and clearly refuses PDF files.

**Security.** The design calls for encrypted files, access limited to assigned
people, and an access log. The prototype records access in a log, but it does
not encrypt files or check a person's identity or project access. Setting
`PCA_STORE_KEY` does not encrypt files.

**Review time.** The design goal is to review a 100-column file in under 30
minutes. The review screens are built, but this goal has not been tested with a
person and a timed review.

## Changes from the Assignment 2 design

Three things changed once the code existed. Each is recorded here with what
prompted it.

### 1. The app checks values as well as column names

Checking only column names can miss a sensitive column with a vague name such as
"Field 7".

The app also checks sample values. If most values look like account or ID
numbers, it masks them even if the column name does not identify them.

The sample `unnamed_columns.csv` and its test show this behavior.

### 2. A file hash helps detect changes

The original file is marked read-only, but elevated privileges can still be
used to change it.

The app records a SHA-256 hash when the file is uploaded. It can compare the
stored file with that hash later and log a change.

This detects a change after it happens; it does not prevent one.

### 3. The outgoing-data check runs before logging

The app checks the sample for values that look like full account or ID numbers
before recording an AI request.

If it finds one, it refuses the request. This check is not a guarantee that
every kind of sensitive information will be detected. Names, emails, and
salaries are not masked by default.

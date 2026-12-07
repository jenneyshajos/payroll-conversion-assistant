# How AI helped with this project

This page explains where AI tools helped, what I changed or rejected, and what
still needs checking.

Claude and Gemini helped with Assignments 1 and 2. Claude also helped build the
prototype, GitHub Copilot helped edit and refine the program, and Claude Code
helped prepare the repository and check the final
report. AI-generated code and writing were treated as drafts and reviewed
before use.

## Where AI helped

| Area | How AI helped | What I decided |
|---|---|---|
| Project structure | Suggested how to split the program into parts. | Kept the main structure and used names that match the report. |
| Matching | Suggested ways to compare column names. | Chose the matching rules. Uncertain matches are left blank instead of guessed. |
| Tests | Suggested test cases. | Reviewed them and replaced checks that did not prove the behavior they claimed to test. |
| Browser review | Drafted parts of the review screen. | Kept the layout and showed the reason and masked sample beside each suggestion. |
| Documentation | Suggested a structure for the README and supporting pages. | Rewrote the limitations to describe what the prototype really does. |
| Editing and refining the program | GitHub Copilot suggested edits and refinements to the program code. | Reviewed each suggestion and kept only the changes that passed the tests. |
| Screenshots | Claude Code checked the screenshots in `docs/images/` against the current program and made new ones from the running app. | Compared the new screenshots with the current pages before replacing the old ones. |
| Repository files | Claude Code drafted the README architecture section, setup steps for macOS and Windows, the code of conduct, the changelog, and the issue and pull request templates. | Reviewed each file before committing it. |
| Final report | Claude Code compared the final project report with the code and listed statements that did not match what the program does. | Decided which corrections to make and edited the report myself. |

## What I rejected or changed

**A way to skip approval.** An early draft included a `force` option that would
let the system release a mapping without approval. I removed it. A test checks
that the approval step cannot be bypassed.

**Masking based only on column names.** A column called "Field 7" could contain
account numbers. The app now checks sample values as well as column names, and
`unnamed_columns.csv` tests this case.

**A log that only recorded a leak afterward.** The app now checks a sample
before an AI request and refuses to send it if it finds a value that looks like
a full account or ID number.

**Encryption claims.** The current code does not encrypt stored files, even if
`PCA_STORE_KEY` is set. The documentation should say this clearly. Do not rely
on that setting to protect data.

**Tests that only checked their own setup.** Some early tests passed because
their sample data was already arranged to make them pass. I changed them to
check the actual files and results instead.

## Issues found by early tests

Three tests failed on the first run. Two revealed problems in the program; one
test needed to change because it did not test what it intended.

1. **The outgoing-data check missed an account number inside JSON.** The check
   now looks for number patterns in the full request, including JSON.

2. **A correction test did not make a real correction.** It chose the same
   column the matcher had already suggested. I changed it to use a different
   column, so the test checks that the correction is saved.

3. **A test checked the wrong part of an explanation.** It expected every
   explanation to start with a letter, even though some start with a column
   name. It now checks that the explanation refers to the correct column.

## What I verified by hand

I reviewed these important parts of the program:

- **`approval.py`** checks for approval before releasing a mapping.
- **`mapping_store.py`** records each person's decision.
- **`masking.py`** hides values the app identifies as account or ID numbers.

The sample files contain made-up data. The local `.workspace/` folder, where
uploaded files are stored, is excluded from Git.

## What remains uncertain

The matcher has only been tested with made-up files created for this project.
Real payroll files may use unfamiliar column names. We do not know how accurate
the suggestions would be on real client files, and this prototype should not be
tested with them.

# AI assistance

The project brief asks for a record of material AI assistance, the validation
work done on it, outputs that were rejected or revised, and remaining
limitations. This is that record.

Assignments 1 and 2 were drafted with help from Claude and Gemini, as recorded
in the Solution Design Report. The prototype was built with Claude. In both
cases the rule was the same: generated code, tests, and explanations are
candidates, not answers.

## Where AI helped

| Area | What it did | What I did with it |
|---|---|---|
| Component scaffolding | Drafted the module split and the dataclasses from the component table in Section 7.2 | Kept the split. Renamed several fields so the code uses the report's words — `target_field`, `source_column`, `status` — rather than generic ones. |
| The matcher's scoring | Proposed exact / alias / token-overlap / similarity tiers | Kept the tiers. Set the threshold and decided that below it a field is left unmatched rather than guessed at. That decision is mine and it is the one I would defend first. |
| Tests | Proposed most of the test cases, one file per implementation step | Read every assertion. Three failed on the first run and all three were real; see below. |
| The browser workbench | Drafted the Flask routes and templates | Kept the structure. Changed the review screen so the reason and the masked sample sit beside each match, because a reviewer deciding without seeing the data is guessing. |
| Documentation | Drafted the README structure and the docs/ files | Rewrote the limitations section. The first draft understated them. |

## What I rejected or changed

**A `force` flag on the Gate.** An early draft of `release()` took
`force: bool = False` so tests could skip approval. That is exactly what NFR-08
forbids, and a convenience for tests becomes a convenience for everyone. It was
removed, and `test_the_gate_has_no_override_parameter` now reads the source and
fails if the word reappears.

**Header-only masking.** The first version of `masking.py` classified a column
as sensitive from its header alone. It is clean and it leaks: legacy exports
arrive with headers like "Field 7". I added value-based classification and
wrote `unnamed_columns.csv` to test it.

**An outbound log that only logged.** The first version recorded what was sent
after sending it. Reading a log after the fact catches a leak that already
happened. The logger now checks the payload before it writes and refuses to
send if anything in it still looks like a full account number.

**A hard dependency on `cryptography`.** Making it required meant the prototype
would not start without a key. Making encryption optional, and saying plainly
in the README that it is off by default, is honest; a hard dependency that
everyone disables is not.

**Tests that checked their own setup.** Several proposed tests asserted things
the fixture had just arranged. They passed and proved nothing. They were
replaced with tests that compare against the original file on disk.

## The three tests that failed on the first run

All three were real, and two of them were defects in my code rather than in the
tests.

1. **`test_the_outbound_log_refuses_a_payload_that_still_has_a_secret` did not
   raise.** The guard split text on whitespace and commas, so an account number
   embedded in JSON (`["491820374651"]`) was never seen as a token. A real hole
   in the control: the guard would not have caught the leak it exists to catch.
   Fixed by scanning with a regex that uses character-class boundaries, so a run
   of digits inside a hex string such as a SHA-256 is not a false positive
   either.

2. **`test_a_correction_keeps_the_original_suggestion_on_the_record` failed.**
   The test corrected Hire Date to "Date of Joining" — which the matcher had
   already chosen, so nothing was being corrected. A test that proved nothing.
   Rewritten against Cost Center, where the suggestion and the correction differ.

3. **`test_every_reason_is_readable_by_a_person` failed on an assertion that
   the reason's first character is a letter.** Reasons start with a quoted
   column name. The assertion was meaningless; it was replaced with one that
   checks the reason actually names the column it is talking about.

## What I verified by hand

Per the implementation plan, these are read line by line before anything
generated goes into them:

- **`approval.py`**, the Approval Gate. Read in full. There is no path out of
  `release()` that does not either raise or find an approval record.
- **`mapping_store.py`**, the status-change logic. Read in full. `ALLOWED_TRANSITIONS`
  is the only route between statuses, and every write requires an actor.
- **`masking.py`**, the hiding rule. Read in full, and the regexes checked
  against the cases in `test_step3_masking.py` one at a time.

I also confirmed that no sample file resembles real payroll data, that no
credential or key appears anywhere in the repository, and that `.workspace/` —
where uploaded files land — is in `.gitignore`.

## What remains uncertain

The matcher has only been tested on synthetic files written by the same person
who wrote the matcher. The awkwardness in those files is awkwardness I thought
of. A real legacy export will be stranger, and the honest answer about matching
accuracy is that it is unknown until one is run through it — which, by design,
cannot happen without permission and real data handling that this prototype
does not have.

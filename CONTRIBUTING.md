# Contributing

Thanks for looking at this. It is a course prototype, so the bar is not
"production ready", but it is "a reviewer can tell what is true about it".

## Getting set up

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
```

All 91 tests should pass before you change anything. If they do not, say so in
your issue rather than working around it.

## The three places that get read line by line

Section 8.1 of the Solution Design Report names three pieces of code that a
person reads in full before any change to them is accepted, whether the change
came from a person or from an AI tool:

1. **`approval.py`** — the Approval Gate. If this is wrong, a mapping nobody
   approved can reach a payroll system.
2. **`mapping_store.py`** — the status-change logic. If this is wrong, a
   suggestion can turn into an approval without a person.
3. **`masking.py`** — the hiding rule. If this is wrong, account and ID numbers
   leak into screens, logs, and outbound payloads.

Changes to these need a test that fails before the change and passes after it.
A change that only adds behavior still needs to show that the existing control
still holds.

There is one rule with no exceptions: **the Gate gets no override.** No `force`
flag, no `skip_approval`, no admin path. `test_the_gate_has_no_override_parameter`
reads the source and fails if any of those words appear. If you think you need
one, open an issue and make the case; do not add it.

## Tests

- Tests live in `tests/`, one file per implementation step, named for the step.
- A new control gets a test in the file for its step. A new feature gets one too.
- Tests use the synthetic files in `data/samples/`. If you need a new case, add
  it to `scripts/make_samples.py` and regenerate, so the files stay reproducible.
- Never add a test fixture built from real client data, even redacted.

## Style

- Python 3.10+, type hints on anything crossing a component boundary.
- Comments explain *why*, not *what*. If a line needs a comment to say what it
  does, rename something instead.
- Every refusal says what was refused and what to do next. An error message that
  only says "invalid input" is a bug.

## Using AI assistance

AI tools are welcome for drafting code, tests, and documentation. The rules
from the project brief apply:

- Treat anything generated as a candidate, not an answer. Read it before using it.
- Do not paste real client data, credentials, or keys into an AI tool.
- Record material AI assistance in [docs/ai-assistance.md](docs/ai-assistance.md):
  what was asked, what came back, and what was changed or rejected.
- Nothing generated goes into the three files above without a human reading
  every line of it.

## Commits and pull requests

- One idea per commit. The message says what changed and why, not "fixes".
- Reference the requirement or step the change serves (`FR-02`, `Step 4`) when
  there is one.
- Say in the pull request what you ran and what you saw, not only what you
  intended.

## Reporting a problem

Open an issue with the file you used (a synthetic one), the command you ran,
what you expected, and what happened. If it involves the Gate, the status
rules, or the hiding rule, say so in the title.

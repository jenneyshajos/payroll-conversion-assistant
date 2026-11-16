# Known limitations

Written so a reviewer can tell what is actually true about this prototype
without running it. Each item says what the limitation is, why it is there, and
what a deployed version would need instead.

## Security and identity

**Sign-in is a name field, not authentication.**
Every write requires a user, and the name is recorded on every status change,
approval, and log entry. But nothing verifies that the person is who they say
they are — anyone with access to the machine can type any name. That is enough
for the traceability requirements to be demonstrated and not enough for NFR-02
to be met. A deployed version needs real identity, and project-level access
control hung off it so that only people assigned to a client's project can open
that client's files.

**At-rest encryption is off unless configured.**
Stored files get owner-only permissions. Encryption applies only when
`PCA_STORE_KEY` is set and `cryptography` is installed. The reason it is
optional rather than required is that a prototype which refuses to start
without a key is a prototype nobody runs; the reason it is in the code at all
is that leaving it out entirely would misrepresent what the design calls for.

**There is no transport security.**
The browser workbench binds to `127.0.0.1` over plain HTTP. It is not meant to
be exposed on a network, and there is nothing in it that would make that safe.

**Permission bits do not stop a privileged process.**
The stored original is marked read-only. A process running as root writes to it
anyway. The SHA-256 integrity check catches the change afterward and logs it,
which means the guarantee is detection rather than prevention. The
demonstration shows this happening rather than claiming otherwise.

## The matcher

**It reads names, not meaning.**
Column headers are compared against the template's field names and a list of
known aliases, with a similarity score as the fallback. It has no idea what a
payroll field means. On the sample messy export it matched Hire Date to
"Reference Date" when "Date of Joining" was the right column — a plausible
wrong answer, which is the most dangerous kind, because a plausible wrong match
is the one most likely to be approved without looking.

This is why every match needs a person's decision, and why the threshold is set
high enough that the matcher leaves a field unmatched rather than guessing at
it. A blank costs a data miner a minute. A wrong match approved by habit costs
somebody their paycheck.

**The alias list is hand-written.**
It covers the shorthand that showed up in the synthetic files and a handful of
real-world conventions. A legacy system nobody anticipated will use headers
that are not on it. The fallback similarity score catches some of those and
nothing catches the rest.

**No external AI service is wired up.**
The AI path is built, tested, and logged, but there is no vendor configured and
none has been approved. The tests use a recording stand-in that proves only
masked headers and ten rows would leave. Whether a real service would suggest
*better* matches than name matching is untested.

**It was tested on files written by the same person who wrote it.**
The synthetic samples are deliberately awkward, but they are awkward in ways
their author thought of. Real client exports will be stranger.

## Scope

**Only six of nine components exist.**
Validation, Export, and Implementation Team Review are designed and not built,
so FR-03, FR-05, FR-06, and FR-07 are not demonstrated. The prototype ends at
an approved mapping. [docs/scope.md](scope.md) explains the split.

**PDF is refused, not read.**
FR-01 names PDF alongside Excel and CSV. PDF is refused by name with a message
that says so. Extracting a table from a PDF needs layout analysis, and a
misread table in a payroll file is worse than a refused file.

**A match is one column to one field.**
Nothing in the prototype handles a template field that needs two client columns
combined, or one client column split across two fields. Both happen in real
conversions, and neither is in the design.

**A decision is final for the run.**
Once a match is approved or rejected it cannot be changed, because re-deciding
would discard the record of what the reviewer said first. In practice a
reviewer who changes their mind has to start the file again, which is fine for
fourteen fields and would not be for a hundred.

## Performance and quality attributes

**NFR-05 is unmeasured.**
The claim is that a data miner can review a 100-column file in under 30 minutes
without reading a manual. The workbench was built with that in mind — one row
per field, the reason and the masked sample side by side — but the number needs
a person, a file, and a clock, and none of that has happened.

**NFR-06 is not applicable yet.**
The under-10-minutes target belongs to Export, which is not built. The matching
step on a 35-row, 18-column file takes well under a second, which says nothing
useful about a real file.

**Nothing has been tested at realistic scale.**
The largest sample has 40 rows. Row count barely matters to this prototype,
since only ten rows ever leave the store and matching works on headers — but
that is an argument, not a measurement.

## Data

**Everything here is synthetic.**
No client file, no real employee, and no real account number appears in this
repository. The "bank account" and "national ID" values are random digits that
only have to look like account numbers so the hiding rule has something to
hide. Nothing in this project has been run against real payroll data, and it
should not be.

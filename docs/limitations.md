# Known limitations

This prototype demonstrates payroll-column matching and review. It is not ready
for real client data. The main limits are listed below.

## Security and identity

**Sign-in does not verify who someone is.**
The app asks for a name or email and records it with actions. Anyone can enter
any name. A real system would need verified user accounts and rules limiting
each person to their assigned client projects.

**Files are not encrypted.**
Files are stored with restricted file permissions, but the current code does
not encrypt them. Setting `PCA_STORE_KEY` does not turn on encryption. Do not
rely on this prototype to protect real payroll data.

**The browser app is not protected for network use.**
It runs on the same computer at `127.0.0.1` using plain HTTP. Do not expose it
to other computers or the internet. Optional AI requests use HTTPS, but that
does not protect files stored on the computer.

**A privileged user can change the stored original.**
The file is marked read-only for ordinary use, but a privileged process can
still change it. The system can detect a change later by comparing a SHA-256
hash. This detects tampering; it does not prevent it.

## The matcher

**A suggested match can be wrong.**
The local matcher compares column names with template names and known
alternatives. It does not understand what the values mean. For example, it
matched "Reference Date" to "Hire Date" in a sample file, even though "Date of
Joining" was the correct column. A person must check every suggestion.

**The alternatives list is limited.**
The local matcher uses a hand-written list of common column names. A client's
file may use names the list does not include.

**Optional AI has not been tested with a real service.**
Without `PCA_AI_API_KEY`, matching stays on the computer. With a key, the app
sends template field names, column headers, sensitivity labels, and up to 10
sample values per column to an OpenAI-compatible service. Values identified as
bank-account or government-ID numbers are masked; other values may be sent as
written. The request is recorded in the outbound log. The tests use a mock
service, so they do not show whether a real AI model improves matches. Do not
send real payroll data unless the service has been approved for that data.

**The examples are synthetic.**
The sample files were made for this project. Real client files may have
different layouts and harder-to-match column names.

## Scope

**The prototype stops after people approve the column matches.**
It does not check payroll rows, create an import file, or support team review.
See [docs/scope.md](scope.md) for what is and is not included.

**PDF files are not supported.**
The app clearly refuses PDFs. Reading tables in PDFs is a separate task, and a
misread payroll table could cause errors.

**Each match connects one source column to one template field.**
The app cannot combine two source columns into one field or split one source
column across two fields.

**A decision cannot be changed after it is made.**
If a reviewer changes their mind, they must start again with the file.

## Performance and quality attributes

**The review-time goal has not been tested.**
The goal is to review a 100-column file in under 30 minutes without a manual.
No timed review has been done.

**The conversion-time goal does not apply yet.**
The goal is to convert a file in under 10 minutes, but file conversion is not
part of this prototype.

**Large files have not been tested.**
The largest sample has 40 rows. The app only shares up to 10 sample rows with
the matcher, but performance on real files has not been measured.

## Data

**Use sample data only.**
The files in this project contain made-up employee details and numbers. The app
has not been tested with real payroll data and should not be used with it.

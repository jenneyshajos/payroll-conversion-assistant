# Security and privacy

This prototype handles the shape of payroll data, which is among the most
sensitive data an employer holds. The rules below are not optional.

## Use synthetic data only

Everything in `data/samples/` is invented by `scripts/make_samples.py`. No
client file, no real employee, and no real account number appears anywhere in
this repository, and none should ever be added.

**Do not upload a real client export to this prototype.** It is a course
project running on a developer's machine without real authentication, without
access control, and with encryption off by default.

## Never commit

- Client files, exports, or extracts, redacted or not
- Personal data of any kind
- Credentials, API keys, tokens, or connection strings
- The `.workspace/` directory, which holds whatever has been uploaded
  (it is in `.gitignore`; check before you commit anyway)

## What the prototype does protect

| Control | Where | What it does |
|---|---|---|
| Hiding rule | `masking.py` | Bank and ID numbers keep only their last four digits on every screen, in every log, and in anything sent outward. Catches columns by header *and* by value. |
| Outbound guard | `audit.py` | Refuses to send a payload that still contains something shaped like a full account or ID number, so a bug in the hiding rule stops the send instead of recording the leak. |
| Sample limit | `document_store.py` | At most ten rows per column ever leave the Document Store. The whole file never does. |
| Read-only original | `document_store.py` | The stored client file is marked read-only, and a SHA-256 check detects any change that got through. |
| Access log | `audit.py` | Every read, write, refusal, and block is recorded with the person and the time. |
| Approval Gate | `approval.py` | Nothing is released without a recorded human approval. There is no override. |

## What it does not protect

- **Identity.** Sign-in is a name field. Anyone with access to the machine can
  type any name. A deployed version needs real authentication and project-level
  access control.
- **Data at rest.** Encryption is applied only when `PCA_STORE_KEY` is set and
  `cryptography` is installed. Otherwise files are protected by owner-only
  filesystem permissions.
- **Data in transit.** The browser workbench binds to `127.0.0.1` over plain
  HTTP. It is not meant to be exposed on a network.
- **A privileged process.** Permission bits do not stop root. The integrity
  check detects tampering after the fact; it does not prevent it.

## Reporting a problem

This is a student project with no deployment. If you find a security problem,
open a GitHub issue describing it, or email
[jenneyshajos2024@fau.edu](mailto:jenneyshajos2024@fau.edu). Please do not
include real data in the report.

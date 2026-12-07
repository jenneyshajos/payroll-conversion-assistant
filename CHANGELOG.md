# Changelog

Notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## Unreleased

### Added
- Optional AI column suggestions through an OpenAI-compatible service, turned
  on with `PCA_AI_API_KEY`. Requests are logged in the outbound log, and
  suggestions are never approved automatically.
- Architecture diagram and component table in the README.
- Code of Conduct, changelog, issue templates, and a pull request template.
- Screenshots of the files, review, and logs screens in the README.

### Changed
- Generated IDs now start with a letter after the prefix (for example
  `file-x6ec6a56359a5`), so the masking check does not mistake an all-digit ID
  for an account number.
- The `ingest_accepted` log entry no longer mentions at-rest encryption.
- The tests badge now shows the live result of the GitHub Actions run.
- Simplified and clarified the project documentation.

### Removed
- The unused file-encryption setting. `PCA_STORE_KEY` is now ignored, and stored
  files are not encrypted. A test confirms the app does not claim otherwise.

## 1.0.0 - 2026-11-16

### Added
- File Ingestion for Excel and CSV files, with PDF and empty files refused with
  a reason (FR-01).
- Document Store with an integrity hash for each stored original.
- Hiding rule for bank-account and ID numbers (NFR-01).
- Access log and outbound log (NFR-02, NFR-07).
- Column Matching Service with a suggestion or "no match found" for every
  template field (FR-02).
- Mapping Store and the status rules (NFR-04).
- Approval Log and Gate, with no override (FR-04, NFR-08).
- Command-line workbench, browser workbench, and a runnable demonstration.
- Test suite with one file per implementation step, and CI that runs the tests
  and the demonstration on every push.
- Synthetic sample files and project documentation.


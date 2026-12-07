## What changed and why

<!-- One idea per pull request. Say what changed and why, not only "fixes". -->

## Related requirement or issue

<!-- For example FR-02, NFR-01, Step 4, or #12. -->

## What I ran and what I saw

<!-- Paste the commands and their results, not only what you intended. -->

- [ ] `pytest` passes
- [ ] `python -m payroll_conversion --user you@epiuse.com demo` runs to the end

## Controls

- [ ] This does not touch `approval.py`, `mapping_store.py`, or `masking.py`
- [ ] It does touch one of them, a person has read every changed line, and a test fails before this change and passes after it

## Checklist

- [ ] Only synthetic data is used; no client data, personal data, credentials, or keys
- [ ] Documentation and `CHANGELOG.md` are updated if behavior changed
- [ ] Material AI assistance is recorded in `docs/ai-assistance.md`

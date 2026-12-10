---
name: Failed Run Report
about: Report a failed Vynix Factory workflow run
title: "[FAIL] "
labels: ["automation", "failed-run"]
---

## Workflow
- [ ] Long video (`vynix-long.yml`)
- [ ] Reels video (`vynix-reels.yml`)

## Run details
- Run ID:
- Date (America/New_York):
- Stage that failed: topic / outline / script / scenes / voiceover / render / release / zapier

## Evidence
- `output/run.json` summary:
- Log artifact name:
- Error excerpt:

## Expected behavior
- [ ] Pipeline produced a manifest even in DRY_RUN
- [ ] No traceback in `logs/run.log`
- [ ] Zapier payload recorded in `output/run.json` when publishing

## Notes
<!-- What was changed since the last successful run? -->

# WCAG checks

These test each WCAG 2.2 Level A and AA criterion in a real browser. The report says which ones are tested so far.

| File | What it holds |
|---|---|
| `states.js` | Every page and dialog the checks open. A test fails when a menu leads to a page that is not listed. |
| `checks.js` | The checks. Each problem names its criterion. |
| `faults.js` | Small pages with one planted fault each. Every criterion a check covers needs at least one. |
| `criteria.json` | The 55 criteria. `stillToTest` says what a check does not cover yet. |

```bash
cd e2e && npx playwright test --project wcag --workers 4
python3 ../scripts/generate_a11y_evidence.py --out ../artifacts/a11y    # writes WCAG_RESULTS.md; needs Python 3.11
```

A criterion passes only when every page is clean and every fault planted for it was caught. With no evidence it is "Not tested".

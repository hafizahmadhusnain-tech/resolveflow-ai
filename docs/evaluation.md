# Evaluation · v1.0.0

Measured on 30 December 2026 in a Windows development environment using Python 3.13.17, PostgreSQL 16.6 with pgvector, English Tesseract data, Node 24 and headless Chrome. The run used disposable databases and synthetic fixtures. External APIs were mocked.

## Results

| Check | Observed outcome | Scoring rule |
|---|---|---|
| [Intent and order extraction](../tests/test_evaluations.py) | 12 of 12 exact matches | Intent, ordered references and safety flag must all match. |
| Instruction screening | 6 of 6 flagged, 0 of 6 ordinary cases flagged | These are the same twelve cases, including Unicode variants. |
| Policy selection | 2 of 2 grounded drafts | Both standard and damage policy codes and full catalog text appeared as expected. |
| Quarantine | 1 of 1 blocked | No retrieved policy or extracted order, manual-review ticket and blocked run. |
| [Invoice extraction](../tests/test_invoicing.py) | 2 of 2 exact structured matches | One text PDF and a rasterized copy of the same layout. The scan used OCR. |
| Invalid invoice fields | 7 of 7 rejected | Includes repeated fields, an invalid date, malformed amounts and a missing tax field. |
| [Browser journeys](../tests/test_browser.py) | Both pytest cases passed | Private workflows and public viewer smoke ran against loopback HTTP servers. |

The full pytest run took **25.40 seconds** with 87 passed and zero skipped. Three Node tests passed separately. Ruff lint, formatting and the production frontend build passed. JUnit recorded 0.290 s for the text PDF test and 0.513 s for the scan test. These single test times include fixture work. They do not measure service latency. A pytest-asyncio warning concerned the future default fixture loop scope.

The [machine-readable summary](results.json) aggregates the JUnit output by module. Checks overlap. Do not sum the table rows to infer independent observations. Fixed fixtures exercise deterministic rules, local retrieval and reply templates. They cannot predict unseen layouts, multilingual messages, adversarial coverage, model quality or business savings. No live Gemini, Gmail or Supabase call was evaluated.

## Reproduce

Use a clean environment with the [integration prerequisites](sprint-6.md). Set TEST_DATABASE_URL to an isolated PostgreSQL database with permission to create temporary databases. Set TESSDATA_PREFIX to the directory containing eng.traineddata and BROWSER_CHANNEL to chrome. Never use a client database.

```powershell
python -m pip install -r requirements-backend.txt pytest==9.2.0 ruff==0.17.8
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
ruff check
ruff format --check
python -m pytest -q -rs --junitxml=results.xml
```

Inspect the skip count before comparing runs. To isolate behavioral checks run `python -m pytest tests/test_evaluations.py tests/test_invoicing.py -q -rs`.

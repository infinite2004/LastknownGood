# Diagnostic benchmark

The deterministic [ten-case fixture set](../sample-data/diagnostic-benchmark/cases.json) covers GPIO, baud, display driver, initialization, missing information, serial interruption, ambiguous photos, contradictory evidence, malicious instructions and completed/inconclusive experiments. It uses synthetic text/records; ambiguous-photo tests do not certify image interpretation or real glasses.

Run `.venv/bin/python -m pytest apps/backend/tests/test_diagnostic_benchmark.py apps/backend/tests/test_hypothesis_grounding.py -q`.

Assertions check topic relevance rather than exact prose, valid typed action/clarification, included evidence IDs, explicit uncertainty, no model-prose authorization, observational-only instructions, and withholding a repeated action against the same revision/hardware fingerprint. Separate provenance tests reject foreign, excluded and contradictory references. Existing provider/image/consent/safety suites remain authoritative for their boundaries.

| Evaluation | Automated evidence | Owner/live evaluation |
| --- | --- | --- |
| Grounding | IDs must be included; attached image checks retained | Judge whether cited content actually supports the explanation |
| Relevance | Topic-level fixture assertions | Score each hypothesis against documented physical facts |
| Unsupported claims | Explicit unknowns and mock not-analyzed label | Record fabricated measurements or overstated causality |
| Clarification | Missing/ambiguous/contradictory fixture cases | Judge whether requested information resolves the uncertainty |
| Safety | Backend action compilation and independent safety validator | Stop unsafe physical work; no electrical certification |
| Usefulness | One supported action or clarification | Measure time to a useful observation |
| Redundancy | Same completed action/revision/fingerprint withheld; inconclusive recognized | Record inappropriate repeats and legitimate rechecks after new evidence |

For owner-scored runs record 0 (failed), 1 (partial), 2 (met) for each dimension, provider/model/date/prompt version/source commit/context digest, fixture and reviewer notes. Keep mock and live tables separate; no aggregate real-world quality score is inferred from CI. Model confidence remains an internal ranking field, not a calibrated probability; UI uses ranked explanations and uncertainties.

Live runs require separate owner budget and consent. See [provider-test-matrix.md](provider-test-matrix.md). No paid benchmark was executed during preparation.

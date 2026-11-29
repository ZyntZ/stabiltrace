# Contributing

Run `python -m pip install ".[test]"` and `python -m pytest -q` before proposing a change. Add a failing counterexample before changing statistical or preparation logic. Keep numerical compatibility tests separate from claims about real-world usefulness. Do not change thresholds after inspecting test data without documenting exploratory status.

Never commit patient, manufacturer-confidential, personal certificate or API-key data. A pull request should state what changed, which tests actually ran, which environments were not tested, and the impact on scope. Do not add a success badge until CI actually runs.

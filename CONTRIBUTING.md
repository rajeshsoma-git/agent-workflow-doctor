# Contributing

Start with the [no-install demo](https://rajeshsoma-git.github.io/agent-workflow-doctor/demo.html), then try the [published alpha](https://github.com/rajeshsoma-git/agent-workflow-doctor/releases/tag/v0.3.0a0).

## Reproduce a result

From the tagged source directory, Python 3.10+:

```sh
python -m pip install .
workflow-doctor analyze examples/quote.json
workflow-doctor compare examples/quote.json examples/faster-pricing.json
workflow-doctor check examples/regression-baseline.json examples/regression-candidate.json --policy examples/regression-policy.json
````

The first two commands should show a 600000 ms modeled baseline and unchanged makespan for the pricing-only improvement. The last command intentionally exits 1 because the declared candidate breaches the supplied budgets. These are synthetic calculations, not measured production performance.

## Useful issues

Open a focused issue with: release or commit, Python/OS, exact command, minimal synthetic JSON, expected vs actual output, and whether you have checked the limitations. Reproduction of an existing example, a new edge case, an onboarding snag or an adapter compatibility report is welcome. Do not submit credentials, raw private traces, customer data or confidential code. Report security issues using [SECURITY.md](SECURITY.md).

## Pull requests

Keep changes small and add a test. Run `python -m unittest discover -s tests -v`; optional integrations need their documented dependencies and test coverage. Explain assumptions and any untested cases. Never treat a modeled improvement as observed deployment performance. Maintainers review and merge on technical merit.

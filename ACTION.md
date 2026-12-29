# Agent Workflow Doctor • experimental GitHub Action

This preview checks declared workflow budgets on Linux with Python 3.10+.
The v0.5.0a0 package release predates this adapter. Marketplace publication
and real fork verification are pending.

## What it does
The action runs the existing deterministic budget comparison with a base-branch
workflow and policy and an independently checked-out proposed workflow. It uses
declared DAG durations and costs; it does not measure live latency, verify
cost/benchmark authenticity, establish equivalent quality/workload, or validate
authorization/production readiness. A green check is not proof of performance.

| Result | Exit | Meaning |
|---|---:|---|
| PASS | 0 | Every configured budget and topology condition passed |
| FAIL | 1 | At least one configured limit failed |
| BLOCKED | 1 | Required cost is unknown or topology is not expressly allowed |
| INVALID | 2 | Missing/unsafe/malformed input or invalid policy |

The step output is `status`. A GitHub step summary shows the checks, status and
numeric values; values may be null for incomplete declared costs. No arbitrary
candidate strings or exception messages enter logs, summary or output files.

## Adoption (after release)
1. In the target repository, keep versioned workflow JSON and policy JSON on
   the protected base branch at the example paths, or choose your own paths.
   Start with the provided small synthetic baseline and policy; tune budgets
   independently. At least one budget is mandatory. Relative basis-point
   budgets (100 bps = 1%) use the base's declared measurements.
2. Copy [the example PR workflow](pr-workflow.yml) to
   `.github/workflows/agent-workflow-budget.yml`. The example is intentionally
   incomplete: replace the action SHA placeholder with the actual reviewed full
   commit SHA after release. It assumes a public PR; private/cross-repository
   access must be tested in your environment.
3. The base and candidate checkouts MUST be separate and immutable for the
   duration of the job. The example pins the base SHA and PR head SHA and uses
   a pinned official Checkout version (v7.0.1, commit
   3d3c42e5aac5ba805825da76410c181273ba90b1). Never install or execute proposed
   code before or after the check in the same job. No submodule or LFS
   fetching is enabled. Use a fresh GitHub-hosted Linux runner with Python
   3.10+ available and no secrets, write token, or persistent credentials.
4. On a test PR, change only the workflow JSON and confirm the expected
   PASS and FAIL jobs; also try missing cost and invalid JSON. A changed PR
   policy cannot relax the base budget because the example reads the base copy.
   Use the synthetic candidate provided here to exercise FAIL.
5. If the signal is useful, maintainers can configure reviewed protected
   workflows/required checks using repository rules. Do not claim the sample
   alone is an adversarial enforcement boundary: PR authors may alter workflow
   definitions and declared task costs/durations. Protect workflow definitions,
   baseline and policy through independent review (rulesets/CODEOWNERS);
   validate data provenance separately. Changes intended to relax a budget or
   expected workload require separate explicit review; base updates take
   effect on a later comparison.

## Input and isolation contract
Inputs are explicitly workspace-relative JSON file paths: baseline and policy
under `trusted/`, candidate under `candidate/`. Each segment must start with
an ASCII letter or digit and may contain ASCII letters/digits, dot, underscore
or hyphen. Absolute paths, traversal, hidden path segments, symlinks anywhere
in the relative path, hardlinked files, non-regular files and files over
1 MiB are rejected. Three distinct files are required. No package installation,
network calls, or evaluation of candidate Python/shell occurs in the action;
it executes the source bundled at its own reviewed SHA via isolated Python.


## Verify this preview

In a clean Python 3.10+ environment install PyYAML 6.0.3 and run
`python -m unittest -v test_action`. This exercises the composite
shell step locally. A real fork check also needs a separate public fork and
a trusted base workflow pinned to the reviewed Action SHA. Use synthetic
fixtures only. Record the base and head repos, SHAs, run URLs and each
expected status. Confirm that changes to candidate policy cannot relax the
base budget. Never use pull_request_target to execute a fork's code.


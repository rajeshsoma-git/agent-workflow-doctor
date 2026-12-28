# Private reusable Action prototype (not published)
The adapter in this private v0.3 candidate runs the bundled trusted source,
with unchanged regression and core implementations from v0.2.0
(b698efb27f84e9909095dffdac8f893daec3935a). The CLI also includes the local
OTLP prototype. None of this is part of the existing v0.2.0 release. Do not
reference the action until a separately reviewed commit and tag exist.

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
2. Copy [the example PR workflow](../examples/pr-workflow.yml) to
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
The fixed Bash command reads arguments only from environment variables.
The path checks are intended for an isolated runner without a concurrent
untrusted process. They are not protection against hostile runner control or
a filesystem race. The adapter does not independently authenticate which Git
checkout supplied the file; trust depends on the reviewed caller workflow.

Use a standard `pull_request` trigger with read-only contents permission.
Do not use `pull_request_target`, privileged follow-up workflows, secrets,
or elevated credentials alongside checkout of untrusted PR content. Never pass
untrusted GitHub context directly into a shell script. Avoid disabling failure,
using continue-on-error, or interpreting absence of a status as success.
Only a completed successful job with PASS represents a positive model result.

## Tests / release gates
Local tests require Python 3.10+ and PyYAML (test-only, not runtime).
Run `python3 -m unittest discover -s action-tests -v` in the prototype.
These tests execute the literal Bash command parsed from action.yml and
check exit codes, runner output file, summary, missing/invalid data, blocked
evidence, budget failures, symlinks, hardlinks, FIFOs, traversal, shell
injection, Python module shadowing and basic caller configuration.
They are not a GitHub-hosted Actions run. Before release, run a real fork PR
in an approved test repo and verify each outcome, SHA pinning and a tampered
candidate policy. Run official metadata/workflow validation and independent
security review; test supported runner images/versions. Any failure is HOLD.
No new capabilities are implied for v0.2.0 and no package build or upload is
required for the action adapter itself.

## Marketplace eligibility
GitHub requires a public action repository, one root metadata file and a
unique eligible action name. Its docs also call for a repository containing
the action's necessary files; decide whether existing repo packaging meets
that requirement or use a narrowly scoped standalone action repo. Confirm name
availability, review the Marketplace Developer Agreement with the owner and
obtain permission to accept it, verify 2FA, create a new reviewed release/tag,
then select the Marketplace publication option/categories and resolve metadata
validation warnings. Never modify the already released v0.2.0 tag or claim
Marketplace publishing is GitHub vetting, a verified creator badge, adoption
or endorsement. No publishing has been performed. Actual approval/terms and
name availability have not been checked in the user's account.

Official sources (checked during prototype preparation):
- [GitHub Action metadata syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/metadata-syntax)
- [GitHub Actions secure use reference](https://docs.github.com/en/actions/reference/security/secure-use)
- [Publishing in GitHub Marketplace](https://docs.github.com/en/actions/how-tos/create-and-publish-actions/publish-in-github-marketplace)
- [Official Checkout v7.0.1 release](https://github.com/actions/checkout/releases/tag/v7.0.1)
- [Official pinned commit](https://github.com/actions/checkout/commit/3d3c42e5aac5ba805825da76410c181273ba90b1)

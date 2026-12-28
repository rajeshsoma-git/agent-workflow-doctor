# Security
Experimental software. Input is parsed as JSON data; no subprocesses, eval,
network calls or remote code are used by the runtime. The CLI accepts local
files only and caps each input at 1 MiB, and the model caps tasks at 500.
Do not supply secrets or production data. Treat files from third parties as
untrusted; avoid running any unrelated commands in a contributed skill.
Report security problems privately to the repository maintainer if a private
reporting channel is available; otherwise ask for a private channel without
posting exploit details or secrets. No independent security audit is claimed.

## Generated reports and CI policies

HTML reports contain the validated task IDs, dependency graph, declared durations/costs and policy. Review these files before sharing; no runtime prompts or traces are needed. Keep budget policies and baseline inputs protected in your CI process. A passing modeled check is not a security, quality or production reliability certification.

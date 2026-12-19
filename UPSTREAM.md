# Upstream investigation

Checked on 20 December 2026 against mini-SWE-agent revision `eea7bc9f9c5eed05a176203c4eb8734c95d26e1e`, version 3.1.0.

## Issue 1062 — partial patch lost on unsuccessful termination

The issue reports an empty submission after a limit or error even though files have already changed. The benchmark runner can subsequently remove the container. [Original report](https://github.com/SWE-agent/mini-swe-agent/issues/1062)

An independent offline reproduction ran DefaultAgent, the existing DeterministicModel, and LocalEnvironment against a temporary Git fixture. There were no paid model requests.

| Case | Exit status | Returned submission characters | Working diff characters |
| --- | --- | --- | --- |
| Explicit submission | Submitted | 119 | 119 |
| Stop after first action | LimitsExceeded | 0 | 119 |

The result confirms that the step-limit path loses the returned patch on the checked revision. Other error and time-limit paths remain to be exercised. No upstream code was modified during this investigation.

## Proposed contribution scope

Preserve a separately identified partial patch before environment cleanup. Retain the actual unsuccessful exit status. Review the agent/environment protocols and all benchmark callers before selecting the narrowest implementation. A recovery failure should retain the original exit information.

Relevant checks should cover explicit submission, empty diff, step limit after edits, model exception after edits, an unavailable environment, and multi-file changes. The original issue and existing pull requests must be checked again before submitting overlapping work. The contribution is currently at the reproduced-issue stage.

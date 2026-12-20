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

## Existing implementation discovered

Authenticated GitHub search on 20 December found an existing open implementation, PR #1073, with opt-in recovery in the SWE-bench runner and preservation of unsuccessful exit status. It addresses the same issue and includes regression coverage and a small Docker experiment. The original issue has no comments. [Existing PR](https://github.com/SWE-agent/mini-swe-agent/pull/1073)

The independent reproduction remains useful evidence. The contribution direction is now to inspect that PR for a concrete uncovered case or select another unmet issue. PatchTrials development has advanced to its own container execution backend. Any future upstream submission should identify the distinct issue it addresses and credit the original reporter and existing implementation.

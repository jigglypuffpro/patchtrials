# Shared frozen-test comparison, version 1

This protocol controls a comparison between one developer agent and a developer plus reviewer. Both use separately supplied frozen tests. The current ten-run fixture study validates execution and accounting with authored answers. Actual model performance remains unmeasured.

## Public development material

`examples/development-v1/task-set.json` pins five synthetic tasks: pagination, stable deduplication, half-open interval overlap, chunk remainders, and lexical POSIX path normalization. Each task includes defective source, an issue, unittest files, a reference repair, and authored responses. Content and directory pins reject edits, missing/added files, and symlinks. The task-set JSON itself receives a SHA-256 fingerprint in every fixture-study trace and summary.

```sh
uv run patchtrials check-tasks examples/development-v1/task-set.json
docker pull python:3.12-slim
uv run patchtrials study-fixture examples/development-v1/task-set.json --output runs/development-study
```

The fixtures submit an unchanged candidate, observe actual assertion failures, then submit the reference repair. Single-agent cases use two authored backend responses; team cases use four. These counts exercise the workflow. They establish no model quality, efficiency, or team advantage. The output contains ten complete trace/export directories, a machine-readable summary with `performance_evaluation: false`, and a combined HTML report. GitHub Actions retains the documented fixture reports as the `fixture-reports` artifact for 14 days.

This task set is public development data with visible tests and reference answers. It must never be relabelled as held-out evaluation. Changed tasks require a new version and fingerprint.

## Controlled live arms

| Control | Single developer | Developer plus reviewer |
| --- | --- | --- |
| Issue and original source | Same pinned bytes | Same pinned bytes |
| Test files | Same supplied frozen suite | Same supplied frozen suite |
| Test visibility | Visible to developer | Visible to developer and reviewer |
| Test generation during run | Disabled | Disabled |
| Model | One configured model | Same model for both roles |
| Backend call cap | 5 | 5, shared across roles |
| Candidate cap | 5 | 5 |
| Completion cap | 4096 per call | 4096 per call |
| Context | Fresh developer prompt with current files and latest evaluation feedback | Same developer structure, plus reviewer feedback |
| Acceptance | Passing frozen evaluation | Passing frozen evaluation and reviewer approval |
| Execution | Same image digest, dependencies and time limits | Same image digest, dependencies and time limits |

The automatic tester-proposal mode of `team-run` is a separate experiment. Use `--tests` in this controlled comparison so test quality does not vary between arms. The evaluator requires an original assertion failure without test errors, identical discovered test IDs and matching manifests. Empty or skipped suites, inconsistent/truncated evidence, timeouts, and infrastructure/cleanup errors remain unevaluated.

Equal caps do not imply equal token consumption, cost, latency, or number of evaluated candidates. Reviewer calls consume the team's shared allowance. A final developer response may exhaust the team budget before review. Record unused budget and actual attempts. Model socket timeouts and container control timeouts are separate; there is no global wall-clock or dollar guarantee.

## Reproducible live invocation

Live experiments require an available endpoint/model and explicit spending authorization. Before the first call, record the controller Git commit, task-set fingerprint, image digest, provider endpoint, requested model, provider pricing/version, total dollar ceiling, replicate count, and the predetermined task/arm order. Select a digest from a pre-pulled image with the task dependencies. The default mutable image tag is a convenience for fixture checks.

For the pagination task, use a fresh output directory per arm/replicate. Set `TASK_IMAGE` to the chosen image digest, and configure the endpoint/model and environment-supplied API key.

```sh
uv run patchtrials single-run examples/development-v1/pagination/source \
  --issue-file examples/development-v1/pagination/issue.txt \
  --tests examples/development-v1/pagination/tests \
  --base-url "$PATCHTRIALS_BASE_URL" --model "$PATCHTRIALS_MODEL" \
  --image "$TASK_IMAGE" --max-calls 5 --max-attempts 5 --max-output-tokens 4096 \
  --output runs/live/pagination-single-1

uv run patchtrials team-run examples/development-v1/pagination/source \
  --issue-file examples/development-v1/pagination/issue.txt \
  --tests examples/development-v1/pagination/tests \
  --base-url "$PATCHTRIALS_BASE_URL" --model "$PATCHTRIALS_MODEL" \
  --image "$TASK_IMAGE" --max-calls 5 --max-attempts 5 --max-output-tokens 4096 \
  --output runs/live/pagination-team-1
```

Repeat the same controls for every task. Predeclare a balanced live arm order and replicate count, including any provider-supported seed/settings. The authored fixture study deliberately uses fixed single-first ordering for deterministic regression checks. No live batch runner, monetary budget enforcement, or real-provider compatibility claim is supplied by that fixture command.

## Evidence and reporting

The primary result is the final exported candidate's verified suite outcome within the caps. Report controller acceptance separately, since team approval additionally needs a reviewer. Also retain every earlier candidate and its test outcome in the trace, without replacing the primary endpoint after seeing results.

Publish task/revision identity, all attempts and failures, termination reason, call counts, actual returned model IDs, provider-reported usage, elapsed time, test evidence, and cleanup status. Keep unevaluated/infrastructure cases visible in the denominator and list their causes separately. Preserve prompts, patches, final candidate files, and frozen tests. An unknown price or missing usage remains unknown; a failed/timed-out HTTP attempt may still incur charges. Authored fixtures have zero model cost because they make no provider requests.

Five small public tasks support development debugging. General effectiveness claims require a separately frozen held-out task set and a predeclared analysis after implementation decisions are fixed. The evaluator assumes cooperative candidate code because imported code shares the unittest process.

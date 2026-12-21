# PatchTrials

Compare coding-agent runs with patches, agent messages, test evidence, and a portable HTML report.

The current version provides an offline scripted demonstration, a mini-SWE-agent trajectory importer, a Docker execution backend, a frozen-suite Python evaluator, a bounded chat API client, and a versioned trace reader. The demonstration executes real Python tests in temporary directories or copied container workspaces. Agent decisions and candidate patches are predetermined, so its outcomes illustrate the workflow. Live model orchestration is scheduled in the development plan.

## Try it

Requires Python 3.11 or later. With [uv](https://docs.astral.sh/uv/), run these commands from the project directory.

```sh
git clone https://github.com/jigglypuffpro/patchtrials.git
cd patchtrials
uv run patchtrials demo
uv run patchtrials compare runs/demo/single.json runs/demo/team.json --html runs/comparison.html
```

Open `runs/demo/report.html` to inspect the full timeline. The demo uses no API key and incurs no model charges.

The fixture is a pagination bug. A first candidate repairs dropped items but misses invalid inputs. A scripted reviewer requests the missing validation, and a second candidate passes the same test file. Both candidates receive the same tests. This deliberately constructed example establishes no general performance advantage for agent teams.

For a standard pip installation, use `python -m pip install -e .` and then the `patchtrials` command.

## Import a mini-SWE-agent run

```sh
uv run patchtrials import-mini examples/mini-recorded.traj.json --output runs/imported.json --html runs/imported.html
uv run patchtrials compare runs/imported.json
```

Replace the example path with your recorded `.traj.json` file. The included example is synthetic and contains an illustrative cost, so it supplies no measured model performance. The importer supports `mini-swe-agent-1.1` object trajectories, objects with a `messages` list and no format marker, and legacy message lists. Each original message is preserved as JSON in its event artifact, including tool calls, response-style records, and multimodal content blocks. Source metadata is retained under `source`.

The importer reads and displays recorded commands. It executes no commands or model calls. `Submitted` is retained as the agent exit status, while the test outcome stays `not_evaluated`. Costs come only from recorded `info.model_stats.instance_cost`; absent costs, elapsed time, and verified test counts remain unknown. Use `--run-id` and `--issue` to override the filename-derived run ID and the first user message used as issue context.

## Run in Docker

With a running Docker engine, pull the fixture image and run the existing demo through the container backend.

```sh
docker pull python:3.12-slim
uv run patchtrials demo --backend docker --output runs/docker-demo
```

Each test command receives a fresh copy of the fixture workspace in a disposable container. The scripted agent decisions remain the same. JSON artifacts contain the command output, exit status, timeout state, elapsed time, and cleanup result.

For another workspace, supply an explicit command. Put `--command` last so its remaining arguments reach the container process.

```sh
uv run patchtrials run-container examples --output runs/command.json --html runs/command.html --timeout 15 --command python --version
```

Use `--image` to select a pre-pulled image with your task's dependencies. Runner defaults are `--network none`, one CPU, 512 MiB memory, 128 processes, dropped capabilities, and `no-new-privileges`. The process uses the source workspace owner's numeric UID/GID, and `docker cp --archive` preserves file ownership in its copy. Host directories are not mounted. Containers are forcibly removed after success, failure, or timeout. A cleanup failure is retained in the result.

Reports retain the first 64 KiB of combined command output and mark truncation. The command timeout covers attached execution; create, copy, inspect, and removal each have a separate 30-second control timeout. Temporary output files can grow until execution ends. Generic command records retain `not_evaluated` as their correctness outcome. The CLI returns the command's exit code, 124 for timeout, or 2 for an infrastructure/cleanup failure.

## Evaluate a Python repair

Supply original code, candidate code, and independently authored unittest files as three directories. Both revisions run in separate disposable containers against the same frozen suite.

```sh
docker pull python:3.12-slim
uv run patchtrials evaluate-python \
  examples/python-repair/original examples/python-repair/candidate examples/python-repair/tests \
  --output runs/evaluation.json --html runs/evaluation.html
```

The evaluator snapshots both revisions before execution and records SHA-256 manifests of source and test files. The suite and runner reach a separate root-owned container directory through a tar archive with explicit UID/GID 0, outside the candidate workspace. The test process runs as the non-root workspace owner with dropped capabilities. Suite directories use mode 755 and files use 644. Python runs with isolated imports and bytecode writing disabled. Input directories containing symlinks or special files are rejected, and host inputs stay unchanged. The workspace owner must be non-root.

A `passed` result requires an assertion failure on the original without test errors, the same ordered test IDs on both revisions, unchanged test manifests before/after each run, and a successful candidate suite. Empty suites, skipped/expected-failure tests, mismatched evidence, timeouts, truncated output, and infrastructure/cleanup errors remain `not_evaluated`. A candidate that still fails the same suite is `failed`. CLI exit codes are 0, 1, and 2 respectively. `--timeout` applies to each revision's execution, with the container runner's separate control timeouts.

Use a pre-pulled `--image` with the task's Python dependencies and flat `test*.py` unittest files, or importable test packages. The project root is added after Python's isolated standard-library paths. This first evaluator assumes cooperative candidate code: tests execute in the same Python process as imported code, so their reported results are not a defence against deliberate in-process tampering. A pass covers the supplied tests. It makes no broader correctness or model-performance claim. Test generation and model-driven handoffs are upcoming milestones.

## Record a model response

`model-request` sends one non-streaming request to a configured Chat Completions endpoint and saves its response as a trace. Set `PATCHTRIALS_API_KEY` in your environment if your endpoint requires authentication. Use `--api-key-env` to choose another environment variable.

```sh
uv run patchtrials model-request \
  --base-url "$PATCHTRIALS_BASE_URL" --model "$PATCHTRIALS_MODEL" \
  --prompt-file issue.txt --max-output-tokens 512 --timeout 30 \
  --output runs/response.json --html runs/response.html
```

The base URL is the API root, such as your provider's `/v1` endpoint. The client appends `/chat/completions` and sends `max_completion_tokens`. Your endpoint must support those fields. Use HTTPS for remote providers. The CLI permits one HTTP attempt, with no automatic retry. `--timeout` bounds socket operations, and responses are limited to 1 MiB. A timeout does not guarantee that the provider stopped generating or billing.

The Python `patchtrials.model.ChatClient` also supports message lists, tool definitions, and a shared `max_calls` limit across concurrent calls on that client. Failed HTTP attempts count toward the limit. Tool calls are recorded for later orchestration. No tools are executed by this command.

Traces preserve requested and returned model IDs, response/request IDs when available, finish reason, and provider-reported token usage. Missing usage and monetary cost remain unknown. Output-token and call limits do not establish a dollar budget. API credentials are supplied only in the request header and are not added to trace metadata. Prompts and responses are recorded, so review them before sharing traces.

HTTP behavior is tested with a local fixture server. Compatibility with a real provider and model performance have not yet been evaluated. A live run requires an endpoint, model choice, and an approved spending budget.

## Check the implementation

```sh
uv run python -m unittest discover -s tests -v
```

Real Docker integration tests can be enabled after pulling the image.

```sh
PATCHTRIALS_DOCKER_TESTS=1 uv run python -m unittest discover -s tests -v
```

Checks cover the installed CLI workflow, test execution, trajectory import, trace validation, unknown costs, HTML escaping, and actual HTTP requests against a local fixture server. Model-client cases include concurrent call limits, error accounting, redirects, timeout, malformed replies, tool calls, and usage preservation. Evaluation checks distinguish incomplete and complete repairs, reject inconclusive evidence, and preserve input files. GitHub Actions exercises real Docker execution, including suite permissions and container cleanup. Runtime code uses only the Python standard library.

## Run records

Each JSON record has a `patchtrials/1` format identifier, issue, run ID, execution kind, outcome, model cost, duration, and ordered events. An optional `agent_exit` records the agent's termination status. Each event contains `agent`, `kind`, `message`, and `artifact` strings. Missing cost and duration are displayed as unknown. An outcome records the producer's declaration and must be interpreted alongside its test evidence.

`compare` reads records and renders their contents as escaped text. It performs no model requests or command execution. `demo` executes the bundled fixture using Python's unittest runner, either locally or in Docker. `run-container` executes the supplied command and preserves its result as a trace. `model-request` records a model response with correctness left `not_evaluated`.

## Development

See [the daily plan](DAILY_PLAN.md) and [progress](PROGRESS.md).

The first live experiment will compare one coding agent against a developer and independent tester under a shared budget. A reviewer, additional model providers, and screenshot tasks follow measured results. Results will disclose model IDs, task revisions, budgets, environment, failed attempts, and evaluation limits.

Useful foundations are [mini-SWE-agent](https://github.com/SWE-agent/mini-swe-agent), [Agentless](https://github.com/OpenAutoCoder/Agentless), and the [OpenHands SDK](https://github.com/OpenHands/software-agent-sdk). This implementation was written for PatchTrials and currently has no runtime dependency on those projects. The importer follows the message and serialization shapes inspected in mini-SWE-agent revision `eea7bc9f9c5eed05a176203c4eb8734c95d26e1e`. The example fixture was authored for PatchTrials.

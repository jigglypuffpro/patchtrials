# PatchTrials

Compare coding-agent runs with patches, agent messages, test evidence, and a portable HTML report.

The first release provides an offline scripted demonstration, a mini-SWE-agent trajectory importer, and a versioned trace reader. The demonstration executes real Python tests in temporary directories. Agent decisions and candidate patches are predetermined, so its outcomes illustrate the workflow. Live model orchestration is scheduled in the development plan.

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

## Check the implementation

```sh
uv run python -m unittest discover -s tests -v
```

Checks cover the installed CLI workflow, test execution, trajectory import, trace validation, unknown costs, and HTML escaping. Runtime code uses only the Python standard library.

## Run records

Each JSON record has a `patchtrials/1` format identifier, issue, run ID, execution kind, outcome, model cost, duration, and ordered events. An optional `agent_exit` records the agent's termination status. Each event contains `agent`, `kind`, `message`, and `artifact` strings. Missing cost and duration are displayed as unknown. An outcome records the producer's declaration and must be interpreted alongside its test evidence.

`compare` reads records and renders their contents as escaped text. It performs no model requests or command execution. `demo` executes only the bundled fixture using Python's unittest runner. Temporary working directories provide filesystem separation for that fixture. A container execution backend for external repository code is planned.

## Development

See [the daily plan](DAILY_PLAN.md), [progress](PROGRESS.md), and [hackathon research](HACKATHONS.md).

The first live experiment will compare one coding agent against a developer and independent tester under a shared budget. A reviewer, additional model providers, and screenshot tasks follow measured results. Results will disclose model IDs, task revisions, budgets, environment, failed attempts, and evaluation limits.

Useful foundations are [mini-SWE-agent](https://github.com/SWE-agent/mini-swe-agent), [Agentless](https://github.com/OpenAutoCoder/Agentless), and the [OpenHands SDK](https://github.com/OpenHands/software-agent-sdk). This implementation was written for PatchTrials and currently has no runtime dependency on those projects. The importer follows the message and serialization shapes inspected in mini-SWE-agent revision `eea7bc9f9c5eed05a176203c4eb8734c95d26e1e`. The example fixture was authored for PatchTrials.

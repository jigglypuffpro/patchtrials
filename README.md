# PatchTrials

Compare coding-agent runs with patches, agent messages, test evidence, and a portable HTML report.

The first release provides an offline scripted demonstration and a versioned trace reader. The demonstration executes real Python tests in temporary directories. Agent decisions and candidate patches are predetermined, so its outcomes illustrate the workflow. Live model orchestration is scheduled in the development plan.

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

## Check the implementation

```sh
uv run python -m unittest discover -s tests -v
```

Checks cover the installed CLI workflow, test execution, trace validation, unknown costs, and HTML escaping. Runtime code uses only the Python standard library.

## Run records

Each JSON record has a `patchtrials/1` format identifier, issue, run ID, execution kind, outcome, model cost, duration, and ordered events. Each event contains `agent`, `kind`, `message`, and `artifact` strings. Missing cost and duration are displayed as unknown. An outcome records the producer's declaration and must be interpreted alongside its test evidence.

`compare` reads records and renders their contents as escaped text. It performs no model requests or command execution. `demo` executes only the bundled fixture using Python's unittest runner. Temporary working directories provide filesystem separation for that fixture. A container execution backend for external repository code is planned.

## Development

See [the daily plan](DAILY_PLAN.md), [progress](PROGRESS.md), and [hackathon research](HACKATHONS.md).

The first live experiment will compare one coding agent against a developer and independent tester under a shared budget. A reviewer, additional model providers, and screenshot tasks follow measured results. Results will disclose model IDs, task revisions, budgets, environment, failed attempts, and evaluation limits.

Useful foundations are [mini-SWE-agent](https://github.com/SWE-agent/mini-swe-agent), [Agentless](https://github.com/OpenAutoCoder/Agentless), and the [OpenHands SDK](https://github.com/OpenHands/software-agent-sdk). This initial implementation was written for PatchTrials and currently has no runtime dependency on those projects. Attribution and licenses will be recorded when adapters or external code are incorporated.

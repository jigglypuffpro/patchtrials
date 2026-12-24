# Project progress

## 20 December 2026

Working name selected — PatchTrials. Source is in this directory. Initial scope is a Python CLI and portable HTML run reports. GitHub is connected as jigglypuffpro, verified through the authenticated profile and repository listing. The public project repository is https://github.com/jigglypuffpro/patchtrials. No live model credentials or spending budget have been provided.

Completed work

- Created installable package, CLI, versioned JSON run records, comparison summaries, and HTML timelines.
- Added an offline scripted developer/tester/reviewer fixture with actual Python subprocess tests.
- Verified that the fixture fails before repair, retains failure after an incomplete candidate, and passes after the scripted complete candidate with the same tests.
- Confirmed seven checks pass through the installed package on Python 3.12 and through the source entry point on Python 3.14.
- Generated runs/demo/report.html with patches, feedback, and test output. Scripted outcomes are explicitly labelled in the report and README.
- Saved a daily plan and verified an AI hackathon shortlist against organiser sources.
- Reproduced mini-SWE-agent issue #1062 against revision eea7bc9f9c5eed05a176203c4eb8734c95d26e1e using deterministic responses and a temporary fixture. A normal submission retains 119 patch characters. A step-limit exit leaves the same 119-character working diff but returns an empty submission. This is an upstream observation, separate from the PatchTrials scripted demo.
- Created and verified the daily device-local check-in for 10 AM IST through 7 January 2027. Scheduled continuation requires this device and Codex to be available.
- Built the source distribution and wheel, and verified in the browser that the HTML comparison renders and its patch-evidence disclosure opens.
- Created the public jigglypuffpro/patchtrials repository with the user's authorization and uploaded the local commit history to main. The origin remote points to https://github.com/jigglypuffpro/patchtrials.git. Authenticated Git push works through the existing credential helper. Verified the README through the GitHub connection and ran the demo from a fresh public clone.

### Scheduled development increment

Today's plan was to advance recorded mini-SWE-agent trajectory import, originally targeted for 21 December. Preserve message evidence, distinguish agent termination from test correctness, and verify malformed input through the CLI.

- Added `patchtrials import-mini` for mini-swe-agent-1.1 objects, objects with a messages list and no format marker, and legacy lists.
- Retained each full source message as a JSON artifact and kept source metadata. Multimodal content and response-style tool records survive import.
- Displayed agent termination separately from the unevaluated outcome. Missing costs, elapsed time, and verified test counts stay unknown.
- Added a synthetic example with explicit provenance and five regression checks for import behavior, malformed files, path collisions, evidence preservation, and inert recorded commands.
- Imported both public upstream sample trajectories at the pinned revision, preserving all 6 and 22 messages respectively, and generated comparison reports.
- Implementation is on `feat/mini-trajectory-import`. The complete suite now has 12 passing tests.

### Further development requested on 20 December

Today's plan advanced to isolated execution after checking the upstream contribution. Issue #1062 already has open PR #1073 covering recovery, so UPSTREAM.md now records the overlap and the need for a distinct contribution.

- Added `run-container` and `demo --backend docker` through the normal CLI.
- Each command uses a copied workspace, the source owner's numeric UID/GID, a pre-pulled image, and bounded execution. Captured results include output, actual exit code, timeout, truncation, cleanup errors, and elapsed time.
- Added a GitHub Actions workflow with Python 3.11 and 3.14 unit jobs plus a Python 3.12 Docker integration job.
- Real Docker testing exposed copied-file and directory ownership problems. Corrected both and verified updates to existing files and creation of new files while preserving the host workspace.
- The successful CI run covers 14 unit checks and five Docker integration cases. These exercise the demo entry point, nonzero exit codes, host-file isolation, timeout cleanup, output truncation/network settings, and failed startup. [Verified CI run](https://github.com/jigglypuffpro/patchtrials/actions/runs/50662460440)
- Local lint, formatting, whitespace checks, and source/wheel builds pass. This Mac has no Docker CLI, so real container verification ran on GitHub-hosted Linux.
- Updated the README with Docker setup, command syntax, defaults, and execution/reporting limits.
- Merged the checked trajectory importer and container runner into main alongside the newer remote commit deleting HACKATHONS.md. Repaired references to the deleted file.

Next deliverable is a live model adapter followed by bounded developer/tester/reviewer orchestration. Live model requests still require an available endpoint and a spending decision. A distinct upstream contribution remains open. Subsequent evaluation must measure real models on held-out tasks before making claims about effectiveness.

## 21 December 2026

Advanced the model adapter milestone after the importer and container runner were completed early.

- Added a standard-library Chat Completions client and `model-request` CLI. Requests use explicit endpoint/model configuration, environment-supplied credentials, one attempt through the CLI, configurable output tokens, socket timeouts, and a 1 MiB response limit.
- Shared client call limits are synchronized across concurrent callers. HTTP failures and timeouts consume an attempt. Redirects are rejected and provider error bodies are omitted from diagnostics.
- Recorded assistant messages, tool-call data, requested/returned model IDs, response/request IDs, finish reason, and provider-reported usage in the existing JSON/HTML workflow. Tool calls remain recorded data. Correctness is unevaluated and monetary cost stays unknown without provider pricing.
- Added nine HTTP contract tests using an actual local fixture server. The full local suite passes 23 tests, with five Docker integration tests reserved for GitHub-hosted Linux. Lint, formatting, and source/wheel builds pass.
- GitHub Actions passed on Python 3.11 and 3.14, and its Python 3.12 Docker job passed all five real container cases. This verifies 28 distinct test cases across the jobs. [Verified CI run](https://github.com/jigglypuffpro/patchtrials/actions/runs/50684376600)
- Changed the existing device-local automation to hourly catch-up checks through 7 January. A locked, atomic daily ledger skips completed dates, prevents overlapping work across dates, and allows stale-lease recovery. Verified concurrent claims, token enforcement, terminal completion, release, and restart behavior against a temporary ledger.
- No external model request or paid API call was made. Real-provider compatibility, monetary budget accounting, and live model evaluation remain pending endpoint and spending configuration. The adapter is ready for the independent tester and bounded orchestration milestones.

## 22 December 2026

Advanced independent test evaluation, using the existing isolated executor and the completed model adapter as foundations for later agent handoffs.

- Added `evaluate-python` to run original and candidate Python projects against separately supplied unittest files. Snapshots and SHA-256 source/test manifests preserve the evaluated inputs. Both revisions are captured before either executes.
- Copied the suite and trusted runner into a separate root-owned container directory, with non-writable permissions for the candidate user. The project copy remains separate. Isolated Python execution disables bytecode writes. Symlinks and special input files are rejected.
- A pass requires a reproduced assertion failure on the original, identical ordered test IDs, frozen test manifests before/after both runs, and a passing candidate. Empty, skipped, expected-failure, truncated, timed-out, inconsistent, and infrastructure-failed evaluations remain unevaluated. Candidate failures stay visible in JSON/HTML evidence.
- Added a runnable `examples/python-repair` fixture, CLI exit statuses, HTML guidance, five local protocol checks, and two real-Docker integration cases for evaluation, suite protection, host-file preservation, and cleanup.
- The full local suite passes 28 tests, with seven Docker cases enabled in GitHub Actions. Lint, formatting, and package-build checks are included in local verification. This Mac still has no Docker engine, so container evidence comes from Linux CI.
- GitHub Actions passed all 35 test cases in the Docker-enabled Python 3.12 job, the Python 3.11/3.14 unit jobs, and the documented example CLI invocation. A permission regression exposed container-user ownership during suite copying. Fixed it using explicit root-owned tar headers and verified that the candidate user cannot write, chmod, or rename protected suite/runner paths. [Verified CI run](https://github.com/jigglypuffpro/patchtrials/actions/runs/50881233104)
- Rechecked all five previously cited hackathon organiser pages. No material deadline or build-window changes were found. The provisional Future AGI target still requires its evaluation/guard/observation integration. No registration or external message was submitted.
- This evaluator assumes cooperative candidate code because imports and tests share a Python process. It establishes evidence for the supplied suite. Model-generated test proposals, bounded developer/tester/reviewer handoffs, real-provider validation, and the distinct upstream contribution remain unfinished.

## 23 December 2026

Connected the model adapter and frozen-suite evaluator through bounded, structured role handoffs.

- Added `team-run` with `patchtrials-team/1` message envelopes. The tester proposes independent unittest files before any developer candidate exists. The coordinator freezes their manifest, evaluates each candidate against the original, and passes real failure evidence to the reviewer and subsequent developer attempt.
- Added shared call and candidate-attempt limits, strict JSON reply schemas, relative Python file proposals, and explicit accepted/exhausted/failed termination. Backend errors consume a call attempt. Malformed responses, tool calls, invalid paths, and inconclusive evaluation stop the run. Reviewer approval cannot override a failing suite.
- Recorded role prompts, replies and usage metadata, patch diffs, frozen manifests, complete evaluation records, and termination reasons. Output includes JSON/HTML plus the last candidate and tests, preserving host inputs and source directory structure. Test outcome and coordinator termination remain separate, including a passing candidate whose review budget was exhausted.
- Added an explicitly authored response fixture that exercises two candidates, revision feedback, and final acceptance. Added optional configured Chat Completions access for all roles with separate message contexts. No real-provider or paid model request was made.
- Added nine local regression checks and one real-Docker team case. Local checks include the full HTTP adapter/controller path against a local fixture server, call exhaustion at each handoff, blocked false acceptance, incomplete evaluation, malformed proposals, output preservation, and invalid input limits. The local suite passes 37 tests, with eight Docker integration cases configured in GitHub Actions.
- Local lint, formatting, whitespace, and source/wheel builds pass. This Mac has no Docker engine, so real-container verification runs in GitHub-hosted Linux. The workflow also runs the documented team CLI example.
- GitHub Actions passed the Python 3.11/3.14 unit jobs and all 45 cases in the Docker-enabled Python 3.12 job, including eight real-container cases. Both documented evaluation and team CLI examples also passed. The team fixture verified actual failure on the incomplete repair, unchanged tests across both candidates, acceptance of the complete repair, and container cleanup. [Verified CI run](https://github.com/jigglypuffpro/patchtrials/actions/runs/51152622381)
- Next work is a single-agent baseline, a pinned development-task set, and a comparison protocol under shared budgets. Live-provider validation, pricing-aware limits, held-out model evaluation, multimodal tasks, Future AGI integration, and a distinct upstream contribution remain unfinished. The last organiser-page recheck was 22 December; the next routine recheck is due 24 December.

## 24 December 2026

Connectivity returned after the first scheduled fetch timed out. Advanced the comparison baseline and development data without making paid model calls.

- Added `single-run` using the same repair/evaluation engine as `team-run`. A single developer receives actual test feedback and accepts a passing candidate. `team-run --tests` uses the identical supplied suite, skips model-generated tests, and retains the additional reviewer acceptance gate.
- Added five public synthetic development tasks with defective source, independent tests, reference repairs, issues, and authored single/team responses. The initial `patchtrials-development-v1` bundle pins 31 files plus directory structure; its SHA-256 fingerprint is `1f1faecf905bffef9cd400438677d582752e3c3d4579cbf87b4055e988c204a1`. Public reference answers remain development material.
- Added `check-tasks` for validation without execution and `study-fixture` for ten complete authored runs. Both strategies receive the same frozen tests and call/candidate caps. Summary JSON explicitly marks model-performance evaluation false, retains failed/exhausted cases, and links complete traces and candidate/test exports.
- Added COMPARISON_PROTOCOL.md with shared controls, actual usage reporting, separate test outcome/controller acceptance, live invocation, image/model pinning, and future held-out requirements. Equal caps do not imply equal actual token consumption, cost, or compute.
- Added eight local regression cases and one real-Docker study case. The local suite passes 45 tests with nine Docker cases deferred to Linux CI. Covered actual HTTP single-agent handoffs, shared suite/cap controls, original failure gates, content tampering, manifest mismatches, failed-case retention, and CLI exports. Lint, formatting, whitespace, and package builds pass.
- Extended CI to run the baseline and ten-run study examples and publish downloadable fixture reports with 14-day retention. This Mac still has no Docker engine, so container evidence is verified on GitHub-hosted Linux.
- The checked implementation was committed after midnight, on 25 December IST. GitHub Actions passed both Python unit jobs and all 54 cases in the Docker-enabled job, including the ten-run comparison and its cleanup checks. The documented commands passed, and the `fixture-reports` artifact was published. An earlier Docker study returned a non-success exit without case diagnostics; a repeat passed without runtime changes. Failure diagnostics and trace retention were added so a recurrence preserves its evidence. [Verified CI run](https://github.com/jigglypuffpro/patchtrials/actions/runs/51646353576)
- Rechecked all five organiser pages. [Future AGI Hacks](https://spaces.geekroom.co.in/hackathons/future-agi-hacks) now advertises a $5,000 cash prize pool, increased from the $500 / ₹50,000 listing seen on 22 December. Registration remains 31 December and submission remains 7 January, 23:59 IST. The required Future AGI integration remains unfinished. [Fly.io](https://fly.io/hackmas/) now lists prize announcements on 4–7 January and additional partner awards; its submission deadline is unchanged. No registration or external message was submitted.
- Next work is separately frozen held-out evaluation material and provider/pricing configuration. Actual model performance, monetary budget enforcement, live provider validation, multimodal work, Future AGI integration, and the distinct upstream contribution remain open. The next organiser recheck is due 26 December.

## Daily publication checkpoint

The 24 December increment crossed midnight before its first commit, leaving no contribution dated 24 December. Future scheduled work should start with a smaller independently useful piece, verify and publish it within an hour when possible, and target publication before 20:00 IST while the device is available. Larger work should be split across checked increments. A day is complete only after publication and relevant checks succeed. Device-local scheduling still depends on this computer, Codex, and connectivity being available.

## 25 December 2026

While publishing the preceding increment, a fresh CI run reproduced the intermittent evaluator failure. Its uploaded trace identified Docker stream multiplexing as the cause: the JSON result record could arrive in the middle of unittest's stderr progress line, making a completed run appear inconclusive.

- Unified the trusted runner's stdout/stderr onto one underlying pipe, directed unittest output to that stream, and put the result record on a new line. Candidate test failures remain failures; the parser retains its strict record and manifest checks.
- Added local and real-Docker regression cases for mixed output without trailing newlines, including stream identity, valid evaluator records, and cleanup.
- Updated the daily automation to smaller checked publication checkpoints, targeting main before 20:00 IST while online. The previous day's late publication is recorded explicitly, and the substantive baseline/task-set work will not be repeated.
- Main CI passed all 56 cases in the Docker-enabled job and both Python unit jobs after the stream fix. The mixed-stream regression, documented examples, ten-run comparison, and report upload all passed. [Verified main CI run](https://github.com/jigglypuffpro/patchtrials/actions/runs/51647713125)

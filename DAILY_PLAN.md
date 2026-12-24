# Daily development plan

Start date 20 December 2026. Timezone Asia/Kolkata. Device-local catch-up checks run hourly through 7 January 2027 while Codex and this device are available. Each check skips completed dates, avoids concurrent work, and retries unfinished work after connectivity returns. Dates are targets, with completed work and blockers recorded in PROGRESS.md. Each day's work starts by inspecting the actual repository state.

The near-term goal is an inspectable coding-agent experiment with independent test evidence, reproducible traces, and a usable report. Future AGI Hacks is the provisional submission target. Live model experiments depend on an available model endpoint and an explicit spending budget. GitHub publishing depends on connected access and a confirmed repository destination.

| Date | Work | Completion evidence |
| --- | --- | --- |
| 20 Dec | Create CLI, run schema, offline fixture, HTML comparison, tests, Git repository, and event shortlist. Inspect an upstream bug. | Runnable local demo, passing checks, saved daily plan. |
| 21 Dec | Import recorded mini-SWE-agent trajectories, preserving raw messages and distinguishing termination from verified correctness. Completed early on 20 December. | Public fixture import and malformed-input checks. |
| 22 Dec | Prioritize the independent frozen-suite evaluator after the adapter. A distinct upstream contribution remains in the backlog because #1062 overlaps existing PR #1073. | Original failure, candidate result, source/test manifests, and protected suite verified in Docker. |
| 23 Dec | Add bounded tester/developer/reviewer handoffs on the existing container and frozen-suite backends. | Tests frozen before candidates, actual failure feedback, bounded retries, and acceptance gated by evaluation. |
| 24 Dec | Add a comparable single-agent baseline, pin five public development tasks, and define a shared-budget comparison protocol. | Shared test manifests and caps, complete authored fixture runs, and live-run instructions. Actual model performance remains unmeasured. |
| 25 Dec | Define a separate held-out task set and predeclare provider/budget settings for later evaluation. The independent evaluator and test-proposal handoffs are already implemented. | Frozen task identity, analysis plan, and clearly recorded access/spending blockers. |
| 26 Dec | Build coordinator and structured agent messages. Implementation completed early on 23 December. Real-provider validation remains pending endpoint and spending configuration. | End-to-end developer–tester handoff with bounded retries. |
| 27 Dec | Add reviewer decisions grounded in patch and test results. Implemented and checked with authored responses on 23 December. | Accepted, revision-requested, exhausted, and failed run cases. |
| 28 Dec | Compare real single-agent and team runs on the pinned development tasks if endpoint and spending access are supplied. The authored fixture comparison was completed on 24 December. | Full traces, actual usage, outcomes, and failure explanations. |
| 29 Dec | Define a separate held-out task set and budget comparison protocol. | Pinned tasks, model settings, and reproducible invocation. |
| 30 Dec | Improve report navigation, cost display, and failed-run inspection. | A report that a new developer can understand unaided. |
| 31 Dec | Recheck event deadlines, register if the user authorizes form submission, and evaluate release readiness. | Deadline record and actual registration state. |
| 1 Jan | Add optional Future AGI evaluation or observation integration. | Recorded integration output if service access is available. |
| 2 Jan | Run the held-out evaluation within the approved budget. | Complete results including failed and timed-out tasks. |
| 3 Jan | Package installation and reproducibility check on a clean environment. | Fresh-install demo and pinned dependencies. |
| 4 Jan | Review implementation, documentation, and attribution. | Passing checks and accurately scoped claims. |
| 5 Jan | Prepare a short walkthrough and hackathon submission draft. | Runnable demo, source links, and submission text. |
| 6 Jan | Conduct final submission rehearsal and fix blocking failures. | New-user setup completed and deadline reverified. |
| 7 Jan | Verify final artifacts and prepare the Future AGI submission for user approval. | Complete reviewable submission before 11:59 PM IST. |

Success measures are one substantive upstream contribution, a reproducible comparison on held-out tasks, and feedback from five developers who try the tool. GitHub stars are tracked as adoption feedback.

Screenshots and browser-based UI repair remain a later milestone after the core experiment works. Hackathon eligibility and build-window restrictions must be checked against organiser rules before any entry.

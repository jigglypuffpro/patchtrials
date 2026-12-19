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

Next deliverable is recorded mini-SWE-agent trajectory import, followed by live model integration and bounded team orchestration. Subsequent evaluation must measure real models on held-out tasks before making claims about effectiveness.

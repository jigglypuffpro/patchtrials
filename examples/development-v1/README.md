# Public development tasks, version 1

Five small Python defects authored for PatchTrials: pagination boundaries, stable deduplication, half-open interval overlap, chunk remainders, and lexical POSIX path normalization.

Each task includes its issue, defective source, independent unittest suite, reference repair, and authored single/team response fixtures. All content and directory structure are pinned by task-set.json. This is public development material, with visible tests and known reference answers. It is not a held-out benchmark.

The authored fixtures intentionally submit an unchanged candidate, receive real test failures, and then submit the reference repair. A smoke run exercises ten orchestration paths and reports actual call counts. It measures no model ability or team advantage. See ../../COMPARISON_PROTOCOL.md for equal-budget controls and the live-run protocol.

Do not change a pinned release in place. Add a new task-set version when issue text, tests, source, fixtures, or reference answers change. The loader rejects changed, missing, added, or linked files.

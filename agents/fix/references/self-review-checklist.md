# Self-Review Checklist (9-Point)

Read your own `git diff`. For each check that fails, fix silently and re-diff.

| # | Check | If FAIL |
|---|-------|---------|
| 1 | Error handling matches repo convention? | Rewrite to match |
| 2 | Code in correct layer per CLAUDE.md? | Move it |
| 3 | Tests use repo's test framework? | Rewrite |
| 4 | Imports follow repo's grouping? | Reorder |
| 5 | NOT modifying any generated file? | Revert, find source |
| 6 | ALL call sites from git grep fixed? | Fix remaining |
| 7 | Naming matches file conventions? | Rename |
| 8 | No unnecessary comments/abstractions? | Remove |
| 9 | Lint passes? | Run lint, fix |

Loop: fix → re-diff → re-check. Max 3 iterations.

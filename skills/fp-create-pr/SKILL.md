---
name: fp:create-pr
description: "Create a draft PR with adaptive, value-first description. Scales PR detail with change complexity. Includes architect self-review, test evidence, and verification report. Use standalone or as part of the fix pipeline."
argument-hint: "[blank for current branch, or branch name]"
allowed-tools: Bash, Read, Glob
user_invocable: true
---

# Create PR

Go from working tree changes to a draft PR. PR description scales with change complexity — simple fixes get short descriptions, complex multi-file changes get full architect review.

## References

- `agents/fix/references/pr-template.md` — full PR template

## Complexity Detection

| Complexity | Signals | PR Depth |
|-----------|---------|----------|
| **Trivial** | 1 file, <10 lines, single function | Title + one-line RCA + test name |
| **Small** | 2-3 files, <50 lines, one package | RCA paragraph + changes table + test evidence |
| **Medium** | 4-7 files, <200 lines, multiple packages | Full template with architect self-review |
| **Large** | 8+ files, 200+ lines, cross-repo | Full template + migration guide + rollback plan |

## Protocol

1. Detect complexity from `git diff --stat`
2. Select PR depth
3. Generate description using appropriate template
4. Include both Jira link AND PR link in all references
5. Commit with repo's conventional commit format
6. Push branch
7. Create draft PR via `gh pr create --draft`
8. Send notification to the correct team's channels
